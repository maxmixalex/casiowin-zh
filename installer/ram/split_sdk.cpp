// SPDX-License-Identifier: GPL-3.0-only
#if !defined(CSW_COMPRESSED_VIRTUAL) || !defined(CSW_VIRTUAL_SDK_TEST) ||                          \
    defined(CSW_DEVICE_INSTALLER)
#error Compressed SDK writer is virtual-only
#endif
#include "csw/split_sdk.hpp"
#include "csw/ram_worker.hpp"
#include "csw/profile.hpp"

namespace {
using Word = std::uint16_t;
using Offset = std::uint32_t;
using csw::ram::Status;
[[gnu::always_inline]] inline volatile Word& flash(Offset p) {
    return *reinterpret_cast<volatile Word*>(0xa0000000u + p);
}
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
[[gnu::always_inline]] inline Word target(const csw::ram::SplitPageJob& job, Offset i) {
    return static_cast<Word>((Word{job.data[i]} << 8) | job.data[i + 1]);
}
} // namespace
extern "C" [[gnu::section(".ilram"), gnu::used, gnu::noinline]] std::uint32_t
csw_split_sdk_page(void* context) {
    const auto address = reinterpret_cast<std::uintptr_t>(context);
    if (address < 0xe500e000u || address > 0xe5012000u - sizeof(csw::ram::SplitPageJob) ||
        address % 4)
        return static_cast<Offset>(Status::invalid);
    const auto& job = *static_cast<const csw::ram::SplitPageJob*>(context);
    if (job.sector < csw::profile::os_start || job.sector >= csw::profile::firmware_size ||
        job.sector % csw::ram::sector_size || job.page >= csw::ram::page_count || job.erase > 1 ||
        (job.erase && job.page != 0))
        return static_cast<Offset>(Status::invalid);
    const Offset start = job.sector + job.page * csw::ram::page_size;
    if (job.erase) {
        unlock();
        flash(0xaaa) = 0x80;
        unlock();
        flash(job.sector) = 0x30;
        wait_ready(job.sector, 0xffff);
    } else {
        for (Offset i = 0; i < csw::ram::page_size; i += 2)
            if ((flash(start + i) & target(job, i)) != target(job, i))
                return static_cast<Offset>(Status::source);
    }
    for (Offset i = 0; i < csw::ram::page_size; i += 2) {
        const Word wanted = target(job, i);
        if (flash(start + i) != wanted) {
            unlock();
            flash(0xaaa) = 0xa0;
            flash(start + i) = wanted;
            wait_ready(start + i, wanted);
        }
    }
    for (Offset i = 0; i < csw::ram::page_size; i += 2)
        if (flash(start + i) != target(job, i))
            return static_cast<Offset>(Status::verify);
    return static_cast<Offset>(Status::ok);
}
