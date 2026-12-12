// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "csw/profile.hpp"
#include "csw/sha256.hpp"

#include <array>
#include <cstdint>
#include <span>
#include <string_view>

namespace csw {
// An explicitly bounded, read-only source. Adapters must return false on I/O failure.
struct Reader {
    using Callback = bool (*)(void*, std::uint32_t, std::span<std::uint8_t>);
    void* context{};
    std::uint32_t size{};
    Callback callback{};
    [[nodiscard]] bool read(std::uint32_t offset, std::span<std::uint8_t> out) const;
};

struct Range {
    std::uint32_t offset{};
    std::uint32_t length{};
    std::uint32_t before{};
    std::uint32_t after{};
};
enum class Mode { unknown, stock, localized };
enum class Error { ok, io, firmware, resource, packet, source, target };
struct Plan {
    Mode mode{Mode::unknown};
    std::array<Range, profile::range_count> ranges{};
};
struct Result {
    Error error{Error::io};
    Plan plan{};
};

[[nodiscard]] bool hash(Reader reader, std::uint32_t length, Digest& digest);
// Compatibility hashes cover only OS bytes, never device-specific bootcode.
// Raw archive/resource hashes and all physical reads/writes are unchanged.
void update_firmware_hash(Sha256& state, std::uint32_t offset, std::span<const std::uint8_t> bytes);
[[nodiscard]] bool hash_firmware(Reader reader, Digest& digest);
[[nodiscard]] bool verify(Reader reader, std::uint32_t size, std::string_view expected);
// Classify an already authenticated OS digest with the same fixed admission
// policy as firmware_mode. This does not authenticate a caller-supplied digest.
[[nodiscard]] Mode firmware_digest_mode(const Digest& digest);
[[nodiscard]] Mode firmware_mode(Reader firmware);
[[nodiscard]] Result preflight(Reader firmware, Reader language, Reader menu, Reader patch);
[[nodiscard]] const char* message(Error error);
[[nodiscard]] constexpr bool needs_erase(std::uint8_t before, std::uint8_t after) {
    return (before & after) != after;
}
} // namespace csw
