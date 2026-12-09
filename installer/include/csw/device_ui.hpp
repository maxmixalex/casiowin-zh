// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include "csw/runtime.hpp"

namespace csw::ui {
// A verified firmware digest determines OS compatibility and patch state;
// architecture and device admission are independent checks.
struct OsVersion {
    std::uint8_t major{};
    std::uint8_t minor{};
    std::uint16_t release{};
    bool valid{};
};
void home(bool virtual_only, Mode mode, bool sh3, bool hardware_supported, OsVersion version);
// Advance the ellipsis only from the ordinary UI context, never an ISR or OS world.
void checking(unsigned frame);
void checked(Mode mode);
// completed_pages is measured in pages actually read back successfully.
void progress(Mode mode, unsigned sector, unsigned completed_pages, bool preparing = false);
void verifying(Mode mode, std::uint32_t hashed_bytes);
void settings(Mode mode, bool chinese);
void help(unsigned page);
void finished(Mode mode, bool success);
void rejected(Error error);
void unsupported();
void unarmed();
void hardware_rejected();
} // namespace csw::ui
