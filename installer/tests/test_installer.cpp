// SPDX-License-Identifier: GPL-3.0-only
#include "csw/image.hpp"
#include "csw/recovery.hpp"
#include "csw/sector.hpp"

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

void firmware_gate() {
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
} // namespace

int main() {
    hash_vectors();
    reader_bounds();
    firmware_gate();
    sector_preparation();
    recovery_gate();
    require(csw::needs_erase(0x00, 0x01) && !csw::needs_erase(0xff, 0x00), "NOR bit transition");
    for (unsigned before = 0; before < 256; ++before) {
        for (unsigned after = 0; after < 256; ++after) {
            const auto b = static_cast<std::uint8_t>(before);
            const auto a = static_cast<std::uint8_t>(after);
            require(csw::needs_erase(b, a) == ((b & a) != a), "NOR transition exhaustiveness");
        }
    }
    std::cout << "SHA-256, bounded reads, firmware gate, 65536 NOR transitions passed\n";
}
