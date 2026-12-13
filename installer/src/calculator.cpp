// SPDX-License-Identifier: GPL-3.0-only
#include "csw/installer.hpp"
#include "csw/sector.hpp"
#include "csw/compact.hpp"
#include "csw/runtime.hpp"
#include "csw/ram_probe.hpp"
#ifdef CSW_COMPRESSED_VIRTUAL
#include "csw/compressed_device.hpp"
#endif
#ifdef CSW_PORTABLE_VIRTUAL
#include "csw/portable_runtime.hpp"
#if !defined(CSW_VIRTUAL_SDK_TEST) || !defined(CSW_PRODUCT_UI) || defined(CSW_DEVICE_INSTALLER)
#error Portable guest execution is a harness-only UI build
#endif
#endif

#include <gint/bfile.h>
#include <gint/cpu.h>
#include <gint/defs/attributes.h>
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
#ifdef CSW_PORTABLE_VIRTUAL
#include <new>
#endif

#if defined(CSW_VIRTUAL_SDK_TEST) || defined(CSW_DEVICE_INSTALLER)
#include "csw/ram_worker.hpp"
extern "C" std::uint32_t csw_sdk_worker(void*);
#endif
#ifdef CSW_PRODUCT_UI
#include "csw/device_ui.hpp"
extern "C" std::uint32_t csw_language_call(std::uint32_t, std::uint32_t);
extern "C" int csw_os_version(std::uint8_t*, std::uint8_t*, std::uint16_t*, std::uint16_t*);
#endif
#ifdef CSW_DEVICE_INSTALLER
#include "csw/nor_guard.hpp"
#endif
#ifdef CSW_VIRTUAL_SDK_TEST
// Initialized and consumed by the test program, never from a file or UI.
// Only the in-process virtual test harness supplies the token.
extern "C" {
GXRAM volatile std::uint32_t csw_virtual_arm{};
}
#endif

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

#ifndef CSW_PRODUCT_UI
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
#endif
#if defined(CSW_PRODUCT_UI) && !defined(CSW_COMPRESSED_VIRTUAL)
std::uint8_t* sector_workspace = nullptr;
#endif
#ifndef CSW_COMPRESSED_VIRTUAL
constexpr std::size_t workspace_size = 4096;
#endif

#ifndef CSW_PRODUCT_UI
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

#endif
#ifndef CSW_COMPRESSED_VIRTUAL
#ifdef CSW_PORTABLE_VIRTUAL
csw::portable::Session portable_session;
csw::portable::Transaction* portable_scratch = nullptr;

// Allocate before switching worlds, just like the existing page buffer.
// The Gint static RAM region has no room for a second max-sector object.
bool allocate_portable_scratch() {
    if (portable_scratch != nullptr) {
        return false;
    }
    void* memory = std::malloc(sizeof(csw::portable::Transaction));
    if (memory == nullptr) {
        return false;
    }
    portable_scratch = ::new (memory) csw::portable::Transaction{};
    return true;
}

void release_portable_scratch() {
    if (portable_scratch != nullptr) {
        portable_scratch->close();
        portable_scratch->~Transaction();
        std::free(portable_scratch);
        portable_scratch = nullptr;
    }
}
bool portable_started = false;
csw::Mode portable_mode = csw::Mode::unknown;
bool portable_settings_available = false;
#else
csw::RuntimePlan runtime_plan{};
#endif
// SDK-owned XYRAM. These values are initialized *after* returning from the
// OS world, since on-chip memory need not survive a world switch.
GXRAM static csw::ram::ProbeJob probe_job{};
GXRAM alignas(16) static std::uint8_t probe_stack[1024]{};

