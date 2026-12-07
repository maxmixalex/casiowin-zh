// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include <cstdint>

// Query-only NOR identification in ILRAM. No program or erase command.
extern "C" std::uint32_t csw_nor_guard(void* context);
