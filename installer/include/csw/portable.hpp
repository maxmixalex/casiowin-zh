// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "csw/runtime.hpp"

namespace csw::portable {
// A local, explicitly offline transaction. Digests bind local endpoints; they
// are not signatures or device admission. No NOR command or device API here.
inline constexpr std::uint32_t max_sectors = 36;
inline constexpr std::uint32_t plan_header_size = 188;
inline constexpr std::uint32_t max_plan_size = plan_header_size + max_sectors * 8;
inline constexpr std::uint32_t max_archive_size =
    compact_header_size + max_sectors * 2 * profile::sector_size;

// Read-only rehearsal of the exact live archive mapping and sector order.
// This is not an authorization token or a physical NOR geometry check.
struct MappedPlan {
    Mode source{Mode::unknown};
    Mode target{Mode::unknown};
    std::uint32_t base{}, length{}, count{};
    Digest packed_digest{};
    std::array<SectorSource, max_sectors> sectors{};
    // Clear in-place: do not materialize a second max-sector plan on the SH stack.
    void clear();
    bool operator==(const MappedPlan&) const = default;
};

class Transaction {
  public:
    [[nodiscard]] Error open(Reader plan, Reader packed);
    // Release borrowed readers and invalidate the parsed transaction.
    void close();
    [[nodiscard]] Error verify_resources(Reader language, Reader menu) const;
    // Validate both complete projected OS endpoints, even when a touched
    // sector is damaged. Unknown source mode then means recoverable, not stock.
    [[nodiscard]] Error inspect(Reader current, Mode& mode) const;
    [[nodiscard]] Error restore(Reader current, Mode target, std::span<std::uint8_t> output) const;
    // Require one contiguous, byte-identical archive in the current storage.
    // For normal transactions require the opposite intact endpoint. Recovery
    // explicitly permits a damaged endpoint, but never unrelated OS damage.
    [[nodiscard]] Error prepare_mapped(Reader current, Reader language, Reader menu, Mode target,
                                       bool recovery, std::span<std::uint8_t> workspace,
                                       MappedPlan& plan) const;
    // Discover the intact endpoint once and prepare the opposite endpoint.
    [[nodiscard]] Error prepare_normal(Reader current, Reader language, Reader menu,
                                       std::span<std::uint8_t> workspace, MappedPlan& plan) const;
    [[nodiscard]] Digest endpoint_digest(Mode target) const {
        return target == Mode::stock ? stock_ : localized_;
    }
    [[nodiscard]] std::uint32_t sector_count() const {
        return count_;
    }
    [[nodiscard]] std::uint32_t archive_size() const {
        return packed_.size;
    }

  private:
    [[nodiscard]] Error prepare_impl(Reader current, Reader language, Reader menu, Mode target,
                                     bool recovery, std::span<std::uint8_t> workspace,
                                     MappedPlan& plan) const;
    [[nodiscard]] bool read_sector(Reader current, std::uint32_t offset, Mode target,
                                   std::uint32_t position, std::span<std::uint8_t> out) const;
    [[nodiscard]] Error verify_projection(Reader current, Mode* mode = nullptr) const;
    Reader packed_{};
    std::uint32_t count_{}, boundary_{}, language_size_{}, menu_size_{};
    Digest stock_{}, localized_{}, language_{}, menu_{}, packed_digest_{};
    std::array<std::uint32_t, max_sectors> order_{}, reverse_{};
    std::array<std::uint16_t, max_sectors * 2 * pages_per_sector> indices_{};
};
} // namespace csw::portable
