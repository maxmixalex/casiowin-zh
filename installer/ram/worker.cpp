// SPDX-License-Identifier: GPL-3.0-only
// Freestanding SH4A worker for virtual NOR integration tests. Never linked
// into a physical-device Add-in. No OS functions, heap, or flash-resident
// constants are allowed here. All inputs and execution are in guest RAM.
#include "csw/ram_worker.hpp"
#include "csw/profile.hpp"

namespace {
using csw::ram::Status;
using Word = std::uint16_t;
using Offset = std::uint32_t;

constexpr Offset flash_base = 0xa0000000;
static_assert(csw::ram::sector_size == csw::profile::sector_size);
constexpr Offset sector_words = csw::ram::sector_size / 2;
constexpr unsigned poll_limit = 2000000;

[[gnu::always_inline]] inline volatile Word& flash(Offset offset) {
    return *reinterpret_cast<volatile Word*>(flash_base + offset);
}

[[gnu::always_inline]] inline void unlock() {
    flash(0xaaa) = 0xaa;
    flash(0x554) = 0x55;
}

// Poll DQ6 toggling on the targeted word, then require exact readback.
// For this test fixture, timeouts never cause an unverified array return:
// the emulator harness checks the error and the NOR busy state separately.
[[gnu::always_inline]] inline Status wait_ready(Offset offset, Word expected) {
    for (unsigned i = 0; i < poll_limit; ++i) {
        const Word before = flash(offset);
        const Word after = flash(offset);
        if (((before ^ after) & 0x40) == 0 && after == expected) {
            return Status::ok;
        }
    }
    return Status::timeout;
}

[[gnu::always_inline]] inline bool permitted(Offset offset) {
    for (auto sector : csw::profile::install_order) {
        if (offset == sector) {
            return true;
        }
    }
    return false;
}
} // namespace

extern "C" std::uint32_t csw_ram_worker(const csw::ram::Job*) asm("csw_ram_worker");

extern "C" [[gnu::section(".text.entry"), gnu::used]] std::uint32_t
csw_ram_worker(const csw::ram::Job* job) {
    // Validate the one known virtual test layout. No dynamic address mapping.
    if (reinterpret_cast<std::uintptr_t>(job) != csw::ram::job_address || !permitted(job->offset) ||
        job->erase > 1) {
        return static_cast<std::uint32_t>(Status::invalid);
    }
    const Offset offset = job->offset;
    const auto* desired = reinterpret_cast<const volatile Word*>(csw::ram::sector_address);
    if (job->erase == 0) {
        for (Offset i = 0; i < sector_words; ++i) {
            const Word target = desired[i];
            if ((flash(offset + 2 * i) & target) != target) {
                return static_cast<std::uint32_t>(Status::source);
            }
        }
    } else {
        unlock();
        flash(0xaaa) = 0x80;
        unlock();
        flash(offset) = 0x30;
        const auto result = wait_ready(offset, 0xffff);
        if (result != Status::ok) {
            return static_cast<std::uint32_t>(result);
        }
    }
    for (Offset i = 0; i < sector_words; ++i) {
        const Offset address = offset + 2 * i;
        const Word target = desired[i];
        if (flash(address) != target) {
            unlock();
            flash(0xaaa) = 0xa0;
            flash(address) = target;
            const auto result = wait_ready(address, target);
            if (result != Status::ok) {
                return static_cast<std::uint32_t>(result);
            }
        }
    }
    for (Offset i = 0; i < sector_words; ++i) {
        if (flash(offset + 2 * i) != desired[i]) {
            return static_cast<std::uint32_t>(Status::verify);
        }
    }
    return static_cast<std::uint32_t>(Status::ok);
}
