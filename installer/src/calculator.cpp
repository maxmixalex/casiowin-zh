// SPDX-License-Identifier: GPL-3.0-only
#include "csw/installer.hpp"
#include "csw/sector.hpp"
#include "csw/compact.hpp"

#include <gint/bfile.h>
#include <gint/display.h>
#include <gint/gint.h>
#include <gint/hardware.h>
#include <gint/keyboard.h>

#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <span>

namespace {
// All BFile calls are made inside the OS world. This adapter only opens files
// read-only; in particular, no BFile_Create/Write/Remove or NOR command exists.
class File {
  public:
    explicit File(const char* name) {
        std::array<std::uint16_t, 32> path{};
        constexpr char prefix[] = "\\\\fls0\\";
        std::size_t pos = 0;
        for (char ch : prefix) {
            if (ch != '\0') {
                path[pos++] = static_cast<std::uint16_t>(ch);
            }
        }
        while (*name != '\0' && pos + 1 < path.size()) {
            path[pos++] = static_cast<std::uint16_t>(*name++);
        }
        if (*name != '\0') {
            return;
        }
        fd_ = BFile_Open(path.data(), BFile_ReadOnly);
        if (fd_ >= 0) {
            const int size = BFile_Size(fd_);
            if (size >= 0) {
                size_ = static_cast<std::uint32_t>(size);
            } else {
                close();
            }
        }
    }
    File(const File&) = delete;
    File& operator=(const File&) = delete;
    ~File() {
        close();
    }
    csw::Reader reader() {
        return {this, size_, read};
    }
    bool close() {
        if (fd_ < 0) {
            return true;
        }
        const auto fd = fd_;
        fd_ = -1;
        return BFile_Close(fd) == 0;
    }

  private:
    static bool read(void* context, std::uint32_t offset, std::span<std::uint8_t> output) {
        const auto& file = *static_cast<File*>(context);
        if (file.fd_ < 0) {
            return false;
        }
        // The CASIOWIN BFile ABI commonly reports bytes remaining, while
        // some wrappers report bytes read. Require a valid return and exact
        // SHA-256 of the entire resource; never trust the return alone.
        std::fill(output.begin(), output.end(), 0);
        const auto count = static_cast<int>(output.size());
        const auto rc = BFile_Read(file.fd_, output.data(), count, static_cast<int>(offset));
        const auto remaining = static_cast<int>(file.size_ - offset - output.size());
        return rc >= 0 && (rc == remaining || rc == count);
    }
    int fd_{-1};
    std::uint32_t size_{};
};

// This read-only adapter is used by the compact-archive mapping check. No
// data from other user files is retained or exported.
bool read_flash(void*, std::uint32_t offset, std::span<std::uint8_t> output) {
    if (offset > csw::profile::rom_size || output.size() > csw::profile::rom_size - offset) {
        return false;
    }
    const auto* src = reinterpret_cast<volatile const std::uint8_t*>(0xa0000000u + offset);
    for (auto& byte : output) {
        byte = *src++;
    }
    return true;
}

bool read_firmware(void*, std::uint32_t offset, std::span<std::uint8_t> output) {
    // Do not expose storage to the ordinary firmware check.
    return offset <= csw::profile::firmware_size &&
           output.size() <= csw::profile::firmware_size - offset &&
           read_flash(nullptr, offset, output);
}

std::uint32_t mapped_pages{};
int verify_backup_in_os_world() {
    mapped_pages = 0;
    File file("ZH_PAGE.BIN");
    csw::CompactRecovery decoded;
    const csw::Reader firmware{nullptr, csw::profile::rom_size, read_firmware};
    const csw::Reader raw{nullptr, csw::profile::rom_size, read_flash};
    auto error = decoded.open(file.reader());
    if (error == csw::Error::ok) {
        error = csw::verify_recovery(firmware, decoded.reader());
    }
    std::uint32_t location{};
    if (error == csw::Error::ok) {
        error = csw::locate_compact(raw, file.reader(), location);
    }
    if (error == csw::Error::ok) {
        // This is only an observation. No raw address survives the call.
        mapped_pages = decoded.unique_pages();
    }
    return static_cast<int>(file.close() ? error : csw::Error::io);
}

csw::Mode last_mode = csw::Mode::unknown;
csw::PreparationSummary last_summary{};
std::uint8_t* sector_workspace = nullptr;
constexpr std::size_t workspace_size = 4096;

int check_in_os_world() {
    File language("ZH_CN.G1L");
    File menu("ZH_MENU.G1N");
    File patch("ZH_PATCH.BIN");
    const csw::Reader firmware{nullptr, csw::profile::rom_size, read_firmware};
    const auto result = csw::preflight(firmware, language.reader(), menu.reader(), patch.reader());
    last_mode = result.plan.mode;
    auto error = result.error;
    if (error == csw::Error::ok && sector_workspace != nullptr) {
        last_summary = csw::prepare_all(firmware, patch.reader(), result.plan,
                                        {sector_workspace, workspace_size});
        error = last_summary.error;
    }
    const bool a = language.close();
    const bool b = menu.close();
    const bool c = patch.close();
    return static_cast<int>(a && b && c ? error : csw::Error::io);
}

bool supported_hardware() {
    return gint[HWMPU] == HWMPU_SH7305 && gint[HWCALC] == HWCALC_FX9860G_SH4 &&
           (gint[HWROM] & ~HW_LOADED) == csw::profile::rom_size &&
           (gint[HWFS] & ~HW_LOADED) == HWFS_CASIOWIN;
}

void screen(const char* line1, const char* line2, const char* line3) {
    dclear(C_WHITE);
    drect(0, 0, 127, 10, C_BLACK);
    dtext(2, 1, C_WHITE, "CASIOWIN zh-CN");
    dtext(2, 15, C_BLACK, line1);
    dtext(2, 26, C_BLACK, line2);
    dtext(2, 37, C_BLACK, line3);
    dtext(2, 49, C_BLACK, "F2:Check F3:Plan");
    dtext(2, 56, C_BLACK, "EXIT:Quit");
    dupdate();
}
} // namespace

