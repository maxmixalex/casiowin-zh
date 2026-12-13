// SPDX-License-Identifier: GPL-3.0-only
// Isolated instruction-level codec benchmark: no flash mutation or OS calls.
#include "csw/split_plan.hpp"
#include "emu98/machine.hpp"
#include <algorithm>
#include <array>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <vector>

namespace {
namespace codec = csw::compression;
using Bytes = std::vector<std::uint8_t>;
constexpr std::uint32_t entry = 0xa8001000, job = 0xa8008000, ret = 0xa8009000, output = 0xa800a000,
                        scratch = 0xa800c000, input = 0xa800e000, first = 0xa8010000,
                        stack = 0xa807ff00;
void require(bool value, const char* message) {
    if (!value) {
        throw std::runtime_error(message);
    }
}
Bytes load(const std::filesystem::path& path) {
    std::ifstream f(path, std::ios::binary | std::ios::ate);
    require(f && f.tellg() > 0 && f.tellg() <= 4 * 1024 * 1024, "invalid file");
    Bytes data(static_cast<std::size_t>(f.tellg()));
    f.seekg(0);
    require(static_cast<bool>(f.read(reinterpret_cast<char*>(data.data()),
                                     static_cast<std::streamsize>(data.size()))),
            "read failed");
    return data;
}
void stage(emu98::Machine& m, std::uint32_t address, std::span<const std::uint8_t> data) {
    for (std::size_t i = 0; i < data.size(); ++i) {
        m.write(address + static_cast<std::uint32_t>(i), 1, data[i]);
    }
}
std::uint32_t call(emu98::Machine& m, const std::array<std::uint32_t, 8>& args,
                   std::size_t code_size, std::uint64_t& cycles) {
    for (std::size_t i = 0; i < args.size(); ++i) {
        m.write(job + static_cast<std::uint32_t>(4 * i), 4, args[i]);
    }
    m.cpu.pc = entry;
    m.cpu.pr = ret;
    m.set_sr(emu98::MD | emu98::IMASK | emu98::BL);
    m.cpu.r[4] = job;
    m.cpu.r[15] = stack;
    const auto start = m.cpu.cycles;
    while (m.cpu.pc != ret) {
        require(m.cpu.pc >= entry && m.cpu.pc - entry + 4 <= code_size,
                "codec escaped isolated worker code");
        require(m.cpu.cycles - start < (args[6] == 3 ? 200'000'000 : 10'000'000),
                "codec cycle limit");
        m.step();
        require(m.cpu.illegal == 0 && m.cpu.exceptions == 0 && m.cpu.interrupts == 0,
                "guest CPU exception");
    }
    require(m.cpu.r[15] == stack, "unbalanced worker stack");
    cycles = m.cpu.cycles - start;
    return m.cpu.r[0];
}
void equal_ram(emu98::Machine& m, std::uint32_t address, std::span<const std::uint8_t> expected) {
    for (std::size_t i = 0; i < expected.size(); ++i) {
        require(m.peek(address + static_cast<std::uint32_t>(i), 1) == expected[i],
                "guest byte mismatch");
    }
}
} // namespace
int main(int argc, char** argv) {
    try {
        require(argc == 4, "usage: emu98-compression-tests WORKER CORPUS_DIR PROFILE");
        const auto worker = load(argv[1]);
        const std::filesystem::path dir(argv[2]);
        const auto rom = load(dir / "stock.bin"), stock = load(dir / "ZHBACKUP.BIN"),
                   bundle = load(dir / "ZH_PATCH.BIN"), original = load(dir / "original-pages.bin"),
                   localized = load(dir / "localized-pages.bin");
        codec::PatchFile patch;
        csw::Reader reader{const_cast<Bytes*>(&bundle), static_cast<std::uint32_t>(bundle.size()),
                           [](void* c, std::uint32_t p, std::span<std::uint8_t> out) {
                               auto& b = *static_cast<const Bytes*>(c);
                               std::copy_n(b.begin() + p, out.size(), out.begin());
                               return true;
                           }};
        require(patch.open(reader) == csw::Error::ok, "patch failed");
        const auto diff = std::span(bundle).subspan(patch.forward_offset(), patch.forward().size);
        require(worker.size() < job - entry && original.size() == localized.size() &&
                    original.size() % codec::page_bytes == 0,
                "bad fixture");
        const auto second =
            first + static_cast<std::uint32_t>((stock.size() + 3) & ~std::size_t{3});
        require(second + diff.size() < stack - 0x4000, "guest storage exceeds fixture RAM");
        emu98::Machine machine(rom, true, emu98::NorProfile{}, argv[3]);
        stage(machine, entry, worker);
        const auto descriptor = load(dir / "host-plan.bin");
        const auto sectors = original.size() / 0x10000;
        require(sectors > 0 && sectors <= 36 && descriptor.size() == 188 + sectors * 8,
                "invalid fixture sector order");
        constexpr std::uint32_t order = 0xa8009800;
        stage(machine, order, std::span(descriptor).subspan(188, sectors * 4));
        std::uint64_t backup_cycles = 0;
        const auto generated =
            call(machine,
                 {order, static_cast<std::uint32_t>(sectors), 0xa0000000,
                  static_cast<std::uint32_t>(stock.size()), first, scratch, 3, input},
                 worker.size(), backup_cycles);
        require(generated == stock.size(), "native backup generation size drift");
        equal_ram(machine, first, stock);
        // The following reads use the archive actually generated by SH.

        stage(machine, second, diff);
        std::array<std::uint16_t, codec::hash_slots> table{};
        std::array<std::uint8_t, codec::max_block> packed{};
        std::uint64_t enc_total = 0, stock_total = 0, localized_total = 0, enc_max = 0,
                      stock_max = 0, localized_max = 0;
        const auto count = original.size() / codec::page_bytes;
        for (std::size_t i = 0; i < count; ++i) {
            const auto page = std::span(original).subspan(i * codec::page_bytes, codec::page_bytes);
            std::uint64_t cycles = 0;
            stage(machine, input, page);
            const auto n = call(machine, {input, codec::page_bytes, 0, 0, output, scratch, 2, 0},
                                worker.size(), cycles);
            const auto host_n = codec::encode(page, packed, table);
            if (n != host_n) {
                std::cerr << "page " << i << " guest " << n << " host " << host_n << " cycles "
                          << cycles << "\n";
            }
            require(n == host_n, "guest encoder length drift");
            equal_ram(machine, output, std::span(packed).first(n));
            enc_total += cycles;
            enc_max = std::max(enc_max, cycles);
            for (const auto target : {false, true}) {
                const auto& bytes = target ? localized : original;
                const auto expected =
                    std::span(bytes).subspan(i * codec::page_bytes, codec::page_bytes);
                const auto ok = call(machine,
                                     {first, static_cast<std::uint32_t>(stock.size()), second,
                                      static_cast<std::uint32_t>(diff.size()), output, scratch,
                                      target ? 1u : 0u, static_cast<std::uint32_t>(i)},
                                     worker.size(), cycles);
                require(ok == 1, "guest decode rejected valid archive");
                equal_ram(machine, output, expected);
                auto& total = target ? localized_total : stock_total;
                auto& maximum = target ? localized_max : stock_max;
                total += cycles;
                maximum = std::max(maximum, cycles);
            }
        }
        require(std::equal(rom.begin(), rom.end(), machine.flash_image().begin()) &&
                    machine.unknown_mmio().empty() && machine.nor_status()->programs == 0 &&
                    machine.nor_status()->erases == 0,
                "read-only fixture mutated Flash or MMIO");
        std::cout << "{\"backup_cycles\":" << backup_cycles << ",\"backup_bytes\":" << generated
                  << ",\"pages\":" << count << ",\"encoder_cycles\":" << enc_total
                  << ",\"stock_decoder_cycles\":" << stock_total
                  << ",\"localized_decoder_cycles\":" << localized_total
                  << ",\"encoder_max_cycles\":" << enc_max << ",\"stock_max_cycles\":" << stock_max
                  << ",\"localized_max_cycles\":" << localized_max << "}\n";
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
