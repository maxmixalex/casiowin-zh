// SPDX-License-Identifier: GPL-3.0-only
#include "csw/compact.hpp"

#include <algorithm>

namespace csw {
namespace {
constexpr std::array<std::uint8_t, 8> magic{'C', 'S', 'W', 'P', 'A', 'G', 'E', '1'};
constexpr std::uint32_t map_offset = 16;
constexpr std::uint32_t map_end = map_offset + 2 * logical_pages;
constexpr std::uint32_t compare_chunk = 1024;
static_assert(map_end < compact_header_size && logical_pages <= 65535);
static_assert(recovery_size == recovery_header_size + logical_pages * page_size);

std::uint32_t be32(std::span<const std::uint8_t, 4> b) {
    return (std::uint32_t{b[0]} << 24) | (std::uint32_t{b[1]} << 16) | (std::uint32_t{b[2]} << 8) |
           b[3];
}

void put32(std::span<std::uint8_t, 4> b, std::uint32_t value) {
    for (auto& byte : b) {
        byte = static_cast<std::uint8_t>(value >> 24);
        value <<= 8;
    }
}

Error compare(Reader raw, Reader file, std::uint32_t base, bool& same) {
    std::array<std::uint8_t, compare_chunk> a{}, b{};
    same = false;
    for (std::uint32_t pos = 0; pos < file.size;) {
        const auto count = std::min(compare_chunk, file.size - pos);
        auto left = std::span(a).first(count);
        auto right = std::span(b).first(count);
        if (!raw.read(base + pos, left) || !file.read(pos, right)) {
            return Error::io;
        }
        if (!std::equal(left.begin(), left.end(), right.begin())) {
            return Error::ok;
        }
        pos += count;
    }
    same = true;
    return Error::ok;
}
} // namespace

Error read_compact_map(Reader packed, std::span<std::uint16_t> indices, std::uint32_t& unique) {
    unique = 0;
    if (indices.empty() || indices.size() > (compact_header_size - map_offset) / 2) {
        return Error::packet;
    }
    const auto logical = static_cast<std::uint32_t>(indices.size());
    const auto end = map_offset + 2 * logical;
    std::array<std::uint8_t, map_offset> head{};
    if (packed.size < compact_header_size + page_size ||
        packed.size > compact_header_size + logical * page_size || !packed.read(0, head) ||
        !std::equal(magic.begin(), magic.end(), head.begin()) ||
        be32(std::span(head).subspan<8, 4>()) != logical) {
        return Error::packet;
    }
    const auto count = be32(std::span(head).subspan<12, 4>());
    if (count == 0 || count > logical || packed.size != compact_header_size + count * page_size) {
        return Error::packet;
    }
    // Read the complete map in bounded chunks, retaining canonical first-use order.
    std::array<std::uint8_t, 256> buffer{};
    std::uint32_t next = 0;
    for (std::uint32_t pos = map_offset; pos < end;) {
        const auto n = std::min(static_cast<std::uint32_t>(buffer.size()), end - pos);
        auto bytes = std::span(buffer).first(n);
        if (!packed.read(pos, bytes)) {
            return Error::packet;
        }
        for (std::uint32_t i = 0; i < n; i += 2) {
            const auto index =
                static_cast<std::uint16_t>((std::uint16_t{bytes[i]} << 8) | bytes[i + 1]);
            if (index >= count || index > next) {
                return Error::packet;
            }
            if (index == next) {
                ++next;
            }
            indices[(pos - map_offset + i) / 2] = index;
        }
        pos += n;
    }
    if (next != count) {
        return Error::packet;
    }
    for (std::uint32_t pos = end; pos < compact_header_size;) {
        const auto n =
            std::min(static_cast<std::uint32_t>(buffer.size()), compact_header_size - pos);
        auto bytes = std::span(buffer).first(n);
        if (!packed.read(pos, bytes) ||
            std::any_of(bytes.begin(), bytes.end(), [](auto b) { return b != 0; })) {
            return Error::packet;
        }
        pos += n;
    }
    unique = count;
    return Error::ok;
}

Error CompactRecovery::open(Reader packed) {
    packed_ = {};
    unique_ = 0;
    const auto error = read_compact_map(packed, indices_, unique_);
    if (error == Error::ok) {
        packed_ = packed;
    }
    return error;
}

Reader CompactRecovery::reader() {
    return unique_ == 0 ? Reader{} : Reader{this, recovery_size, read};
}

bool CompactRecovery::read(void* context, std::uint32_t offset, std::span<std::uint8_t> output) {
    const auto& self = *static_cast<CompactRecovery*>(context);
    if (self.unique_ == 0) {
        return false;
    }
    if (offset < recovery_header_size) {
        const auto n = std::min<std::size_t>(output.size(), recovery_header.size() - offset);
        std::copy_n(recovery_header.begin() + offset, n, output.begin());
        offset += static_cast<std::uint32_t>(n);
        output = output.subspan(n);
    }
    while (!output.empty()) {
        const auto logical = offset - recovery_header_size;
        const auto page = logical / page_size;
        const auto within = logical % page_size;
        const auto n = std::min(output.size(), static_cast<std::size_t>(page_size - within));
        if (page >= logical_pages ||
            !self.packed_.read(compact_header_size + self.indices_[page] * page_size + within,
                               output.first(n))) {
            return false;
        }
        offset += static_cast<std::uint32_t>(n);
        output = output.subspan(n);
    }
    return true;
}

bool CompactRecovery::sector_pages(std::uint32_t sector, Mode target, std::uint32_t raw_base,
                                   std::span<std::uint32_t, pages_per_sector> result) const {
    const auto it = std::find(profile::install_order.begin(), profile::install_order.end(), sector);
    if (unique_ == 0 || (target != Mode::stock && target != Mode::localized) ||
        it == profile::install_order.end() || raw_base < profile::firmware_size ||
        raw_base % 2 != 0 || raw_base > profile::rom_size ||
        packed_.size > profile::rom_size - raw_base) {
        return false;
    }
    const auto bank = 2 * static_cast<std::uint32_t>(it - profile::install_order.begin()) +
                      (target == Mode::stock ? 0u : 1u);
    for (std::uint32_t i = 0; i < pages_per_sector; ++i) {
        result[i] =
            raw_base + compact_header_size + indices_[bank * pages_per_sector + i] * page_size;
    }
    return true;
}

Error compact_recovery(std::span<const std::uint8_t> canonical, std::span<std::uint8_t> output,
                       std::uint32_t& size) {
    size = 0;
    if (canonical.size() != recovery_size || output.size() < compact_max_size ||
        !std::equal(recovery_header.begin(), recovery_header.end(), canonical.begin())) {
        return Error::packet;
    }
    std::fill_n(output.begin(), compact_header_size, 0);
    std::copy(magic.begin(), magic.end(), output.begin());
    put32(output.subspan<8, 4>(), logical_pages);
    std::uint32_t unique = 0;
    for (std::uint32_t i = 0; i < logical_pages; ++i) {
        const auto page = canonical.subspan(recovery_header_size + i * page_size, page_size);
        std::uint32_t index = 0;
        for (; index < unique; ++index) {
            const auto start = output.begin() + compact_header_size + index * page_size;
            if (std::equal(page.begin(), page.end(), start)) {
                break;
            }
        }
        if (index == unique) {
            std::copy(page.begin(), page.end(),
                      output.begin() + compact_header_size + unique * page_size);
            ++unique;
        }
        output[map_offset + 2 * i] = static_cast<std::uint8_t>(index >> 8);
        output[map_offset + 2 * i + 1] = static_cast<std::uint8_t>(index);
    }
    put32(output.subspan<12, 4>(), unique);
    size = compact_header_size + unique * page_size;
    return Error::ok;
}

Error locate_compact(Reader raw_flash, Reader packed, std::uint32_t& offset) {
    std::array<std::uint16_t, logical_pages> indices{};
    return locate_compact(raw_flash, packed, offset, indices);
}

Error locate_compact(Reader raw_flash, Reader packed, std::uint32_t& offset,
                     std::span<std::uint16_t> indices) {
    offset = 0;
    std::uint32_t unique{};
    if (raw_flash.size != profile::rom_size ||
        read_compact_map(packed, indices, unique) != Error::ok ||
        packed.size > profile::rom_size - profile::firmware_size) {
        return Error::packet;
    }
    return locate_compact_exact(raw_flash, packed, offset);
}

Error locate_compact_exact(Reader raw_flash, Reader packed, std::uint32_t& offset) {
    offset = 0;
    if (raw_flash.size != profile::rom_size || packed.size < compact_header_size + page_size ||
        packed.size > profile::rom_size - profile::firmware_size) {
        return Error::packet;
    }
    return locate_storage_file(raw_flash, packed, offset);
}

Error locate_storage_file(Reader raw_flash, Reader packed, std::uint32_t& offset) {
    offset = 0;
    if (raw_flash.size != profile::rom_size || packed.size < map_offset ||
        packed.size > profile::rom_size - profile::firmware_size) {
        return Error::packet;
    }
    std::array<std::uint8_t, map_offset> prefix{};
    if (!packed.read(0, prefix)) {
        return Error::io;
    }
    constexpr auto stride = compare_chunk;
    std::array<std::uint8_t, stride + map_offset> buffer{};
    const auto end = profile::rom_size - packed.size;
    unsigned matches = 0;
    unsigned candidates = 0;
    std::uint32_t found = 0;
    for (auto pos = profile::firmware_size; pos <= end; pos += stride) {
        const auto count = std::min(stride, end - pos + 1);
        if (!raw_flash.read(pos, std::span(buffer).first(count + map_offset - 1))) {
            return Error::io;
        }
        for (std::uint32_t i = 0; i < count; i += 2) {
            if (!std::equal(prefix.begin(), prefix.end(), buffer.begin() + i)) {
                continue;
            }
            if (++candidates > 16) {
                return Error::source;
            }
            bool same = false;
            const auto result = compare(raw_flash, packed, pos + i, same);
            if (result != Error::ok) {
                return result;
            }
            if (same) {
                if (++matches > 1) {
                    return Error::source;
                }
                found = pos + i;
            }
        }
    }
    if (matches != 1) {
        return Error::source;
    }
    offset = found;
    return Error::ok;
}
} // namespace csw
