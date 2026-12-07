// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include <cstdint>

namespace csw::ram {
// Test ABI for the freestanding SH worker. The entire target sector and
// job record must already reside in RAM, independently of NOR availability.
// It is deliberately not linked into the physical-device Add-in.
inline constexpr std::uint32_t entry = 0xa8001000;
inline constexpr std::uint32_t job_address = 0xa8008000;
inline constexpr std::uint32_t sector_address = 0xa8020000;
inline constexpr std::uint32_t stack_address = 0xa807ff00;
inline constexpr std::uint32_t return_address = 0xa8009000;
inline constexpr std::uint32_t sector_size = 0x10000;

struct Job {
    std::uint32_t offset;
    std::uint32_t erase;
};
enum class Status : std::uint32_t { ok, invalid, source, timeout, verify };
} // namespace csw::ram
