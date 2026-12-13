// SPDX-License-Identifier: GPL-3.0-only
// Isolated codec fixture; no NOR operations, OS calls, or production entry.
#include "csw/split_recovery.hpp"

namespace codec = csw::compression;
extern "C" std::uint32_t csw_ram_worker(const std::uint32_t*) asm("csw_ram_worker");
extern "C" [[gnu::section(".text.entry")]] std::uint32_t csw_ram_worker(const std::uint32_t* job) {
    const auto* first = reinterpret_cast<const std::uint8_t*>(job[0]);
    auto* output = reinterpret_cast<std::uint8_t*>(job[4]);
    if (job[6] == 3) {
        // Virtual fixture only: the authenticated sector order is staged by
        // the harness. Read actual original Flash, never mutate it.
        struct Source {
            const std::uint32_t* order;
            std::size_t count;
            std::uint32_t base;
        } source{reinterpret_cast<const std::uint32_t*>(first), job[1], job[2]};
        codec::PageSource pages{&source, [](void* context, std::size_t i) {
                                    const auto& s = *static_cast<const Source*>(context);
                                    if (i >= s.count * 16) {
                                        return std::span<const std::uint8_t>{};
                                    }
                                    const auto offset = s.order[i / 16];
                                    if (offset < 0x10000 || offset >= 0x250000 ||
                                        offset % 0x10000 != 0) {
                                        return std::span<const std::uint8_t>{};
                                    }
                                    return std::span<const std::uint8_t>(
                                        reinterpret_cast<const std::uint8_t*>(
                                            s.base + offset + (i % 16) * codec::page_bytes),
                                        codec::page_bytes);
                                }};
        if (source.count == 0 || source.count > 36 || source.base != 0xa0000000) {
            return 0;
        }
        auto& layout = *reinterpret_cast<codec::BackupLayout*>(job[7]);
        auto buffer = std::span<std::uint8_t, codec::page_bytes>(
            reinterpret_cast<std::uint8_t*>(job[5]), codec::page_bytes);
        auto table = std::span<std::uint16_t, codec::hash_slots>(
            reinterpret_cast<std::uint16_t*>(job[5] + codec::page_bytes), codec::hash_slots);
        struct File {
            std::span<std::uint8_t> bytes;
            std::size_t written;
        } file{{output, job[3]}, 0};
        codec::BackupSink sink{&file,
                               [](void* context, std::span<const std::uint8_t> data) {
                                   auto& f = *static_cast<File*>(context);
                                   if (data.size() > f.bytes.size() - f.written) {
                                       return false;
                                   }
                                   for (const auto byte : data) {
                                       f.bytes[f.written++] = byte;
                                   }
                                   return true;
                               },
                               job[3]};
        return codec::measure_backup(pages, source.count * 16, layout, buffer, table) &&
                       codec::write_backup(pages, layout, sink, buffer, table) &&
                       file.written == layout.size
                   ? layout.size
                   : 0u;
    }
    if (job[6] == 2) {
        auto* table = reinterpret_cast<std::uint16_t*>(job[5]);
        return static_cast<std::uint32_t>(
            codec::encode({first, job[1]}, {output, codec::max_block},
                          std::span<std::uint16_t, codec::hash_slots>(table, codec::hash_slots)));
    }
    const auto* second = reinterpret_cast<const std::uint8_t*>(job[2]);
    auto* scratch = reinterpret_cast<std::uint8_t*>(job[5]);
    codec::SplitRecovery archive;
    return archive.open({first, job[1]}, {second, job[3]}) &&
                   archive.page(
                       job[7], job[6] == 1,
                       std::span<std::uint8_t, codec::page_bytes>(output, codec::page_bytes),
                       std::span<std::uint8_t, codec::max_block>(scratch, codec::max_block))
               ? 1u
               : 0u;
}

// GCC may emit this for the local archive's zero initialization. Keep the
// isolated fixture entirely freestanding, with no external runtime imports.
extern "C" void* memset(void* ptr, int value, std::size_t size) {
    auto* out = static_cast<volatile std::uint8_t*>(ptr);
    for (std::size_t i = 0; i < size; ++i) {
        out[i] = static_cast<std::uint8_t>(value);
    }
    return ptr;
}

extern "C" void* memcpy(void* dst, const void* src, std::size_t size) {
    auto* out = static_cast<volatile std::uint8_t*>(dst);
    const auto* in = static_cast<const volatile std::uint8_t*>(src);
    for (std::size_t i = 0; i < size; ++i) {
        out[i] = in[i];
    }
    return dst;
}
