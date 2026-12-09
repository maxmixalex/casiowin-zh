// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include <cstddef>
#include <cstdint>
#include <array>

namespace csw::ram {
// Test ABI for the freestanding SH worker. The job is in RAM. Source bytes
// can be in RAM or in a separately verified immutable storage copy; the
// latter is read only between completed NOR operations. The default checker
// does not link the worker; the guarded candidate is explicitly opt-in.
inline constexpr std::uint32_t entry = 0xa8001000;
inline constexpr std::uint32_t job_address = 0xa8008000;
inline constexpr std::uint32_t sector_address = 0xa8020000;
inline constexpr std::uint32_t stack_address = 0xa807ff00;
inline constexpr std::uint32_t return_address = 0xa8009000;
inline constexpr std::uint32_t sector_size = 0x10000;

inline constexpr std::uint32_t page_size = 4096;
inline constexpr std::uint32_t page_count = sector_size / page_size;
inline constexpr std::uint32_t whole_sector = 0xffffffffu;

struct Job {
    std::uint32_t offset;
    std::uint32_t erase;
    std::uint32_t storage_source;
    std::array<std::uint32_t, page_count> pages;
    // For a paged transaction the worker advances this cursor only after
    // readback; page_count is terminal, not a request to erase again.
    std::uint32_t next_page{whole_sector};
};
static_assert(offsetof(Job, next_page) == 12 + 4 * page_count);
enum class Status : std::uint32_t { ok, invalid, source, timeout, verify };
} // namespace csw::ram
