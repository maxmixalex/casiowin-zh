// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "csw/recovery.hpp"

namespace csw {
inline constexpr std::uint32_t page_size = 4096;
inline constexpr std::uint32_t pages_per_sector = profile::sector_size / page_size;
inline constexpr std::uint32_t logical_pages =
    2 * pages_per_sector * static_cast<std::uint32_t>(profile::install_order.size());
inline constexpr std::uint32_t compact_header_size = page_size;
inline constexpr std::uint32_t compact_max_size = compact_header_size + logical_pages * page_size;

// Shared structural parser for fixed and locally generated host transactions.
// The caller provides the exact logical page count via the bounded map span.
[[nodiscard]] Error read_compact_map(Reader packed, std::span<std::uint16_t> indices,
                                     std::uint32_t& unique);

// Bounded random-access view of a private, deduplicated recovery archive.
// The decoded Reader is borrowed: keep this object and the input Reader's
// backing storage alive. Opening checks structure, not firmware identity.
class CompactRecovery {
  public:
    [[nodiscard]] Error open(Reader packed);
    [[nodiscard]] Reader reader();
    [[nodiscard]] std::uint32_t unique_pages() const {
        return unique_;
    }
    // The caller must authenticate the entire archive (a known canonical digest
    // or verify_recovery) and verify the immutable raw storage mapping.
    [[nodiscard]] bool sector_pages(std::uint32_t sector, Mode target, std::uint32_t raw_base,
                                    std::span<std::uint32_t, pages_per_sector> result) const;

  private:
    static bool read(void*, std::uint32_t, std::span<std::uint8_t>);
    Reader packed_{};
    std::array<std::uint16_t, logical_pages> indices_{};
    std::uint32_t unique_{};
};

// Host-side encoder. Input must be verified against both firmware endpoints.
// Writes only to the caller's private buffer, never to Flash.
[[nodiscard]] Error compact_recovery(std::span<const std::uint8_t> canonical,
                                     std::span<std::uint8_t> output, std::uint32_t& size);

// Locate a unique, exact, contiguous copy of the packed file in storage.
// No filesystem metadata or inferred address is trusted. Noncontiguous or
// ambiguous placement fails closed. Full byte comparison, not a marker match,
// establishes equivalence. This is a read-only mapping rehearsal.
[[nodiscard]] Error locate_compact(Reader raw_flash, Reader packed, std::uint32_t& offset);
// Dynamic variant for a verified local descriptor. The logical page count is
// supplied by its bounded map, not by the compiled device profile.
[[nodiscard]] Error locate_compact(Reader raw_flash, Reader packed, std::uint32_t& offset,
                                   std::span<std::uint16_t> indices);
// Exact contiguous-byte locator for a caller that already validated the
// compact header and its authenticated map. Does not interpret the map.
// The caller must still verify the digest of the located live archive.
[[nodiscard]] Error locate_compact_exact(Reader raw_flash, Reader packed, std::uint32_t& offset);
// Locate a byte-exact, even-aligned immutable file of arbitrary size.
[[nodiscard]] Error locate_storage_file(Reader raw_flash, Reader file, std::uint32_t& offset);
} // namespace csw
