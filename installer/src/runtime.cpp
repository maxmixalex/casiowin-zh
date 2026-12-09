// SPDX-License-Identifier: GPL-3.0-only
#include "csw/runtime.hpp"

#include <algorithm>

namespace csw {
namespace {
struct Slice {
    Reader raw;
    std::uint32_t base;
    static bool read(void* context, std::uint32_t offset, std::span<std::uint8_t> bytes) {
        const auto& self = *static_cast<Slice*>(context);
        return self.raw.read(self.base + offset, bytes);
    }
};

bool valid_bounds(Reader raw, const RuntimePlan& plan) {
    return raw.size == profile::rom_size && plan.base >= profile::firmware_size &&
           plan.base % 2 == 0 && plan.base <= raw.size && plan.length >= compact_header_size &&
           plan.length <= compact_max_size && plan.length <= raw.size - plan.base;
}
} // namespace

Error prepare_compact_runtime(Reader firmware, Reader raw, Reader language, Reader menu,
                              Reader packed, std::span<std::uint8_t> workspace, RuntimePlan& plan) {
    plan = {};
    if (workspace.size() != page_size) {
        return Error::io;
    }
    const auto mode = firmware_mode(firmware);
    if (mode == Mode::unknown) {
        return Error::firmware;
    }
    if (mode == Mode::stock &&
        (!verify(language, profile::language_size, profile::language_sha256) ||
         !verify(menu, profile::menu_size, profile::menu_sha256))) {
        return Error::resource;
    }
    CompactRecovery decoded;
    auto error = decoded.open(packed);
    if (error == Error::ok && packed.size != profile::packed_size) {
        error = Error::packet;
    }
    RuntimePlan candidate;
    if (error == Error::ok) {
        error = locate_compact(raw, packed, candidate.base);
    }
    if (error != Error::ok) {
        return error;
    }
    candidate.length = packed.size;
    if (!valid_bounds(raw, candidate)) {
        return Error::io;
    }
    Slice mapped{raw, candidate.base};
    if (!hash({&mapped, candidate.length, Slice::read}, candidate.length,
              candidate.packed_digest) ||
        !matches(candidate.packed_digest, profile::packed_sha256)) {
        return Error::source;
    }
    const auto& order = mode == Mode::stock ? profile::install_order : profile::uninstall_order;
    const auto target = mode == Mode::stock ? Mode::localized : Mode::stock;
    std::array<std::uint8_t, 256> current{};
    for (std::size_t i = 0; i < order.size(); ++i) {
        auto& sector = candidate.sectors[i];
        sector.offset = order[i];
        if (!decoded.sector_pages(sector.offset, target, candidate.base, sector.pages)) {
            return Error::source;
        }
        for (std::uint32_t p = 0; p < pages_per_sector; ++p) {
            if (!raw.read(sector.pages[p], workspace)) {
                return Error::io;
            }
            for (std::uint32_t pos = 0; pos < page_size;
                 pos += static_cast<std::uint32_t>(current.size())) {
                if (!firmware.read(sector.offset + p * page_size + pos, current)) {
                    return Error::io;
                }
                for (std::size_t j = 0; j < current.size(); ++j) {
                    const auto after = workspace[pos + j];
                    sector.changed += static_cast<std::uint32_t>(current[j] != after);
                    sector.erase |= needs_erase(current[j], after);
                }
            }
        }
    }
    candidate.source = mode;
    plan = candidate;
    return Error::ok;
}

Error prepare_runtime(Reader firmware, Reader raw, Reader language, Reader menu, Reader patch,
                      Reader packed, std::span<std::uint8_t> workspace, RuntimePlan& plan) {
    plan = {};
    if (workspace.size() != page_size) {
        return Error::io;
    }
    const auto checked = preflight(firmware, language, menu, patch);
    if (checked.error != Error::ok) {
        return checked.error;
    }
    const auto expected = prepare_all(firmware, patch, checked.plan, workspace);
    if (expected.error != Error::ok) {
        return expected.error;
    }
    RuntimePlan candidate;
    const auto error =
        prepare_compact_runtime(firmware, raw, language, menu, packed, workspace, candidate);
    if (error != Error::ok) {
        return error;
    }
    std::uint32_t changed{}, erased{};
    for (const auto& sector : candidate.sectors) {
        changed += sector.changed;
        erased += static_cast<std::uint32_t>(sector.erase);
    }
    if (candidate.source != checked.plan.mode || changed != expected.changed_bytes ||
        erased != expected.erased || expected.sectors != candidate.sectors.size()) {
        return Error::target;
    }
    plan = candidate;
    return Error::ok;
}

Error revalidate_runtime(Reader firmware, Reader raw, const RuntimePlan& plan) {
    if (plan.source != Mode::stock && plan.source != Mode::localized) {
        return Error::firmware;
    }
    if (!valid_bounds(raw, plan)) {
        return Error::source;
    }
    if (firmware_mode(firmware) != plan.source) {
        return Error::firmware;
    }
    Slice source{raw, plan.base};
    Digest actual{};
    if (!hash({&source, plan.length, Slice::read}, plan.length, actual)) {
        return Error::io;
    }
    if (actual != plan.packed_digest || !matches(actual, profile::packed_sha256)) {
        return Error::source;
    }
    // Reconstruct the page table from the live, digest-matched archive, not
    // from a cached physical mapping. Reject mutated or stale plan data.
    CompactRecovery decoded;
    if (decoded.open({&source, plan.length, Slice::read}) != Error::ok) {
        return Error::packet;
    }
    const auto& order =
        plan.source == Mode::stock ? profile::install_order : profile::uninstall_order;
    const auto target = plan.source == Mode::stock ? Mode::localized : Mode::stock;
    for (std::size_t i = 0; i < order.size(); ++i) {
        std::array<std::uint32_t, pages_per_sector> expected{};
        if (plan.sectors[i].offset != order[i] ||
            !decoded.sector_pages(order[i], target, plan.base, expected) ||
            expected != plan.sectors[i].pages) {
            return Error::source;
        }
    }
    return Error::ok;
}
} // namespace csw
