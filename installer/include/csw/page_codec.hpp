// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include <cstddef>
#include <cstdint>
#include <span>

namespace csw::compression {
inline constexpr std::size_t page_bytes = 4096;
inline constexpr std::size_t mask_bytes = page_bytes / 8;
inline constexpr std::size_t max_block = page_bytes + mask_bytes;
inline constexpr std::size_t hash_slots = 1024;

// Independent standard LZ4 blocks (no frame header or cross-page dictionary).
// A zero result means use the uncompressed input instead. No heap allocation;
// the caller supplies the output and reusable 2 KiB search table.
// The input and output buffers must not overlap.
[[nodiscard]] std::size_t encode(std::span<const std::uint8_t> input,
                                 std::span<std::uint8_t> output,
                                 std::span<std::uint16_t, hash_slots> scratch);
// Exact output length, bounded reads and copies, and no trailing input.
// On failure the output is scratch only and must not be used.
[[nodiscard]] bool decode(std::span<const std::uint8_t> input, std::span<std::uint8_t> output);

enum class Delta : std::uint8_t { unchanged = 0, runs = 1, mask = 2 };
// Apply forward-only replacement bytes to a complete original page. Validate
// every bound and the entire record before changing even one byte of the page.
// This record is NOT sufficient for recovery without the stock backup.
[[nodiscard]] bool apply_delta(std::span<std::uint8_t, page_bytes> page, Delta kind,
                               std::span<const std::uint8_t> replacement);
} // namespace csw::compression
