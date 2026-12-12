// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "csw/compact.hpp"
#include "csw/sector.hpp"

namespace csw {
struct SectorSource {
    std::uint32_t offset{};
    std::array<std::uint32_t, pages_per_sector> pages{};
    std::uint32_t changed{};
    bool erase{};
    bool operator==(const SectorSource&) const = default;
};

// Ephemeral plan. No file handles or pointers are retained; storage offsets
// may be retained across a key-only confirmation; cancel or an OS world
// switch invalidates the plan.
struct RuntimePlan {
    Mode source{Mode::unknown};
    std::uint32_t base{};
    std::uint32_t length{};
    Digest packed_digest{};
    std::array<SectorSource, profile::install_order.size()> sectors{};
};

[[nodiscard]] Error prepare_runtime(Reader firmware, Reader raw, Reader language, Reader menu,
                                    Reader patch, Reader packed, std::span<std::uint8_t> workspace,
                                    RuntimePlan& plan);
// Installer package uses the verified compact archive as its only firmware
// payload. It does not require a second copy of the reversible patch.
[[nodiscard]] Error prepare_compact_runtime(Reader firmware, Reader raw, Reader language,
                                            Reader menu, Reader packed,
                                            std::span<std::uint8_t> workspace, RuntimePlan& plan);
// Check the identity of the live firmware and storage bytes again after the
// file handles have been closed. The caller still owns the mapping lifetime.
[[nodiscard]] Error revalidate_runtime(Reader firmware, Reader raw, const RuntimePlan& plan);
} // namespace csw
