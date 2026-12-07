// SPDX-License-Identifier: GPL-3.0-only
// Device candidate: the same narrow Macronix identity, CFI geometry and
// protection policy used by the pre-split installer. Run only in ILRAM with
// an isolated on-chip stack and masked interrupts/exceptions.
#include "csw/nor_guard.hpp"
#include "csw/profile.hpp"

namespace {
using Word = std::uint16_t;
using Offset = std::uint32_t;

[[gnu::always_inline]] inline volatile Word& flash(Offset offset) {
    return *reinterpret_cast<volatile Word*>(0xa0000000u + offset);
}
[[gnu::always_inline]] inline std::uint8_t cfi(Offset word) {
    return static_cast<std::uint8_t>(flash(word * 2));
}
[[gnu::always_inline]] inline void reset_array() {
    flash(0) = 0xf0;
}
[[gnu::always_inline]] inline void select(Offset base) {
    flash(0xaaa) = 0xaa;
    flash(0x554) = 0x55;
    flash(base + 0xaaa) = 0x90;
}
[[gnu::always_inline]] inline bool protected_sector(Offset offset) {
    select(offset);
    const bool protected_word = (flash(offset + 4) & 0xffu) != 0;
    reset_array();
    return protected_word;
}
[[gnu::always_inline]] inline std::uint32_t fingerprint() {
    // The full SHA-256 is checked outside the query; this uncached read-array
    // fingerprint is an additional guard against returning in query mode.
    std::uint32_t result = 2166136261u;
    for (Offset offset = 0; offset < csw::profile::firmware_size; offset += 2) {
        result = (result ^ flash(offset)) * 16777619u;
    }
    return result;
}
[[gnu::always_inline]] inline bool watchdog_active() {
    return (*reinterpret_cast<volatile const std::uint8_t*>(0xa4520004u) & 0x80u) != 0;
}
} // namespace

extern "C" [[gnu::section(".ilram"), gnu::used, gnu::noinline]] std::uint32_t csw_nor_guard(void*) {
    if (watchdog_active()) {
        return 1;
    }
    const auto before = fingerprint();
    flash(0xaa) = 0x98;
    const bool geometry = cfi(0x10) == 'Q' && cfi(0x11) == 'R' && cfi(0x12) == 'Y' &&
                          cfi(0x13) == 2 && cfi(0x14) == 0 && cfi(0x27) == 22 && cfi(0x28) == 2 &&
                          cfi(0x29) == 0 && cfi(0x2c) == 2 && cfi(0x2d) == 7 && cfi(0x2e) == 0 &&
                          cfi(0x2f) == 32 && cfi(0x30) == 0 && cfi(0x31) == 62 && cfi(0x32) == 0 &&
                          cfi(0x33) == 0 && cfi(0x34) == 1;
    reset_array();
    bool identity = false;
    if (geometry) {
        select(0);
        identity = (flash(0) & 0xffu) == 0xc2 && flash(2) == 0x22a8;
        reset_array();
    }
    bool unprotected = false;
    if (identity) {
        const auto& order = csw::profile::install_order;
        static_assert(order.size() == 5);
        unprotected = !protected_sector(order[0]) && !protected_sector(order[1]) &&
                      !protected_sector(order[2]) && !protected_sector(order[3]) &&
                      !protected_sector(order[4]);
    }
    reset_array();
    if (fingerprint() != before) {
        // It is unsafe to fetch from the flash-backed caller until array mode
        // is proven restored. Require an external reset instead.
        for (;;) {
            asm volatile("nop" ::: "memory");
        }
    }
    return geometry && identity && unprotected && !watchdog_active() ? 0u : 1u;
}
