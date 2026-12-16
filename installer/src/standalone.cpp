// SPDX-License-Identifier: GPL-3.0-only
#include "csw/catalog.hpp"
#include "csw/device_ui.hpp"
#include "csw/page_job.hpp"
#include <gint/bfile.h>
#include <gint/cpu.h>
#include <gint/gint.h>
#include <gint/hardware.h>
#include <gint/keyboard.h>
#include <gint/mmu.h>
#include <algorithm>

extern "C" const std::uint8_t csw_catalog[], csw_catalog_end[];
extern "C" int csw_os_version(std::uint8_t*, std::uint8_t*, std::uint16_t*, std::uint16_t*);
namespace {
using namespace csw::catalog;
using csw::Mode;
namespace ui = csw::ui;
Entry entry;
PageJob job;
alignas(16) Byte ram_stack[384];
alignas(4) Byte buffer[1024];
const auto* const rom = reinterpret_cast<const Byte*>(0xa0000000u);
const Byte* backup;
ui::OsVersion version;
csw::Sha256 sha;
int query_version() {
    std::uint16_t build = 0;
    version.valid = csw_os_version(&version.major, &version.minor, &version.release, &build) == 1;
    return 0;
}
template <class T> T physical(T p) {
    return reinterpret_cast<T>(reinterpret_cast<std::uintptr_t>(mmu_uram()) +
                               (reinterpret_cast<std::uintptr_t>(p) - 0x08100000));
}
bool invoke(decltype(&csw_check_flash) body) {
    auto call = physical(&csw_ram_call);
    auto* work = physical(&job);
    auto* stack = physical(ram_stack + sizeof ram_stack);
    auto function = physical(body);
    cpu_atomic_start();
    auto status = call(work, stack, function);
    cpu_atomic_end();
    return status == 0;
}
constexpr char16_t filenames[][21] = {u"\\\\fls0\\ZH_CN.G1L", u"\\\\fls0\\ZH_MENU.G1N",
                                      u"\\\\fls0\\ZHBACKUP.BIN"};

bool fill(unsigned file, Size pos, Size n) {
    if (file != 2)
        return entry.resource(file, pos, {buffer, n});
    if (pos < sizeof buffer) {
        std::fill_n(buffer, n, 0xff);
        if (!pos)
            std::copy_n(entry.row, 32, buffer);
    } else {
        auto src = entry.source_at(pos);
        std::copy_n(rom + src, n, buffer);
    }
    return true;
}
// BFile accepts only even transfers. Declare the exact file size, including
// for odd-length message tables, and pad only the final bus transfer.
int prepare_file(int file) {
    const auto* name = reinterpret_cast<const std::uint16_t*>(filenames[file]);
    int size = file == 2 ? entry.backup_size() : entry.length(file);
    if (!size)
        return 0;
    auto fd = BFile_Open(name, BFile_ReadOnly);
    if (fd == BFile_EntryNotFound && entry.mode == Mode::stock) {
        int requested = size;
        if (BFile_Create(name, BFile_File, &requested) < 0)
            return 0;
        fd = BFile_Open(name, BFile_WriteOnly);
        if (fd < 0)
            return 0;
        bool ok = true;
        for (int pos = 0; ok && pos < size; pos += sizeof buffer) {
            int n = std::min<int>(size - pos, sizeof buffer);
            if (n & 1)
                buffer[n] = 0xff;
            ok = fill(file, pos, n) && BFile_Write(fd, buffer, n + (n & 1)) >= 0;
        }
        if (BFile_Close(fd) < 0 || !ok) {
            BFile_Remove(name);
            return 0;
        }
        fd = BFile_Open(name, BFile_ReadOnly);
    }
    if (fd < 0)
        return 0;
    bool ok = BFile_Size(fd) == size;
    sha = {};
    for (int pos = 0; ok && pos < size; pos += sizeof buffer) {
        auto n = std::min<int>(size - pos, sizeof buffer);
        auto ret = BFile_Read(fd, buffer, n, pos);
        ok = ret == n || ret == size - pos - n;
        if (file == 2) {
            if (!pos)
                ok = ok && std::equal(buffer, buffer + 32, entry.row);
            if (pos >= static_cast<int>(sizeof buffer) && entry.mode == Mode::stock) {
                auto src = entry.source_at(pos);
                ok = ok && std::equal(buffer, buffer + n, rom + src);
            }
        } else
            sha.update({buffer, static_cast<Size>(n)});
    }
    return BFile_Close(fd) == 0 && ok && (file == 2 || entry.matches(file + 2, sha.finish()));
}
bool make_page(Size p) {
    auto offset = entry.backup_at(p);
    if (offset)
        std::copy_n(backup + offset, page, job.bytes);
    else
        std::fill_n(job.bytes, page, 0xff);
    return entry.mode == Mode::localized || entry.overlay(p, job.bytes);
}
csw::Digest system_hash(bool project) {
    sha = {};
    for (Size s = 1; s <= 36; s++) {
        if (!project)
            ui::checking(s);
        else
            ui::backup_progress(entry.mode, ui::BackupStage::verify, (s - 1) * sector,
                                end - sector);
        if (!project ||
            std::find(entry.order().begin(), entry.order().end(), s) == entry.order().end()) {
            sha.update({rom + s * sector, sector});
            continue;
        }
        for (Size p = s * sector; p < (s + 1) * sector; p += page) {
            if (!make_page(p))
                return {};
            sha.update(job.bytes);
        }
    }
    return sha.finish();
}
// All OS calls finish before the first erase. Accept a raw storage mapping
// only when the complete projected OS authenticates against the other endpoint.
bool map_backup() {
    for (Size pos = end; pos <= 0x400000 - entry.backup_size(); pos += 2) {
        if (rom[pos] != entry.row[0] || !std::equal(entry.row, entry.row + 32, rom + pos))
            continue;
        backup = rom + pos;
        if (entry.mode == Mode::stock) {
            bool ok = true;
            for (Size block = sizeof buffer; block < entry.backup_size(); block += sizeof buffer) {
                auto src = rom + entry.source_at(block);
                if (!std::equal(src, src + sizeof buffer, backup + block)) {
                    ok = false;
                    break;
                }
            }
            if (!ok)
                continue;
        }
        if (entry.matches(entry.mode == Mode::stock ? 1 : 0, system_hash(true)))
            return true;
    }
    return false;
}
bool apply() {
    auto list = entry.order(entry.mode == Mode::localized);
    unsigned done = 0;
    for (auto s : list) {
        for (Size p = s * sector; p < (s + 1) * sector; p += page) {
            job.offset = p;
            if (!make_page(p) || !invoke(csw_program_page) ||
                !std::equal(job.bytes, job.bytes + page, rom + p))
                return false;
            if ((p / page) % 32 == 31)
                ui::progress(entry.mode, done, ((p % sector) + page) / 4096, false, list.size());
        }
        ++done;
    }
    sha = {};
    for (Size s = 1; s <= 36; s++) {
        ui::verifying(entry.mode, (s - 1) * sector, list.size());
        sha.update({rom + s * sector, sector});
    }
    return entry.matches(entry.mode == Mode::stock ? 1 : 0, sha.finish());
}
int product_key() {
    return getkey_opt(GETKEY_NONE, nullptr).key;
}
constexpr bool compressed_ui = false;
void product_help() {
#if defined(CSW_PORTABLE_VIRTUAL) || defined(CSW_COMPRESSED_VIRTUAL)
    constexpr bool portable = true;
#else
    constexpr bool portable = false;
#endif
    unsigned topic = 0;
    unsigned offset = 0;
    constexpr std::array<int, csw::ui::help_topics> topics{KEY_F1, KEY_F2, KEY_F3, KEY_F4};
    for (;;) {
        csw::ui::help(topic, offset, portable, compressed_ui);
        const int key = product_key();
        if (key == KEY_F6 || key == KEY_EXIT) {
            return;
        }
        if (key == KEY_UP && offset != 0) {
            --offset;
        } else if (key == KEY_DOWN &&
                   offset + csw::ui::help_visible_lines <
                       csw::ui::help_line_count(topic, portable, compressed_ui)) {
            ++offset;
        } else {
            const auto it = std::find(topics.begin(), topics.end(), key);
            if (it != topics.end()) {
                topic = static_cast<unsigned>(it - topics.begin());
                offset = 0;
            }
        }
    }
}
} // namespace
int main() {
    if ((gint[HWFS] & ~HW_LOADED) != HWFS_CASIOWIN || (gint[HWROM] & ~HW_LOADED) != 0x400000) {
        ui::hardware_rejected();
        product_key();
        return 1;
    }
    gint_world_switch(GINT_CALL(query_version));
    auto extent = static_cast<Size>(csw_catalog_end - csw_catalog);
    auto digest = system_hash(false);
    for (Size pos = end; pos <= 0x400000 - extent; pos += 2) {
        if (rom[pos] != 0x43 || rom[pos + 1] != 0x5a || rom[pos + 2] != 0x33 ||
            rom[pos + 3] != 0x37)
            continue;
        sha = {};
        sha.update({rom + pos, extent});
        if (!csw::matches(sha.finish(), CSW_CATALOG_SHA256))
            continue;
        entry = lookup({rom + pos, extent}, digest);
        if (entry.row)
            break;
    }
    if (!entry.row) {
        ui::unsupported();
        product_key();
        return 1;
    }
    job.sh3 = isSH3();
    job.count = entry.order().size();
    std::copy_n(entry.order().begin(), job.count, job.sectors);
    for (;;) {
        ui::home(false, entry.mode, job.sh3, true, version, false, false);
        clearevents();
        int key = product_key();
        if (key == KEY_EXIT)
            return 0;
        if (key == KEY_F6) {
            product_help();
            continue;
        }
        if (key != KEY_F1)
            continue;
        ui::checking(0);
        if (!invoke(csw_check_flash)) {
            ui::hardware_rejected();
            product_key();
            return 1;
        }
        ui::checked(entry.mode);
        clearevents();
        if (product_key() != KEY_F1)
            continue;
        const bool install = entry.mode == Mode::stock;
        const auto total = entry.backup_size() + (install ? entry.length(0) + entry.length(1) : 0);
        Size completed = 0;
        for (int f = install ? 0 : 2; f < 3; f++) {
            ui::backup_progress(entry.mode,
                                install ? ui::BackupStage::write : ui::BackupStage::verify,
                                completed, total);
            if (!gint_world_switch(GINT_CALL(prepare_file, f))) {
                ui::rejected(csw::Error::io, true);
                product_key();
                return 1;
            }
            if (f < 2)
                completed += entry.length(f);
        }
        if (!map_backup() || !invoke(csw_check_flash)) {
            ui::rejected(csw::Error::target, true);
            product_key();
            return 1;
        }
        bool success = apply();
        ui::finished(entry.mode, success);
        for (;;)
            product_key();
    }
}
