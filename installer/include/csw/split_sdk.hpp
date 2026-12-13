// SPDX-License-Identifier: GPL-3.0-only
#pragma once
#include "csw/page_codec.hpp"
#include <array>

namespace csw::ram {
// All control data and the complete decoded page live in SH4A XYRAM.
// The SDK bridge and worker run from ILRAM. Never link into physical targets.
struct SplitPageJob {
    std::uint32_t sector{}, page{}, erase{};
    alignas(4) std::array<std::uint8_t, compression::page_bytes> data{};
};
} // namespace csw::ram
extern "C" std::uint32_t csw_split_sdk_page(void* job);
