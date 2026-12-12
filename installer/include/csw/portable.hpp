// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "csw/compact.hpp"

namespace csw::portable {
// A local, explicitly offline transaction. Digests bind local endpoints; they
// are not signatures or device admission. No NOR command or device API here.
inline constexpr std::uint32_t max_sectors = 36;
inline constexpr std::uint32_t plan_header_size = 188;
inline constexpr std::uint32_t max_plan_size = plan_header_size + max_sectors * 8;
inline constexpr std::uint32_t max_archive_size =
    compact_header_size + max_sectors * 2 * profile::sector_size;

class Transaction {
  public:
    [[nodiscard]] Error open(Reader plan, Reader packed);
    [[nodiscard]] Error verify_resources(Reader language, Reader menu) const;
    // Validate both complete projected OS endpoints, even when a touched
    // sector is damaged. Unknown source mode then means recoverable, not stock.
    [[nodiscard]] Error inspect(Reader current, Mode& mode) const;
    [[nodiscard]] Error restore(Reader current, Mode target, std::span<std::uint8_t> output) const;
    [[nodiscard]] std::uint32_t sector_count() const {
        return count_;
    }
    [[nodiscard]] std::uint32_t archive_size() const {
        return packed_.size;
    }

  private:
    [[nodiscard]] bool read_sector(Reader current, std::uint32_t offset, Mode target,
                                   std::uint32_t position, std::span<std::uint8_t> out) const;
    [[nodiscard]] Error verify_projection(Reader current) const;
    Reader packed_{};
    std::uint32_t count_{}, boundary_{}, language_size_{}, menu_size_{};
    Digest stock_{}, localized_{}, language_{}, menu_{};
    std::array<std::uint32_t, max_sectors> order_{};
    std::array<std::uint16_t, max_sectors * 2 * pages_per_sector> indices_{};
};
} // namespace csw::portable