#ifdef CSW_PORTABLE_VIRTUAL
int inspect_portable_in_os_world() {
    portable_mode = csw::Mode::unknown;
    portable_settings_available = false;
    File descriptor("ZH_PLAN.BIN");
    File packed("ZH_PAGE.BIN");
    const csw::Reader raw{nullptr, csw::profile::rom_size, read_flash};
    if (portable_scratch == nullptr) {
        return static_cast<int>(csw::Error::io);
    }
    auto error = portable_scratch->open(descriptor.reader(), packed.reader());
    if (error == csw::Error::ok) {
        error = portable_scratch->inspect(raw, portable_mode);
        // inspect() authenticates both projections and checks the live bytes
        // of every changed sector against the identified endpoint. Reuse that
        // exact OS digest to decide whether the fixed settings ABI is available.
        // product_settings() still rehashes live Flash immediately before use.
        portable_settings_available =
            error == csw::Error::ok && portable_mode != csw::Mode::unknown &&
            csw::firmware_digest_mode(portable_scratch->endpoint_digest(portable_mode)) ==
                portable_mode;
    }
    portable_scratch->close();
    const bool a = descriptor.close();
    const bool b = packed.close();
    if (!a || !b || error != csw::Error::ok) {
        portable_mode = csw::Mode::unknown;
        portable_settings_available = false;
    }
    return 0;
}

int prepare_runtime_in_os_world() {
    File descriptor("ZH_PLAN.BIN");
    File language("ZH_CN.G1L");
    File menu("ZH_MENU.G1N");
    File packed("ZH_PAGE.BIN");
    const csw::Reader raw{nullptr, csw::profile::rom_size, read_flash};
    if (portable_scratch == nullptr || sector_workspace == nullptr) {
        return static_cast<int>(csw::Error::io);
    }
    const auto error = portable_session.prepare(
        raw, descriptor.reader(), packed.reader(), language.reader(), menu.reader(),
        {sector_workspace, workspace_size}, *portable_scratch);
    const bool a = descriptor.close();
    const bool b = language.close();
    const bool c = menu.close();
    const bool d = packed.close();
    if (!a || !b || !c || !d) {
        portable_session.cancel();
        return static_cast<int>(csw::Error::io);
    }
    return static_cast<int>(error);
}
#elif defined(CSW_PRODUCT_UI)
int prepare_runtime_in_os_world() {
    File language("ZH_CN.G1L");
    File menu("ZH_MENU.G1N");
    File packed("ZH_PAGE.BIN");
    const csw::Reader firmware{nullptr, csw::profile::rom_size, read_firmware};
    const csw::Reader raw{nullptr, csw::profile::rom_size, read_flash};
    const auto error = csw::prepare_compact_runtime(
        firmware, raw, language.reader(), menu.reader(), packed.reader(),
        {sector_workspace, workspace_size}, runtime_plan);
    const bool a = language.close();
    const bool b = menu.close();
    const bool c = packed.close();
    return static_cast<int>(a && b && c ? error : csw::Error::io);
}
#else
int prepare_runtime_in_os_world() {
    File language("ZH_CN.G1L");
    File menu("ZH_MENU.G1N");
    File patch("ZH_PATCH.BIN");
    File packed("ZH_PAGE.BIN");
    const csw::Reader firmware{nullptr, csw::profile::rom_size, read_firmware};
    const csw::Reader raw{nullptr, csw::profile::rom_size, read_flash};
    const auto error =
        csw::prepare_runtime(firmware, raw, language.reader(), menu.reader(), patch.reader(),
                             packed.reader(), {sector_workspace, workspace_size}, runtime_plan);
    const bool a = language.close();
    const bool b = menu.close();
    const bool c = patch.close();
    const bool d = packed.close();
    return static_cast<int>(a && b && c && d ? error : csw::Error::io);
}
#endif

bool inside(std::uintptr_t address, std::size_t size, std::uint32_t base, std::uint32_t length) {
    return address >= base && address - base <= length && size <= length - (address - base);
}