int main() {
    screen("SDK preflight", "Read-only check", "F4:Check backup");
    for (;;) {
        const int key = getkey().key;
        if (key == KEY_EXIT) {
            return 0;
        }
        if (key != KEY_F2 && key != KEY_F3 && key != KEY_F4) {
            continue;
        }
        if (!supported_hardware()) {
            screen("Unsupported model", "SH4A OS 2.05 only", "No Flash writes");
            continue;
        }
        if (key == KEY_F4) {
            screen("Checking backup", "Both endpoints", "Please wait");
            const auto error =
                static_cast<csw::Error>(gint_world_switch(GINT_CALL(verify_backup_in_os_world)));
            if (error == csw::Error::ok) {
                char summary[32]{};
                std::snprintf(summary, sizeof(summary), "%lu pages mapped",
                              static_cast<unsigned long>(mapped_pages));
                screen("Backup verified", summary, "No Flash writes");
            } else {
                screen(csw::message(error), "Backup rejected", "No Flash writes");
            }
            continue;
        }
        const bool plan = key == KEY_F3;
        if (plan) {
            sector_workspace = static_cast<std::uint8_t*>(std::malloc(workspace_size));
            if (sector_workspace == nullptr) {
                screen("RAM unavailable", "Need 4 KiB", "No Flash writes");
                continue;
            }
        }
        screen("Checking firmware", "Checking files", "Please wait");
        const auto error = static_cast<csw::Error>(gint_world_switch(GINT_CALL(check_in_os_world)));
        const char* mode = last_mode == csw::Mode::stock       ? "Stock firmware"
                           : last_mode == csw::Mode::localized ? "Localized firmware"
                                                               : "Unknown firmware";
        std::free(sector_workspace);
        sector_workspace = nullptr;
        if (plan && error == csw::Error::ok) {
            char summary[32]{};
            std::snprintf(summary, sizeof(summary), "%lu sectors, %lu erase",
                          static_cast<unsigned long>(last_summary.sectors),
                          static_cast<unsigned long>(last_summary.erased));
            screen("RAM plan verified", summary, "No Flash writes");
        } else {
            screen(csw::message(error), mode, "No Flash writes");
        }
    }
}
