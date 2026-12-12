// SPDX-License-Identifier: GPL-3.0-only
// Runs the freestanding SH worker in isolated Emu98 guest RAM only.
#include "csw/image.hpp"
#include "csw/ram_worker.hpp"
#include "csw/recovery.hpp"
#include "csw/compact.hpp"
#include "csw/portable_runtime.hpp"
#include "portable_fixture.hpp"
#include "emu98/machine.hpp"

#include <algorithm>
#include <cstddef>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <vector>

namespace {
using Bytes = std::vector<std::uint8_t>;
using Offset = std::uint32_t;
using Pages = std::array<Offset, csw::ram::page_count>;
static_assert(csw::ram::page_count == csw::pages_per_sector);
using csw::ram::Status;
constexpr auto sector_size = csw::ram::sector_size;
constexpr std::uint64_t cycle_limit = 50'000'000;

void require(bool ok, const char* message) {
    if (!ok) {
        throw std::runtime_error(message);
    }
}

Bytes load(const std::filesystem::path& path, std::uint32_t maximum) {
    std::ifstream file(path, std::ios::binary | std::ios::ate);
    const auto size = file.tellg();
    require(file && size > 0 && size <= static_cast<std::streamoff>(maximum), "invalid input size");
    Bytes bytes(static_cast<std::size_t>(size));
    file.seekg(0);
    require(static_cast<bool>(file.read(reinterpret_cast<char*>(bytes.data()), size)),
            "read failed");
    return bytes;
}

bool read(void* context, Offset offset, std::span<std::uint8_t> output) {
    const auto& data = *static_cast<const Bytes*>(context);
    std::copy_n(data.begin() + offset, output.size(), output.begin());
    return true;
}

csw::Reader view(Bytes& data) {
    return {&data, static_cast<Offset>(data.size()), read};
}

bool equal(std::span<const std::uint8_t> a, std::span<const std::uint8_t> b) {
    return a.size() == b.size() && std::equal(a.begin(), a.end(), b.begin());
}

void stage(emu98::Machine& machine, Offset address, std::span<const std::uint8_t> data) {
    for (std::size_t i = 0; i < data.size(); ++i) {
        machine.write(address + static_cast<Offset>(i), 1, data[i]);
    }
}

void start(emu98::Machine& machine, const Bytes& worker, Offset offset, Offset erase,
           std::span<const std::uint8_t> desired, const Pages* pages = nullptr,
           Offset page = csw::ram::whole_sector) {
    require(desired.size() == sector_size, "incomplete sector staged");
    require(!machine.nor_status()->busy, "NOR already busy");
    stage(machine, csw::ram::entry, worker);
    if (pages == nullptr) {
        stage(machine, csw::ram::sector_address, desired);
    }
    machine.write(csw::ram::job_address, 4, offset);
    machine.write(csw::ram::job_address + 4, 4, erase);
    machine.write(csw::ram::job_address + 8, 4, pages != nullptr ? 1u : 0u);
    for (std::uint32_t i = 0; i < csw::ram::page_count; ++i) {
        machine.write(csw::ram::job_address + 12 + 4 * i, 4, pages != nullptr ? (*pages)[i] : 0u);
    }
    machine.write(csw::ram::job_address + offsetof(csw::ram::Job, next_page), 4, page);
    machine.cpu.pc = csw::ram::entry;
    machine.cpu.pr = csw::ram::return_address;
    machine.set_sr(emu98::MD | emu98::IMASK | emu98::BL);
    machine.cpu.r[4] = csw::ram::job_address;
    machine.cpu.r[15] = csw::ram::stack_address;
}

// Require the next instruction and possible delay slot to be in RAM.
// Interrupts are masked; no OS calls or actual hardware access.
void step(emu98::Machine& machine, const Bytes& worker, std::uint64_t deadline) {
    const auto pc = machine.cpu.pc;
    require(machine.cpu.cycles < deadline, "RAM worker exceeded cycle budget");
    require(pc >= csw::ram::entry && pc - csw::ram::entry + 4 <= worker.size(),
            "execution escaped RAM image");
    machine.step();
    require(machine.cpu.illegal == 0 && machine.cpu.exceptions == 0 && machine.cpu.interrupts == 0,
            "RAM worker CPU exception");
}

void finish(emu98::Machine& machine, const Bytes& worker, Status expected) {
    const auto deadline = machine.cpu.cycles + cycle_limit;
    while (machine.cpu.pc != csw::ram::return_address) {
        step(machine, worker, deadline);
    }
    require(machine.cpu.r[0] == static_cast<Offset>(expected), "unexpected RAM worker result");
    const auto status = machine.nor_status();
    require(status && !status->busy && status->mode == "array" && status->rejected == 0 &&
                machine.unknown_mmio().empty(),
            "invalid NOR or MMIO state after worker return");
    require(machine.cpu.r[15] == csw::ram::stack_address, "worker did not restore stack pointer");
}

void synthetic(const Bytes& worker) {
    Bytes flash(csw::profile::rom_size, 0xff);
    constexpr std::string_view signature = "CASIOWIN";
    std::copy(signature.begin(), signature.end(), flash.begin() + 0x10000);
    const auto offset = csw::profile::install_order.front();
    Bytes desired(sector_size, 0xff);
    desired[0] = 0x12;
    desired[1] = 0x34;
    desired.back() = 0x7f;
    auto expected = flash;
    std::copy(desired.begin(), desired.end(), expected.begin() + offset);
    emu98::Machine machine(flash, true, emu98::NorProfile{});
    start(machine, worker, offset, 0, desired);
    finish(machine, worker, Status::ok);
    require(equal(machine.flash_image(), expected) && machine.nor_status()->programs == 2 &&
                machine.nor_status()->erases == 0,
            "program-only transaction mismatch");
    Bytes erased(sector_size, 0xff);
    start(machine, worker, offset, 0, erased);
    finish(machine, worker, Status::source);
    require(equal(machine.flash_image(), expected), "source rejection changed Flash");
    start(machine, worker, 0, 1, erased);
    finish(machine, worker, Status::invalid);
    require(equal(machine.flash_image(), expected), "Bootcode rejection changed Flash");
    start(machine, worker, offset, 2, erased);
    finish(machine, worker, Status::invalid);
    require(equal(machine.flash_image(), expected), "invalid erase flag changed Flash");
    start(machine, worker, offset, 1, erased);
    finish(machine, worker, Status::ok);
    require(equal(machine.flash_image(), flash) && machine.nor_status()->erases == 1,
            "erase transaction mismatch");
    // A second machine exercises a verified storage source instead of a
    // complete sector in RAM. Its storage is synthetic, not a user's image.
    auto backed = flash;
    Pages pages{};
    const auto storage = csw::profile::firmware_size + 2;
    std::copy(desired.begin(), desired.end(), backed.begin() + storage);
    for (std::uint32_t i = 0; i < pages.size(); ++i) {
        pages[i] = storage + i * csw::ram::page_size;
    }
    emu98::Machine mapped(backed, true, emu98::NorProfile{});
    auto wrong = pages;
    wrong[0] = offset;
    start(mapped, worker, offset, 1, desired, &wrong);
    finish(mapped, worker, Status::invalid);
    require(equal(mapped.flash_image(), backed), "firmware-backed source accepted");
    wrong = pages;
    wrong.back() = csw::profile::rom_size - 2;
    start(mapped, worker, offset, 1, desired, &wrong);
    finish(mapped, worker, Status::invalid);
    require(equal(mapped.flash_image(), backed), "out-of-bounds source accepted");
    wrong = pages;
    ++wrong[1];
    start(mapped, worker, offset, 1, desired, &wrong);
    finish(mapped, worker, Status::invalid);
    require(equal(mapped.flash_image(), backed), "odd-address source accepted");
    start(mapped, worker, offset, 0, desired, &pages);
    finish(mapped, worker, Status::ok);
    auto mapped_expected = backed;
    std::copy(desired.begin(), desired.end(), mapped_expected.begin() + offset);
    require(equal(mapped.flash_image(), mapped_expected), "storage-sourced program mismatch");
    start(mapped, worker, offset, 1, desired, &pages);
    finish(mapped, worker, Status::ok);
    require(equal(mapped.flash_image(), mapped_expected) && mapped.nor_status()->erases == 1,
            "storage-sourced erase/program mismatch");
    // Page-wise UI worker: full-image equality at every readback boundary,
    // one erase for the whole sector, and a terminal cursor that cannot re-erase.
    Bytes varied(sector_size, 0xff);
    for (Offset page = 0; page < csw::ram::page_count; ++page) {
        varied[page * csw::ram::page_size] = static_cast<std::uint8_t>(0x80u + page);
        varied[(page + 1) * csw::ram::page_size - 1] = 0x7f;
    }
    auto paged_source = flash;
    std::copy(varied.begin(), varied.end(), paged_source.begin() + storage);
    for (bool erase : {false, true}) {
        Bytes initial(csw::profile::rom_size);
        std::copy(paged_source.begin(), paged_source.end(), initial.begin());
        if (erase) {
            std::fill_n(initial.begin() + offset, sector_size, 0);
        }
        Bytes projected(csw::profile::rom_size);
        std::copy(initial.begin(), initial.end(), projected.begin());
        emu98::Machine paged(initial, true, emu98::NorProfile{});
        for (Offset page = 0; page < csw::ram::page_count; ++page) {
            start(paged, worker, offset, static_cast<Offset>(erase), varied, &pages, page);
            finish(paged, worker, Status::ok);
            require(paged.peek(csw::ram::job_address + offsetof(csw::ram::Job, next_page), 4) ==
                        page + 1,
                    "page cursor did not advance after verification");
            if (erase && page == 0) {
                std::fill_n(projected.begin() + offset, sector_size, 0xff);
            }
            const auto pos = page * csw::ram::page_size;
            std::copy_n(varied.begin() + pos, csw::ram::page_size,
                        projected.begin() + offset + pos);
            require(equal(paged.flash_image(), projected),
                    "page affected bytes outside its window");
            require(paged.nor_status()->erases == static_cast<unsigned>(erase),
                    "page erased again");
        }
        start(paged, worker, offset, 1, varied, &pages, csw::ram::page_count);
        finish(paged, worker, Status::invalid);
        require(equal(paged.flash_image(), projected), "terminal cursor wrote again");
    }
    // The first non-erasing page must precheck even unvisited pages.
    auto incompatible = paged_source;
    incompatible[offset + csw::ram::page_size] = 0;
    emu98::Machine blocked(incompatible, true, emu98::NorProfile{});
    start(blocked, worker, offset, 0, varied, &pages, 0);
    finish(blocked, worker, Status::source);
    require(equal(blocked.flash_image(), incompatible),
            "incompatible later page was not prechecked");
    require(blocked.peek(csw::ram::job_address + offsetof(csw::ram::Job, next_page), 4) == 0,
            "failed page advanced progress");
    // Calling only the last page cannot report success for an incomplete sector.
    emu98::Machine incomplete(paged_source, true, emu98::NorProfile{});
    start(incomplete, worker, offset, 0, varied, &pages, csw::ram::page_count - 1);
    finish(incomplete, worker, Status::verify);
    require(incomplete.peek(csw::ram::job_address + offsetof(csw::ram::Job, next_page), 4) ==
                csw::ram::page_count - 1,
            "failed full-sector verification advanced cursor");
    std::cout << "PASS: 32 page readbacks, erase once, terminal cursor, full-sector checks\n";
    std::cout << "Synthetic RAM execution: RAM and storage sources, erase and bounds passed\n";
}

bool erase_required(std::span<const std::uint8_t> source, std::span<const std::uint8_t> target) {
    return !std::equal(source.begin(), source.end(), target.begin(),
                       [](auto before, auto after) { return !csw::needs_erase(before, after); });
}

unsigned cuts(const Bytes& worker, Bytes& before, Bytes& target, Bytes& archive, Offset offset,
              bool erase, const Bytes& stock, const Bytes& localized, const Pages* pages) {
    unsigned count = 0;
    const auto desired = std::span(target).subspan(offset, sector_size);
    // Each interrupted machine is independent. Cut while a real guest-issued
    // operation is busy, then recover offline to either complete endpoint.
    for (const auto operation : {"erase", "program"}) {
        if (!erase && std::string_view(operation) == "erase") {
            continue;
        }
        for (const auto outcome : {emu98::CutOutcome::unchanged, emu98::CutOutcome::partial,
                                   emu98::CutOutcome::complete}) {
            emu98::Machine machine(before, true, emu98::NorProfile{});
            start(machine, worker, offset, static_cast<Offset>(erase), desired, pages);
            const auto deadline = machine.cpu.cycles + cycle_limit;
            while (machine.cpu.pc != csw::ram::return_address) {
                step(machine, worker, deadline);
                const auto status = machine.nor_status();
                if (status->busy && status->operation == operation) {
                    break;
                }
            }
            const auto status = machine.nor_status();
            require(status->busy && status->operation == operation,
                    "missing requested NOR operation");
            auto restarted = machine.cold_restart(outcome);
            require(!restarted->nor_status()->busy, "reset left NOR busy");
            Bytes damaged(restarted->flash_image().begin(), restarted->flash_image().end());
            Bytes recovered(before.size());
            // Compare against full known endpoints reconstructed from the archive;
            // unaffected current storage must be preserved in both directions.
            for (const auto endpoint : {csw::Mode::stock, csw::Mode::localized}) {
                require(csw::recover_image(view(damaged), view(archive), endpoint, recovered) ==
                            csw::Error::ok,
                        "guest-issued cut could not be recovered");
                const auto& canonical = endpoint == csw::Mode::stock ? stock : localized;
                require(recovered == canonical, "guest-issued cut recovery image mismatch");
            }
            ++count;
        }
    }
    return count;
}

unsigned transition(const Bytes& worker, Bytes& source, Bytes& target, Bytes& archive,
                    csw::Mode mode, const csw::CompactRecovery* packed = nullptr,
                    Offset raw_base = 0) {
    emu98::Machine machine(source, true, emu98::NorProfile{});
    const auto& order =
        mode == csw::Mode::stock ? csw::profile::install_order : csw::profile::uninstall_order;
    unsigned interrupted = 0;
    const auto& stock = mode == csw::Mode::stock ? source : target;
    const auto& localized = mode == csw::Mode::localized ? source : target;
    auto before = source;
    for (const auto offset : order) {
        const auto desired = std::span(target).subspan(offset, sector_size);
        const auto erase = erase_required(std::span(before).subspan(offset, sector_size), desired);
        Pages source_pages{};
        const Pages* pages = nullptr;
        if (packed != nullptr) {
            const auto target_mode =
                mode == csw::Mode::stock ? csw::Mode::localized : csw::Mode::stock;
            require(packed->sector_pages(offset, target_mode, raw_base, source_pages),
                    "invalid compact page map");
            // Prove every mapped byte belongs to the known target sector,
            // and that prior writes cannot modify the source storage.
            for (std::uint32_t i = 0; i < source_pages.size(); ++i) {
                const auto expected = desired.subspan(i * csw::ram::page_size, csw::ram::page_size);
                require(equal(std::span(before).subspan(source_pages[i], csw::ram::page_size),
                              expected),
                        "mapped source mismatch before transaction");
            }
            pages = &source_pages;
        }
        interrupted +=
            cuts(worker, before, target, archive, offset, erase, stock, localized, pages);
        start(machine, worker, offset, static_cast<Offset>(erase), desired, pages);
        finish(machine, worker, Status::ok);
        std::copy(desired.begin(), desired.end(), before.begin() + offset);
        require(equal(machine.flash_image(), before), "worker changed a non-target sector");
    }
    const auto status = machine.nor_status();
    require(equal(machine.flash_image(), target), "complete guest transaction mismatch");
    std::cout << (mode == csw::Mode::stock ? "install" : "uninstall") << ": " << status->erases
              << " erases, " << status->programs << " word programs, " << interrupted
              << " guest power cuts, " << machine.cpu.cycles << " model cycles\n";
    return interrupted;
}

// Exercise the shared closed-file session with the real freestanding SH
// worker in guest RAM. This does not exercise an original OS's Add-in loader.
csw::Reader machine_reader(emu98::Machine& machine) {
    return {&machine, csw::profile::rom_size,
            [](void* context, Offset offset, std::span<std::uint8_t> out) {
                const auto raw = static_cast<emu98::Machine*>(context)->flash_image();
                std::copy_n(raw.begin() + offset, out.size(), out.begin());
                return true;
            }};
}

struct GuestSession {
    emu98::Machine* machine{};
    const Bytes* worker{};
    Offset pages{}, hashed{};
};

csw::Error guest_page(void* context, const csw::SectorSource& sector, Offset page) {
    auto& state = *static_cast<GuestSession*>(context);
    auto& machine = *state.machine;
    const auto before = machine.flash_image().subspan(sector.offset, sector_size);
    start(machine, *state.worker, sector.offset, static_cast<Offset>(sector.erase), before,
          &sector.pages, page);
    finish(machine, *state.worker, Status::ok);
    require(machine.peek(csw::ram::job_address + offsetof(csw::ram::Job, next_page), 4) == page + 1,
            "native portable cursor did not advance");
    ++state.pages;
    return csw::Error::ok;
}

void guest_progress(void* context, csw::portable::Stage stage, Offset done, Offset total) {
    auto& state = *static_cast<GuestSession*>(context);
    require(done <= total, "native portable progress exceeded total");
    if (stage == csw::portable::Stage::verifying) {
        require(done >= state.hashed, "native portable verification regressed");
        state.hashed = done;
    } else {
        require(done == state.pages * csw::ram::page_size, "native progress before readback");
    }
}

void portable_guest(const Bytes& worker, Bytes stock, Bytes localized, Bytes descriptor,
                    Bytes packed, Bytes language, Bytes menu, bool staged) {
    require(stock.size() == csw::profile::rom_size && localized.size() == stock.size(),
            "invalid portable guest ROM size");
    if (!staged) {
        // Local disposable fixture only; not a physical filesystem allocator.
        const auto base = csw::profile::firmware_size + 2;
        require(packed.size() <= stock.size() - base &&
                    std::all_of(stock.begin() + base,
                                stock.begin() + base + static_cast<std::ptrdiff_t>(packed.size()),
                                [](auto b) { return b == 0xff; }),
                "portable fixture storage unavailable");
        std::copy(packed.begin(), packed.end(), stock.begin() + base);
    }
    std::copy_n(stock.begin(), csw::profile::os_start, localized.begin());
    std::copy(stock.begin() + csw::profile::firmware_size, stock.end(),
              localized.begin() + csw::profile::firmware_size);
    emu98::Machine machine(stock, true, emu98::NorProfile{});
    std::array<std::uint8_t, csw::page_size> workspace{};
    std::uint32_t pages = 0;
    bool outside_fixed = false;
    for (auto target : {csw::Mode::localized, csw::Mode::stock}) {
        csw::portable::Session session;
        csw::portable::Transaction scratch;
        const auto raw = machine_reader(machine);
        // Restoring the original OS must be independent of translation files.
        const auto messages = target == csw::Mode::localized ? view(language) : csw::Reader{};
        const auto softkeys = target == csw::Mode::localized ? view(menu) : csw::Reader{};
        require(session.prepare(raw, view(descriptor), view(packed), messages, softkeys, workspace,
                                scratch) == csw::Error::ok &&
                    session.mapping().target == target,
                "native portable session preparation failed");
        const auto count = session.mapping().count;
        for (const auto& sector : std::span(session.mapping().sectors).first(count)) {
            outside_fixed |=
                std::find(csw::profile::install_order.begin(), csw::profile::install_order.end(),
                          sector.offset) == csw::profile::install_order.end();
        }
        GuestSession run{&machine, &worker};
        require(session.execute(raw, {&run, guest_page, guest_progress}) == csw::Error::ok &&
                    run.pages == count * csw::ram::page_count &&
                    run.hashed == csw::profile::os_size &&
                    equal(machine.flash_image(), target == csw::Mode::stock ? stock : localized),
                "native portable session endpoint differs");
        pages += run.pages;
    }
    // Dynamic geometry remains OS-only even in the isolated test worker.
    Bytes erased(sector_size, 0xff);
    for (const auto offset : {0u, csw::profile::firmware_size, csw::profile::os_start + 2}) {
        start(machine, worker, offset, 1, erased);
        finish(machine, worker, Status::invalid);
        require(equal(machine.flash_image(), stock), "invalid dynamic destination wrote Flash");
    }
    std::cout << "Portable guest: " << pages
              << " verified pages, outside fixed order=" << outside_fixed
              << ", cycles=" << machine.cpu.cycles << '\n';
    // The synthetic six-sector fixture must exercise a target not in the
    // fixed production profile. Otherwise it proves no dynamic capability.
    if (!staged) {
        require(outside_fixed, "no dynamic destination exercised");
    }
}

void owned_rom(const Bytes& worker, const std::filesystem::path& rom,
               const std::filesystem::path& resources,
               const std::filesystem::path& compact_path = {}) {
    auto stock = load(rom, csw::profile::rom_size);
    auto language = load(resources / "ZH_CN.G1L", csw::profile::language_size);
    auto menu = load(resources / "ZH_MENU.G1N", csw::profile::menu_size);
    auto patch = load(resources / "ZH_PATCH.BIN", csw::profile::patch_size);
    Bytes localized(stock.size()), archive(csw::recovery_size);
    require(csw::rehearse_image(view(stock), view(language), view(menu), view(patch),
                                csw::Mode::stock, localized)
                    .error == csw::Error::ok,
            "offline expected image failed");
    require(csw::create_recovery(view(stock), view(language), view(menu), view(patch), archive) ==
                csw::Error::ok,
            "archive creation failed");
    Bytes packed;
    csw::CompactRecovery decoded;
    Offset raw_base{};
    const csw::CompactRecovery* source = nullptr;
    if (!compact_path.empty()) {
        packed = load(compact_path, csw::compact_max_size);
        require(decoded.open(view(packed)) == csw::Error::ok &&
                    csw::verify_recovery(view(stock), decoded.reader()) == csw::Error::ok &&
                    csw::locate_compact(view(stock), view(packed), raw_base) == csw::Error::ok,
                "compact archive is not a unique verified copy in storage");
        Bytes restored(csw::recovery_size);
        require(decoded.reader().read(0, restored) && restored == archive,
                "compact canonical archive differs");
        source = &decoded;
        std::cout << "Verified storage source: " << decoded.unique_pages() << " pages\n";
    }
    const auto forward =
        transition(worker, stock, localized, archive, csw::Mode::stock, source, raw_base);
    const auto reverse =
        transition(worker, localized, stock, archive, csw::Mode::localized, source, raw_base);
    const auto count = forward + reverse;
    require(load(rom, csw::profile::rom_size) == stock, "original ROM changed");
    std::cout << count << " real guest-issued interruption cases, " << 2 * count
              << " exact offline recoveries\n";
}
} // namespace

