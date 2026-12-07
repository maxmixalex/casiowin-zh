// SPDX-License-Identifier: GPL-3.0-only
#pragma once

#include <cstdint>

namespace csw::ram {
// Fixed-width ABI shared by the SDK adapter and the emulator test fixture.
// Control data and the call stack live in the SDK-owned on-chip RAM sections.
struct ProbeJob {
    std::uint32_t offset;
    std::uint32_t pages[16];
    std::uint32_t changed;
    std::uint32_t erase;
    std::uint32_t observed_sr;
};
} // namespace csw::ram

extern "C" std::uint32_t csw_ram_call(void* job, void* stack_top, std::uint32_t (*body)(void*));
extern "C" std::uint32_t csw_probe_body(void* job);
