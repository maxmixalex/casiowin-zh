// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "csw/installer.hpp"

namespace csw::catalog {
using Byte = std::uint8_t;
using Size = std::uint32_t;
using Bytes = std::span<const Byte>;
using Buffer = std::span<Byte>;
constexpr Size sector = 65536, end = 0x250000, page = 256;
struct Entry {
    Bytes data{};
    const Byte* row{};
    Mode mode{Mode::unknown};
    Bytes order(bool reverse = false) const;
    Size backup_size() const;
    Size source_at(Size file_offset) const;
    Size backup_at(Size address) const;
    Size length(unsigned file) const;
    bool matches(unsigned index, const Digest& digest) const;
    bool resource(unsigned file, Size offset, Buffer output) const;
    bool overlay(Size address, Buffer output) const;
};
Entry lookup(Bytes data, const Digest& os);
} // namespace csw::catalog
