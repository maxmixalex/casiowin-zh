// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "csw/installer.hpp"

namespace csw {
// Construct one complete replacement sector in caller-owned RAM. The source
// and patch must be the same read-only inputs accepted by preflight(). This
// operation never issues NOR commands, even when an erase would be required.
struct SectorPreparation {
    Error error{Error::io};
    bool erase{};
    std::uint32_t changed_bytes{};
};
[[nodiscard]] SectorPreparation prepare_sector(Reader source, Reader patch, const Plan& plan,
                                               std::uint32_t offset,
                                               std::span<std::uint8_t> desired);
struct PreparationSummary {
    Error error{Error::io};
    std::uint32_t sectors{};
    std::uint32_t erased{};
    std::uint32_t changed_bytes{};
};
// Stream complete sector plans in reusable pages. Unlike prepare_sector(),
// this reports aggregate statistics and does not retain the complete image.
[[nodiscard]] PreparationSummary prepare_all(Reader source, Reader patch, const Plan& plan,
                                             std::span<std::uint8_t> workspace);
} // namespace csw
