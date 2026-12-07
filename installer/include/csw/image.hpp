// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "csw/installer.hpp"

namespace csw {
// Offline-only NOR transaction. `output` must be a separate, 4 MiB buffer.
// Never use a physical flash mapping as the output of this API.
struct Rehearsal {
    Error error{Error::io};
    std::uint32_t sectors{};
    std::uint32_t erased{};
};
[[nodiscard]] Rehearsal rehearse_image(Reader source, Reader language, Reader menu, Reader patch,
                                       Mode expected, std::span<std::uint8_t> output);
} // namespace csw
