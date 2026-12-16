// SPDX-License-Identifier: GPL-3.0-only
// Opt-in native SDK integration. All files and writes belong to an in-process
// Emu98 instance using an owned-ROM copy. Never opens a physical device.
#include "csw/image.hpp"
#include "csw/runtime.hpp"
#include "csw/ram_worker.hpp"
#include "csw/portable.hpp"
#include "emu98/machine.hpp"

#include <algorithm>
#include <cstddef>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <iomanip>
#include <stdexcept>
#include <sstream>
#include <vector>

namespace {
using Bytes = std::vector<std::uint8_t>;
using Address = std::uint32_t;
using Cycle = std::uint64_t;
constexpr Address ilram_base = 0xe5200000u;
constexpr Address xyram_base = 0xe500e000u;
constexpr Address token = 0x43535756u;
constexpr Cycle preparation_budget = 5'000'000'000;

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

bool equal(std::span<const std::uint8_t> a, std::span<const std::uint8_t> b) {
    return a.size() == b.size() && std::equal(a.begin(), a.end(), b.begin());
}

csw::Reader view(const Bytes& bytes) {
    return {const_cast<Bytes*>(&bytes), static_cast<Address>(bytes.size()),
            [](void* context, Address offset, std::span<std::uint8_t> out) {
                const auto& data = *static_cast<const Bytes*>(context);
                std::copy_n(data.begin() + offset, out.size(), out.begin());
                return true;
            }};
}

struct Symbols {
    Address arm{};
    Address body{};
    Address probe{};
    Address bridge{};
    Address confirmation{};
    Address guard{};
    Address checked{};
    Address finished{};
    Address verifying{};
    Address home{};
    bool portable{};
};

Symbols symbols(const std::filesystem::path& path) {
    std::ifstream in(path);
    require(static_cast<bool>(in), "missing SDK symbol list");
    Symbols result;
    std::string line;
    while (std::getline(in, line)) {
        std::istringstream fields(line);
        std::string value, type, name;
        if (!(fields >> value >> type >> name)) {
            continue;
        }
        if (name.find("portable_page") != std::string::npos) {
            result.portable = true;
        }
        if (name == "_csw_virtual_arm" || name == "csw_virtual_arm") {
            result.arm = static_cast<Address>(std::stoul(value, nullptr, 16));
        } else if (name == "_csw_sdk_worker" || name == "csw_sdk_worker") {
            result.body = static_cast<Address>(std::stoul(value, nullptr, 16));
        } else if (name == "_csw_probe_body" || name == "csw_probe_body") {
            result.probe = static_cast<Address>(std::stoul(value, nullptr, 16));
        } else if (name == "_csw_ram_call" || name == "csw_ram_call") {
            result.bridge = static_cast<Address>(std::stoul(value, nullptr, 16));
        } else if (name == "_csw_confirm_key" || name == "csw_confirm_key") {
            result.confirmation = static_cast<Address>(std::stoul(value, nullptr, 16));
        } else if (name == "_csw_nor_guard" || name == "csw_nor_guard") {
            result.guard = static_cast<Address>(std::stoul(value, nullptr, 16));
        } else if (name.ends_with("_ZN3csw2ui7checkedENS_4ModeE")) {
            result.checked = static_cast<Address>(std::stoul(value, nullptr, 16));
        } else if (name.find("_ZN3csw2ui4homeEbNS_4ModeEbb") != std::string::npos) {
            result.home = static_cast<Address>(std::stoul(value, nullptr, 16));
        } else if (name.find("_ZN3csw2ui9verifyingENS_4ModeE") != std::string::npos) {
            result.verifying = static_cast<Address>(std::stoul(value, nullptr, 16));
        } else if (name.ends_with("_ZN3csw2ui8finishedENS_4ModeEb")) {
            result.finished = static_cast<Address>(std::stoul(value, nullptr, 16));
        }
    }
    require(result.guard != 0 || (result.arm >= xyram_base && result.arm < xyram_base + 16384 &&
                                  result.arm % 4 == 0),
            "arming variable not in XYRAM");
    for (auto address : {result.body, result.probe, result.bridge}) {
        require(address >= ilram_base && address < ilram_base + 4096 && address % 2 == 0,
                "SDK code not in ILRAM");
    }
    return result;
}

struct Resources {
    Bytes language, menu, patch, packed;
};

Bytes stage(const Bytes& rom, const Resources& r, const Bytes& addin, const char* name,
            bool compact_only, const emu98::NorProfile& profile) {
    const std::vector<emu98::StorageFile> files{
        {name, addin}, {"ZH_CN.G1L", r.language}, {"ZH_MENU.G1N", r.menu}};
    const auto initial = emu98::Machine::stage_files(rom, files, profile);
    emu98::Machine usb(initial, false, profile);
    usb.enable_usb();
    usb.run(25'000'000);
    usb.usb_connect(true);
    usb.run(20'000'000);
    usb.key("F1");
    usb.run(12'000'000);
    auto host = usb.usb_host();
    host.enumerate();
    if (!compact_only) {
        host.put("ZH_PATCH.BIN", r.patch);
    }
    host.put("ZH_PAGE.BIN", r.packed);
    host.end();
    usb.usb_connect(false);
    usb.run(20'000'000);
    const auto status = usb.nor_status();
    require(status && !status->busy && status->rejected == 0 && usb.cpu.illegal == 0,
            "native resource staging failed");
    auto flash = usb.flash_image();
    require(equal(flash.first(csw::profile::firmware_size),
                  std::span(rom).first(csw::profile::firmware_size)),
            "staging modified firmware");
    return {flash.begin(), flash.end()};
}

// Optional recording from a newly initialized 16-application menu with a
// single Manager icon. Never change guest state to reach the next frame.
struct Capture {
    std::filesystem::path directory;
    std::string phase;
    unsigned serial = 0;
    void save(const emu98::Machine& machine, std::string_view event) {
        std::ostringstream name;
        name << phase << std::setw(3) << std::setfill('0') << serial++ << "-" << event << ".raw";
        std::ofstream out(directory / name.str(), std::ios::binary);
        out.write(reinterpret_cast<const char*>(machine.lcd.data()), machine.lcd.size());
        out.close();
        require(out.good(), "Cannot save LCD");
    }
    void press(emu98::Machine& machine, const char* key) {
        machine.key(key);
        machine.run(15'000'000);
        save(machine, std::string_view(key) == "/" ? "DIV" : key);
    }
};

void launch(emu98::Machine& machine, const Symbols& syms, csw::Mode expected = csw::Mode::unknown,
            Capture* capture = nullptr) {
    if (capture) {
        machine.enable_usb();
        machine.run(25'000'000);
        for (auto key : {"EXIT", "MENU", "DOWN", "DOWN", "DOWN", "DOWN"})
            capture->press(machine, key);
        machine.set_breakpoint(syms.home);
        machine.key("EXE");
        machine.run(25'000'000);
        capture->save(machine, "launch");
        machine.run(preparation_budget);
        capture->save(machine, "beforehome");
        require(machine.at_breakpoint() && machine.cpu.r[5] == static_cast<unsigned>(expected),
                "Manager mode mismatch");
        machine.clear_breakpoint();
        machine.run(25'000'000);
        capture->save(machine, "home");
        return;
    }
    machine.run(25'000'000);
    for (auto key : {"DOWN", "DOWN", "DOWN", "DOWN", "RIGHT", "RIGHT"}) {
        machine.key(key);
        machine.run(12'000'000);
    }
    if (syms.home != 0) {
        machine.set_breakpoint(syms.home);
    }
    machine.key("EXE");
    if (syms.home != 0) {
        machine.run(preparation_budget);
        require(machine.at_breakpoint() && machine.cpu.r[5] == static_cast<unsigned>(expected),
                "home did not identify the running firmware");
        machine.clear_breakpoint();
    }
    machine.run(25'000'000);
    require(machine.cpu.illegal == 0 && (syms.arm == 0 || machine.peek(syms.arm, 4) == 0),
            "native Add-in launch or token initialization failed");
}

csw::RuntimePlan plan_for(const Bytes& image, const Resources& r) {
    std::array<std::uint8_t, csw::page_size> workspace{};
    csw::RuntimePlan plan;
    require(csw::prepare_runtime(view(image), view(image), view(r.language), view(r.menu),
                                 view(r.patch), view(r.packed), workspace, plan) == csw::Error::ok,
            "host mapped plan rejected");
    require(csw::revalidate_runtime(view(image), view(image), plan) == csw::Error::ok,
            "host mapped plan revalidation failed");
    auto wrong = plan;
    ++wrong.sectors.front().pages.front();
    require(csw::revalidate_runtime(view(image), view(image), wrong) == csw::Error::source,
            "changed page map accepted");
    auto damaged = image;
    damaged[plan.base + csw::page_size + 123] ^= 1;
    require(csw::revalidate_runtime(view(damaged), view(damaged), plan) == csw::Error::source,
            "changed archive accepted after handoff");
    damaged = image;
    damaged[csw::profile::install_order.front()] ^= 1;
    require(csw::revalidate_runtime(view(damaged), view(damaged), plan) == csw::Error::firmware,
            "changed firmware accepted after handoff");
    return plan;
}

void execute_bridge(emu98::Machine& machine, const Symbols& syms, const csw::SectorSource& sector,
                    bool writing, Address page = csw::ram::whole_sector) {
    require(machine.at_breakpoint() && machine.cpu.pc == syms.bridge, "SDK bridge not reached");
    const auto before = machine.cpu;
    const auto body = writing ? syms.body : syms.probe;
    const auto return_pc = before.pr;
    require((before.sr & emu98::IMASK) == emu98::IMASK && before.r[6] == body &&
                before.r[5] > xyram_base && before.r[5] <= xyram_base + 16384 &&
                before.r[4] >= xyram_base && before.r[4] < xyram_base + 16384,
            "SDK bridge arguments or interrupt mask invalid");
    require(machine.peek(before.r[4], 4) == sector.offset, "guest sector offset mismatch");
    const Address page_offset = writing ? 12 : 4;
    for (Address i = 0; i < sector.pages.size(); ++i) {
        require(machine.peek(before.r[4] + page_offset + i * 4, 4) == sector.pages[i],
                "guest mapped page differs from verified host plan");
    }
    if (writing) {
        require(machine.peek(before.r[4] + 4, 4) == static_cast<Address>(sector.erase) &&
                    machine.peek(before.r[4] + 8, 4) == 1,
                "guest erase or source selection mismatch");
        require(machine.peek(before.r[4] + offsetof(csw::ram::Job, next_page), 4) == page,
                "guest page cursor mismatch");
    }
    const auto limit = before.cycles + 50'000'000;
    machine.clear_breakpoint();
    bool entered = false;
    while (machine.cpu.pc != return_pc) {
        const auto pc = machine.cpu.pc;
        require(pc >= ilram_base && pc < ilram_base + 4096 && machine.cpu.cycles < limit,
                "SDK RAM bridge escaped or exceeded budget");
        if (pc == body || machine.nor_status()->busy) {
            entered = true;
            require((machine.cpu.sr & (emu98::BL | emu98::IMASK)) == (emu98::BL | emu98::IMASK) &&
                        machine.cpu.r[15] >= xyram_base && machine.cpu.r[15] < xyram_base + 16384,
                    "guest execution context is not isolated RAM");
        }
        machine.step();
        require(machine.cpu.illegal == before.illegal &&
                    machine.cpu.exceptions == before.exceptions &&
                    machine.cpu.interrupts == before.interrupts,
                "interrupt or exception during RAM bridge");
    }
    const auto nor = machine.nor_status();
    constexpr auto control = emu98::BL | emu98::IMASK | emu98::MD | emu98::RB;
    require(entered && machine.cpu.r[0] == 0 && machine.cpu.r[15] == before.r[15] &&
                machine.cpu.pr == before.pr && machine.cpu.vbr == before.vbr &&
                (machine.cpu.sr & control) == (before.sr & control) &&
                std::equal(machine.cpu.r.begin() + 8, machine.cpu.r.begin() + 15,
                           before.r.begin() + 8) &&
                nor && !nor->busy && nor->mode == "array" && nor->rejected == 0,
            "RAM bridge failed to restore caller context or NOR state");
    if (writing && page != csw::ram::whole_sector) {
        require(machine.peek(before.r[4] + offsetof(csw::ram::Job, next_page), 4) == page + 1,
                "guest did not advance verified page cursor");
    }
    if (!writing) {
        require(machine.peek(before.r[4] + 68, 4) == sector.changed &&
                    machine.peek(before.r[4] + 72, 4) == static_cast<Address>(sector.erase),
                "RAM probe observations differ from host plan");
    }
}

// Product UI drives the identical verified worker with ordinary user keys. The
// emulator harness never arms the opt-in hardware candidate: its CFI model
// explicitly supplies the previously supported bottom-boot Macronix geometry.
emu98::NorProfile candidate_profile() {
    emu98::NorProfile profile;
    emu98::NorIdentification id;
    id.source = "Synthetic model of the supported legacy installer CFI/JEDEC policy";
    id.cfi.resize(0x25, 0);
    const auto set = [&](unsigned word, std::uint8_t value) { id.cfi[word - 0x10] = value; };
    set(0x10, 'Q');
    set(0x11, 'R');
    set(0x12, 'Y');
    set(0x13, 2);
    set(0x27, 22);
    set(0x28, 2);
    set(0x2c, 2);
    set(0x2d, 7);
    set(0x2f, 32);
    set(0x31, 62);
    set(0x34, 1);
    id.autoselect = {{0, 0xc2}, {1, 0x22a8}};
    for (const auto offset : csw::profile::install_order) {
        id.autoselect[offset / 2 + 2] = 0;
    }
    profile.identification = std::move(id);
    return profile;
}

void verify_product_check(const Bytes& staged, const Symbols& syms,
                          const emu98::NorProfile& profile) {
    require(syms.checked != 0 && syms.home != 0, "Missing product UI symbols");
    emu98::Machine machine(staged, false, profile);
    launch(machine, syms, csw::Mode::stock);
    const auto initial = *machine.nor_status();
    // HOME F2/F6 are non-writing settings/help pages. MENU and EXE must
    // not dispatch the OS or enter preflight. A fresh F1 is required.
    const auto home_lcd = machine.lcd;
    for (auto key : {"EXE", "MENU"}) {
        machine.key(key);
        machine.run(25'000'000);
        require(machine.lcd == home_lcd && equal(machine.flash_image(), staged),
                "Unexpected HOME action");
    }
    for (auto key : {"F2", "F6"}) {
        machine.key(key);
        machine.run(25'000'000);
        require(machine.lcd != home_lcd && equal(machine.flash_image(), staged),
                "Missing read-only HOME submenu");
        machine.key("F6");
        machine.run(25'000'000);
        require(machine.lcd == home_lcd && equal(machine.flash_image(), staged),
                "Submenu did not return to HOME");
    }
    if (syms.arm != 0) {
        machine.write(syms.arm, 4, token);
    }
    machine.key("F1");
    machine.set_breakpoint(syms.checked);
    machine.run(preparation_budget);
    require(machine.at_breakpoint() && machine.cpu.r[4] == static_cast<unsigned>(csw::Mode::stock),
            "F1 preflight did not report the checked stock firmware");
    machine.clear_breakpoint();
    machine.run(25'000'000);
    const auto confirm_lcd = machine.lcd;
    machine.key("MENU");
    machine.run(25'000'000);
    require(machine.lcd == confirm_lcd, "MENU switched away from confirmation");
    const auto after = *machine.nor_status();
    require(equal(machine.flash_image(), staged) && after.programs == initial.programs &&
                after.erases == initial.erases && !after.busy && after.mode == "array" &&
                after.rejected == 0,
            "Preflight modified Flash");
    machine.key("F6");
    machine.set_breakpoint(syms.home);
    machine.run(preparation_budget);
    require(machine.at_breakpoint(), "F6 did not return to HOME");
    machine.clear_breakpoint();
    machine.run(25'000'000);
    machine.key("EXIT");
    machine.run(25'000'000);
    require(equal(machine.flash_image(), staged) && machine.cpu.illegal == 0 &&
                machine.cpu.pc == 0x80010c3cu,
            "HOME EXIT did not return to the original OS menu");
    std::cout << "PASS: F1 preflight, MENU blocked, cancel and EXIT leave Flash unchanged\n"
              << std::flush;

    // Help has stable topic tabs and line-based scrolling, not page arrows.
    emu98::Machine help_machine(staged, false, profile);
    launch(help_machine, syms, csw::Mode::stock);
    help_machine.key("F6");
    help_machine.run(25'000'000);
    const auto first = help_machine.lcd;
    help_machine.key("DOWN");
    help_machine.run(25'000'000);
    require(help_machine.lcd != first, "Help did not scroll");
    help_machine.key("UP");
    help_machine.run(25'000'000);
    require(help_machine.lcd == first, "Help did not scroll back");
    help_machine.key("F2");
    help_machine.run(25'000'000);
    require(help_machine.lcd != first && equal(help_machine.flash_image(), staged),
            "Help topic switch failed or wrote Flash");
}

// RAM selection indices are observed only by the emulator harness. The
// production application uses the original OS getters/setters instead.
void verify_native_settings(const Bytes& image, const Symbols& syms,
                            const emu98::NorProfile& profile, csw::Mode mode) {
    emu98::Machine machine(image, false, profile);
    launch(machine, syms, mode);
    const auto home = machine.lcd;
    const auto press = [&](const char* key) {
        machine.key(key);
        machine.run(preparation_budget);
        require(machine.cpu.illegal == 0 && equal(machine.flash_image(), image),
                "Native language setting changed Flash or faulted");
    };
    press("F2");
    require(machine.lcd != home, "Native settings did not open");
    constexpr Address message_index = 0x88006bfcu;
    constexpr Address menu_index = 0x88006c10u;
    press("F1");
    require(machine.peek(message_index, 4) == (mode == csw::Mode::localized ? 5u : 0u),
            "Incorrect message language selection");
    press("DOWN");
    press("F1");
    require(machine.peek(menu_index, 4) == (mode == csw::Mode::localized ? 1u : 0u),
            "Incorrect menu language selection");
    press("F2");
    press("UP");
    press("F2");
    require(machine.peek(message_index, 4) == 0 && machine.peek(menu_index, 4) == 0,
            "Native language settings did not restore English");
    press("F6");
    require(machine.lcd == home, "Settings did not return to HOME");
    std::cout << "PASS: independent native message/menu selection and English restore\n"
              << std::flush;
}

void product_transition(emu98::Machine& machine, const Symbols& syms, const Bytes& before,
                        const Bytes& desired, const Resources& r, bool cancel_test,
                        Capture* capture = nullptr) {
    require(syms.confirmation != 0, "Missing confirmation symbol");
    const auto plan = plan_for(before, r);
    std::array<std::uint8_t, csw::page_size> workspace{};
    csw::RuntimePlan compact_plan;
    require(csw::prepare_compact_runtime(view(before), view(before), view(r.language), view(r.menu),
                                         view(r.packed), workspace, compact_plan) == csw::Error::ok,
            "compact-only product plan rejected");
    require(compact_plan.source == plan.source && compact_plan.base == plan.base &&
                compact_plan.packed_digest == plan.packed_digest,
            "product plan differs from historical patch plan");
    for (std::size_t i = 0; i < plan.sectors.size(); ++i) {
        require(compact_plan.sectors[i].offset == plan.sectors[i].offset &&
                    compact_plan.sectors[i].pages == plan.sectors[i].pages &&
                    compact_plan.sectors[i].changed == plan.sectors[i].changed &&
                    compact_plan.sectors[i].erase == plan.sectors[i].erase,
                "compact-only plan differs from audited patch");
    }
    launch(machine, syms, plan.source, capture);
    const auto initial = *machine.nor_status();
    auto no_write = [&] {
        const auto status = *machine.nor_status();
        require(equal(machine.flash_image(), before) && status.erases == initial.erases &&
                    status.programs == initial.programs && !status.busy && status.rejected == 0,
                "product wrote before explicit confirmation");
    };
    auto confirmation = [&] {
        if (syms.arm != 0) {
            machine.write(syms.arm, 4, token);
        }
        machine.key("F1");
        machine.set_breakpoint(syms.confirmation);
        if (capture) {
            machine.run(25'000'000);
            capture->save(machine, "preflight");
        }
        machine.run(preparation_budget);
        require(machine.at_breakpoint() && machine.cpu.pc == syms.confirmation &&
                    machine.cpu.illegal == 0,
                "product confirmation not reached");
        no_write();
        machine.clear_breakpoint();
        machine.run(25'000'000);
    };
    if (cancel_test) {
        if (syms.arm != 0) {
            machine.key("F1");
            machine.run(25'000'000);
            no_write();
            // A failure screen has no action even if a virtual token arrives.
            machine.write(syms.arm, 4, token);
            for (auto key : {"EXE", "F1", "F2", "MENU"}) {
                machine.key(key);
                machine.run(25'000'000);
                no_write();
            }
            machine.key("F6");
            machine.set_breakpoint(syms.home);
            machine.run(preparation_budget);
            require(machine.at_breakpoint(), "Failure did not return to HOME");
            machine.clear_breakpoint();
            machine.run(25'000'000);
        }
        confirmation();
        machine.key("F6");
        machine.set_breakpoint(syms.home);
        machine.run(preparation_budget);
        require(machine.at_breakpoint(), "Cancel did not return to HOME");
        machine.clear_breakpoint();
        machine.run(25'000'000);
        no_write();
        std::cout << "PASS: F1 preflight and cancel leave Flash unchanged\n" << std::flush;
    }
    confirmation();
    if (capture)
        capture->save(machine, "confirm");
    // The OS-world switch may replace the SDK XYRAM contents. Re-arm only
    // this virtual instance after the read-only preparation has completed.
    if (syms.arm != 0) {
        machine.write(syms.arm, 4, token);
    }
    std::cout << "PASS: Chinese product confirmation LCD " << emu98::sha256(machine.lcd) << "\n"
              << std::flush;
    machine.key("F1");
    // There are repeated read-only handoffs after confirmation, and one
    // hardware query in the candidate. Only the writer changes array bytes.
    machine.set_breakpoint(syms.bridge);
    Bytes projected = before;
    unsigned index = 0;
    Address page = 0;
    unsigned read_only = 0;
    auto last_lcd = machine.lcd;
    while (index < plan.sectors.size()) {
        machine.run(preparation_budget);
        require(machine.at_breakpoint() && machine.cpu.pc == syms.bridge,
                "product RAM bridge not reached");
        if (machine.cpu.r[6] == syms.body) {
            const auto& sector = plan.sectors[index];
            require(machine.lcd != last_lcd, "product LCD did not refresh between page handoffs");
            last_lcd = machine.lcd;
            if (capture)
                capture->save(machine, "write");
            execute_bridge(machine, syms, sector, true, page);
            if (page == 0 && sector.erase) {
                std::fill_n(projected.begin() + sector.offset, csw::profile::sector_size, 0xff);
            }
            const auto offset = sector.offset + page * csw::ram::page_size;
            std::copy_n(desired.begin() + offset, csw::ram::page_size, projected.begin() + offset);
            require(equal(machine.flash_image(), projected), "product page mismatch");
            if (++page == csw::ram::page_count) {
                page = 0;
                ++index;
                std::cout << "PASS: product sector " << index << "/5 (16 page readbacks)\n"
                          << std::flush;
            }
        } else if (machine.cpu.r[6] == syms.probe) {
            require(read_only < 10, "unexpected extra RAM probes");
            execute_bridge(machine, syms, plan.sectors[read_only++ % 5], false);
            no_write();
        } else {
            require(syms.guard != 0 && machine.cpu.r[6] == syms.guard,
                    "unexpected product bridge body");
            const auto return_pc = machine.cpu.pr;
            machine.clear_breakpoint();
            machine.set_breakpoint(return_pc);
            machine.run(100'000'000);
            require(machine.at_breakpoint() && machine.cpu.r[0] == 0 &&
                        machine.nor_status()->mode == "array",
                    "candidate hardware policy rejected");
            no_write();
        }
        machine.set_breakpoint(syms.bridge);
    }
    machine.clear_breakpoint();
    require(syms.verifying != 0 && syms.finished != 0, "Missing final verification UI symbols");
    constexpr Address interval = 32u * 1024u;
    // The actual guest SHA reader, not a timer, drives the black overlay.
    for (Address bytes = 0; bytes <= csw::profile::os_size; bytes += interval) {
        machine.set_breakpoint(syms.verifying);
        if (capture)
            capture->save(machine, "verify");
        machine.run(preparation_budget);
        require(machine.at_breakpoint() && machine.cpu.r[4] == static_cast<Address>(plan.source) &&
                    machine.cpu.r[5] == bytes,
                "Unexpected firmware verification progress");
        require(equal(machine.flash_image(), desired) && !machine.nor_status()->busy,
                "Verification must not mutate Flash");
        machine.clear_breakpoint();
        machine.step();
    }
    machine.set_breakpoint(syms.finished);
    machine.run(preparation_budget);
    require(machine.at_breakpoint() && machine.cpu.r[5] == 1, "Final digest did not succeed");
    machine.clear_breakpoint();
    machine.run(25'000'000);
    require(equal(machine.flash_image(), desired) && machine.cpu.illegal == 0 &&
                !machine.nor_status()->busy && machine.nor_status()->rejected == 0,
            "product full image mismatch");
    if (capture)
        capture->save(machine, "finish");
    std::cout << "PASS: product transaction, completion LCD " << emu98::sha256(machine.lcd) << "\n"
              << std::flush;
}

void transition(emu98::Machine& machine, const Symbols& syms, const Bytes& before,
                const Bytes& desired, const Resources& r, bool test_unarmed) {
    const auto plan = plan_for(before, r);
    launch(machine, syms);
    const auto initial_nor = *machine.nor_status();
    if (test_unarmed) {
        machine.key("F6");
        machine.run(25'000'000);
        require(equal(machine.flash_image(), before) &&
                    machine.nor_status()->erases == initial_nor.erases &&
                    machine.nor_status()->programs == initial_nor.programs,
                "unarmed virtual Add-in changed flash");
        std::cout << "PASS: unarmed native Add-in writes nothing\n" << std::flush;
    }
    // Arm only this in-process virtual instance, never a physical calculator.
    machine.write(syms.arm, 4, token);
    machine.key("F6");
    machine.set_breakpoint(syms.bridge);
    for (const auto& sector : plan.sectors) {
        machine.run(preparation_budget);
        execute_bridge(machine, syms, sector, false);
        require(equal(machine.flash_image(), before), "read-only probe changed flash");
        machine.set_breakpoint(syms.bridge);
    }
    std::cout << "PASS: five read-only RAM handoffs, exact plan and restored context\n"
              << std::flush;
    machine.set_breakpoint(syms.bridge);
    Bytes projected = before;
    for (const auto& sector : plan.sectors) {
        machine.run(preparation_budget);
        execute_bridge(machine, syms, sector, true);
        std::copy_n(desired.begin() + sector.offset, csw::profile::sector_size,
                    projected.begin() + sector.offset);
        require(equal(machine.flash_image(), projected), "native SDK worker touched wrong bytes");
        machine.set_breakpoint(syms.bridge);
        std::cout << "PASS: SDK sector " << sector.offset << "/" << sector.changed << "\n"
                  << std::flush;
    }
    machine.clear_breakpoint();
    // Final full firmware hash in the Add-in, then halt for cold reset.
    machine.run(1'000'000'000);
    require(equal(machine.flash_image(), desired) && machine.cpu.illegal == 0 &&
                !machine.nor_status()->busy && machine.nor_status()->rejected == 0,
            "complete native SDK transition failed");
    const auto final_nor = *machine.nor_status();
    std::cout << (plan.source == csw::Mode::stock ? "install" : "uninstall") << ": "
              << final_nor.erases - initial_nor.erases << " native erases, "
              << final_nor.programs - initial_nor.programs << " native programs; LCD "
              << emu98::sha256(machine.lcd) << "\n"
              << std::flush;
}
// Opt-in full Add-in qualification on a disposable native USB-staged ROM.
// Unlike emu98-portable-tests, every write is executed by the actual SDK
// application and isolated SH worker. The input has exactly one Add-in
// (ZHPORT, first user application); this never contacts a physical device.
void reach(emu98::Machine& machine, Address address, const char* label,
           bool retain_breakpoint = false) {
    machine.set_breakpoint(address);
    const auto end = machine.cpu.cycles + preparation_budget;
    unsigned idle = 0;
    while (machine.cpu.cycles < end && !machine.at_breakpoint() && machine.cpu.illegal == 0) {
        const auto pc = machine.cpu.pc;
        const auto lcd = machine.lcd;
        machine.run(std::min<Cycle>(100'000'000, end - machine.cpu.cycles));
        // A rejected preflight or a crash can remain indefinitely in getkey.
        // Fail instead of burning the remainder of a multi-billion-cycle budget.
        if (!machine.at_breakpoint() && machine.cpu.sleeping && machine.cpu.pc == pc &&
            machine.lcd == lcd) {
            if (++idle == 3) {
                break;
            }
        } else {
            idle = 0;
        }
    }
    if (!machine.at_breakpoint()) {
        std::cerr << label << ": " << machine.status_json() << '\n';
        throw std::runtime_error(label);
    }
    if (!retain_breakpoint) {
        machine.clear_breakpoint();
    }
}

void portable_product_transition(emu98::Machine& machine, const Symbols& syms,
                                 csw::portable::Transaction& tx, const Bytes& before,
                                 const Bytes& language, const Bytes& menu, csw::Mode source) {
    csw::portable::MappedPlan plan;
    std::array<std::uint8_t, csw::page_size> workspace{};
    require(tx.prepare_normal(view(before), view(language), view(menu), workspace, plan) ==
                    csw::Error::ok &&
                plan.source == source,
            "host portable plan rejected");
    Bytes desired(before.size());
    require(tx.restore(view(before), plan.target, desired) == csw::Error::ok,
            "host portable endpoint rejected");
    machine.enable_usb();
    machine.run(25'000'000);
    machine.key("EXIT"); // leave native factory self-test, if present
    machine.run(25'000'000);
    require(equal(machine.flash_image(), before), "cold boot changed staged fixture");
    machine.key("H");
    reach(machine, syms.home, "portable HOME not reached");
    require(machine.cpu.r[5] == static_cast<unsigned>(source), "portable HOME mode differs");
    const auto home_cycles = machine.cpu.cycles;
    std::cout << "PASS: portable " << (source == csw::Mode::stock ? "stock" : "localized")
              << " HOME, cycles " << home_cycles << '\n'
              << std::flush;
    machine.run(12'000'000);
    const auto initial_nor = *machine.nor_status();
    const auto no_write = [&] {
        const auto status = *machine.nor_status();
        require(equal(machine.flash_image(), before) && status.erases == initial_nor.erases &&
                    status.programs == initial_nor.programs && status.rejected == 0 &&
                    !status.busy && status.mode == "array",
                "portable preflight modified Flash");
    };
    // Unarmed F1 must refuse any operation. Only this virtual harness can set
    // the volatile token; it is never read from an on-device package.
    require(machine.peek(syms.arm, 4) == 0, "portable HOME unexpectedly armed");
    machine.key("F1");
    machine.run(25'000'000);
    no_write();
    machine.key("F6");
    reach(machine, syms.home, "unarmed action did not return to HOME");
    std::cout << "PASS: unarmed portable action, zero NOR writes\n" << std::flush;
    machine.run(12'000'000);
    const auto preflight = [&] {
        machine.write(syms.arm, 4, token);
        machine.key("F1");
        for (const auto& sector : std::span(plan.sectors).first(plan.count)) {
            reach(machine, syms.bridge, "portable preflight RAM probe not reached", true);
            execute_bridge(machine, syms, sector, false);
            no_write();
        }
        reach(machine, syms.confirmation, "portable confirmation not reached");
        no_write();
        std::cout << "PASS: portable confirmation, " << plan.count << " read-only probes, cycles "
                  << machine.cpu.cycles << '\n'
                  << std::flush;
    };
    preflight();
    const auto confirm_cycles = machine.cpu.cycles;
    if (source == csw::Mode::stock) {
        // Cancelling must discard the plan and token before a fresh F1
        // preflight can begin. Never simulate a write to validate cancel.
        machine.key("F6");
        reach(machine, syms.home, "cancel did not return to HOME");
        require(machine.peek(syms.arm, 4) == 0 && machine.cpu.r[5] == static_cast<unsigned>(source),
                "cancel retained arm token or changed source mode");
        no_write();
        machine.run(12'000'000);
        preflight();
        std::cout << "PASS: portable cancel and fresh preflight, no NOR writes\n" << std::flush;
    }
    no_write();
    std::cout << "PASS: portable HOME and preflight, " << plan.count
              << " read-only RAM probes, cycles " << home_cycles << '/' << confirm_cycles
              << ", LCD " << emu98::sha256(machine.lcd) << '\n'
              << std::flush;
    // OS-world preparation can replace XYRAM. Re-arm only after the actual
    // confirmation screen has been reached, and use an ordinary F1 key.
    machine.write(syms.arm, 4, token);
    machine.key("F1");
    Bytes projected = before;
    auto last_lcd = machine.lcd;
    for (std::uint32_t i = 0; i < plan.count; ++i) {
        const auto& sector = plan.sectors[i];
        for (std::uint32_t page = 0; page < csw::ram::page_count; ++page) {
            reach(machine, syms.bridge, "portable SDK page bridge not reached", true);
            require(machine.cpu.r[6] == syms.body, "unexpected portable SDK bridge body");
            require(machine.lcd != last_lcd, "portable progress LCD did not advance");
            last_lcd = machine.lcd;
            execute_bridge(machine, syms, sector, true, page);
            if (page == 0 && sector.erase) {
                std::fill_n(projected.begin() + sector.offset, csw::profile::sector_size, 0xff);
            }
            const auto offset = sector.offset + page * csw::ram::page_size;
            std::copy_n(desired.begin() + offset, csw::ram::page_size, projected.begin() + offset);
            require(equal(machine.flash_image(), projected), "portable guest page differs");
        }
        std::cout << "PASS: portable sector " << i + 1 << '/' << plan.count << " (16 readbacks)\n"
                  << std::flush;
    }
    reach(machine, syms.finished, "portable final verification not reached");
    require(machine.cpu.r[5] == 1, "portable final digest rejected");
    machine.run(12'000'000);
    const auto status = *machine.nor_status();
    require(equal(machine.flash_image(), desired) && machine.cpu.illegal == 0 && !status.busy &&
                status.mode == "array" && status.rejected == 0,
            "portable guest endpoint differs");
    std::cout << "PASS: portable " << (source == csw::Mode::stock ? "install" : "uninstall") << ", "
              << status.erases - initial_nor.erases << " erases, "
              << status.programs - initial_nor.programs << " programs, final LCD "
              << emu98::sha256(machine.lcd) << '\n'
              << std::flush;
}

int portable_sdk(const char* rom, const char* resources, const char* addin, const char* sym,
                 bool uninstall_only = false) {
    const auto stock = load(rom, csw::profile::rom_size);
    const std::filesystem::path dir(resources);
    const auto descriptor = load(dir / "ZH_PLAN.BIN", csw::portable::max_plan_size);
    const auto archive = load(dir / "ZH_PAGE.BIN", csw::portable::max_archive_size);
    const auto language = load(dir / "ZH_CN.G1L", 65535);
    const auto menu = load(dir / "ZH_MENU.G1N", 65535);
    const auto binary = load(addin, 128 * 1024);
    const auto syms = symbols(sym);
    require(syms.portable && syms.arm != 0 && syms.home != 0 && syms.confirmation != 0 &&
                syms.finished != 0 && syms.guard == 0,
            "expected the virtual ZHPORT application and symbol list");
    require(stock.size() == csw::profile::rom_size, "invalid staged ROM size");
    const auto storage = std::span(stock).subspan(csw::profile::firmware_size);
    for (const auto* file : {&descriptor, &archive, &language, &menu, &binary}) {
        const auto it = std::search(storage.begin(), storage.end(), file->begin(), file->end());
        require(it != storage.end(), "native staged resource absent or different");
    }
    csw::portable::Transaction tx;
    require(tx.open(view(descriptor), view(archive)) == csw::Error::ok,
            "portable descriptor rejected");
    if (uninstall_only) {
        // A separately USB-staged localized image may contain user data
        // created after installation. Do not compare it to old stock storage.
        Bytes expected(stock.size());
        require(tx.restore(view(stock), csw::Mode::stock, expected) == csw::Error::ok,
                "expected stock image rejected");
        emu98::Machine machine(stock, false, emu98::NorProfile{});
        portable_product_transition(machine, syms, tx, stock, language, menu, csw::Mode::localized);
        require(equal(machine.flash_image(), expected) &&
                    load(rom, csw::profile::rom_size) == stock,
                "native uninstall or input differs");
        std::cout << "PASS: native ZHPORT uninstall with exact current storage\n";
        return 0;
    }
    Bytes localized(stock.size());
    require(tx.restore(view(stock), csw::Mode::localized, localized) == csw::Error::ok,
            "expected localized image rejected");
    emu98::Machine machine(stock, false, emu98::NorProfile{});
    portable_product_transition(machine, syms, tx, stock, language, menu, csw::Mode::stock);
    auto reboot = machine.cold_restart();
    portable_product_transition(*reboot, syms, tx, localized, language, menu, csw::Mode::localized);
    require(equal(reboot->flash_image(), stock) && load(rom, csw::profile::rom_size) == stock,
            "portable roundtrip or original ROM differs");
    std::cout << "PASS: native ZHPORT complete install / cold restart / uninstall\n";
    return 0;
}
} // namespace

int main(int argc, char** argv) {
    try {
        if (argc == 6 && (std::string_view(argv[5]) == "--portable-staged" ||
                          std::string_view(argv[5]) == "--portable-uninstall-staged")) {
            return portable_sdk(argv[1], argv[2], argv[3], argv[4],
                                std::string_view(argv[5]) == "--portable-uninstall-staged");
        }
        const bool record = argc == 7 && std::string_view(argv[5]) == "--record-staged";
        require(record || argc == 5 || (argc == 4 && std::string_view(argv[3]) == "--plan-only"),
                "Usage: emu98-sdk-tests ROM RESOURCES ZHVM.G1A SYMBOLS (or --plan-only); ROM "
                "RESOURCES G1A SYMBOLS --record-staged NEW_DIR; "
                "STAGED_ROM RESOURCES ZHPORT.G1A SYMBOLS --portable-staged or "
                "--portable-uninstall-staged");
        const auto original = load(argv[1], csw::profile::rom_size);
        const std::filesystem::path dir = argv[2];
        const Resources r{load(dir / "ZH_CN.G1L", csw::profile::language_size),
                          load(dir / "ZH_MENU.G1N", csw::profile::menu_size),
                          load(dir / "ZH_PATCH.BIN", csw::profile::patch_size),
                          load(dir / "ZH_PAGE.BIN", csw::compact_max_size)};
        if (argc == 4) {
            const auto plan = plan_for(original, r);
            std::uint32_t changed{}, erased{};
            for (const auto& sector : plan.sectors) {
                changed += sector.changed;
                erased += static_cast<std::uint32_t>(sector.erase);
            }
            std::cout << "PASS: mapped plan, stale mapping and firmware rejected: " << changed
                      << " changed bytes, " << erased << " erases\n";
            return 0;
        }
        const auto syms = symbols(argv[4]);
        const bool product = syms.confirmation != 0;
        const auto profile = syms.guard ? candidate_profile() : emu98::NorProfile{};
        const auto name = syms.guard ? "ZHINST.G1A" : product ? "ZHUI.G1A" : "ZHVM.G1A";
        const auto addin = load(argv[3], 128 * 1024);
        const auto staged = record ? original : stage(original, r, addin, name, product, profile);
        Bytes localized(staged.size());
        require(csw::rehearse_image(view(staged), view(r.language), view(r.menu), view(r.patch),
                                    csw::Mode::stock, localized)
                        .error == csw::Error::ok,
                "host expected image failed");
        if (record) {
            require(syms.guard && !syms.arm && product && syms.home && syms.finished,
                    "Use guarded ZHINST");
            require(std::filesystem::create_directory(argv[6]), "Expected new recording directory");
            Capture capture{argv[6], "install"};
            emu98::Machine manager(staged, false, profile);
            product_transition(manager, syms, staged, localized, r, false, &capture);
            {
                auto display = manager.cold_restart();
                capture = {argv[6], "native"};
                display->enable_usb();
                display->run(25'000'000);
                for (auto key :
                     {"EXIT", "MENU", "G",    "MENU", "G",    "F3", "DOWN", "DOWN", "DOWN", "DOWN",
                      "DOWN", "F1",   "EXIT", "F6",   "DOWN", "F1", "EXIT", "EXIT", "MENU", "A",
                      "F3",   "XTT",  "-",    "2",    "EXE",  "F6", "MENU", "1",    "1",    "/",
                      "0",    "EXE",  "EXIT", "MENU", "D",    "F6", "DOWN", "EXIT", "MENU"}) {
                    capture.press(*display, key);
                }
                require(display->peek(0x88006bfcu, 4) == 5 && display->peek(0x88006c10u, 4) == 1,
                        "Both native languages should be Chinese");
                require(display->cpu.illegal == 0, "Manager display fault");
            }
            auto revert = manager.cold_restart();
            capture = {argv[6], "remove"};
            product_transition(*revert, syms, localized, staged, r, false, &capture);
            require(equal(revert->flash_image(), original), "Stock or storage changed");
            return 0;
        }
        if (product) {
            verify_product_check(staged, syms, profile);
            verify_native_settings(staged, syms, profile, csw::Mode::stock);
            verify_native_settings(localized, syms, profile, csw::Mode::localized);
        }
        emu98::Machine machine(staged, false, profile);
        if (product) {
            product_transition(machine, syms, staged, localized, r, true);
        } else {
            transition(machine, syms, staged, localized, r, true);
        }
        auto reboot = machine.cold_restart();
        if (product) {
            product_transition(*reboot, syms, localized, staged, r, false);
        } else {
            transition(*reboot, syms, localized, staged, r, false);
        }
        require(load(argv[1], csw::profile::rom_size) == original, "input ROM changed");
        std::cout << "PASS: native SDK install/uninstall, exact full image and original ROM\n";
        return 0;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