csw::Error rehearse_runtime(bool animate = false) {
#ifndef CSW_PRODUCT_UI
    (void)animate;
#endif
    // Fail closed if the linked SDK layout is not the expected SH4A on-chip
    // memory placement. Never switch BL with a mapped stack or control data.
    if (!inside(reinterpret_cast<std::uintptr_t>(&csw_ram_call), 2, 0xe5200000, 4096) ||
        !inside(reinterpret_cast<std::uintptr_t>(&csw_probe_body), 2, 0xe5200000, 4096) ||
        !inside(reinterpret_cast<std::uintptr_t>(&probe_job), sizeof(probe_job), 0xe500e000,
                16384) ||
        !inside(reinterpret_cast<std::uintptr_t>(probe_stack), sizeof(probe_stack), 0xe500e000,
                16384)) {
        return csw::Error::firmware;
    }
    gint_world_sync();
#ifdef CSW_PORTABLE_VIRTUAL
    const auto& mapped = portable_session.mapping();
    if (mapped.count == 0 || mapped.count > mapped.sectors.size()) {
        return csw::Error::packet;
    }
    const auto sectors = std::span(mapped.sectors).first(mapped.count);
#else
    const csw::Reader firmware{nullptr, csw::profile::rom_size, read_firmware};
    const csw::Reader raw{nullptr, csw::profile::rom_size, read_flash};
    const auto checked = csw::revalidate_runtime(firmware, raw, runtime_plan);
    if (checked != csw::Error::ok) {
        return checked;
    }
    const auto sectors = std::span(runtime_plan.sectors);
#endif
    const auto original = cpu_getSR();
    const auto original_vbr = cpu_getVBR();
#ifdef CSW_PRODUCT_UI
    unsigned frame = 2;
#endif
    for (const auto& sector : sectors) {
#ifdef CSW_PRODUCT_UI
        if (animate) {
            csw::ui::checking(frame++);
        }
#endif
        probe_job = {};
        probe_job.offset = sector.offset;
        std::copy(sector.pages.begin(), sector.pages.end(), probe_job.pages);
        cpu_atomic_start();
        const auto status =
            csw_ram_call(&probe_job, probe_stack + sizeof(probe_stack), csw_probe_body);
        cpu_atomic_end();
        const auto restored = cpu_getSR();
        if (status != 0 || restored.IMASK != original.IMASK || restored.BL != original.BL ||
            restored.RB != original.RB || restored.MD != original.MD ||
            cpu_getVBR() != original_vbr || probe_job.changed != sector.changed ||
            probe_job.erase != static_cast<std::uint32_t>(sector.erase)) {
            return csw::Error::target;
        }
    }
#ifdef CSW_PRODUCT_UI
    return csw::Error::ok;
#else
    return csw::revalidate_runtime(firmware, raw, runtime_plan);
#endif
}

#if defined(CSW_VIRTUAL_SDK_TEST) || defined(CSW_DEVICE_INSTALLER)
GXRAM static csw::ram::Job write_job{};
#ifdef CSW_VIRTUAL_SDK_TEST
constexpr std::uint32_t virtual_arm_token = 0x43535756u;
#endif

#ifdef CSW_PORTABLE_VIRTUAL
csw::Error portable_page(void*, const csw::SectorSource& sector, std::uint32_t page) {
    write_job.offset = sector.offset;
    write_job.erase = static_cast<std::uint32_t>(sector.erase);
    write_job.storage_source = 1;
    write_job.pages = sector.pages;
    write_job.next_page = page;
    portable_started = true;
    const auto status = csw_ram_call(&write_job, probe_stack + sizeof(probe_stack), csw_sdk_worker);
    return status == 0 && write_job.next_page == page + 1 ? csw::Error::ok : csw::Error::target;
}

void portable_progress(void*, csw::portable::Stage stage, std::uint32_t done, std::uint32_t) {
    const auto& plan = portable_session.mapping();
    if (stage == csw::portable::Stage::verifying) {
        csw::ui::verifying(plan.source, done, plan.count);
    } else {
        csw::ui::progress(plan.source, done / csw::ram::sector_size,
                          (done % csw::ram::sector_size) / csw::ram::page_size,
                          stage == csw::portable::Stage::preparing, plan.count);
    }
}
#endif

