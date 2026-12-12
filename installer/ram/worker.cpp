// SPDX-License-Identifier: GPL-3.0-only
// SH4A NOR worker shared by isolated virtual tests and the opt-in device
// candidate. Never linked into the default read-only checker. No OS functions, heap, or
// flash-resident constants are allowed here. Execution and control data remain in guest RAM.
#include "csw/ram_worker.hpp"
#include "csw/profile.hpp"

#if defined(CSW_PORTABLE_VIRTUAL) && defined(CSW_DEVICE_INSTALLER)
#error The dynamic range worker must never enter the physical candidate
#endif
#if defined(CSW_PORTABLE_VIRTUAL) && !defined(CSW_VIRTUAL_SDK_TEST) &&                             \
    !defined(CSW_PORTABLE_FREESTANDING)
#error Portable worker requires an explicit virtual test target
#endif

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
#if defined(CSW_VIRTUAL_SDK_TEST) || defined(CSW_DEVICE_INSTALLER)
    // Busy state is not established. Returning to the storage-backed Add-in
    // could fetch from the same NOR die. Stay in on-chip RAM until virtual reset.
    for (;;) {
        asm volatile("nop" ::: "memory");
    }
#else
    return Status::timeout;
#endif
}

[[gnu::always_inline]] inline bool permitted(Offset offset) {
#ifdef CSW_PORTABLE_VIRTUAL
    // Only in the explicitly armed virtual target. A verified Session limits
    // the precise sector set and the harness additionally checks writes.
    return offset >= csw::profile::os_start && offset < csw::profile::firmware_size &&
           offset % csw::ram::sector_size == 0;
#else
    static_assert(csw::profile::install_order.size() == 5);
    const auto& order = csw::profile::install_order;
    return offset == order[0] || offset == order[1] || offset == order[2] || offset == order[3] ||
           offset == order[4];
#endif
}
// The source table points into storage only. Its content is verified by the
// harness before entry. Never use a source pointer during a busy operation.
[[gnu::always_inline]] inline bool valid_source(const csw::ram::Job& job) {
    if (job.storage_source > 1) {
        return false;
    }
    if (job.storage_source == 1) {
        for (auto page : job.pages) {
            if (page < csw::profile::firmware_size || page % 2 != 0 ||
                page > csw::profile::rom_size - csw::ram::page_size) {
                return false;
            }
        }
    }
    return true;
}

[[gnu::always_inline]] inline Word target_word(const csw::ram::Job& job, Offset i) {
    if (job.storage_source == 1) {
        const auto byte = 2 * i;
        return flash(job.pages[byte / csw::ram::page_size] + byte % csw::ram::page_size);
    }
    const auto* desired = reinterpret_cast<const volatile Word*>(csw::ram::sector_address);
    return desired[i];
}
} // namespace

#if defined(CSW_VIRTUAL_SDK_TEST) || defined(CSW_DEVICE_INSTALLER)
// Only explicit installer/test targets link this variant. The normal
// checker has no access to it. The ABI bridge executes on an XYRAM stack.
extern "C" [[gnu::section(".ilram"), gnu::used, gnu::noinline]] std::uint32_t
csw_sdk_worker(void* context) {
    auto* job = static_cast<csw::ram::Job*>(context);
    const auto address = reinterpret_cast<std::uintptr_t>(job);
    if (address < 0xe500e000u || address > 0xe5012000u - sizeof(*job) || job->storage_source != 1 ||
        !permitted(job->offset) || job->erase > 1 || !valid_source(*job)) {
#else
extern "C" std::uint32_t csw_ram_worker(csw::ram::Job*) asm("csw_ram_worker");

extern "C" [[gnu::section(".text.entry"), gnu::used]] std::uint32_t
csw_ram_worker(csw::ram::Job* job) {
    // Validate the one known virtual test layout. No dynamic address mapping.
    if (reinterpret_cast<std::uintptr_t>(job) != csw::ram::job_address || !permitted(job->offset) ||
        job->erase > 1 || !valid_source(*job)) {
#endif
        return static_cast<std::uint32_t>(Status::invalid);
    }
    const auto page = job->next_page;
    const bool whole = page == csw::ram::whole_sector;
#ifdef CSW_PRODUCT_UI
    if (whole) {
        return static_cast<std::uint32_t>(Status::invalid);
    }
#endif
    if (!whole && page >= csw::ram::page_count) {
        return static_cast<std::uint32_t>(Status::invalid);
    }
    const bool first = whole || page == 0;
    const Offset begin = whole ? 0 : page * (csw::ram::page_size / 2);
    const Offset end = whole ? sector_words : begin + csw::ram::page_size / 2;
    const Offset offset = job->offset;
    if (job->erase == 0 || !first) {
        // Before the first non-erasing write, check the entire sector, not
        // merely the first page. Later pages cannot silently require erasure.
        const Offset check_end = first ? sector_words : end;
        for (Offset i = begin; i < check_end; ++i) {
            const Word target = target_word(*job, i);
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
    for (Offset i = begin; i < end; ++i) {
        const Offset address = offset + 2 * i;
        const Word target = target_word(*job, i);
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
    // Each page is verified before the UI may count it. On the last page,
    // verify the whole sector again, including pages from earlier calls.
    const Offset verify_begin = end == sector_words ? 0 : begin;
    for (Offset i = verify_begin; i < end; ++i) {
        if (flash(offset + 2 * i) != target_word(*job, i)) {
            return static_cast<std::uint32_t>(Status::verify);
        }
    }
    if (!whole) {
        job->next_page = page + 1;
    }
    return static_cast<std::uint32_t>(Status::ok);
}
