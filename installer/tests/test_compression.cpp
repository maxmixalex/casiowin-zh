// SPDX-License-Identifier: GPL-3.0-only
#include "csw/split_recovery.hpp"

#include <algorithm>
#include <array>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <random>
#include <vector>

namespace {
namespace codec = csw::compression;
using Bytes = std::vector<std::uint8_t>;
using Page = std::array<std::uint8_t, codec::page_bytes>;
void require(bool condition, const char* message) {
    if (!condition) {
        std::cerr << "FAIL: " << message << '\n';
        std::exit(1);
    }
}
Bytes load(const char* path) {
    std::ifstream in(path, std::ios::binary | std::ios::ate);
    const auto size = in.tellg();
    require(in && size >= 0 && size < 16 * 1024 * 1024, "invalid input");
    Bytes out(static_cast<std::size_t>(size));
    in.seekg(0);
    require(static_cast<bool>(in.read(reinterpret_cast<char*>(out.data()), size)), "read failed");
    return out;
}
void codec_roundtrip() {
    std::mt19937 rng(205209);
    std::array<std::uint16_t, codec::hash_slots> scratch{};
    std::array<std::uint8_t, codec::max_block + 2> input{}, packed{}, output{};
    std::size_t compressed = 0;
    for (std::size_t i = 0; i < 500; ++i) {
        const auto length = i < 32 ? i + 1 : 1 + rng() % codec::max_block;
        for (std::size_t j = 0; j < length; ++j) {
            input[j] = static_cast<std::uint8_t>(i % 4 == 0   ? j % 7
                                                 : i % 4 == 1 ? rng()
                                                 : i % 4 == 2 ? rng() % 16
                                                              : 255);
        }
        packed[length] = 0x73;
        output[length] = 0x91;
        const auto in = std::span(input).first(length);
        const auto n = codec::encode(in, std::span(packed).first(length), scratch);
        require(packed[length] == 0x73, "encode guard byte");
        if (n != 0) {
            ++compressed;
            auto encoded = std::span(packed).first(n);
            require(n < length && codec::decode(encoded, std::span(output).first(length)) &&
                        std::equal(in.begin(), in.end(), output.begin()) && output[length] == 0x91,
                    "roundtrip or decode bounds");
            require(!codec::decode(encoded.first(n - 1), std::span(output).first(length)),
                    "truncated final literals accepted");
            require(!codec::decode(encoded, std::span(output).first(length - 1)),
                    "short output accepted");
        }
    }
    require(compressed > 150, "expected compressible fixtures");
    Page page{};
    page.fill(0xff);
    const auto original = page;
    const Bytes bad_run{0, 1, 0, 1, 7, 0x10, 0, 0, 1, 1};
    require(!codec::apply_delta(page, codec::Delta::runs, bad_run) && page == original,
            "invalid later run modified page");
    const Bytes run{0, 1, 0, 1, 7, 0x0f, 0xff, 0, 1, 2};
    require(codec::apply_delta(page, codec::Delta::runs, run) && page[1] == 7 && page.back() == 2,
            "sparse run replacement");
    Bytes mask(codec::mask_bytes + 1, 0);
    mask[0] = 1;
    mask.back() = 4;
    require(codec::apply_delta(page, codec::Delta::mask, mask) && page[0] == 4,
            "bitmap replacement");
    mask[0] = 3;
    const auto before = page;
    require(!codec::apply_delta(page, codec::Delta::mask, mask) && page == before,
            "bad bitmap modified page");
    const Bytes malformed[] = {{0x10, 0x31, 0, 0}, {0x10, 0x31, 2, 0}, {0xf0, 255}, {0}};
    for (const auto& bad : malformed) {
        require(!codec::decode(bad, page), "invalid LZ4 block accepted");
    }
    // Tiny canonical archive: all sixteen stock pages alias one raw page;
    // page 1 has a single changed byte. No native firmware in test data.
    Bytes stock(16 + 32 + 2 + codec::page_bytes, 0);
    Bytes forward(16 + 16 * 6 + 5, 0);
    const auto header = [](Bytes& b, const char* tag, std::uint8_t unique) {
        std::copy_n(tag, 8, b.begin());
        b[9] = 16;
        b[11] = unique;
        for (unsigned i = 0; i < 4; ++i) {
            b[12 + i] = static_cast<std::uint8_t>(b.size() >> (24 - 8 * i));
        }
    };
    header(stock, "CSWSTK02", 1);
    stock[48] = 16;
    std::fill(stock.begin() + 50, stock.end(), 0xff);
    header(forward, "CSWDIF02", 0);
    forward[23] = 1;
    forward[25] = forward[27] = 5;
    forward[113] = 3;
    forward[115] = 1;
    forward[116] = 7;
    codec::SplitRecovery archive;
    std::array<std::uint8_t, codec::max_block> delta{};
    require(archive.open(stock, forward) && archive.page_count() == 16 &&
                archive.page(1, true, page, delta) && page[3] == 7 && page[4] == 255 &&
                archive.page(1, false, page, delta) && page == original,
            "split archive roundtrip");
    require(!archive.page(16, true, page, delta), "out of range logical page accepted");
    stock[17] = 1;
    require(!archive.open(stock, forward) && archive.page_count() == 0 &&
                !archive.page(0, false, page, delta),
            "bad map retained old archive");
    stock[17] = 0;
    forward[27] = 6;
    require(!archive.open(stock, forward), "invalid forward size accepted");
    std::cout << "PASS: 500 codec cases, " << compressed
              << " compressed; strict split and delta bounds\n";
}
void real_archive(int argc, char** argv) {
    require(argc == 5, "usage: compression-tests STOCK DIFF ORIGINAL_PAGES LOCALIZED_PAGES");
    const auto stock = load(argv[1]), diff = load(argv[2]), original = load(argv[3]),
               localized = load(argv[4]);
    // Generate the stock archive from original pages directly, not from a
    // prebuilt archive. The sink is a bounded new-file analogue.
    codec::BackupLayout layout;
    std::array<std::uint16_t, codec::hash_slots> generation_table{};
    Page generation_buffer{};
    auto source_bytes = original;
    codec::PageSource source{&source_bytes, [](void* ctx, std::size_t i) {
                                 const auto& pages = *static_cast<Bytes*>(ctx);
                                 return std::span<const std::uint8_t>(pages).subspan(
                                     i * codec::page_bytes, codec::page_bytes);
                             }};
    require(codec::measure_backup(source, original.size() / codec::page_bytes, layout,
                                  generation_buffer, generation_table) &&
                layout.size == stock.size(),
            "streaming backup size mismatch");
    Bytes generated;
    codec::BackupSink sink{&generated,
                           [](void* ctx, std::span<const std::uint8_t> bytes) {
                               auto& result = *static_cast<Bytes*>(ctx);
                               result.insert(result.end(), bytes.begin(), bytes.end());
                               return true;
                           },
                           layout.size - 1};
    require(!codec::write_backup(source, layout, sink, generation_buffer, generation_table) &&
                generated.empty(),
            "insufficient capacity wrote a partial backup");
    sink.capacity = layout.size;
    require(codec::write_backup(source, layout, sink, generation_buffer, generation_table) &&
                generated == stock,
            "streaming backup differs from Python reference");
    codec::SplitRecovery archive;
    require(archive.open(stock, diff), "archive parse");
    require(original.size() == archive.page_count() * codec::page_bytes &&
                localized.size() == original.size(),
            "fixture page size");
    std::array<std::uint8_t, codec::max_block> scratch{}, encoded{};
    std::array<std::uint16_t, codec::hash_slots> table{};
    Page page{}, decoded{};
    for (std::size_t i = 0; i < archive.page_count(); ++i) {
        for (const bool target : {false, true}) {
            const auto& bytes = target ? localized : original;
            const auto expected =
                std::span(bytes).subspan(i * codec::page_bytes, codec::page_bytes);
            require(archive.page(i, target, page, scratch) &&
                        std::equal(page.begin(), page.end(), expected.begin()),
                    "page mismatch");
            const auto n = codec::encode(page, encoded, table);
            if (n) {
                require(codec::decode(std::span(encoded).first(n), decoded) && decoded == page,
                        "native encoder failed real page");
            }
        }
    }
    std::cout << "PASS: " << archive.page_count() * 2 << " actual endpoint pages\n";
}
} // namespace

int main(int argc, char** argv) {
    if (argc == 1) {
        codec_roundtrip();
    } else {
        real_archive(argc, argv);
    }
}
