// SPDX-License-Identifier: GPL-3.0-only
// Read-only SDK-resident execution. No NOR command or OS/library call.
#include "csw/ram_probe.hpp"
#include "csw/profile.hpp"

extern "C" [[gnu::section(".ilram"), gnu::used, gnu::noinline]] std::uint32_t
csw_probe_body(void* context) {
    auto* job = static_cast<csw::ram::ProbeJob*>(context);
    static_assert(csw::profile::sector_size == 65536);
    const auto offset = job->offset;
#ifdef CSW_PORTABLE_VIRTUAL
#if !defined(CSW_VIRTUAL_SDK_TEST) || defined(CSW_DEVICE_INSTALLER)
#error Portable probe is harness-only
#endif
    if (offset < csw::profile::os_start || offset >= csw::profile::firmware_size ||
        offset % csw::profile::sector_size != 0) {
        return 1;
    }
#else
    static_assert(csw::profile::install_order.size() == 5);
    using csw::profile::install_order;
    if (offset != install_order[0] && offset != install_order[1] && offset != install_order[2] &&
        offset != install_order[3] && offset != install_order[4]) {
        return 1;
    }
#endif
    std::uint32_t sr{};
    asm volatile("stc sr,%0" : "=r"(sr));
    job->observed_sr = sr;
    if ((sr & 0x100000f0u) != 0x100000f0u) {
        return 2;
    }
    for (unsigned p = 0; p < 16; ++p) {
        const auto page = job->pages[p];
        if (page < csw::profile::firmware_size || page % 2 != 0 ||
            page > csw::profile::rom_size - 4096) {
            return 1;
        }
    }
    std::uint32_t changed{}, erase{};
    for (unsigned p = 0; p < 16; ++p) {
        const auto* source =
            reinterpret_cast<const volatile std::uint8_t*>(0xa0000000u + job->pages[p]);
        const auto* current =
            reinterpret_cast<const volatile std::uint8_t*>(0xa0000000u + offset + p * 4096u);
        for (unsigned i = 0; i < 4096; ++i) {
            const auto before = current[i];
            const auto after = source[i];
            changed += static_cast<std::uint32_t>(before != after);
            erase |= static_cast<std::uint32_t>((before & after) != after);
        }
    }
    job->changed = changed;
    job->erase = erase;
    return 0;
}
