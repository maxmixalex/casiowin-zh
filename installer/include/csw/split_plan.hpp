// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "csw/installer.hpp"
#include "csw/split_recovery.hpp"

namespace csw::compression {
// Experimental split descriptor. Uses the same endpoint and protection policy
// as CSWOFF01, but binds the compact forward file instead of a legacy archive.
// The local backup is authenticated by BOTH complete projected OS endpoints.
// This is a local compatibility descriptor, not a signature or device permit.
inline constexpr std::uint32_t split_header_size = 188;
inline constexpr std::uint32_t split_max_sectors = 36;
// Device bundle: bounded descriptor immediately followed by forward payload.
// No second file or duplicated payload; the original descriptor digest still
// binds the full forward data. Readers borrow this view and its backing file.
class PatchFile {
  public:
    [[nodiscard]] Error open(Reader file);
    [[nodiscard]] Reader descriptor();
    [[nodiscard]] Reader forward();
    [[nodiscard]] std::uint32_t forward_offset() const {
        return descriptor_size_;
    }

  private:
    Reader file_{};
    std::uint32_t descriptor_size_{}, forward_size_{};
};
struct ProjectionWorkspace {
    std::array<std::uint8_t, page_bytes> stock{}, localized{};
    std::array<std::uint8_t, max_block> delta{};
};
class SplitPlan {
  public:
    [[nodiscard]] Error open(Reader descriptor);
    [[nodiscard]] Error verify_stock(Reader raw) const;
    [[nodiscard]] Error verify_forward(Reader forward) const;
    [[nodiscard]] Error verify_resources(Reader language, Reader menu) const;
    // Unknown mode with valid projections means a damaged, recoverable OS.
    // Validate fresh archive bytes on every call, including unrelated sectors.
    [[nodiscard]] Error inspect(Reader raw, std::span<const std::uint8_t> stock,
                                std::span<const std::uint8_t> forward, ProjectionWorkspace& work,
                                Mode& mode, WorkProgress progress = {}) const;
    [[nodiscard]] std::span<const std::uint32_t> order(Mode mode) const;
    [[nodiscard]] std::size_t page_index(std::uint32_t sector, std::uint32_t page) const;
    [[nodiscard]] Digest endpoint(Mode mode) const;
    [[nodiscard]] std::uint32_t count() const {
        return count_;
    }

  private:
    std::uint32_t count_{}, boundary_{}, forward_size_{}, language_size_{}, menu_size_{};
    Digest stock_{}, localized_{}, forward_{}, language_{}, menu_{};
    std::array<std::uint32_t, split_max_sectors> order_{}, reverse_{};
};
// The logical compressed file may be odd-sized. CASIOWIN writes only even
// sizes; use one 0xff padding byte if necessary, outside the encoded format.
[[nodiscard]] std::span<const std::uint8_t> logical_file(std::span<const std::uint8_t> physical);
} // namespace csw::compression