int main(int argc, char** argv) {
    try {
        require(argc == 2 || argc == 3 || argc == 4 || argc == 5,
                "usage: emu98-ram-tests WORKER [--portable | OWNED_ROM RESOURCES [COMPACT]]");
        const auto worker = load(argv[1], 0x6000);
        require(worker.size() % 2 == 0, "unaligned worker size");
        if (argc >= 3 && std::string_view(argv[2]) == "--portable") {
            if (argc == 3) {
                csw_test::Fixture fixture(6);
                portable_guest(worker, fixture.stock, fixture.localized, fixture.plan,
                               fixture.packed, fixture.language, fixture.menu, false);
            } else {
                require(argc == 5, "portable staged ROM requires a package directory");
                const std::filesystem::path package(argv[4]);
                portable_guest(worker, load(argv[3], csw::profile::rom_size),
                               load(package / "simulation.bin", csw::profile::rom_size),
                               load(package / "host-plan.bin", csw::portable::max_plan_size),
                               load(package / "ZH_PAGE.BIN", csw::portable::max_archive_size),
                               load(package / "ZH_CN.G1L", csw::profile::rom_size),
                               load(package / "ZH_MENU.G1N", csw::profile::rom_size), true);
            }
            return 0;
        }
        require(argc != 3, "unrecognized guest worker mode");
        synthetic(worker);
        if (argc >= 4) {
            owned_rom(worker, argv[2], argv[3], argc == 5 ? argv[4] : "");
        }
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