csw::Error execute_runtime() {
    if (!inside(reinterpret_cast<std::uintptr_t>(&csw_sdk_worker), 2, 0xe5200000, 4096) ||
        !inside(reinterpret_cast<std::uintptr_t>(&write_job), sizeof(write_job), 0xe500e000,
                16384)) {
        return csw::Error::firmware;
    }
#ifdef CSW_PORTABLE_VIRTUAL
    portable_started = false;
    const csw::Reader raw{nullptr, csw::profile::rom_size, read_flash};
    cpu_atomic_start();
    const auto result = portable_session.execute(raw, {nullptr, portable_page, portable_progress});
    cpu_atomic_end();
    return result;
#else
#ifndef CSW_PRODUCT_UI
    const auto checked = rehearse_runtime();
    if (checked != csw::Error::ok) {
        return checked;
    }
#endif
    // No filesystem calls or world switches once the plan is accepted.
    // The product redraws only between verified page operations in array mode.
    // There are no display calls in the RAM worker or while NOR is busy.
    // Entry is restricted by the caller's virtual or device gate.
    const csw::Reader before{nullptr, csw::profile::rom_size, read_firmware};
    csw::Digest boot_before{};
    if (!csw::hash(before, csw::profile::sector_size, boot_before)) {
        return csw::Error::io;
    }
    cpu_atomic_start();
    csw::Error result = csw::Error::ok;
#ifdef CSW_PRODUCT_UI
    unsigned sector_index = 0;
#endif
    for (const auto& sector : runtime_plan.sectors) {
        write_job.offset = sector.offset;
        write_job.erase = static_cast<std::uint32_t>(sector.erase);
        write_job.storage_source = 1;
        std::copy(sector.pages.begin(), sector.pages.end(), write_job.pages.begin());
#ifdef CSW_PRODUCT_UI
        write_job.next_page = 0;
        csw::ui::progress(runtime_plan.source, sector_index, 0, sector.erase);
        for (unsigned page = 0; page < csw::ram::page_count; ++page) {
            const auto status =
                csw_ram_call(&write_job, probe_stack + sizeof(probe_stack), csw_sdk_worker);
            if (status != 0 || write_job.next_page != page + 1) {
                result = csw::Error::target;
                break;
            }
            csw::ui::progress(runtime_plan.source, sector_index, write_job.next_page);
        }
        if (result != csw::Error::ok) {
            break;
        }
        ++sector_index;
#else
        write_job.next_page = csw::ram::whole_sector;
        const auto status =
            csw_ram_call(&write_job, probe_stack + sizeof(probe_stack), csw_sdk_worker);
        if (status != 0) {
            result = csw::Error::target;
            break;
        }
#endif
    }
    cpu_atomic_end();
    if (result != csw::Error::ok) {
        return csw::Error::target;
    }
#ifdef CSW_PRODUCT_UI
    // Report completed hash input at safe read boundaries. The reader never
    // accesses user storage or reports final success before digest comparison.
    csw::ui::verifying(runtime_plan.source, 0);
    const csw::Reader firmware{
        nullptr, csw::profile::rom_size,
        [](void*, std::uint32_t offset, std::span<std::uint8_t> out) {
            if (offset > csw::profile::os_start && offset % (32u * 1024u) == 0) {
                csw::ui::verifying(runtime_plan.source, offset - csw::profile::os_start);
            }
            return read_firmware(nullptr, offset, out);
        }};
#else
    const csw::Reader firmware{nullptr, csw::profile::rom_size, read_firmware};
#endif
    const auto target =
        runtime_plan.source == csw::Mode::stock ? csw::Mode::localized : csw::Mode::stock;
    csw::Digest boot_after{};
    if (csw::firmware_mode(firmware) != target ||
        !csw::hash(before, csw::profile::sector_size, boot_after) || boot_before != boot_after) {
        return csw::Error::target;
    }
#ifdef CSW_PRODUCT_UI
    csw::ui::verifying(runtime_plan.source, csw::profile::os_size);
#endif
    return csw::Error::ok;
#endif // CSW_PORTABLE_VIRTUAL
}
#endif

#endif // !CSW_COMPRESSED_VIRTUAL

bool supported_hardware() {
    return gint[HWMPU] == HWMPU_SH7305 && gint[HWCALC] == HWCALC_FX9860G_SH4 &&
           (gint[HWROM] & ~HW_LOADED) == csw::profile::rom_size &&
           (gint[HWFS] & ~HW_LOADED) == HWFS_CASIOWIN;
}

#if defined(CSW_COMPRESSED_VIRTUAL)
constexpr std::uint32_t virtual_arm_token = 0x43535756u;
#endif
#ifdef CSW_PRODUCT_UI
#ifdef CSW_COMPRESSED_VIRTUAL
constexpr bool compressed_ui = true;
#else
constexpr bool compressed_ui = false;
#endif
void clear_product_plan() {
#ifdef CSW_COMPRESSED_VIRTUAL
    csw::compressed_device::cancel();
#elif defined(CSW_PORTABLE_VIRTUAL)
    portable_session.cancel();
#else
    runtime_plan = {};
#endif
}

