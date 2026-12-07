// SPDX-License-Identifier: GPL-3.0-only
#include "csw/recovery.hpp"
#include "csw/sector.hpp"

#include <algorithm>

namespace csw {
namespace {
constexpr std::array<std::uint8_t, recovery_header_size> header{
    'C', 'S', 'W', 'R', 'E', 'C', '0', '1', 0, 1, 0, 0, 0, 0, 0, 5};
static_assert(profile::sector_size == 65536 && profile::install_order.size() == 5);
constexpr std::uint32_t chunk_size = 4096;

std::uint32_t archive_offset(std::size_t index, Mode mode) {
    const auto bank = mode == Mode::stock ? 0u : 1u;
    return recovery_header_size + (2 * static_cast<std::uint32_t>(index) + bank) *
                                      profile::sector_size;
}

// Never parse offsets from the archive. The immutable profile alone determines
// which sectors can be restored, including the checksum sector.
Reader projected_sector(Reader current, Reader archive, std::uint32_t offset, Mode mode,
                        std::uint32_t& source_offset) {
    const auto it = std::find(profile::install_order.begin(), profile::install_order.end(), offset);
    if (it == profile::install_order.end()) {
        source_offset = offset;
        return current;
    }
    source_offset = archive_offset(static_cast<std::size_t>(it - profile::install_order.begin()),
                                   mode);
    return archive;
}

Error project_hash(Reader current, Reader archive, Mode mode) {
    std::array<std::uint8_t, chunk_size> workspace{};
    Sha256 hash_state;
    for (std::uint32_t offset = 0; offset < profile::firmware_size; offset += profile::sector_size) {
        std::uint32_t source_offset{};
        const auto source = projected_sector(current, archive, offset, mode, source_offset);
        for (std::uint32_t done = 0; done < profile::sector_size; done += chunk_size) {
            if (!source.read(source_offset + done, workspace)) {
                return Error::io;
            }
            hash_state.update(workspace);
        }
    }
    const auto expected = mode == Mode::stock ? profile::stock_firmware_sha256
                                              : profile::patched_firmware_sha256;
    return matches(hash_state.finish(), expected) ? Error::ok : Error::target;
}

bool read_memory(void* context, std::uint32_t offset, std::span<std::uint8_t> output) {
    const auto& bytes = *static_cast<const std::span<std::uint8_t>*>(context);
    std::copy_n(bytes.begin() + offset, output.size(), output.begin());
    return true;
}
} // namespace

Error create_recovery(Reader firmware, Reader language, Reader menu, Reader patch,
                      std::span<std::uint8_t> archive) {
    if (archive.size() != recovery_size) {
        return Error::packet;
    }
    const auto checked = preflight(firmware, language, menu, patch);
    if (checked.error != Error::ok) {
        return checked.error;
    }
    const auto before = checked.plan.mode;
    const auto after = before == Mode::stock ? Mode::localized : Mode::stock;
    std::copy(header.begin(), header.end(), archive.begin());
    for (std::size_t i = 0; i < profile::install_order.size(); ++i) {
        const auto offset = profile::install_order[i];
        auto original = archive.subspan(archive_offset(i, before), profile::sector_size);
        auto desired = archive.subspan(archive_offset(i, after), profile::sector_size);
        if (!firmware.read(offset, original)) {
            return Error::io;
        }
        const auto prepared = prepare_sector(firmware, patch, checked.plan, offset, desired);
        if (prepared.error != Error::ok) {
            return prepared.error;
        }
    }
    const Reader candidate{&archive, recovery_size, read_memory};
    return verify_recovery(firmware, candidate);
}

Error verify_recovery(Reader current, Reader archive) {
    if (current.size != profile::rom_size || archive.size != recovery_size) {
        return Error::packet;
    }
    std::array<std::uint8_t, recovery_header_size> actual{};
    if (!archive.read(0, actual) || actual != header) {
        return Error::packet;
    }
    const auto stock = project_hash(current, archive, Mode::stock);
    return stock == Error::ok ? project_hash(current, archive, Mode::localized) : stock;
}

Error recover_image(Reader current, Reader archive, Mode target, std::span<std::uint8_t> output) {
    if (target == Mode::unknown || output.size() != profile::rom_size) {
        return Error::firmware;
    }
    const auto verified = verify_recovery(current, archive);
    if (verified != Error::ok) {
        return verified;
    }
    for (std::uint32_t offset = 0; offset < profile::rom_size; offset += profile::sector_size) {
        std::uint32_t source_offset{};
        const auto source = projected_sector(current, archive, offset, target, source_offset);
        if (!source.read(source_offset, output.subspan(offset, profile::sector_size))) {
            return Error::io;
        }
    }
    Sha256 hash_state;
    hash_state.update(output.first(profile::firmware_size));
    const auto expected = target == Mode::stock ? profile::stock_firmware_sha256
                                                : profile::patched_firmware_sha256;
    return matches(hash_state.finish(), expected) ? Error::ok : Error::target;
}
} // namespace csw
