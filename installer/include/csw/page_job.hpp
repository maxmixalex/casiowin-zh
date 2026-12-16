// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include <cstdint>
struct PageJob {
    std::uint32_t offset;
    std::uint8_t count, sectors[6], sh3;
    alignas(4) std::uint8_t bytes[256];
};
extern "C" std::uint32_t csw_program_page(void*);
extern "C" std::uint32_t csw_check_flash(void*);
extern "C" std::uint32_t csw_ram_call(void*, void*, std::uint32_t (*)(void*));