csw::Mode prepared_source() {
#ifdef CSW_COMPRESSED_VIRTUAL
    return csw::compressed_device::source();
#elif defined(CSW_PORTABLE_VIRTUAL)
    return portable_session.mapping().source;
#else
    return runtime_plan.source;
#endif
}

csw::Error prepare_product() {
#ifdef CSW_COMPRESSED_VIRTUAL
    return csw::compressed_device::prepare();
#else
    csw::ui::checking(0);
    clear_product_plan();
    sector_workspace = static_cast<std::uint8_t*>(std::malloc(workspace_size));
    if (sector_workspace == nullptr) {
        return csw::Error::io;
    }
#ifdef CSW_PORTABLE_VIRTUAL
    if (!allocate_portable_scratch()) {
        std::free(sector_workspace);
        sector_workspace = nullptr;
        return csw::Error::io;
    }
#endif
    csw::ui::checking(1);
    auto error = static_cast<csw::Error>(gint_world_switch(GINT_CALL(prepare_runtime_in_os_world)));
#ifdef CSW_PORTABLE_VIRTUAL
    release_portable_scratch();
#endif
    std::free(sector_workspace);
    sector_workspace = nullptr;
    if (error == csw::Error::ok) {
        error = rehearse_runtime(true);
    }
    return error;
#endif
}

#ifdef CSW_DEVICE_INSTALLER
bool hardware_admitted() {
    if (!inside(reinterpret_cast<std::uintptr_t>(&csw_nor_guard), 2, 0xe5200000, 4096)) {
        return false;
    }
    gint_world_sync();
    cpu_atomic_start();
    const auto status = csw_ram_call(&probe_job, probe_stack + sizeof(probe_stack), csw_nor_guard);
    cpu_atomic_end();
    return status == 0;
}
#endif

// Do not let gint's default MENU, feature or power-off handlers dispatch an
// OS-world task switch. EXIT is an explicit normal return only before writes.
int product_key() {
    return getkey_opt(GETKEY_NONE, nullptr).key;
}

extern "C" [[gnu::noinline]] int csw_confirm_key() {
    int decision = 0;
    do {
        decision = product_key();
    } while (decision != KEY_F1 && decision != KEY_F6 && decision != KEY_EXIT);
    return decision;
}

void wait_back() {
    clearevents();
    for (;;) {
        const int key = product_key();
        if (key == KEY_F6 || key == KEY_EXIT) {
            return;
        }
    }
}

csw::ui::OsVersion detected_version{};

int query_version_in_os_world() {
    std::uint16_t build{};
    auto& version = detected_version;
    version = {};
    version.valid = csw_os_version(&version.major, &version.minor, &version.release, &build) == 1;
    return 0;
}

csw::ui::OsVersion query_version() {
    // The read-only 0x15 ABI is shared by the original fx-9860G families.
    // Do not dispatch it on an unrecognized OS/filesystem family.
    const auto model = gint[HWCALC];
    if ((model == HWCALC_FX9860G_SH3 || model == HWCALC_FX9860G_SH4 ||
         model == HWCALC_FX9860G_SLIM) &&
        (gint[HWFS] & ~HW_LOADED) == HWFS_CASIOWIN) {
        gint_world_switch(GINT_CALL(query_version_in_os_world));
    }
    return detected_version;
}

// These are the original OS language selector ABIs of the audited target.
// Never modify the language table pointers or selected indices directly.
struct LanguageApi {
    std::uint32_t count, current, table, set, english_offset, size;
    std::string_view digest;
};
constexpr std::array<LanguageApi, 2> language_apis{{
    {0x26b, 0x262, 0x26f, 0x261, 0x2a82c, csw::profile::language_size,
     csw::profile::language_sha256},
    {0x26c, 0x267, 0x270, 0x266, 0x5f650, csw::profile::menu_size, csw::profile::menu_sha256},
}};
constexpr std::uint32_t no_language = 0xffffffffu;
struct LanguageInventory {
    std::uint32_t current{no_language};
    std::uint32_t english{no_language};
    std::uint32_t chinese{no_language};
};
csw::ui::Languages language_ui{};
csw::Mode settings_mode = csw::Mode::unknown;
unsigned settings_row = 0;
bool settings_chinese = false;

