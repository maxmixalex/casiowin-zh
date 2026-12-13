// SPDX-License-Identifier: GPL-3.0-only
// Opt-in whole-application integration on a disposable USB-staged virtual ROM.
// Only the harness arms the existing virtual token. No physical device access.
#include "csw/split_plan.hpp"
#include "csw/split_sdk.hpp"
#include "csw/ram_worker.hpp"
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
using csw::Mode;
constexpr auto os_end = csw::profile::firmware_size;
constexpr auto os_start = csw::profile::os_start;
constexpr auto rom_size = csw::profile::rom_size;
void require(bool ok, const char* error) {
    if (!ok)
        throw std::runtime_error(error);
}
Bytes load(const std::filesystem::path& path) {
    std::ifstream f(path, std::ios::binary | std::ios::ate);
    require(f && f.tellg() > 0 && f.tellg() <= rom_size, "invalid input");
    Bytes data(static_cast<std::size_t>(f.tellg()));
    f.seekg(0);
    require(static_cast<bool>(f.read(reinterpret_cast<char*>(data.data()),
                                     static_cast<std::streamsize>(data.size()))),
            "read failed");
    return data;
}
csw::Reader view(const Bytes& b) {
    return {const_cast<Bytes*>(&b), static_cast<Address>(b.size()),
            [](void* c, Address p, std::span<std::uint8_t> out) {
                auto& b = *static_cast<const Bytes*>(c);
                std::copy_n(b.begin() + p, out.size(), out.begin());
                return true;
            }};
}
void save(const std::filesystem::path& path, std::span<const std::uint8_t> bytes) {
    require(!std::filesystem::exists(path), "refusing overwrite");
    std::ofstream f(path, std::ios::binary);
    require(static_cast<bool>(f.write(reinterpret_cast<const char*>(bytes.data()),
                                      static_cast<std::streamsize>(bytes.size()))),
            "output failed");
}
struct Symbols {
    Address arm{}, home{}, result{}, confirm{}, bridge{}, body{}, finished{}, rejected{},
        backup_progress{}, unarmed{};
};
Symbols symbols(const std::filesystem::path& path) {
    std::ifstream f(path);
    Symbols s;
    std::string line;
    while (std::getline(f, line)) {
        std::istringstream fields(line);
        std::string value, type, name;
        if (!(fields >> value >> type >> name))
            continue;
        Address* ptr = nullptr;
        if (name == "_csw_virtual_arm")
            ptr = &s.arm;
        else if (name.find("_ZN3csw2ui4homeEbNS_4ModeEbb") != std::string::npos)
            ptr = &s.home;
        else if (name == "_csw_compressed_backup_result")
            ptr = &s.result;
        else if (name.find("_ZN3csw2ui15backup_progress") != std::string::npos)
            ptr = &s.backup_progress;
        else if (name.ends_with("_ZN3csw2ui7unarmedEv"))
            ptr = &s.unarmed;
        else if (name == "_csw_confirm_key")
            ptr = &s.confirm;
        else if (name == "_csw_ram_call")
            ptr = &s.bridge;
        else if (name == "_csw_split_sdk_page")
            ptr = &s.body;
        else if (name.ends_with("_ZN3csw2ui8finishedENS_4ModeEb"))
            ptr = &s.finished;
        else if (name.ends_with("_ZN3csw2ui8rejectedENS_5ErrorEb"))
            ptr = &s.rejected;
        if (ptr)
            *ptr = static_cast<Address>(std::stoul(value, nullptr, 16));
    }
    require(s.arm && s.home && s.result && s.confirm && s.bridge && s.body && s.finished &&
                s.rejected && s.backup_progress && s.unarmed,
            "missing compressed SDK symbols");
    return s;
}
void reach(emu98::Machine& m, Address addr, const char* label) {
    m.set_breakpoint(addr);
    const auto end = m.cpu.cycles + 8'000'000'000ULL;
    unsigned idle = 0;
    while (m.cpu.cycles < end && !m.at_breakpoint() && m.cpu.illegal == 0) {
        auto pc = m.cpu.pc;
        auto lcd = m.lcd;
        m.run(std::min<std::uint64_t>(100'000'000, end - m.cpu.cycles));
        if (!m.at_breakpoint() && m.cpu.sleeping && pc == m.cpu.pc && lcd == m.lcd) {
            if (++idle == 3)
                break;
        } else
            idle = 0;
    }
    if (!m.at_breakpoint()) {
        std::cerr << label << ": " << m.status_json() << '\n';
        save("compressed-failure.raw", m.lcd);
        throw std::runtime_error(label);
    }
    m.clear_breakpoint();
}
// Observe the actual LCD renderer and preparation result, not a host-side
// reconstruction of what should have happened. The virtual writer must not
// be entered until all backup work is complete.
void backup_trace(emu98::Machine& m, const Symbols& syms, Mode source, bool reject) {
    unsigned stage = 0, seen = 0;
    std::uint32_t done = 0, total = 0;
    const auto end = m.cpu.cycles + 8'000'000'000ULL;
    for (;;) {
        m.set_breakpoint(syms.result);
        m.add_breakpoint(syms.rejected);
        m.add_breakpoint(syms.unarmed);
        m.add_breakpoint(syms.bridge);
        m.add_breakpoint(syms.backup_progress);
        unsigned idle = 0;
        while (!m.at_breakpoint() && m.cpu.cycles < end && !m.cpu.illegal) {
            const auto pc = m.cpu.pc;
            m.run(std::min<std::uint64_t>(100'000'000, end - m.cpu.cycles));
            if (!m.at_breakpoint() && m.cpu.sleeping && pc == m.cpu.pc) {
                if (++idle == 3)
                    break;
            } else
                idle = 0;
        }
        require(m.at_breakpoint(), "backup stage stopped without checkpoint");
        m.clear_breakpoint();
        if (m.cpu.pc == syms.rejected) {
            std::cerr << "Preparation rejected, error " << m.cpu.r[4] << ", exceptions "
                      << m.cpu.exceptions << '\n';
            require(reject, "unexpected preparation rejection");
            return;
        }
        require(m.cpu.pc != syms.unarmed, "confirmation lost authorization");
        require(m.cpu.pc != syms.bridge, "worker reached before authenticated backup");
        if (m.cpu.pc == syms.result) {
            require(!reject && stage == 3 && done == total && (seen & 8u) != 0,
                    "preparation succeeded without complete verification progress");
            require(m.cpu.r[6] ? seen == 8u : seen == 15u,
                    "incorrect backup generation progress on reuse/new backup");
            return;
        }
        require(m.cpu.pc == syms.backup_progress && m.cpu.r[4] == static_cast<unsigned>(source),
                "unexpected progress call");
        const auto next = m.cpu.r[5], value = m.cpu.r[6], limit = m.cpu.r[7];
        require(next < 4 && limit != 0 && value <= limit, "invalid progress arguments");
        if (next == 3)
            require(limit == csw::profile::rom_size, "redundant normal verification scan");
        if (!(seen & (1u << next))) {
            require(!seen || (next > stage && done == total), "progress stage transition invalid");
            stage = next;
            done = 0;
            total = limit;
            seen |= 1u << next;
            std::cout << "PASS: progress stage " << stage << ", total " << total << '\n'
                      << std::flush;
        }
        require(stage == next && total == limit && value >= done, "progress regressed");
        const bool capture = done < total / 2 && value >= total / 2;
        done = value;
        if (capture) {
            const auto ret = m.cpu.pr;
            reach(m, ret, "LCD progress renderer did not return");
            save("progress-" + std::to_string(stage) + ".raw", m.lcd);
        } else {
            m.step();
        }
    }
}
bool same_os(std::span<const std::uint8_t> a, std::span<const std::uint8_t> b) {
    return std::equal(a.begin(), a.begin() + os_end, b.begin());
}
void check_worker(emu98::Machine& m, const Symbols& syms, Address sector, Address page,
                  std::span<const std::uint8_t> expected, Bytes& projected) {
    const auto before = m.cpu;
    require(before.pc == syms.bridge && before.r[6] == syms.body &&
                (before.sr & emu98::IMASK) == emu98::IMASK && before.r[4] >= 0xe500e000u &&
                before.r[4] <= 0xe5012000u - sizeof(csw::ram::SplitPageJob),
            "invalid bridge args");
    const auto job = before.r[4];
    require(m.peek(job, 4) == sector && m.peek(job + 4, 4) == page, "unexpected job page");
    const auto erase = m.peek(job + 8, 4);
    require(erase <= 1 && (!erase || page == 0), "invalid erase request");
    const auto offset = sector + page * csw::ram::page_size;
    for (Address i = 0; i < csw::ram::page_size; ++i)
        require(m.peek(job + static_cast<Address>(offsetof(csw::ram::SplitPageJob, data)) + i, 1) ==
                    expected[offset + i],
                "decoded job page mismatch");
    bool entered = false;
    while (m.cpu.pc != before.pr) {
        require(m.cpu.pc >= 0xe5200000u && m.cpu.pc < 0xe5201000u &&
                    m.cpu.cycles - before.cycles < 50'000'000,
                "worker escaped ILRAM or timed out");
        if (m.cpu.pc == syms.body || m.nor_status()->busy) {
            entered = true;
            require((m.cpu.sr & (emu98::BL | emu98::IMASK)) == (emu98::BL | emu98::IMASK) &&
                        m.cpu.r[15] >= 0xe500e000u && m.cpu.r[15] < 0xe5012000u,
                    "worker context not isolated");
        }
        m.step();
        require(m.cpu.illegal == before.illegal && m.cpu.exceptions == before.exceptions &&
                    m.cpu.interrupts == before.interrupts,
                "fault in worker");
    }
    require(entered && m.cpu.r[0] == 0 && m.cpu.r[15] == before.r[15] && m.cpu.vbr == before.vbr &&
                m.nor_status() && !m.nor_status()->busy && m.nor_status()->rejected == 0,
            "worker failed");
    if (erase)
        std::fill_n(projected.begin() + sector, csw::ram::sector_size, 0xff);
    std::copy_n(expected.begin() + offset, csw::ram::page_size, projected.begin() + offset);
    require(std::ranges::equal(m.flash_image(), projected), "worker modified unexpected bytes");
}
} // namespace
int main(int argc, char** argv) {
    try {
        require(argc == 6 || argc == 7,
                "usage: emu98-compressed-sdk-tests STAGED_ROM CORPUS "
                "SYMBOLS OUTPUT_ROM install|uninstall [cancel|reject|reject-after-confirm]");
        const auto initial = load(argv[1]);
        const std::filesystem::path dir(argv[2]);
        auto bundle = load(dir / "ZH_PATCH.BIN"), backup = load(dir / "ZHBACKUP.BIN");
        csw::compression::PatchFile patch;
        require(patch.open(view(bundle)) == csw::Error::ok, "patch failed");
        if (backup.size() % 2)
            backup.push_back(0xff);
        const bool install = std::string_view(argv[5]) == "install";
        require(install || std::string_view(argv[5]) == "uninstall", "invalid mode");
        const std::string_view flag = argc == 7 ? argv[6] : "";
        const auto source = install ? Mode::stock : Mode::localized,
                   target = install ? Mode::localized : Mode::stock;
        const auto expected = load(dir / (install ? "simulation.bin" : "stock.bin"));
        csw::compression::SplitPlan plan;
        require(plan.open(patch.descriptor()) == csw::Error::ok, "descriptor failed");
        auto syms = symbols(argv[3]);
        emu98::Machine m(initial, false, emu98::NorProfile{});
        m.enable_usb();
        m.run(25'000'000);
        m.key("EXIT");
        m.run(25'000'000);
        m.key("H");
        reach(m, syms.home, "compressed HOME not reached");
        require(m.cpu.r[5] == static_cast<unsigned>(source), "HOME source mismatch");
        m.run(12'000'000);
        require(m.peek(syms.arm, 4) == 0, "unexpected authorization");
        std::cout << "PASS: HOME, cycles " << m.cpu.cycles << '\n' << std::flush;
        m.key("F1");
        m.run(25'000'000);
        require(std::ranges::equal(initial, m.flash_image()), "unarmed action changed Flash");
        m.key("F6");
        reach(m, syms.home, "unarmed refusal did not return home");
        m.run(12'000'000);
        m.write(syms.arm, 4, 0x43535756u);
        const auto quick_start = m.cpu.cycles;
        const auto before = *m.nor_status();
        m.key("F1");
        if (flag == "reject") {
            reach(m, syms.rejected, "rejection not reached");
            require(same_os(initial, m.flash_image()), "rejection changed firmware");
            std::cout << "PASS: preflight rejected, error " << m.cpu.r[4] << '\n';
            save(argv[4], m.flash_image());
            return 0;
        }
        reach(m, syms.confirm, "confirmation not reached");
        require(std::ranges::equal(initial, m.flash_image()) &&
                    m.nor_status()->programs == before.programs &&
                    m.nor_status()->erases == before.erases,
                "quick preflight wrote Flash");
        std::cout << "PASS: quick preflight, cycles " << m.cpu.cycles - quick_start
                  << ", zero Flash writes\n"
                  << std::flush;
        m.key("F1", "release-all");
        m.run(12'000'000);
        require(std::ranges::equal(initial, m.flash_image()), "confirmation changed Flash");
        if (flag == "cancel") {
            m.key("F6");
            reach(m, syms.home, "cancel did not return home");
            require(m.peek(syms.arm, 4) == 0 && std::ranges::equal(initial, m.flash_image()),
                    "cancel modified Flash or retained token");
            save(argv[4], m.flash_image());
            std::cout << "PASS: cancel before backup, entire Flash unchanged\n";
            return 0;
        }
        m.write(syms.arm, 4, 0x43535756u);
        m.key("F1", "down");
        m.set_breakpoint(syms.backup_progress);
        m.add_breakpoint(syms.rejected);
        m.run(6'000'000);
        m.key("F1", "up");
        backup_trace(m, syms, source, flag == "reject-after-confirm");
        if (flag == "reject-after-confirm") {
            require(same_os(initial, m.flash_image()), "confirmed failure changed OS");
            save(argv[4], m.flash_image());
            std::cout << "PASS: confirmed preparation refused without OS writes\n";
            return 0;
        }
        const auto need = m.cpu.r[4], written = m.cpu.r[5], reused = m.cpu.r[6];
        require(same_os(initial, m.flash_image()), "backup changed firmware");
        const auto start = m.flash_image().begin() + os_end;
        const auto found = std::search(start, m.flash_image().end(), backup.begin(), backup.end());
        require(found != m.flash_image().end() &&
                    std::search(found + 1, m.flash_image().end(), backup.begin(), backup.end()) ==
                        m.flash_image().end(),
                "backup not exact and unique");
        require((reused && !need && !written) ||
                    (!reused && need == backup.size() && written == backup.size()),
                "backup counts differ");
        std::cout << "PASS: backup after confirmation, needed " << need << ", written " << written
                  << ", reused " << reused << ", cycles " << m.cpu.cycles << '\n'
                  << std::flush;
        Bytes preflight(m.flash_image().begin(), m.flash_image().end());
        if (!std::filesystem::exists("backup-checkpoint.bin"))
            save("backup-checkpoint.bin", preflight);
        Bytes projected = preflight;
        unsigned pages = 0;
        for (auto sector : plan.order(target)) {
            if (std::equal(projected.begin() + sector,
                           projected.begin() + sector + csw::ram::sector_size,
                           expected.begin() + sector))
                continue;
            for (Address page = 0; page < 16; ++page) {
                reach(m, syms.bridge, "compressed page bridge not reached");
                check_worker(m, syms, sector, page, expected, projected);
                ++pages;
            }
            std::cout << "PASS: sector, pages " << pages << '\n' << std::flush;
        }
        reach(m, syms.finished, "final verification not reached");
        require(m.cpu.r[5] == 1 && std::ranges::equal(projected, m.flash_image()) &&
                    std::equal(expected.begin() + os_start, expected.begin() + os_end,
                               m.flash_image().begin() + os_start) &&
                    std::equal(preflight.begin() + os_end, preflight.end(),
                               m.flash_image().begin() + os_end),
                "final endpoint mismatch");
        m.run(12'000'000);
        require(m.cpu.illegal == 0 && m.nor_status() && !m.nor_status()->busy &&
                    m.nor_status()->rejected == 0,
                "final guest fault");
        save(argv[4], m.flash_image());
        std::cout << "PASS: native compressed " << argv[5] << ", " << pages << " pages, cycles "
                  << m.cpu.cycles << '\n'
                  << std::flush;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
