// SPDX-License-Identifier: GPL-3.0-only
// Host-only execution of the dynamic storage-backed plan against Emu98's
// TimedNor model. No device adapter, guest RAM worker or NOR identity claim.
#include "portable_fixture.hpp"
#include "csw/portable_runtime.hpp"
#include "emu98/nor.hpp"

#include <filesystem>
#include <fstream>
#include <stdexcept>

namespace {
using namespace csw_test;
using csw::Mode;
using csw::portable::MappedPlan;
using csw::portable::Transaction;
using Offset = std::uint32_t;
using Word = std::uint16_t;
using Cycle = std::uint64_t;

struct Operation {
    Offset offset;
    Word word;
    bool erase;
};

Word word_at(std::span<const std::uint8_t> bytes, Offset offset) {
    return static_cast<Word>((std::uint16_t{bytes[offset]} << 8) | bytes[offset + 1]);
}

Bytes load(const std::filesystem::path& path, std::uint32_t maximum) {
    std::ifstream input(path, std::ios::binary | std::ios::ate);
    require(input && input.tellg() > 0 && input.tellg() <= maximum, "invalid input size");
    Bytes result(static_cast<std::size_t>(input.tellg()));
    input.seekg(0);
    require(static_cast<bool>(input.read(reinterpret_cast<char*>(result.data()),
                                         static_cast<std::streamsize>(result.size()))),
            "input read failed");
    return result;
}

// This is ONLY a fixture allocation in disposable host memory, not a Bfile
// allocator. A separate --staged path tests a guest-created archive.
void stage(Bytes& live, const Bytes& packed) {
    for (Offset pos = os_end; pos + packed.size() <= live.size();) {
        const auto start = live.begin() + pos;
        const auto end = start + static_cast<std::ptrdiff_t>(packed.size());
        const auto dirty = std::find_if(start, end, [](auto byte) { return byte != 0xff; });
        if (dirty == end) {
            std::copy(packed.begin(), packed.end(), start);
            return;
        }
        pos = (static_cast<Offset>(dirty - live.begin()) + 2) & ~Offset{1};
    }
    throw std::runtime_error("No erased contiguous fixture span in virtual storage");
}

struct Package {
    Bytes descriptor, packed, language, menu;
};

MappedPlan prepare(Transaction& tx, Package& package, Bytes& live, Mode target, bool recovery) {
    // Reopen the original local files after every reset; never trust a saved
    // RAM cursor or a previously verified storage pointer during recovery.
    require(tx.open(reader(package.descriptor), reader(package.packed)) == csw::Error::ok,
            "descriptor failed");
    MappedPlan plan;
    std::array<std::uint8_t, page_size> workspace{};
    require(tx.prepare_mapped(reader(live), reader(package.language), reader(package.menu), target,
                              recovery, workspace, plan) == csw::Error::ok,
            "mapped preparation failed");
    return plan;
}

// Use the common public NOR status API, including the pinned Emu98 CI core.
// Complete command sequences and zero rejections are checked independently.
bool array_ready(const emu98::TimedNor& nor, Cycle now) {
    const auto status = nor.status(now);
    return !status.busy && status.mode == "array";
}

void issue(emu98::TimedNor& nor, Bytes& live, const Operation& op, Cycle now) {
    require(array_ready(nor, now) && op.offset >= os_start && op.offset < os_end,
            "NOR not idle or command outside OS");
    const auto unlock = [&] {
        nor.write(live, 0xaaa, 2, 0xaa, now);
        nor.write(live, 0x554, 2, 0x55, now);
    };
    unlock();
    nor.write(live, 0xaaa, 2, op.erase ? 0x80 : 0xa0, now);
    if (op.erase) {
        unlock();
    }
    nor.write(live, op.offset, 2, op.erase ? 0x30 : op.word, now);
    require(nor.status(now).busy, "NOR did not enter busy state");
}

void finish(emu98::TimedNor& nor, Bytes& live, const Operation& op, Cycle& now) {
    now = nor.deadline();
    nor.advance(live, now);
    require(array_ready(nor, now) && nor.status(now).rejected == 0 &&
                nor.read(live, op.offset, 2, now) == op.word,
            "NOR completion/readback failed");
    if (op.erase) {
        require(std::all_of(live.begin() + op.offset, live.begin() + op.offset + sector_size,
                            [](auto b) { return b == 0xff; }),
                "incomplete sector erase");
    }
}

std::vector<Operation> sector_ops(const Bytes& live, const csw::SectorSource& sector,
                                  const MappedPlan& plan, Bytes& desired) {
    std::uint32_t changed = 0;
    bool erase = false;
    for (Offset p = 0; p < csw::pages_per_sector; ++p) {
        const auto source = sector.pages[p];
        require(source >= plan.base + page_size && source % 2 == 0 &&
                    source <= plan.base + plan.length - page_size,
                "invalid mapped page source");
        std::copy_n(live.begin() + source, page_size, desired.begin() + p * page_size);
    }
    for (Offset p = 0; p < sector_size; ++p) {
        const auto before = live[sector.offset + p];
        changed += static_cast<std::uint32_t>(before != desired[p]);
        erase |= csw::needs_erase(before, desired[p]);
    }
    require(changed == sector.changed && erase == sector.erase, "stale sector plan");
    std::vector<Operation> result;
    if (erase) {
        result.push_back({sector.offset, 0xffff, true});
    }
    for (Offset p = 0; p < sector_size; p += 2) {
        const auto word = word_at(desired, p);
        if (word != (erase ? Word{0xffff} : word_at(live, sector.offset + p))) {
            result.push_back({sector.offset + p, word, false});
        }
    }
    return result;
}

struct Statistics {
    std::uint64_t programs{}, erases{};
    std::uint32_t cuts{}, recovered{};
};
struct CutMatrix {
    const Bytes& stock;
    const Bytes& localized;
    bool deep;
};

Statistics execute(Package& package, Bytes& live, Mode target, bool recovery, const Bytes& expected,
                   const CutMatrix* cuts = nullptr) {
    Transaction tx;
    const auto plan = prepare(tx, package, live, target, recovery);
    // In the model, there is no asynchronous mutator. Compare a freshly
    // reconstructed plan immediately before entering NOR operations.
    require(prepare(tx, package, live, target, recovery) == plan, "confirmation changed mapping");
    Bytes desired(sector_size);
    emu98::TimedNor nor(emu98::NorProfile{});
    Cycle now = 0;
    Statistics stats;
    for (Offset s = 0; s < plan.count; ++s) {
        const auto& sector = plan.sectors[s];
        const auto ops = sector_ops(live, sector, plan, desired);
        const std::size_t first_program = !ops.empty() && ops.front().erase ? 1 : 0;
        for (std::size_t i = 0; i < ops.size(); ++i) {
            const bool cut_here =
                cuts && (cuts->deep ? ops[i].erase || i == first_program ||
                                          i == first_program + (ops.size() - first_program) / 2 ||
                                          i + 1 == ops.size()
                                    : s == 0 && i == 0);
            if (cut_here) {
                for (auto outcome : {emu98::CutOutcome::unchanged, emu98::CutOutcome::partial,
                                     emu98::CutOutcome::complete}) {
                    auto damaged = live;
                    emu98::TimedNor interrupted(emu98::NorProfile{});
                    issue(interrupted, damaged, ops[i], 0);
                    interrupted.cut(damaged, 1, outcome);
                    require(array_ready(interrupted, 1), "power cut left NOR busy");
                    for (const auto endpoint : {Mode::stock, Mode::localized}) {
                        auto resumed = damaged;
                        const auto& wanted =
                            endpoint == Mode::stock ? cuts->stock : cuts->localized;
                        // The resumed transaction itself executes through TimedNor;
                        // it does not replace damaged bytes with an offline image.
                        const auto result = execute(package, resumed, endpoint, true, wanted);
                        stats.programs += result.programs;
                        stats.erases += result.erases;
                        ++stats.recovered;
                    }
                    ++stats.cuts;
                }
            }
            issue(nor, live, ops[i], now);
            finish(nor, live, ops[i], now);
        }
        require(std::equal(desired.begin(), desired.end(), live.begin() + sector.offset),
                "mapped sector readback failed");
    }
    Mode mode{};
    require(tx.inspect(reader(live), mode) == csw::Error::ok && mode == target && live == expected,
            "full transaction endpoint differs");
    const auto status = nor.status(now);
    require(array_ready(nor, now) && status.rejected == 0, "unexpected NOR rejection");
    stats.programs += status.programs;
    stats.erases += status.erases;
    return stats;
}

// The exact shared session used by the virtual Add-in, driven here by the
// in-process NOR model. This exercises the callback/verification boundary,
// including real page-level NOR commands; it is not SH CPU execution.
struct SessionNor {
    Bytes* live{};
    emu98::TimedNor nor{emu98::NorProfile{}};
    Cycle now{};
    Offset pages{}, verified{};
};

csw::Error session_page(void* context, const csw::SectorSource& sector, Offset page) {
    auto& session = *static_cast<SessionNor*>(context);
    auto& live = *session.live;
    if (page == 0 && sector.erase) {
        const Operation erase{sector.offset, 0xffff, true};
        issue(session.nor, live, erase, session.now);
        finish(session.nor, live, erase, session.now);
    }
    const auto target = sector.offset + page * page_size;
    const auto source = sector.pages[page];
    for (Offset pos = 0; pos < page_size; pos += 2) {
        const auto word = word_at(live, source + pos);
        const auto before = word_at(live, target + pos);
        require((before & word) == word, "session page requires unexpected erase");
        if (word != before) {
            const Operation program{target + pos, word, false};
            issue(session.nor, live, program, session.now);
            finish(session.nor, live, program, session.now);
        }
    }
    if (page + 1 == csw::pages_per_sector) {
        for (Offset p = 0; p < csw::pages_per_sector; ++p) {
            require(std::equal(live.begin() + sector.pages[p],
                               live.begin() + sector.pages[p] + page_size,
                               live.begin() + sector.offset + p * page_size),
                    "session whole-sector readback differs");
        }
    }
    ++session.pages;
    return csw::Error::ok;
}

void session_progress(void* context, csw::portable::Stage stage, Offset done, Offset total) {
    auto& session = *static_cast<SessionNor*>(context);
    require(done <= total, "session progress exceeds total");
    if (stage == csw::portable::Stage::verifying) {
        require(done >= session.verified, "session verification regressed");
        session.verified = done;
    } else {
        require(done == session.pages * page_size, "session progress before readback");
    }
}

std::uint32_t session_roundtrip(Package& package, const Bytes& stock, const Bytes& localized) {
    auto live = stock;
    std::uint32_t pages = 0;
    for (const auto target : {Mode::localized, Mode::stock}) {
        csw::portable::Session session;
        csw::portable::Transaction scratch;
        std::array<std::uint8_t, page_size> workspace{};
        require(session.prepare(reader(live), reader(package.descriptor), reader(package.packed),
                                reader(package.language), reader(package.menu),
                                workspace, scratch) == csw::Error::ok &&
                    session.mapping().target == target,
                "session preparation failed");
        const auto total = session.mapping().count * csw::pages_per_sector;
        SessionNor runner;
        runner.live = &live;
        require(session.execute(reader(live), {&runner, session_page, session_progress}) ==
                        csw::Error::ok &&
                    live == (target == Mode::localized ? localized : stock) &&
                    runner.pages == total && runner.verified == os_end - os_start &&
                    array_ready(runner.nor, runner.now) &&
                    runner.nor.status(runner.now).rejected == 0,
                "portable session roundtrip failed");
        pages += runner.pages;
    }
    return pages;
}

void verify(Bytes stock, Bytes localized, Package package, bool already_staged, bool deep) {
    require(stock.size() == rom_size && localized.size() == rom_size, "invalid ROM size");
    if (!already_staged) {
        stage(stock, package.packed);
    }
    // Preserve the same current Bootcode and storage for both endpoints.
    std::copy_n(stock.begin(), os_start, localized.begin());
    std::copy(stock.begin() + os_end, stock.end(), localized.begin() + os_end);
    const auto session_pages = session_roundtrip(package, stock, localized);
    const CutMatrix cuts{stock, localized, deep};
    auto live = stock;
    const auto forward = execute(package, live, Mode::localized, false, localized, &cuts);
    const auto reverse = execute(package, live, Mode::stock, false, stock, &cuts);
    std::cout << "{\"install\":true,\"uninstall\":true,\"cut_cases\":"
              << forward.cuts + reverse.cuts
              << ",\"recovery_runs\":" << forward.recovered + reverse.recovered
              << ",\"nor_programs\":" << forward.programs + reverse.programs
              << ",\"nor_erases\":" << forward.erases + reverse.erases
              << ",\"guest_staged\":" << (already_staged ? "true" : "false")
              << ",\"session_pages\":" << session_pages << "}\n";
}
} // namespace

int main(int argc, char** argv) {
    try {
        if (argc == 1) {
            // CI fixture independent of any copyrighted firmware or user data.
            Fixture fixture(6);
            verify(fixture.stock, fixture.localized,
                   {fixture.plan, fixture.packed, fixture.language, fixture.menu}, false, true);
            return 0;
        }
        require(argc >= 3 && argc <= 5,
                "usage: emu98-portable-tests [ROM PACKAGE [--deep] [--staged]]");
        bool deep = false, staged = false;
        for (int i = 3; i < argc; ++i) {
            const std::string_view arg = argv[i];
            require(arg == "--deep" || arg == "--staged", "invalid argument");
            deep |= arg == "--deep";
            staged |= arg == "--staged";
        }
        const std::filesystem::path dir(argv[2]);
        verify(load(argv[1], rom_size), load(dir / "simulation.bin", rom_size),
               {load(dir / "host-plan.bin", csw::portable::max_plan_size),
                load(dir / "ZH_PAGE.BIN", csw::portable::max_archive_size),
                load(dir / "ZH_CN.G1L", rom_size), load(dir / "ZH_MENU.G1N", rom_size)},
               staged, deep);
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
