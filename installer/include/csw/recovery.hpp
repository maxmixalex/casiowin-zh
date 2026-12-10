// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "csw/installer.hpp"

namespace csw {
// Local, firmware-specific archive. It stores complete stock and localized
// sectors, not a complete ROM or the user's storage. Never distribute it.
inline constexpr std::uint32_t recovery_header_size = 16;
static_assert(!profile::install_order.empty() && profile::install_order.size() <= 36);
static_assert(profile::install_order.size() == profile::uninstall_order.size());
inline constexpr std::array<std::uint8_t, recovery_header_size> recovery_header{
    'C', 'S', 'W', 'R', 'E', 'C', '0', '1',
    0,   1,   0,   0,   0,   0,   0,   static_cast<std::uint8_t>(profile::install_order.size())};
inline constexpr std::uint32_t recovery_size =
    recovery_header_size +
    2 * profile::sector_size * static_cast<std::uint32_t>(profile::install_order.size());

// Create the canonical archive from either verified end state. The result
// is independent of the direction of the next transaction.
[[nodiscard]] Error create_recovery(Reader firmware, Reader language, Reader menu, Reader patch,
                                    std::span<std::uint8_t> archive);

// Reconstruct both known firmware endpoints from the unaffected parts of
// `current` and the archive. Both OS SHA-256 fingerprints must match.
// A damaged target sector is permitted; damage elsewhere in the OS fails closed.
// Bootcode and storage are preserved without comparing them to a reference.
[[nodiscard]] Error verify_recovery(Reader current, Reader archive);

// Offline-only recovery into a separate output image. No physical NOR API.
// Validation precedes any output mutation. Unaffected bytes are preserved.
[[nodiscard]] Error recover_image(Reader current, Reader archive, Mode target,
                                  std::span<std::uint8_t> output);
} // namespace csw
