// SPDX-License-Identifier: GPL-3.0-only
#pragma once
// Native BFile backup adapter shared by the harness-only SDK builds.
// Every filesystem call must execute in the OS world, before any OS NOR writes.
#if !defined(CSW_BACKUP_VIRTUAL) && !defined(CSW_COMPRESSED_VIRTUAL)
#error Private virtual backup adapter
#endif
#include "csw/compact.hpp"
#include "csw/split_plan.hpp"
#include <gint/bfile.h>
#include <gint/gint.h>
#include <algorithm>
#include <new>
namespace csw::device_backup {
namespace codec = csw::compression;
using csw::Error;
using csw::Reader;
constexpr std::uint32_t flash_base = 0xa0000000u;
constexpr std::size_t max_file = csw::profile::rom_size - csw::profile::firmware_size;
// CASIOWIN native storage uses 8.3 names (ZH_BACKUP would have 9 letters).
constexpr std::uint16_t stock_name[] = {'\\', '\\', 'f', 'l', 's', '0', '\\', 'Z', 'H', 'B',
                                        'A',  'C',  'K', 'U', 'P', '.', 'B',  'I', 'N', 0};
constexpr std::uint16_t patch_name[] = {'\\', '\\', 'f', 'l', 's', '0', '\\', 'Z', 'H', '_',
                                        'P',  'A',  'T', 'C', 'H', '.', 'B',  'I', 'N', 0};
constexpr std::uint16_t language_name[] = {'\\', '\\', 'f', 'l', 's', '0', '\\', 'Z', 'H',
                                           '_',  'C',  'N', '.', 'G', '1', 'L',  0};
constexpr std::uint16_t menu_name[] = {'\\', '\\', 'f', 'l', 's', '0', '\\', 'Z', 'H', '_',
                                       'M',  'E',  'N', 'U', '.', 'G', '1',  'N', 0};
// Native BFile calls must always run in the OS world. The integrated
// manager switches only for filesystem calls, so it can render real progress
// in the ordinary gint world. The older storage-only harness stays in OS world.
#define CSW_BFILE(switched, fn, ...)                                                               \
    ((switched) ? gint_world_switch(GINT_CALL(fn, __VA_ARGS__)) : fn(__VA_ARGS__))
struct File {
    explicit File(const std::uint16_t* name, bool switched = false)
        : switched(switched), fd(CSW_BFILE(switched, BFile_Open, name, BFile_ReadOnly)) {
        if (fd >= 0) {
            const auto n = CSW_BFILE(switched, BFile_Size, fd);
            if (n < 0) {
                close();
                fd = BFile_DeviceError;
            } else
                size = static_cast<std::uint32_t>(n);
        }
    }
    File(const File&) = delete;
    File& operator=(const File&) = delete;
    ~File() {
        close();
    }
    bool close() {
        if (fd < 0)
            return true;
        const auto old = fd;
        fd = BFile_DeviceError;
        return CSW_BFILE(switched, BFile_Close, old) == 0;
    }
    Reader reader() {
        return {this, size, [](void* c, std::uint32_t p, std::span<std::uint8_t> o) {
                    const auto& f = *static_cast<File*>(c);
                    if (f.fd < 0)
                        return false;
                    std::fill(o.begin(), o.end(), 0);
                    const int n = static_cast<int>(o.size());
                    const auto ret =
                        CSW_BFILE(f.switched, BFile_Read, f.fd, o.data(), n, static_cast<int>(p));
                    return ret >= 0 && (ret == static_cast<int>(f.size - p - o.size()) || ret == n);
                }};
    }
    bool switched;
    int fd;
    std::uint32_t size{};
};
inline bool read_raw(void*, std::uint32_t pos, std::span<std::uint8_t> out) {
    const auto* in = reinterpret_cast<volatile const std::uint8_t*>(flash_base + pos);
    for (auto& b : out)
        b = *in++;
    return true;
}
inline Reader raw() {
    return {nullptr, csw::profile::rom_size, read_raw};
}
inline std::span<const std::uint8_t> mapped(File& file) {
    std::uint32_t pos = 0;
    if (file.fd < 0 || csw::locate_storage_file(raw(), file.reader(), pos) != Error::ok)
        return {};
    return {reinterpret_cast<const std::uint8_t*>(flash_base + pos), file.size};
}
// Distinct phases reuse the same heap allocation, rather than stacking
// the generator, BFile staging buffer and verifier at the same time.
struct Generator {
    codec::BackupLayout layout{};
    std::array<std::uint8_t, codec::page_bytes> page{};
    std::array<std::uint16_t, codec::hash_slots> table{};
    std::array<std::uint8_t, 1024> buffer{};
};
constexpr auto scratch_size = std::max(sizeof(Generator), sizeof(codec::ProjectionWorkspace));
// Status ABI for the in-process test harness. Never used to grant writes.
enum class Result : int {
    ok,
    unarmed,
    descriptor,
    stock,
    resources,
    forward,
    map,
    measure,
    create,
    write,
    close,
    verify,
    memory,
    filesystem,
    exists_error
};
struct Stats {
    std::uint32_t required_bytes{}, written_bytes{}, reused{};
    void (*checkpoint)(std::uint32_t){};
    codec::WorkProgress measure{}, write{};
};
inline int create_backup(const codec::SplitPlan& plan, void* scratch, Stats& stats,
                         bool switched = false) {
    auto& w = *::new (scratch) Generator{};
    auto source = codec::PageSource{
        const_cast<codec::SplitPlan*>(&plan), [](void* c, std::size_t i) {
            const auto order = static_cast<const codec::SplitPlan*>(c)->order(csw::Mode::localized);
            if (i >= order.size() * 16)
                return std::span<const std::uint8_t>{};
            const auto* p = reinterpret_cast<const std::uint8_t*>(flash_base + order[i / 16] +
                                                                  (i % 16) * codec::page_bytes);
            return std::span<const std::uint8_t>(p, codec::page_bytes);
        }};
    if (!codec::measure_backup(source, plan.count() * 16, w.layout, w.page, w.table, stats.measure))
        return static_cast<int>(Result::measure);
    const auto allocation = (w.layout.size + 1u) & ~1u;
    stats.required_bytes = allocation;
    if (allocation > max_file)
        return static_cast<int>(Result::measure);
    int n = static_cast<int>(allocation);
    // CASIOWIN Create allocates the fixed size and refuses an existing entry.
    // Never remove, overwrite, optimize or modify a pre-existing backup.
    if (CSW_BFILE(switched, BFile_Create, static_cast<const std::uint16_t*>(stock_name), BFile_File,
                  &n) != 0 ||
        n != static_cast<int>(allocation))
        return static_cast<int>(Result::create);
    const int fd = CSW_BFILE(switched, BFile_Open, static_cast<const std::uint16_t*>(stock_name),
                             BFile_WriteOnly);
    if (fd < 0)
        return static_cast<int>(Result::write);
    stats.write.report(0, allocation);
    struct Sink {
        int fd;
        bool switched;
        std::uint32_t used{}, offset{};
        std::span<std::uint8_t> buffer;
        Stats& stats;
        bool flush() {
            if (used == 0)
                return true;
            if (used % 2 != 0)
                return false;
            const auto result =
                CSW_BFILE(switched, BFile_Write, fd, static_cast<const void*>(buffer.data()),
                          static_cast<int>(used));
            if (result < 0 ||
                (result != static_cast<int>(offset + used) && result != static_cast<int>(used)))
                return false;
            offset += used;
            used = 0;
            stats.written_bytes = offset;
            stats.write.report(offset, stats.required_bytes);
            if (stats.checkpoint)
                stats.checkpoint(offset);
            return true;
        }
        bool append(std::span<const std::uint8_t> bytes) {
            while (!bytes.empty()) {
                const auto n = std::min<std::size_t>(buffer.size() - used, bytes.size());
                std::copy_n(bytes.begin(), n, buffer.begin() + used);
                used += static_cast<std::uint32_t>(n);
                bytes = bytes.subspan(n);
                if (used == buffer.size() && !flush())
                    return false;
            }
            return true;
        }
    } sink{fd, switched, 0, 0, w.buffer, stats};
    codec::BackupSink output{&sink,
                             [](void* c, std::span<const std::uint8_t> bytes) {
                                 return static_cast<Sink*>(c)->append(bytes);
                             },
                             allocation};
    bool ok = codec::write_backup(source, w.layout, output, w.page, w.table);
    const std::uint8_t padding = 0xff;
    if (ok && w.layout.size % 2)
        ok = sink.append({&padding, 1});
    ok = ok && sink.flush() && sink.offset == allocation;
    const bool closed = CSW_BFILE(switched, BFile_Close, fd) == 0;
    if (!closed)
        return static_cast<int>(Result::close);
    return static_cast<int>(ok ? Result::ok : Result::write);
}
#undef CSW_BFILE
} // namespace csw::device_backup