bool language_resource(const LanguageApi& api, std::uint32_t address) {
    // The native table pointer follows the 32-byte resource wrapper. Only
    // inspect pointers into mapped storage, never arbitrary RAM or MMIO.
    if ((address & 0xe0000000u) != 0x80000000u && (address & 0xe0000000u) != 0xa0000000u) {
        return false;
    }
    const auto offset = address & 0x1fffffffu;
    if (offset < csw::profile::firmware_size + 32u || offset >= csw::profile::rom_size ||
        api.size > csw::profile::rom_size - (offset - 32u)) {
        return false;
    }
    // Read via the uncached ROM mapping and hash the complete wrapper+data.
    auto base = offset - 32u;
    const csw::Reader resource{
        &base, api.size, [](void* context, std::uint32_t pos, std::span<std::uint8_t> out) {
            return read_flash(nullptr, *static_cast<std::uint32_t*>(context) + pos, out);
        }};
    return csw::verify(resource, api.size, api.digest);
}

LanguageInventory inventory(const LanguageApi& api) {
    LanguageInventory result;
    const auto count = csw_language_call(api.count, 0);
    if (count == 0 || count > 64) {
        return result;
    }
    const auto current = csw_language_call(api.current, 0);
    if (current < count) {
        result.current = current;
    }
    for (std::uint32_t index = 0; index < count; ++index) {
        const auto address = csw_language_call(api.table, index);
        if (address == 0x80000000u + api.english_offset) {
            result.english = index;
        }
        if (settings_mode == csw::Mode::localized && language_resource(api, address)) {
            result.chinese = index;
        }
    }
    return result;
}

int query_languages_in_os_world() {
    using csw::ui::Language;
    for (unsigned row = 0; row < language_apis.size(); ++row) {
        const auto found = inventory(language_apis[row]);
        auto& view = language_ui.rows[row];
        view.english_available = found.english != no_language;
        view.chinese_available = found.chinese != no_language;
        view.current = found.current == no_language     ? Language::unknown
                       : found.current == found.english ? Language::english
                       : found.current == found.chinese ? Language::chinese
                                                        : Language::other;
    }
    return 0;
}

int set_language_in_os_world() {
    const auto& api = language_apis[settings_row];
    const auto found = inventory(api);
    const auto index = settings_chinese ? found.chinese : found.english;
    if (index == no_language) {
        return 0;
    }
    const auto status = csw_language_call(api.set, index);
    return status == 1 && csw_language_call(api.current, 0) == index ? 1 : 0;
}

bool settings_locked = false;
void product_settings(csw::Mode mode) {
    if (settings_locked || mode == csw::Mode::unknown || !supported_hardware()) {
        return;
    }
    // Recheck immediately before dispatching the version-specific native ABI.
    const csw::Reader firmware{nullptr, csw::profile::rom_size, read_firmware};
    if (csw::firmware_mode(firmware) != mode) {
        return;
    }
    settings_mode = mode;
    settings_row = 0;
    bool failed = false;
    gint_world_switch(GINT_CALL(query_languages_in_os_world));
    clearevents();
    for (;;) {
        csw::ui::settings(mode, language_ui, settings_row, failed);
        const int key = product_key();
        if (key == KEY_F6 || key == KEY_EXIT) {
            return;
        }
        if (key == KEY_UP || key == KEY_DOWN) {
            settings_row = 1u - settings_row;
            failed = false;
        } else if ((key == KEY_F1 && language_ui.rows[settings_row].chinese_available) ||
                   (key == KEY_F2 && language_ui.rows[settings_row].english_available)) {
            settings_chinese = key == KEY_F1;
            failed = gint_world_switch(GINT_CALL(set_language_in_os_world)) != 1;
            gint_world_switch(GINT_CALL(query_languages_in_os_world));
            clearevents();
        }
    }
}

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

