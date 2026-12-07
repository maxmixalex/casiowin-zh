// SPDX-License-Identifier: GPL-3.0-only
#include "csw/image.hpp"

#include <algorithm>

namespace csw {
Rehearsal rehearse_image(Reader source, Reader language, Reader menu, Reader patch, Mode expected,
                         std::span<std::uint8_t> output) {
    const auto checked = preflight(source, language, menu, patch);
    if (checked.error != Error::ok) {
        return {checked.error};
    }
    const bool install = expected == Mode::stock;
    if (expected == Mode::unknown || checked.plan.mode != expected ||
        output.size() != profile::rom_size) {
        return {Error::firmware};
    }
    // Copy the original image. All changes are limited to this disposable buffer.
    for (std::uint32_t offset = 0; offset < profile::rom_size; offset += profile::sector_size) {
        if (!source.read(offset, output.subspan(offset, profile::sector_size))) {
            return {Error::io};
        }
    }
    const auto& order = install ? profile::install_order : profile::uninstall_order;
    std::array<std::uint8_t, profile::sector_size> desired{};
    Rehearsal result{Error::ok};
    for (const auto offset : order) {
        auto sector = output.subspan(offset, profile::sector_size);
        std::copy(sector.begin(), sector.end(), desired.begin());
        for (const auto& range : checked.plan.ranges) {
            if (range.offset >= offset && range.offset - offset < profile::sector_size) {
                auto part = std::span(desired).subspan(range.offset - offset, range.length);
                if (!patch.read(install ? range.after : range.before, part)) {
                    return {Error::io};
                }
            }
        }
        bool erase = false;
        for (std::size_t i = 0; i < sector.size(); ++i) {
            erase |= needs_erase(sector[i], desired[i]);
        }
        if (erase) {
            std::fill(sector.begin(), sector.end(), 0xff);
            ++result.erased;
        }
        // NOR programming only clears bits. Verify every programmed sector.
        for (std::size_t i = 0; i < sector.size(); ++i) {
            sector[i] &= desired[i];
        }
        if (!std::equal(sector.begin(), sector.end(), desired.begin())) {
            return {Error::target};
        }
        ++result.sectors;
    }
    Sha256 final_hash;
    final_hash.update(output.first(profile::firmware_size));
    const auto target = install ? profile::patched_firmware_sha256 : profile::stock_firmware_sha256;
    if (!matches(final_hash.finish(), target)) {
        return {Error::target};
    }
    // Check every untouched sector, including user storage. No operation is
    // allowed to change it, even if the supplied ROM contains different data.
    for (std::uint32_t offset = 0; offset < profile::rom_size; offset += profile::sector_size) {
        if (std::find(order.begin(), order.end(), offset) != order.end()) {
            continue;
        }
        if (!source.read(offset, desired) ||
            !std::equal(desired.begin(), desired.end(), output.begin() + offset)) {
            return {Error::target};
        }
    }
    return result;
}
} // namespace csw
