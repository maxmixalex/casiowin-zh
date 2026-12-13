// SPDX-License-Identifier: GPL-3.0-only
// Whole-application backup test on private disposable virtual ROMs. Native
// BFile creates the backup; the harness never enables OS firmware writes.
#include "csw/split_plan.hpp"
#include "emu98/machine.hpp"
#include <algorithm>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <vector>

namespace {
using Bytes = std::vector<std::uint8_t>;
using Address = std::uint32_t;
void require(bool ok, const char* error) {
    if (!ok)
        throw std::runtime_error(error);
}
Bytes load(const std::filesystem::path& path) {
    std::ifstream f(path, std::ios::binary | std::ios::ate);
    require(f && f.tellg() > 0 && f.tellg() <= 4 * 1024 * 1024, "invalid input");
    Bytes data(static_cast<std::size_t>(f.tellg()));
    f.seekg(0);
    require(static_cast<bool>(f.read(reinterpret_cast<char*>(data.data()),
                                     static_cast<std::streamsize>(data.size()))),
            "read failed");
    return data;
}
struct Symbols {
    Address arm{}, ready{}, result{}, checkpoint{};
};
Symbols symbols(const std::filesystem::path& file) {
    std::ifstream f(file);
    require(static_cast<bool>(f), "missing symbols");
    Symbols s;
    std::string line;
    while (std::getline(f, line)) {
        std::istringstream fields(line);
        std::string value, type, name;
        if (!(fields >> value >> type >> name))
            continue;
        Address* ptr = nullptr;
        if (name == "_csw_backup_ready" || name == "csw_backup_ready")
            ptr = &s.ready;
        if (name == "_csw_backup_arm" || name == "csw_backup_arm")
            ptr = &s.arm;
        if (name == "_csw_backup_result" || name == "csw_backup_result")
            ptr = &s.result;
        if (name == "_csw_backup_checkpoint" || name == "csw_backup_checkpoint")
            ptr = &s.checkpoint;
        if (ptr)
            *ptr = static_cast<Address>(std::stoul(value, nullptr, 16));
    }
    require(s.arm && s.ready && s.result, "missing backup test symbols");
    return s;
}
void reach(emu98::Machine& m, Address addr, const char* label) {
    m.set_breakpoint(addr);
    const auto end = m.cpu.cycles + 4'000'000'000ULL;
    unsigned idle = 0;
    while (m.cpu.cycles < end && !m.at_breakpoint() && m.cpu.illegal == 0) {
        auto pc = m.cpu.pc;
        auto lcd = m.lcd;
        m.run(std::min<std::uint64_t>(50'000'000, end - m.cpu.cycles));
        if (m.cpu.cycles % 200'000'000 == 0)
            std::cerr << label << " cycles " << m.cpu.cycles << " PC " << std::hex << m.cpu.pc
                      << std::dec << '\n';
        if (!m.at_breakpoint() && m.cpu.sleeping && pc == m.cpu.pc && lcd == m.lcd) {
            if (++idle == 3)
                break;
        } else
            idle = 0;
    }
    if (!m.at_breakpoint()) {
        std::cerr << label << ": " << m.status_json() << '\n';
        throw std::runtime_error(label);
    }
    m.clear_breakpoint();
}
void save(const std::filesystem::path& path, std::span<const std::uint8_t> bytes) {
    require(!std::filesystem::exists(path), "refusing overwrite");
    std::ofstream f(path, std::ios::binary);
    require(static_cast<bool>(f.write(reinterpret_cast<const char*>(bytes.data()),
                                      static_cast<std::streamsize>(bytes.size()))),
            "output failed");
}
} // namespace
int main(int argc, char** argv) {
    try {
        require(argc == 7 || argc == 8, "usage: emu98-backup-tests STAGED_ROM SYMBOLS PROFILE "
                                        "EXPECTED_STATUS OUTPUT_ROM EXPECTED_BACKUP [unarmed|cut]");
        const auto initial = load(argv[1]);
        const auto syms = symbols(argv[2]);
        const auto expected = static_cast<unsigned>(std::stoul(argv[4]));
        const std::string_view flag = argc == 8 ? argv[7] : "";
        emu98::Machine m(initial, false, emu98::NorProfile{}, argv[3]);
        m.enable_usb();
        m.run(25'000'000);
        m.key("EXIT");
        m.run(25'000'000);
        m.key("H");
        reach(m, syms.ready, "backup entry not reached");
        std::cout << "PASS: native backup Add-in entry, cycles " << m.cpu.cycles << '\n'
                  << std::flush;
        require(m.read(syms.arm, 4) == 0, "unexpected arm token");
        if (flag != "unarmed")
            m.write(syms.arm, 4, 0x43535742u);
        m.run(12'000'000);
        m.key("EXE");
        if (flag == "cut") {
            require(syms.checkpoint != 0, "missing checkpoint symbol");
            reach(m, syms.checkpoint, "backup write checkpoint not reached");
            require(m.cpu.r[4] == 1024, "unexpected first-write length");
            auto restarted = m.cold_restart(emu98::CutOutcome::partial);
            require(std::equal(initial.begin(), initial.begin() + csw::profile::firmware_size,
                               restarted->flash_image().begin()),
                    "interrupted backup changed OS/Bootcode");
            save(argv[5], restarted->flash_image());
            std::cout << "PASS: interrupted backup, no OS change\n";
            return 0;
        }
        reach(m, syms.result, "native backup result not reached");
        const auto status = m.cpu.r[4], needed = m.cpu.r[5], written = m.cpu.r[6],
                   reused = m.cpu.r[7];
        std::cout << "{\"status\":" << status << ",\"needed\":" << needed
                  << ",\"written\":" << written << ",\"reused\":" << reused
                  << ",\"cycles\":" << m.cpu.cycles << "}\n"
                  << std::flush;
        require(status == expected, "unexpected native result status");
        const auto live = m.flash_image();
        require(std::equal(initial.begin(), initial.begin() + csw::profile::firmware_size,
                           live.begin()),
                "backup changed protected firmware");
        require(m.cpu.illegal == 0 && m.nor_status() && !m.nor_status()->busy &&
                    m.nor_status()->rejected == 0,
                "guest/NOR fault");
        if (status == 0) {
            auto backup = load(argv[6]);
            if (backup.size() % 2)
                backup.push_back(0xff);
            const auto first = std::search(live.begin() + csw::profile::firmware_size, live.end(),
                                           backup.begin(), backup.end());
            require(first != live.end(), "backup data differs or fragmented");
            const auto second = std::search(first + 1, live.end(), backup.begin(), backup.end());
            require(second == live.end(), "ambiguous backup mapping");
            require((reused && written == 0 && needed == 0) ||
                        (!reused && needed == backup.size() && written == backup.size()),
                    "unexpected output byte count");
        }
        if (flag == "unarmed" || reused)
            require(std::equal(initial.begin(), initial.end(), live.begin()),
                    "readonly path mutated storage");
        save(argv[5], live);
        std::cout << "PASS: native backup status, protected firmware unchanged\n";
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