int product_main() {
#ifdef CSW_VIRTUAL_SDK_TEST
    constexpr bool virtual_only = true;
    csw_virtual_arm = 0;
#else
    constexpr bool virtual_only = false;
#endif
    const bool sh3 = isSH3();
    const bool hardware = supported_hardware();
    csw::ui::checking(0);
    const auto version = query_version();
    // Never read the target's fixed ROM range on unsupported hardware.
    csw::Mode mode = csw::Mode::unknown;
    bool settings_available = true;
    if (hardware) {
        csw::ui::checking(1);
#ifdef CSW_COMPRESSED_VIRTUAL
        mode = csw::compressed_device::inspect(settings_available);
#elif defined(CSW_PORTABLE_VIRTUAL)
        // Dynamic language selectors are not yet admitted. Keep the settings
        // shortcut only for the original audited OS ABI.
        settings_available = false;
        if (allocate_portable_scratch()) {
            gint_world_switch(GINT_CALL(inspect_portable_in_os_world));
            release_portable_scratch();
            mode = portable_mode;
            settings_available = portable_settings_available;
        }
#else
        const csw::Reader firmware{nullptr, csw::profile::rom_size, read_firmware};
        mode = csw::firmware_mode(firmware);
#endif
    }
#ifdef CSW_VIRTUAL_SDK_TEST
    csw_virtual_arm = 0;
#endif
    for (;;) {
        clearevents();
        csw::ui::home(virtual_only, mode, sh3, hardware, version, false, settings_available);
        for (;;) {
            const int key = product_key();
            if (key == KEY_EXIT) {
                return 0;
            }
            if (key == KEY_F1 && hardware && mode != csw::Mode::unknown) {
                break;
            }
            if ((key == KEY_F2 && hardware && mode != csw::Mode::unknown && !settings_locked &&
                 settings_available) ||
                key == KEY_F6) {
                if (key == KEY_F2) {
                    product_settings(mode);
                } else {
                    product_help();
                }
                // Discard any queued actions before returning to HOME.
                clearevents();
                csw::ui::home(virtual_only, mode, sh3, hardware, version, false,
                              settings_available);
            }
        }
        if (!supported_hardware()) {
            csw::ui::unsupported();
            wait_back();
            return 0;
        }
#ifdef CSW_VIRTUAL_SDK_TEST
        if (csw_virtual_arm != virtual_arm_token) {
            csw_virtual_arm = 0;
            csw::ui::unarmed();
            wait_back();
            continue;
        }
#endif
        auto error = prepare_product();
        if (error != csw::Error::ok || prepared_source() != mode) {
            clear_product_plan();
            csw::ui::rejected(error == csw::Error::ok ? csw::Error::firmware : error,
                              compressed_ui);
            wait_back();
            continue;
        }
#ifdef CSW_DEVICE_INSTALLER
        if (!hardware_admitted()) {
            clear_product_plan();
            csw::ui::hardware_rejected();
            wait_back();
            continue;
        }
#endif
        // The confirmation handler is key-only. Compressed mode retains only
        // its quick preflight result; full backup preparation runs afterwards.
        // Other paths retain the validated plan and recheck before writing.
        clearevents();
        csw::ui::checked(mode, compressed_ui);
        const auto decision = csw_confirm_key();
        if (decision != KEY_F1) {
            clear_product_plan();
#ifdef CSW_VIRTUAL_SDK_TEST
            csw_virtual_arm = 0;
#endif
            continue;
        }
#ifdef CSW_VIRTUAL_SDK_TEST
        const auto armed = csw_virtual_arm;
        csw_virtual_arm = 0;
        if (armed != virtual_arm_token) {
            clear_product_plan();
            csw::ui::unarmed();
            wait_back();
            continue;
        }
#endif
        // The fixed paths already completed preparation. Compressed mode
        // performs all persistent backup work after this confirmation.
#if !defined(CSW_PORTABLE_VIRTUAL) && !defined(CSW_COMPRESSED_VIRTUAL)
        const csw::Reader firmware{nullptr, csw::profile::rom_size, read_firmware};
        const csw::Reader raw{nullptr, csw::profile::rom_size, read_flash};
        error = csw::revalidate_runtime(firmware, raw, runtime_plan);
        if (error != csw::Error::ok || prepared_source() != mode) {
            clear_product_plan();
            csw::ui::rejected(error == csw::Error::ok ? csw::Error::firmware : error,
                              compressed_ui);
            wait_back();
            continue;
        }
#endif
#ifdef CSW_DEVICE_INSTALLER
        if (!hardware_admitted()) {
            clear_product_plan();
            csw::ui::hardware_rejected();
            wait_back();
            continue;
        }
#endif
        settings_locked = true;
#ifdef CSW_COMPRESSED_VIRTUAL
        error = csw::compressed_device::execute();
#else
        error = execute_runtime();
#endif
        clear_product_plan();
#if defined(CSW_PORTABLE_VIRTUAL) || defined(CSW_COMPRESSED_VIRTUAL)
#ifdef CSW_COMPRESSED_VIRTUAL
        if (error != csw::Error::ok && !csw::compressed_device::started()) {
#else
        if (error != csw::Error::ok && !portable_started) {
#endif
            settings_locked = false;
            csw::ui::rejected(error, compressed_ui);
            wait_back();
            continue;
        }
#endif
        csw::ui::finished(mode, error == csw::Error::ok);
        // EXIT may dismiss a successful result to a locked HOME, never the OS.
        // No setting calls, file operations or task switching before RESTART.
        if (error == csw::Error::ok) {
            clearevents();
            while (product_key() != KEY_EXIT) {
            }
            const auto installed =
                mode == csw::Mode::stock ? csw::Mode::localized : csw::Mode::stock;
            csw::ui::home(virtual_only, installed, sh3, hardware, version, true);
        }
        for (;;) {
            sleep();
        }
    }
}
#else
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
#endif
} // namespace

