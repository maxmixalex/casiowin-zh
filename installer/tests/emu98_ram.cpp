// SPDX-License-Identifier: GPL-3.0-only
// Runs the freestanding SH worker in isolated Emu98 guest RAM only.
#include "csw/image.hpp"
#include "csw/ram_worker.hpp"
#include "csw/recovery.hpp"
#include "emu98/machine.hpp"

#include <algorithm>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <vector>

namespace {
using Bytes = std::vector<std::uint8_t>;
using Offset = std::uint32_t;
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
           std::span<const std::uint8_t> desired) {
    require(desired.size() == sector_size, "incomplete sector staged");
    require(!machine.nor_status()->busy, "NOR already busy");
    stage(machine, csw::ram::entry, worker);
    stage(machine, csw::ram::sector_address, desired);
    machine.write(csw::ram::job_address, 4, offset);
    machine.write(csw::ram::job_address + 4, 4, erase);
    machine.cpu.pc = csw::ram::entry;
    machine.cpu.pr = csw::ram::return_address;
    machine.cpu.r[4] = csw::ram::job_address;
    machine.cpu.r[15] = csw::ram::stack_address;
    machine.set_sr(emu98::MD | emu98::IMASK | emu98::BL);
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
    require(status && !status->busy && status->rejected == 0 && machine.unknown_mmio().empty(),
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
    std::cout
        << "Synthetic RAM execution: program, erase, source and protected-range checks passed\n";
}

bool erase_required(std::span<const std::uint8_t> source, std::span<const std::uint8_t> target) {
    return !std::equal(source.begin(), source.end(), target.begin(),
                       [](auto before, auto after) { return !csw::needs_erase(before, after); });
}

unsigned cuts(const Bytes& worker, Bytes& before, Bytes& target, Bytes& archive, Offset offset,
              bool erase, const Bytes& stock, const Bytes& localized) {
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
            start(machine, worker, offset, static_cast<Offset>(erase), desired);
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
                    csw::Mode mode) {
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
        interrupted += cuts(worker, before, target, archive, offset, erase, stock, localized);
        start(machine, worker, offset, static_cast<Offset>(erase), desired);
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

void owned_rom(const Bytes& worker, const std::filesystem::path& rom,
               const std::filesystem::path& resources) {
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
    const auto forward = transition(worker, stock, localized, archive, csw::Mode::stock);
    const auto reverse = transition(worker, localized, stock, archive, csw::Mode::localized);
    const auto count = forward + reverse;
    require(load(rom, csw::profile::rom_size) == stock, "original ROM changed");
    std::cout << count << " real guest-issued interruption cases, " << 2 * count
              << " exact offline recoveries\n";
}
} // namespace

int main(int argc, char** argv) {
    try {
        require(argc == 2 || argc == 4, "usage: emu98-ram-tests WORKER [OWNED_ROM RESOURCES]");
        const auto worker = load(argv[1], 0x6000);
        require(worker.size() % 2 == 0, "unaligned worker size");
        synthetic(worker);
        if (argc == 4) {
            owned_rom(worker, argv[2], argv[3]);
        }
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
