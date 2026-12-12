// SPDX-License-Identifier: GPL-3.0-only
#include "csw/image.hpp"
#include "csw/recovery.hpp"
#include "csw/compact.hpp"
#include "csw/sector.hpp"
#include "csw/runtime.hpp"

#include <algorithm>
#include <cstdlib>
#include <iostream>
#include <string_view>
#include <vector>

namespace {
void require(bool value, std::string_view message) {
    if (!value) {
        std::cerr << "FAIL: " << message << '\n';
        std::exit(1);
    }
}

struct Memory {
    std::vector<std::uint8_t> data;
    bool fail{};
    static bool read(void* context, std::uint32_t offset, std::span<std::uint8_t> out) {
        auto& self = *static_cast<Memory*>(context);
        if (self.fail) {
            return false;
        }
        std::copy_n(self.data.begin() + offset, out.size(), out.begin());
        return true;
    }
    csw::Reader reader() {
        return {this, static_cast<std::uint32_t>(data.size()), read};
    }
};

void hash_vectors() {
    csw::Sha256 empty;
    require(csw::matches(empty.finish(),
                         "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"),
            "SHA-256 empty");
    csw::Sha256 abc;
    constexpr std::array<std::uint8_t, 3> bytes{'a', 'b', 'c'};
    abc.update(std::span(bytes).first(1));
    abc.update(std::span(bytes).last(2));
    require(csw::matches(abc.finish(),
                         "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"),
            "SHA-256 abc");
    csw::Sha256 million;
    const std::vector<std::uint8_t> data(1000, 'a');
    for (int i = 0; i < 1000; ++i) {
        million.update(data);
    }
    require(csw::matches(million.finish(),
                         "cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0"),
            "SHA-256 million a");
    require(!csw::matches(million.finish(), "bad"), "invalid hex length");
}

void reader_bounds() {
    Memory mem{{1, 2, 3, 4}};
    std::array<std::uint8_t, 2> out{};
    require(mem.reader().read(2, out) && out[0] == 3 && out[1] == 4, "valid read");
    require(!mem.reader().read(3, out), "out of bounds read");
    require(!mem.reader().read(0xffffffffu, out), "overflow read");
    mem.fail = true;
    csw::Digest hash{};
    require(!csw::hash(mem.reader(), 4, hash), "propagate read failure");
    require(!csw::Reader{}.read(0, out), "null reader rejection");
}

void device_identity() {
    Memory first{std::vector<std::uint8_t>(csw::profile::rom_size, 0x42)};
    auto second = first;
    constexpr auto offset = csw::profile::device_id_offset;
    constexpr auto size = csw::profile::device_id_size;
    std::fill_n(second.data.begin() + offset, size, 0x96);
    csw::Digest a{}, b{}, raw_a{}, raw_b{};
    require(csw::hash_firmware(first.reader(), a) && csw::hash_firmware(second.reader(), b) &&
                a == b,
            "Product ID must not be a compatibility condition");
    require(csw::hash(first.reader(), csw::profile::sector_size, raw_a) &&
                csw::hash(second.reader(), csw::profile::sector_size, raw_b) && raw_a != raw_b,
            "Raw boot hash must preserve device identity");
    for (std::uint32_t chunk : {1u, 7u, 19u, 1024u, 4096u}) {
        csw::Sha256 state;
        for (std::uint32_t pos = 0; pos < csw::profile::firmware_size;) {
            const auto count = std::min(chunk, csw::profile::firmware_size - pos);
            csw::update_firmware_hash(state, pos, std::span(second.data).subspan(pos, count));
            pos += count;
        }
        require(state.finish() == a, "Identity normalization depends on chunk size");
    }
    for (const auto neighbor : {0x1000u, offset - 1u, offset + size}) {
        second.data[neighbor] ^= 1;
        require(csw::hash_firmware(second.reader(), b) && b == a, "Bootcode affected OS identity");
    }
    second.data[csw::profile::os_start] ^= 1;
    require(csw::hash_firmware(second.reader(), b) && b != a, "OS byte excluded");
}

void firmware_gate() {
    const auto decode = [](std::string_view hex) {
        csw::Digest result{};
        constexpr std::string_view digits = "0123456789abcdef";
        require(hex.size() == result.size() * 2, "invalid profile digest length");
        for (std::size_t i = 0; i < result.size(); ++i) {
            const auto hi = digits.find(hex[2 * i]);
            const auto lo = digits.find(hex[2 * i + 1]);
            require(hi != digits.npos && lo != digits.npos, "invalid profile digest digit");
            result[i] = static_cast<std::uint8_t>((hi << 4) | lo);
        }
        return result;
    };
    const auto stock = decode(csw::profile::stock_firmware_sha256);
    const auto localized = decode(csw::profile::patched_firmware_sha256);
    require(csw::firmware_digest_mode(stock) == csw::Mode::stock &&
                csw::firmware_digest_mode(localized) == csw::Mode::localized,
            "authenticated digest must retain exact fixed ABI classification");
    auto wrong = stock;
    wrong.back() ^= 1;
    require(csw::firmware_digest_mode(wrong) == csw::Mode::unknown,
            "wrong digest must never admit fixed settings ABI");
    Memory invalid{std::vector<std::uint8_t>(csw::profile::rom_size)};
    require(csw::firmware_mode(invalid.reader()) == csw::Mode::unknown, "wrong OS rejected");
    const auto result = csw::preflight(invalid.reader(), {}, {}, {});
    require(result.error == csw::Error::firmware, "unknown firmware fails closed");
    std::vector<std::uint8_t> out(csw::profile::rom_size, 0x5a);
    require(csw::rehearse_image(invalid.reader(), {}, {}, {}, csw::Mode::stock, out).error ==
                csw::Error::firmware,
            "offline invalid source rejected");
    require(std::all_of(out.begin(), out.end(), [](auto b) { return b == 0x5a; }),
            "no output mutation before preflight");
}
void runtime_gate() {
    Memory invalid{std::vector<std::uint8_t>(csw::profile::rom_size, 0xff)};
    csw::RuntimePlan plan;
    plan.source = csw::Mode::stock;
    std::array<std::uint8_t, csw::page_size> workspace{};
    require(csw::prepare_runtime(invalid.reader(), invalid.reader(), {}, {}, {}, {}, workspace,
                                 plan) == csw::Error::firmware &&
                plan.source == csw::Mode::unknown && plan.base == 0,
            "failed preparation clears stale plan");
    plan.source = csw::Mode::localized;
    require(csw::prepare_compact_runtime(invalid.reader(), invalid.reader(), {}, {}, {}, workspace,
                                         plan) == csw::Error::firmware &&
                plan.source == csw::Mode::unknown && plan.base == 0,
            "compact preparation clears stale plan on failure");
    require(csw::revalidate_runtime(invalid.reader(), invalid.reader(), plan) ==
                csw::Error::firmware,
            "empty handoff rejected");
    plan.source = csw::Mode::stock;
    plan.base = csw::profile::rom_size - 1;
    plan.length = csw::page_size;
    require(csw::revalidate_runtime(invalid.reader(), invalid.reader(), plan) == csw::Error::source,
            "invalid raw source bounds rejected");
    require(csw::prepare_runtime(invalid.reader(), invalid.reader(), {}, {}, {}, {},
                                 std::span(workspace).first(1), plan) == csw::Error::io &&
                plan.source == csw::Mode::unknown,
            "invalid workspace cannot retain plan");
}

void recovery_gate() {
    Memory invalid{std::vector<std::uint8_t>(csw::profile::rom_size, 0xff)};
    Memory archive{std::vector<std::uint8_t>(csw::recovery_size, 0xff)};
    std::vector<std::uint8_t> output(csw::profile::rom_size, 0x5a);
    const auto sentinel = output;
    require(csw::verify_recovery(invalid.reader(), archive.reader()) == csw::Error::packet,
            "invalid archive header rejected");
    require(csw::recover_image(invalid.reader(), archive.reader(), csw::Mode::stock, output) ==
                    csw::Error::packet &&
                output == sentinel,
            "invalid archive cannot mutate output");
    const auto original_archive = archive.data;
    require(csw::create_recovery(invalid.reader(), {}, {}, {}, archive.data) ==
                    csw::Error::firmware &&
                archive.data == original_archive,
            "unknown ROM cannot generate recovery archive");
}

void sector_preparation() {
    const auto offset = csw::profile::install_order[1];
    Memory source{std::vector<std::uint8_t>(csw::profile::rom_size, 0xff)};
    Memory patch;
    csw::Plan plan;
    plan.mode = csw::Mode::stock;
    for (std::size_t i = 0; i < plan.ranges.size(); ++i) {
        const auto start = offset + static_cast<std::uint32_t>(i * 4);
        const auto at = static_cast<std::uint32_t>(patch.data.size());
        plan.ranges[i] = {start, 2, at, at + 2};
        patch.data.insert(patch.data.end(), {0xff, 0xff, 0x7f, 0x00});
    }
    std::vector<std::uint8_t> workspace(csw::profile::sector_size);
    const auto forward =
        csw::prepare_sector(source.reader(), patch.reader(), plan, offset, workspace);
    require(forward.error == csw::Error::ok && !forward.erase &&
                forward.changed_bytes == plan.ranges.size() * 2,
            "program-only sector preparation");
    require(workspace[0] == 0x7f && workspace[1] == 0 && workspace[2] == 0xff &&
                workspace[3] == 0xff && source.data[offset] == 0xff,
            "sector image and source preservation");
    std::copy(workspace.begin(), workspace.end(), source.data.begin() + offset);
    plan.mode = csw::Mode::localized;
    const auto reverse =
        csw::prepare_sector(source.reader(), patch.reader(), plan, offset, workspace);
    require(reverse.error == csw::Error::ok && reverse.erase &&
                std::all_of(workspace.begin(), workspace.end(), [](auto b) { return b == 0xff; }),
            "reverse preparation requires erase");
    source.data[offset] = 0;
    require(csw::prepare_sector(source.reader(), patch.reader(), plan, offset, workspace).error ==
                csw::Error::source,
            "source changed after preflight");
    require(csw::prepare_sector(source.reader(), patch.reader(), plan, 0, workspace).error ==
                csw::Error::firmware,
            "Bootcode sector rejected");
    require(csw::prepare_sector(source.reader(), patch.reader(), plan, offset,
                                std::span(workspace).first(1024))
                    .error == csw::Error::firmware,
            "undersized workspace rejected");
    // Exercise the exact same preparation for five sectors with a patch that
    // crosses a scratch page boundary and deliberately non-divisor page sizes.
    Memory streamed{std::vector<std::uint8_t>(csw::profile::rom_size, 0xff)};
    Memory stream_patch;
    csw::Plan stream_plan;
    stream_plan.mode = csw::Mode::stock;
    auto order = csw::profile::install_order;
    std::sort(order.begin(), order.end());
    std::uint32_t expected_changes = 0;
    for (std::size_t i = 0; i < stream_plan.ranges.size(); ++i) {
        const bool checksum = i + 1 == stream_plan.ranges.size();
        const auto length = checksum ? 4u : 6u;
        const auto start =
            checksum ? csw::profile::checksum_offset
                     : order[i % (order.size() - 1)] + static_cast<std::uint32_t>(i * 8 + 4093);
        const auto at = static_cast<std::uint32_t>(stream_patch.data.size());
        stream_plan.ranges[i] = {start, length, at, at + length};
        stream_patch.data.insert(stream_patch.data.end(), length, 0xff);
        stream_patch.data.insert(stream_patch.data.end(), length, 0x7f);
        expected_changes += length;
    }
    std::sort(stream_plan.ranges.begin(), stream_plan.ranges.end(),
              [](const auto& a, const auto& b) { return a.offset < b.offset; });
    for (const auto size : {1u, 1023u, 4096u, csw::profile::sector_size}) {
        std::vector<std::uint8_t> pages(size);
        const auto summary =
            csw::prepare_all(streamed.reader(), stream_patch.reader(), stream_plan, pages);
        require(summary.error == csw::Error::ok && summary.sectors == order.size() &&
                    summary.erased == 0 && summary.changed_bytes == expected_changes,
                "streaming and full-sector plans agree");
    }
    plan.ranges[0].length = csw::profile::sector_size + 1;
    require(csw::prepare_sector(source.reader(), patch.reader(), plan, offset, workspace).error ==
                csw::Error::packet,
            "cross-sector patch rejected");
}
void compact_archive() {
    Memory canonical{std::vector<std::uint8_t>(csw::recovery_size)};
    std::copy(csw::recovery_header.begin(), csw::recovery_header.end(), canonical.data.begin());
    for (std::uint32_t i = 0; i < csw::logical_pages; ++i) {
        const auto at = csw::recovery_header_size + i * csw::page_size;
        std::fill_n(canonical.data.begin() + at, csw::page_size, static_cast<std::uint8_t>(i % 3));
    }
    Memory packed{std::vector<std::uint8_t>(csw::compact_max_size)};
    std::uint32_t written{};
    require(csw::compact_recovery(canonical.data, packed.data, written) == csw::Error::ok,
            "encode compact archive");
    packed.data.resize(written);
    csw::CompactRecovery decoded;
    require(decoded.open(packed.reader()) == csw::Error::ok && decoded.unique_pages() == 3 &&
                written == 4 * csw::page_size,
            "compact unique page count");
    std::vector<std::uint8_t> roundtrip(csw::recovery_size);
    require(decoded.reader().read(0, roundtrip) && roundtrip == canonical.data,
            "compact archive exact roundtrip");
    for (std::uint32_t at : {0u, 15u, 16u, 4095u, 4096u, csw::recovery_size - 9}) {
        std::array<std::uint8_t, 9> partial{};
        require(decoded.reader().read(at, partial) &&
                    std::equal(partial.begin(), partial.end(), canonical.data.begin() + at),
                "compact unaligned read across boundary");
    }
    require(!decoded.reader().read(csw::recovery_size, std::span(roundtrip).first(1)),
            "compact bounds");
    Memory raw{std::vector<std::uint8_t>(csw::profile::rom_size, 0xff)};
    // Deliberately cross a scanner chunk boundary and do not assume page alignment.
    const auto location = csw::profile::firmware_size + 1020;
    std::copy(packed.data.begin(), packed.data.end(), raw.data.begin() + location);
    std::uint32_t found{};
    require(csw::locate_compact(raw.reader(), packed.reader(), found) == csw::Error::ok &&
                found == location,
            "verified contiguous source mapping");
    std::array<std::uint32_t, csw::pages_per_sector> pages{};
    require(decoded.sector_pages(csw::profile::install_order.front(), csw::Mode::localized, found,
                                 pages),
            "localized sector map");
    for (std::uint32_t i = 0; i < pages.size(); ++i) {
        const auto start =
            csw::recovery_header_size + csw::profile::sector_size + i * csw::page_size;
        require(std::equal(canonical.data.begin() + start,
                           canonical.data.begin() + start + csw::page_size,
                           raw.data.begin() + pages[i]),
                "mapped page matches canonical archive");
    }
    require(
        !decoded.sector_pages(0, csw::Mode::stock, found, pages) &&
            !decoded.sector_pages(csw::profile::install_order.front(), csw::Mode::stock, 0, pages),
        "map cannot reference firmware");
    // A valid-looking header alone cannot authorize any source.
    raw.data[location + 2 * csw::page_size] ^= 1;
    require(csw::locate_compact(raw.reader(), packed.reader(), found) == csw::Error::source &&
                found == 0,
            "corrupt raw copy rejected");
    raw.data[location + 2 * csw::page_size] ^= 1;
    std::copy(packed.data.begin(), packed.data.end(), raw.data.begin() + location + written + 2);
    require(csw::locate_compact(raw.reader(), packed.reader(), found) == csw::Error::source &&
                found == 0,
            "ambiguous copies rejected");
    packed.data[17] = 1;
    require(decoded.open(packed.reader()) == csw::Error::packet && decoded.unique_pages() == 0 &&
                !decoded.reader().read(0, std::span(roundtrip).first(1)),
            "invalid page index closes view");
    packed.data[17] = 0;
    packed.data[csw::compact_header_size - 1] = 1;
    require(decoded.open(packed.reader()) == csw::Error::packet, "nonzero padding rejected");
    packed.data[csw::compact_header_size - 1] = 0;
    packed.data.pop_back();
    require(decoded.open(packed.reader()) == csw::Error::packet, "truncated archive rejected");
}
} // namespace

int main() {
    hash_vectors();
    reader_bounds();
    firmware_gate();
    device_identity();
    sector_preparation();
    recovery_gate();
    runtime_gate();
    compact_archive();
    require(csw::needs_erase(0x00, 0x01) && !csw::needs_erase(0xff, 0x00), "NOR bit transition");
    for (unsigned before = 0; before < 256; ++before) {
        for (unsigned after = 0; after < 256; ++after) {
            const auto b = static_cast<std::uint8_t>(before);
            const auto a = static_cast<std::uint8_t>(after);
            require(csw::needs_erase(b, a) == ((b & a) != a), "NOR transition exhaustiveness");
        }
    }
    std::cout
        << "SHA-256, bounded reads, compact archive, firmware gate, 65536 NOR transitions passed\n";
}
