// SPDX-License-Identifier: GPL-3.0-only
#include "csw/installer.hpp"

#include <algorithm>

namespace csw {
namespace {
constexpr std::size_t chunk_size = 1024;
constexpr std::uint32_t boot_size = 0x10000;
constexpr std::array<std::uint8_t, 8> magic{'C', 'S', 'W', 'Z', 'H', '0', '0', '1'};

std::uint32_t be32(std::span<const std::uint8_t, 4> bytes) {
    return (std::uint32_t{bytes[0]} << 24) | (std::uint32_t{bytes[1]} << 16) |
           (std::uint32_t{bytes[2]} << 8) | bytes[3];
}

bool permitted(std::uint32_t offset, std::uint32_t length) {
    if (offset < boot_size || offset >= profile::firmware_size || length == 0 ||
        length > profile::firmware_size - offset) {
        return false;
    }
    if (offset + length > profile::protected_start &&
        !(offset == profile::checksum_offset && length == 4)) {
        return false;
    }
    const auto sector = offset - offset % profile::sector_size;
    return length <= profile::sector_size - (offset - sector) &&
           std::find(profile::install_order.begin(), profile::install_order.end(), sector) !=
               profile::install_order.end();
}

bool parse_packet(Reader reader, Plan& plan) {
    if (!verify(reader, profile::patch_size, profile::patch_sha256)) {
        return false;
    }
    std::array<std::uint8_t, 12> header{};
    if (!reader.read(0, header) || !std::equal(magic.begin(), magic.end(), header.begin()) ||
        be32(std::span(header).subspan<8, 4>()) != profile::range_count) {
        return false;
    }
    std::uint32_t position = 12;
    std::uint32_t previous_end = 0;
    for (auto& range : plan.ranges) {
        std::array<std::uint8_t, 8> fields{};
        if (!reader.read(position, fields)) {
            return false;
        }
        position += 8;
        range.offset = be32(std::span(fields).first<4>());
        range.length = be32(std::span(fields).last<4>());
        if (!permitted(range.offset, range.length) || range.offset < previous_end ||
            range.length > (reader.size - position) / 2) {
            return false;
        }
        previous_end = range.offset + range.length;
        range.before = position;
        range.after = position + range.length;
        position += 2 * range.length;
    }
    return position == reader.size;
}

bool feed(Reader reader, std::uint32_t offset, std::uint32_t length, Sha256& hash,
          bool normalize = false) {
    std::array<std::uint8_t, chunk_size> buffer{};
    while (length != 0) {
        const auto count = std::min(length, static_cast<std::uint32_t>(buffer.size()));
        auto bytes = std::span(buffer).first(count);
        if (!reader.read(offset, bytes)) {
            return false;
        }
        if (normalize) {
            update_firmware_hash(hash, offset, bytes);
        } else {
            hash.update(bytes);
        }
        length -= count;
        offset += count;
    }
    return true;
}

// Hash the entire projected firmware, not just the changed bytes. All actual
// source bytes of a range must match its expected before/after payload.
Error verify_transition(Reader firmware, Reader patch, const Plan& plan) {
    Sha256 projected;
    std::uint32_t position = 0;
    std::array<std::uint8_t, chunk_size> current{};
    std::array<std::uint8_t, chunk_size> expected{};
    for (const auto& range : plan.ranges) {
        if (!feed(firmware, position, range.offset - position, projected, true)) {
            return Error::io;
        }
        const bool forward = plan.mode == Mode::stock;
        for (std::uint32_t done = 0; done < range.length;) {
            const auto n = std::min(range.length - done, static_cast<std::uint32_t>(chunk_size));
            auto a = std::span(current).first(n);
            auto b = std::span(expected).first(n);
            if (!firmware.read(range.offset + done, a) ||
                !patch.read((forward ? range.before : range.after) + done, b)) {
                return Error::io;
            }
            if (!std::equal(a.begin(), a.end(), b.begin())) {
                return Error::source;
            }
            if (!patch.read((forward ? range.after : range.before) + done, b)) {
                return Error::io;
            }
            projected.update(b);
            done += n;
        }
        position = range.offset + range.length;
    }
    if (!feed(firmware, position, profile::firmware_size - position, projected, true)) {
        return Error::io;
    }
    const auto target = plan.mode == Mode::stock ? profile::patched_firmware_sha256
                                                 : profile::stock_firmware_sha256;
    return matches(projected.finish(), target) ? Error::ok : Error::target;
}
} // namespace

bool Reader::read(std::uint32_t offset, std::span<std::uint8_t> out) const {
    if (offset > size || out.size() > size - offset || callback == nullptr) {
        return false;
    }
    return out.empty() || callback(context, offset, out);
}

bool hash(Reader reader, std::uint32_t length, Digest& digest) {
    Sha256 state;
    if (length > reader.size || !feed(reader, 0, length, state)) {
        return false;
    }
    digest = state.finish();
    return true;
}

bool verify(Reader reader, std::uint32_t size, std::string_view expected) {
    Digest digest{};
    return reader.size == size && hash(reader, size, digest) && matches(digest, expected);
}

void update_firmware_hash(Sha256& state, std::uint32_t offset, std::span<const std::uint8_t> bytes) {
    constexpr auto first = profile::device_id_offset;
    constexpr auto last = first + profile::device_id_size;
    if (offset >= last || bytes.size() <= (offset < first ? first - offset : 0u)) {
        state.update(bytes);
        return;
    }
    const auto prefix = offset < first ? first - offset : 0u;
    const auto masked = std::min<std::size_t>(bytes.size() - prefix, last - (offset + prefix));
    constexpr std::array<std::uint8_t, profile::device_id_size> zeros{};
    state.update(bytes.first(prefix));
    state.update(std::span(zeros).first(masked));
    state.update(bytes.subspan(prefix + masked));
}

bool hash_firmware(Reader reader, Digest& digest) {
    Sha256 state;
    if (reader.size != profile::rom_size ||
        !feed(reader, 0, profile::firmware_size, state, true)) {
        return false;
    }
    digest = state.finish();
    return true;
}

Mode firmware_mode(Reader firmware) {
    Digest digest{};
    if (!hash_firmware(firmware, digest)) {
        return Mode::unknown;
    }
    if (matches(digest, profile::stock_firmware_sha256)) {
        return Mode::stock;
    }
    if (matches(digest, profile::patched_firmware_sha256)) {
        return Mode::localized;
    }
    return Mode::unknown;
}

Result preflight(Reader firmware, Reader language, Reader menu, Reader patch) {
    Result result;
    result.plan.mode = firmware_mode(firmware);
    if (result.plan.mode == Mode::unknown) {
        result.error = Error::firmware;
        return result;
    }
    // Restoring the stock OS must remain possible after deleting the language files.
    if (result.plan.mode == Mode::stock &&
        (!verify(language, profile::language_size, profile::language_sha256) ||
         !verify(menu, profile::menu_size, profile::menu_sha256))) {
        result.error = Error::resource;
        return result;
    }
    if (!parse_packet(patch, result.plan)) {
        result.error = Error::packet;
        return result;
    }
    result.error = verify_transition(firmware, patch, result.plan);
    return result;
}

const char* message(Error error) {
    switch (error) {
    case Error::ok:
        return "Verified";
    case Error::io:
        return "Read error";
    case Error::firmware:
        return "OS mismatch";
    case Error::resource:
        return "Resource error";
    case Error::packet:
        return "Patch error";
    case Error::source:
        return "Source mismatch";
    case Error::target:
        return "Target mismatch";
    }
    return "Unknown error";
}
} // namespace csw
