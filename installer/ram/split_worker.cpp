// SPDX-License-Identifier: GPL-3.0-only
// Isolated virtual SH3/SH4A compressed-page NOR experiment only. Not linked
// into any SDK Add-in or physical writer. The harness authenticates both OS
// projections and all sixteen pages before asking the worker to erase.
#if !defined(CSW_SPLIT_FREESTANDING) || defined(CSW_DEVICE_INSTALLER)
#error Compressed NOR worker requires the isolated virtual target
#endif
#include "csw/split_recovery.hpp"
#include "csw/ram_worker.hpp"

namespace {
namespace codec = csw::compression;
using Offset = std::uint32_t;
using Word = std::uint16_t;
using Status = csw::ram::Status;
constexpr Offset flash_base = 0xa0000000, os_start = 0x10000, os_end = 0x250000, rom_end = 0x400000;
constexpr Offset page_address = 0xa800a000, delta_address = 0xa800c000;
struct Job {
    Offset stock_base, stock_size, forward_base, forward_size, logical, sector, page, localized,
        erase;
};
inline volatile Word& flash(Offset address) {
    return *reinterpret_cast<volatile Word*>(flash_base + address);
}
inline void unlock() {
    flash(0xaaa) = 0xaa;
    flash(0x554) = 0x55;
}
Status wait_ready(Offset p, Word expected) {
    for (unsigned i = 0; i < 2000000; ++i) {
        const Word a = flash(p), b = flash(p);
        if (((a ^ b) & 0x40) == 0 && b == expected)
            return Status::ok;
    }
    // In the isolated test no caller may continue after a busy timeout.
    return Status::timeout;
}
std::span<const std::uint8_t> file(Offset base, Offset size) {
    if (base < os_end || base % 2 || base > rom_end || size < 16 || size > rom_end - base)
        return {};
    auto b = std::span<const std::uint8_t>(reinterpret_cast<const std::uint8_t*>(flash_base + base),
                                           size);
    const Offset n = (Offset{b[12]} << 24) | (Offset{b[13]} << 16) | (Offset{b[14]} << 8) | b[15];
    if (n < 16 || n > size || (n != size && (n % 2 == 0 || size - n != 1 || b[n] != 0xff)))
        return {};
    return b.first(n);
}
} // namespace
extern "C" std::uint32_t csw_ram_worker(const Job*) asm("csw_ram_worker");
extern "C" [[gnu::section(".text.entry"), gnu::used]] std::uint32_t csw_ram_worker(const Job* job) {
    if (reinterpret_cast<std::uintptr_t>(job) != csw::ram::job_address || job->sector < os_start ||
        job->sector >= os_end || job->sector % 0x10000 || job->page >= 16 || job->localized > 1 ||
        job->erase > 1 || (job->erase && job->page != 0))
        return static_cast<Offset>(Status::invalid);
    const auto stock = file(job->stock_base, job->stock_size),
               forward = file(job->forward_base, job->forward_size);
    if (stock.empty() || forward.empty() ||
        !(job->stock_base + job->stock_size <= job->forward_base ||
          job->forward_base + job->forward_size <= job->stock_base))
        return static_cast<Offset>(Status::invalid);
    codec::SplitRecovery archive;
    auto out = std::span<std::uint8_t, codec::page_bytes>(
        reinterpret_cast<std::uint8_t*>(page_address), codec::page_bytes);
    auto delta = std::span<std::uint8_t, codec::max_block>(
        reinterpret_cast<std::uint8_t*>(delta_address), codec::max_block);
    if (!archive.open(stock, forward) ||
        !archive.page(job->logical, job->localized == 1, out, delta))
        return static_cast<Offset>(Status::source);
    // From this point until array mode resumes, only RAM-resident code and
    // the decoded RAM page are used. No decoder or source reads while busy.
    const Offset start = job->sector + job->page * static_cast<Offset>(codec::page_bytes);
    auto target = [&](Offset i) { return static_cast<Word>((Word{out[i]} << 8) | out[i + 1]); };
    if (job->erase) {
        unlock();
        flash(0xaaa) = 0x80;
        unlock();
        flash(job->sector) = 0x30;
        const auto rc = wait_ready(job->sector, 0xffff);
        if (rc != Status::ok)
            return static_cast<Offset>(rc);
    } else {
        for (Offset i = 0; i < codec::page_bytes; i += 2)
            if ((flash(start + i) & target(i)) != target(i))
                return static_cast<Offset>(Status::source);
    }
    for (Offset i = 0; i < codec::page_bytes; i += 2) {
        const Word wanted = target(i);
        if (flash(start + i) != wanted) {
            unlock();
            flash(0xaaa) = 0xa0;
            flash(start + i) = wanted;
            const auto rc = wait_ready(start + i, wanted);
            if (rc != Status::ok)
                return static_cast<Offset>(rc);
        }
    }
    for (Offset i = 0; i < codec::page_bytes; i += 2)
        if (flash(start + i) != target(i))
            return static_cast<Offset>(Status::verify);
    return static_cast<Offset>(Status::ok);
}
extern "C" void* memset(void* p, int value, std::size_t size) {
    auto* b = static_cast<volatile std::uint8_t*>(p);
    for (std::size_t i = 0; i < size; ++i)
        b[i] = static_cast<std::uint8_t>(value);
    return p;
}
extern "C" void* memcpy(void* p, const void* s, std::size_t size) {
    auto* b = static_cast<volatile std::uint8_t*>(p);
    const auto* a = static_cast<const volatile std::uint8_t*>(s);
    for (std::size_t i = 0; i < size; ++i)
        b[i] = a[i];
    return p;
}
