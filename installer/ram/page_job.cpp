// SPDX-License-Identifier: GPL-3.0-only
// Both CPUs map the add-in's writable data into physical RAM. The caller
// supplies physical aliases for these routines, the job and a private stack.
#include "csw/page_job.hpp"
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
    for (Offset offset = 0; offset < 0x250000u; offset += 2) {
        result = (result ^ flash(offset)) * 16777619u;
    }
    return result;
}
[[gnu::always_inline]] inline bool watchdog_active(bool sh3) {
    if (sh3)
        return (*reinterpret_cast<volatile const std::uint8_t*>(0xffffff86u) & 0x80u) != 0;
    return (*reinterpret_cast<volatile const std::uint8_t*>(0xa4520004u) & 0x80u) != 0;
}
} // namespace

extern "C" [[gnu::section(".data.csw"), gnu::used, gnu::noinline]] std::uint32_t
csw_check_flash(void* p) {
    const auto& job = *static_cast<const PageJob*>(p);
    if (!job.count || job.count > 6)
        return 1;
    if (watchdog_active(job.sh3)) {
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
        unprotected = true;
        for (unsigned i = 0; i < job.count; i++) {
            unsigned n = job.sectors[i];
            if (!n || n > 36 || protected_sector(n << 16))
                unprotected = false;
        }
    }
    reset_array();
    if (fingerprint() != before) {
        // It is unsafe to fetch from the flash-backed caller until array mode
        // is proven restored. Require an external reset instead.
        for (;;) {
            asm volatile("nop" ::: "memory");
        }
    }
    return geometry && identity && unprotected && !watchdog_active(job.sh3) ? 0u : 1u;
}
namespace {
[[gnu::always_inline]] inline void unlock() {
    flash(0xaaa) = 0xaa;
    flash(0x554) = 0x55;
}
[[gnu::always_inline]] inline void wait_ready(Offset p, Word expected) {
    for (unsigned i = 0; i < 2000000; ++i) {
        const Word a = flash(p), b = flash(p);
        if (((a ^ b) & 0x40) == 0 && b == expected)
            return;
    }
    // Never resume ROM execution when NOR array mode is uncertain.
    for (;;)
        asm volatile("nop" ::: "memory");
}

[[gnu::always_inline]] inline Word target(const PageJob& job, Offset i) {
    return (Word{job.bytes[i]} << 8) | job.bytes[i + 1];
}
} // namespace
extern "C" [[gnu::section(".data.csw"), gnu::noinline, gnu::used]] std::uint32_t
csw_program_page(void* p) {
    const auto& job = *static_cast<const PageJob*>(p);
    Offset start = job.offset;
    if (start < 65536 || start >= 0x250000 || start % 256 || job.count > 6)
        return 1;
    bool allowed = false;
    for (unsigned i = 0; i < job.count; ++i)
        if (job.sectors[i] == (start >> 16))
            allowed = true;
    if (!allowed)
        return 1;
    if (!(start & 65535)) {
        unlock();
        flash(0xaaa) = 0x80;
        unlock();
        flash(start) = 0x30;
        wait_ready(start, 0xffff);
    } else {
        for (Offset i = 0; i < 256; i += 2)
            if ((flash(start + i) & target(job, i)) != target(job, i))
                return 2;
    }
    for (Offset i = 0; i < 256; i += 2) {
        const Word wanted = target(job, i);
        if (flash(start + i) != wanted) {
            unlock();
            flash(0xaaa) = 0xa0;
            flash(start + i) = wanted;
            wait_ready(start + i, wanted);
        }
    }
    for (Offset i = 0; i < 256; i += 2)
        if (flash(start + i) != target(job, i))
            return 3;
    return 0;
}
