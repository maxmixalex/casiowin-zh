// SPDX-License-Identifier: GPL-3.0-only
#include "csw/sector.hpp"

#include <algorithm>

namespace csw {
namespace {
bool valid_sector(std::uint32_t offset) {
    return std::find(profile::install_order.begin(), profile::install_order.end(), offset) !=
           profile::install_order.end();
}

bool valid_plan(const Plan& plan, Reader patch) {
    std::uint32_t previous_end = 0;
    for (const auto& range : plan.ranges) {
        if (range.length == 0 || range.offset < previous_end ||
            range.offset >= profile::firmware_size ||
            range.length > profile::firmware_size - range.offset ||
            range.length > profile::sector_size - range.offset % profile::sector_size ||
            !valid_sector(range.offset - range.offset % profile::sector_size) ||
            (range.offset + range.length > profile::protected_start &&
             !(range.offset == profile::checksum_offset && range.length == 4)) ||
            range.before > patch.size || range.length > patch.size - range.before ||
            range.after > patch.size || range.length > patch.size - range.after) {
            return false;
        }
        previous_end = range.offset + range.length;
    }
    return true;
}

// Build a contiguous part of a sector. The caller has verified geometry and
// bounds. A 1 KiB scratch buffer suffices even when a range spans several pages.
SectorPreparation prepare_part(Reader source, Reader patch, const Plan& plan, std::uint32_t offset,
                               std::span<std::uint8_t> desired) {
    if (!source.read(offset, desired)) {
        return {Error::io};
    }
    const auto end = offset + static_cast<std::uint32_t>(desired.size());
    const bool forward = plan.mode == Mode::stock;
    SectorPreparation result{Error::ok};
    std::array<std::uint8_t, 1024> expected{};
    for (const auto& range : plan.ranges) {
        const auto begin = std::max(range.offset, offset);
        const auto finish = std::min(range.offset + range.length, end);
        if (begin >= finish) {
            continue;
        }
        for (auto pos = begin; pos < finish;) {
            const auto count =
                std::min(finish - pos, static_cast<std::uint32_t>(expected.size()));
            auto old = std::span(expected).first(count);
            auto part = desired.subspan(pos - offset, count);
            const auto before = forward ? range.before : range.after;
            const auto after = forward ? range.after : range.before;
            const auto relative = pos - range.offset;
            if (!patch.read(before + relative, old)) {
                return {Error::io};
            }
            if (!std::equal(part.begin(), part.end(), old.begin())) {
                return {Error::source};
            }
            if (!patch.read(after + relative, part)) {
                return {Error::io};
            }
            for (std::size_t i = 0; i < count; ++i) {
                result.erase |= needs_erase(old[i], part[i]);
                result.changed_bytes += static_cast<std::uint32_t>(old[i] != part[i]);
            }
            pos += count;
        }
    }
    return result;
}

SectorPreparation prepare_pages(Reader source, Reader patch, const Plan& plan, std::uint32_t offset,
                                std::span<std::uint8_t> workspace) {
    SectorPreparation result{Error::ok};
    for (std::uint32_t done = 0; done < profile::sector_size;) {
        const auto count = std::min(profile::sector_size - done,
                                    static_cast<std::uint32_t>(workspace.size()));
        const auto part = prepare_part(source, patch, plan, offset + done, workspace.first(count));
        if (part.error != Error::ok) {
            return {part.error};
        }
        result.erase |= part.erase;
        result.changed_bytes += part.changed_bytes;
        done += count;
    }
    if (result.changed_bytes == 0) {
        return {Error::packet};
    }
    return result;
}
} // namespace

SectorPreparation prepare_sector(Reader source, Reader patch, const Plan& plan,
                                 std::uint32_t offset, std::span<std::uint8_t> desired) {
    if (plan.mode == Mode::unknown || !valid_sector(offset) ||
        desired.size() != profile::sector_size) {
        return {Error::firmware};
    }
    if (!valid_plan(plan, patch)) {
        return {Error::packet};
    }
    return prepare_pages(source, patch, plan, offset, desired);
}

PreparationSummary prepare_all(Reader source, Reader patch, const Plan& plan,
                               std::span<std::uint8_t> workspace) {
    if (plan.mode == Mode::unknown || workspace.empty() || workspace.size() > profile::sector_size) {
        return {Error::firmware};
    }
    if (!valid_plan(plan, patch)) {
        return {Error::packet};
    }
    const auto& order =
        plan.mode == Mode::stock ? profile::install_order : profile::uninstall_order;
    PreparationSummary summary{Error::ok};
    for (const auto offset : order) {
        const auto sector = prepare_pages(source, patch, plan, offset, workspace);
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
