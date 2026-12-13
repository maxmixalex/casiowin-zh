// SPDX-License-Identifier: GPL-3.0-only
// Harness-armed storage-only test. Not a product installer. No OS NOR writes.
#if !defined(CSW_BACKUP_VIRTUAL) || defined(CSW_DEVICE_INSTALLER)
#error This Add-in is for virtual storage qualification only
#endif
#include "csw/device_backup.hpp"
#include <gint/bfile.h>
#include <gint/defs/attributes.h>
#include <gint/display.h>
#include <gint/gint.h>
#include <gint/hardware.h>
#include <gint/keyboard.h>
#include <algorithm>
#include <cstdlib>
#include <new>

extern "C" [[gnu::noinline, gnu::used]] void csw_backup_checkpoint(std::uint32_t written) {
    asm volatile("" : : "r"(written) : "memory");
}
namespace {
using namespace csw::device_backup;
constexpr std::uint32_t arm_token = 0x43535742u;
void* scratch = nullptr;
Stats stats{0, 0, 0, csw_backup_checkpoint};
int backup_in_os_world() {
    codec::SplitPlan plan;
    {
        File file(patch_name);
        codec::PatchFile patch;
        if (patch.open(file.reader()) != Error::ok || plan.open(patch.descriptor()) != Error::ok ||
            !file.close())
            return static_cast<int>(Result::descriptor);
    }
    if (plan.verify_stock(raw()) != Error::ok)
        return static_cast<int>(Result::stock);
    {
        File l(language_name), m(menu_name);
        if (plan.verify_resources(l.reader(), m.reader()) != Error::ok || !l.close() || !m.close())
            return static_cast<int>(Result::resources);
    }
    // Verify and close the input before allocation. Any storage movement
    // caused by the allocator invalidates raw pointers; locate again later.
    {
        File f(patch_name);
        codec::PatchFile patch;
        if (patch.open(f.reader()) != Error::ok ||
            plan.verify_forward(patch.forward()) != Error::ok || !f.close())
            return static_cast<int>(Result::forward);
    }
    {
        File old(stock_name);
        if (old.fd >= 0) {
            stats.reused = 1;
            if (!old.close())
                return static_cast<int>(Result::close);
        } else if (old.fd != BFile_EntryNotFound)
            return static_cast<int>(Result::exists_error);
    }
    if (!stats.reused) {
        const auto result = create_backup(plan, scratch, stats);
        if (result != static_cast<int>(Result::ok))
            return result;
    }
    // Close/reopen and authenticate BOTH endpoints from the physical backing.
    // A partial file or a duplicate/fragmented file must never become ready.
    File stock(stock_name), diff(patch_name);
    codec::PatchFile patch;
    const auto s = mapped(stock), bundle = mapped(diff);
    if (s.empty() || bundle.empty() || patch.open(diff.reader()) != Error::ok)
        return static_cast<int>(Result::map);
    const auto d = bundle.subspan(patch.forward_offset());
    auto& verify = *::new (scratch) codec::ProjectionWorkspace{};
    csw::Mode mode{};
    const auto error = plan.inspect(raw(), s, d, verify, mode);
    const bool a = stock.close(), b = diff.close();
    return static_cast<int>(
        error == Error::ok && mode == csw::Mode::stock && a && b ? Result::ok : Result::verify);
}
} // namespace
extern "C" {
// Use ordinary mapped RAM: SH3 has no SH4A XYRAM.
volatile std::uint32_t csw_backup_arm{};
[[gnu::noinline, gnu::used]] void csw_backup_ready() {
    asm volatile("nop" ::: "memory");
}
[[gnu::noinline, gnu::used]] void csw_backup_result(std::uint32_t status, std::uint32_t needed,
                                                    std::uint32_t written, std::uint32_t reuse) {
    // Debugger-visible arguments at the entry, retained by the compiler.
    asm volatile("" ::"r"(status), "r"(needed), "r"(written), "r"(reuse) : "memory");
}
}
int main() {
    dclear(C_WHITE);
    dtext(1, 1, C_BLACK, "Virtual backup test");
    dtext(1, 18, C_BLACK, "EXE: backup  EXIT: quit");
    dupdate();
    csw_backup_ready();
    const auto key = getkey().key;
    if (key != KEY_EXE)
        return 0;
    Result result = Result::unarmed;
    if (csw_backup_arm == arm_token) {
        csw_backup_arm = 0;
        if (gint[HWFS] != HWFS_CASIOWIN)
            result = Result::filesystem;
        else if ((scratch = std::malloc(scratch_size)) == nullptr)
            result = Result::memory;
        else {
            result = static_cast<Result>(gint_world_switch(GINT_CALL(backup_in_os_world)));
            std::free(scratch);
            scratch = nullptr;
        }
    }
    csw_backup_result(static_cast<std::uint32_t>(result), stats.required_bytes, stats.written_bytes,
                      stats.reused);
    dclear(C_WHITE);
    dprint(1, 1, C_BLACK, "Backup result: %d", static_cast<int>(result));
    dprint(1, 18, C_BLACK, "Bytes: %lu", static_cast<unsigned long>(stats.written_bytes));
    dupdate();
    getkey();
    return 0;
}
