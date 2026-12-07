// SPDX-License-Identifier: GPL-3.0-only
#include "csw/sector.hpp"

#include <algorithm>

namespace csw {
namespace {
bool valid_sector(std::uint32_t offset) {
    return std::find(profile::install_order.begin(), profile::install_order.end(), offset) !=
           profile::install_order.end();
}
} // namespace

SectorPreparation prepare_sector(Reader source, Reader patch, const Plan& plan,
                                 std::uint32_t offset, std::span<std::uint8_t> desired) {
    if (plan.mode == Mode::unknown || !valid_sector(offset) ||
        desired.size() != profile::sector_size) {
        return {Error::firmware};
    }
    if (!source.read(offset, desired)) {
        return {Error::io};
    }
    const bool forward = plan.mode == Mode::stock;
    SectorPreparation result{Error::ok};
    std::array<std::uint8_t, 1024> expected{};
    std::uint32_t previous_end = 0;
    for (const auto& range : plan.ranges) {
        if (range.length == 0 || range.offset < previous_end ||
            range.offset >= profile::firmware_size ||
            range.length > profile::firmware_size - range.offset ||
            range.length > profile::sector_size - range.offset % profile::sector_size ||
            !valid_sector(range.offset - range.offset % profile::sector_size) ||
            (range.offset + range.length > profile::protected_start &&
             !(range.offset == profile::checksum_offset && range.length == 4))) {
            return {Error::packet};
        }
        previous_end = range.offset + range.length;
        if (range.offset < offset || range.offset - offset >= profile::sector_size) {
            continue;
        }
        for (std::uint32_t done = 0; done < range.length;) {
            const auto count = std::min(range.length - done,
                                        static_cast<std::uint32_t>(expected.size()));
            auto old = std::span(expected).first(count);
            auto part = desired.subspan(range.offset - offset + done, count);
            const auto before = forward ? range.before : range.after;
            const auto after = forward ? range.after : range.before;
            if (before > patch.size || range.length > patch.size - before ||
                after > patch.size || range.length > patch.size - after ||
                !patch.read(before + done, old)) {
                return {Error::io};
            }
            if (!std::equal(part.begin(), part.end(), old.begin())) {
                return {Error::source};
            }
            if (!patch.read(after + done, part)) {
                return {Error::io};
            }
            for (std::size_t i = 0; i < count; ++i) {
                result.erase |= needs_erase(old[i], part[i]);
                result.changed_bytes += static_cast<std::uint32_t>(old[i] != part[i]);
            }
            done += count;
        }
    }
    if (result.changed_bytes == 0) {
        return {Error::packet};
    }
    return result;
}

PreparationSummary prepare_all(Reader source, Reader patch, const Plan& plan,
                               std::span<std::uint8_t> workspace) {
    if (plan.mode == Mode::unknown) {
        return {Error::firmware};
    }
    const auto& order = plan.mode == Mode::stock ? profile::install_order : profile::uninstall_order;
    PreparationSummary summary{Error::ok};
    for (const auto offset : order) {
        const auto sector = prepare_sector(source, patch, plan, offset, workspace);
        if (sector.error != Error::ok) {
            return {sector.error};
        }
        ++summary.sectors;
        summary.erased += static_cast<std::uint32_t>(sector.erase);
        summary.changed_bytes += sector.changed_bytes;
    }
    return summary;
}
} // namespace csw