int main() {
#ifdef CSW_PRODUCT_UI
    return product_main();
#else
#ifdef CSW_VIRTUAL_SDK_TEST
    csw_virtual_arm = 0;
    screen("VIRTUAL TEST ONLY", "Harness required", "F6:Test transaction");
#else
    screen("SDK preflight", "F4:Check backup", "F5:RAM check");
#endif
    for (;;) {
        const int key = getkey().key;
        if (key == KEY_EXIT) {
            return 0;
        }
#ifdef CSW_VIRTUAL_SDK_TEST
        if (key == KEY_F6) {
            const auto armed = csw_virtual_arm;
            csw_virtual_arm = 0;
            if (armed != virtual_arm_token || !supported_hardware()) {
                screen("Harness required", "Virtual test only", "No Flash writes");
                continue;
            }
            runtime_plan = {};
            sector_workspace = static_cast<std::uint8_t*>(std::malloc(workspace_size));
            if (sector_workspace == nullptr) {
                screen("RAM unavailable", "Need 4 KiB", "No Flash writes");
                continue;
            }
            screen("Virtual preparation", "Files and backup", "Please wait");
            auto error =
                static_cast<csw::Error>(gint_world_switch(GINT_CALL(prepare_runtime_in_os_world)));
            std::free(sector_workspace);
            sector_workspace = nullptr;
            if (error != csw::Error::ok) {
                runtime_plan = {};
                screen(csw::message(error), "Runtime rejected", "No Flash writes");
                continue;
            }
            screen("Virtual transaction", "RAM execution", "Please wait");
            error = execute_runtime();
            runtime_plan = {};
            // Do not return to the old OS environment after changing its code.
            screen(error == csw::Error::ok ? "Virtual verified" : "Virtual stopped",
                   "Cold restart needed", "Emu98 test only");
            for (;;) {
                sleep();
            }
        }
#endif
        if (key != KEY_F2 && key != KEY_F3 && key != KEY_F4 && key != KEY_F5) {
            continue;
        }
        if (!supported_hardware()) {
            screen("Unsupported model", "SH4A OS 2.05 only", "No Flash writes");
            continue;
        }
        if (key == KEY_F5) {
            runtime_plan = {};
            sector_workspace = static_cast<std::uint8_t*>(std::malloc(workspace_size));
            if (sector_workspace == nullptr) {
                screen("RAM unavailable", "Need 4 KiB", "No Flash writes");
                continue;
            }
            screen("Checking runtime", "Files and backup", "Please wait");
            auto error =
                static_cast<csw::Error>(gint_world_switch(GINT_CALL(prepare_runtime_in_os_world)));
            std::free(sector_workspace);
            sector_workspace = nullptr;
            if (error == csw::Error::ok) {
                screen("Checking runtime", "RAM context", "Please wait");
                error = rehearse_runtime();
            }
            runtime_plan = {};
            probe_job = {};
            if (error == csw::Error::ok) {
                screen("Runtime verified", "5 RAM sectors", "No Flash writes");
            } else {
                screen(csw::message(error), "Runtime rejected", "No Flash writes");
            }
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
#endif
}
