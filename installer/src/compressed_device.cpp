// SPDX-License-Identifier: GPL-3.0-only
#include "csw/compressed_device.hpp"
#include "csw/device_backup.hpp"
#include "csw/device_ui.hpp"
#include "csw/ram_probe.hpp"
#include "csw/split_sdk.hpp"
#include "csw/split_session.hpp"
#include <gint/cpu.h>
#include <gint/defs/attributes.h>
#include <gint/gint.h>
#include <cstdlib>

// Harness checkpoints do not grant authorization; only calculator.cpp's
// existing confirmation token gates entry into the preparation/write path.
extern "C" [[gnu::noinline, gnu::used]] void
csw_compressed_backup_checkpoint(std::uint32_t written) {
    asm volatile("" : : "r"(written) : "memory");
}
extern "C" [[gnu::noinline, gnu::used]] void
csw_compressed_backup_result(std::uint32_t needed, std::uint32_t written, std::uint32_t reused) {
    asm volatile("" : : "r"(needed), "r"(written), "r"(reused) : "memory");
}
namespace csw::compressed_device {
namespace {
namespace bk = device_backup;
namespace codec = compression;
codec::SplitSession session;
codec::MappedFile stock{}, forward{};
void* scratch = nullptr;
Mode detected = Mode::unknown, operation = Mode::unknown, pending = Mode::unknown;
Digest detected_os{}, pending_descriptor{};
bool settings = false, write_started = false;
unsigned sectors = 0;
GXRAM alignas(4) static ram::SplitPageJob job{};
GXRAM alignas(16) static std::uint8_t stack[1024]{};

codec::MappedFile mapping(bk::File& f) {
    auto bytes = bk::mapped(f);
    if (bytes.empty())
        return {};
    return {
        static_cast<std::uint32_t>(reinterpret_cast<std::uintptr_t>(bytes.data()) - bk::flash_base),
        bytes};
}
// The quick check deliberately does not hash the full OS again. HOME already
// authenticated it, and after confirmation we reauthenticate the live OS
// before even creating a backup. Nothing persistent happens in preflight.
int inspect_in_os_world() {
    detected = Mode::unknown;
    settings = false;
    bk::File file(bk::patch_name);
    codec::PatchFile patch;
    codec::SplitPlan plan;
    if (patch.open(file.reader()) != Error::ok || plan.open(patch.descriptor()) != Error::ok ||
        !file.close() || !hash_firmware(bk::raw(), detected_os))
        return 0;
    if (detected_os == plan.endpoint(Mode::stock))
        detected = Mode::stock;
    else if (detected_os == plan.endpoint(Mode::localized))
        detected = Mode::localized;
    settings = detected != Mode::unknown && firmware_digest_mode(detected_os) == detected;
    return 0;
}
bool present(const std::uint16_t* name) {
    bk::File file(name);
    return file.fd >= 0 && file.size != 0 && file.close();
}
int quick_in_os_world() {
    bk::File file(bk::patch_name);
    codec::PatchFile patch;
    codec::SplitPlan plan;
    if (patch.open(file.reader()) != Error::ok || plan.open(patch.descriptor()) != Error::ok ||
        !hash(patch.descriptor(), patch.descriptor().size, pending_descriptor) || !file.close())
        return static_cast<int>(Error::packet);
    if (detected == Mode::unknown || plan.endpoint(detected) != detected_os)
        return static_cast<int>(Error::firmware);
    if (detected == Mode::stock && (!present(bk::language_name) || !present(bk::menu_name)))
        return static_cast<int>(Error::resource);
    if (detected == Mode::localized && !present(bk::stock_name))
        return static_cast<int>(Error::source);
    pending = detected;
    return static_cast<int>(Error::ok);
}
void show_progress(ui::BackupStage stage, std::uint32_t done, std::uint32_t total) {
    // Update at real completed checkpoints, not in interrupts or OS world.
    ui::backup_progress(operation, stage, done, total);
}
bool authenticate_live(const codec::SplitPlan& plan) {
    struct Check {
        Reader raw;
        std::uint32_t done{};
    } check{bk::raw()};
    show_progress(ui::BackupStage::system, 0, profile::os_size);
    Reader observed{&check, check.raw.size,
                    [](void* c, std::uint32_t pos, std::span<std::uint8_t> out) {
                        auto& state = *static_cast<Check*>(c);
                        if (!state.raw.read(pos, out))
                            return false;
                        const auto previous = state.done;
                        state.done += static_cast<std::uint32_t>(out.size());
                        if (previous / (32 * 1024u) != state.done / (32 * 1024u) ||
                            state.done == profile::os_size)
                            show_progress(ui::BackupStage::system, state.done, profile::os_size);
                        return true;
                    }};
    Digest digest{};
    return hash_firmware(observed, digest) && digest == plan.endpoint(operation) &&
           digest == detected_os;
}
int validate_inputs_in_os_world(void* context) {
    const auto& plan = *static_cast<const codec::SplitPlan*>(context);
    if (operation == Mode::stock) {
        bk::File l(bk::language_name), m(bk::menu_name);
        const auto e = plan.verify_resources(l.reader(), m.reader());
        const bool a = l.close(), b = m.close();
        if (e != Error::ok || !a || !b)
            return static_cast<int>(Error::resource);
    }
    bk::File file(bk::patch_name);
    codec::PatchFile patch;
    if (patch.open(file.reader()) != Error::ok ||
        plan.verify_forward(patch.forward()) != Error::ok || !file.close())
        return static_cast<int>(Error::source);
    return static_cast<int>(Error::ok);
}
int map_in_os_world() {
    // Allocation can relocate storage. Map only after creation and close both
    // handles before opening descriptor/resources to respect the handle limit.
    bk::File s(bk::stock_name), d(bk::patch_name);
    codec::PatchFile patch;
    stock = mapping(s);
    const auto bundle = mapping(d);
    forward = {};
    if (!bundle.bytes.empty() && patch.open(d.reader()) == Error::ok) {
        const auto offset = patch.forward_offset();
        forward = {bundle.base + offset, bundle.bytes.subspan(offset)};
    }
    const bool a = s.close(), b = d.close();
    if (!a || !b)
        return static_cast<int>(Error::io);
    if (stock.bytes.empty() || forward.bytes.empty())
        return static_cast<int>(Error::source);
    return static_cast<int>(Error::ok);
}
Error prepare_confirmed() {
    codec::SplitPlan plan;
    {
        bk::File file(bk::patch_name, true);
        codec::PatchFile patch;
        Digest actual{};
        if (patch.open(file.reader()) != Error::ok || plan.open(patch.descriptor()) != Error::ok ||
            !hash(patch.descriptor(), patch.descriptor().size, actual) ||
            actual != pending_descriptor || !file.close())
            return Error::packet;
    }
    bk::Stats stats{0, 0, 0, csw_compressed_backup_checkpoint};
    stats.measure = {nullptr, [](void*, std::uint32_t done, std::uint32_t total) {
                         if (done % (16 * codec::page_bytes) == 0 || done == total)
                             show_progress(ui::BackupStage::measure, done, total);
                     }};
    stats.write = {nullptr, [](void*, std::uint32_t done, std::uint32_t total) {
                       if (done % (8 * 1024u) == 0 || done == total)
                           show_progress(ui::BackupStage::write, done, total);
                   }};
    {
        bk::File existing(bk::stock_name, true);
        if (existing.fd >= 0) {
            stats.reused = 1;
            if (!existing.close())
                return Error::io;
        } else if (existing.fd != BFile_EntryNotFound || operation != Mode::stock) {
            // Never create a stock backup from a localized/damaged OS.
            return Error::source;
        }
    }
    if (!stats.reused) {
        // Only a new backup needs independent source/input authentication
        // before allocating storage. Reuse performs no persistent writes;
        // session.prepare() already authenticates both projections, forward
        // data and (for installation) language files and checks live identity.
        if (!authenticate_live(plan))
            return Error::firmware;
        const auto inputs = static_cast<Error>(
            gint_world_switch(GINT_CALL(validate_inputs_in_os_world, static_cast<void*>(&plan))));
        if (inputs != Error::ok)
            return inputs;
        if (bk::create_backup(plan, scratch, stats, true) != static_cast<int>(bk::Result::ok))
            return Error::io;
    }
    show_progress(ui::BackupStage::verify, 0, codec::preparation_scan_bytes());
    const auto mapped = static_cast<Error>(gint_world_switch(GINT_CALL(map_in_os_world)));
    if (mapped != Error::ok)
        return mapped;
    bk::File file(bk::patch_name, true), l(bk::language_name, true), m(bk::menu_name, true);
    codec::PatchFile patch;
    Digest actual{};
    if (patch.open(file.reader()) != Error::ok ||
        !hash(patch.descriptor(), patch.descriptor().size, actual) || actual != pending_descriptor)
        return Error::packet;
    auto& work = *::new (scratch) codec::ProjectionWorkspace{};
    auto result = session.prepare(bk::raw(), patch.descriptor(), stock, forward, l.reader(),
                                  m.reader(), work, Mode::unknown, false,
                                  {nullptr, [](void*, std::uint32_t done, std::uint32_t total) {
                                       show_progress(ui::BackupStage::verify, done, total);
                                   }});
    const bool a = file.close(), b = l.close(), c = m.close();
    if (!a || !b || !c)
        result = Error::io;
    if (result == Error::ok && session.source() != operation)
        result = Error::firmware;
    if (result == Error::ok)
        csw_compressed_backup_result(stats.required_bytes, stats.written_bytes, stats.reused);
    return result;
}
bool inside(std::uintptr_t a, std::size_t n, std::uint32_t base, std::uint32_t size) {
    return a >= base && a - base <= size && n <= size - (a - base);
}
bool ram_layout() {
    return inside(reinterpret_cast<std::uintptr_t>(&csw_ram_call), 2, 0xe5200000, 4096) &&
           inside(reinterpret_cast<std::uintptr_t>(&csw_split_sdk_page), 2, 0xe5200000, 4096) &&
           inside(reinterpret_cast<std::uintptr_t>(&job), sizeof(job), 0xe500e000, 16384) &&
           inside(reinterpret_cast<std::uintptr_t>(stack), sizeof(stack), 0xe500e000, 16384);
}
Error write_page(void*, std::uint32_t sector, std::uint32_t page, bool erase,
                 std::span<const std::uint8_t, codec::page_bytes> data) {
    job.sector = sector;
    job.page = page;
    job.erase = erase ? 1u : 0u;
    std::copy(data.begin(), data.end(), job.data.begin());
    // Page is fully decoded and copied before the ILRAM call. No storage or
    // mapped-heap reads while NOR is busy; the worker reads only its XYRAM job.
    write_started = true;
    const auto rc = csw_ram_call(&job, stack + sizeof(stack), csw_split_sdk_page);
    return rc == 0 ? Error::ok : Error::target;
}
void progress(void*, bool verifying, std::uint32_t done, std::uint32_t total) {
    (void)total;
    if (verifying)
        ui::verifying(operation, done, sectors);
    else
        ui::progress(operation, done / profile::sector_size,
                     (done % profile::sector_size) / codec::page_bytes, false, sectors);
}
} // namespace
Mode inspect(bool& settings_available) {
    gint_world_switch(GINT_CALL(inspect_in_os_world));
    settings_available = settings;
    return detected;
}
void cancel() {
    session.cancel();
    stock = {};
    forward = {};
    std::free(scratch);
    scratch = nullptr;
    operation = pending = Mode::unknown;
    sectors = 0;
}
Mode source() {
    return pending;
}
bool started() {
    return write_started;
}
Error prepare() {
    cancel();
    write_started = false;
    if (!ram_layout())
        return Error::firmware;
    ui::checking(1);
    const auto result = static_cast<Error>(gint_world_switch(GINT_CALL(quick_in_os_world)));
    if (result != Error::ok)
        cancel();
    return result;
}
Error execute() {
    write_started = false;
    if (pending == Mode::unknown || !ram_layout())
        return Error::firmware;
    operation = pending;
    scratch = std::malloc(bk::scratch_size);
    if (!scratch)
        return Error::io;
    const auto prepared = prepare_confirmed();
    if (prepared != Error::ok)
        return prepared;
    sectors = session.count();
    ui::progress(operation, 0, 0, true, sectors);
    gint_world_sync();
    cpu_atomic_start();
    const auto result = session.execute(bk::raw(), stock, forward,
                                        *static_cast<codec::ProjectionWorkspace*>(scratch),
                                        {nullptr, write_page, progress});
    cpu_atomic_end();
    return result;
}
} // namespace csw::compressed_device
