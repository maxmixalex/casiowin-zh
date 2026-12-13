// SPDX-License-Identifier: GPL-3.0-only
// Compressed-source transaction qualification with the existing timed NOR.
// No physical device, no expanded archive in the transaction source.
#include "csw/split_session.hpp"
#include "portable_fixture.hpp"
#include "emu98/nor.hpp"
#include <filesystem>
#include <fstream>
#include <stdexcept>

namespace {
using namespace csw_test;
using csw::Error;
using csw::Mode;
namespace codec = csw::compression;
using Offset = std::uint32_t;
using Cycle = std::uint64_t;
using Word = std::uint16_t;
Bytes load(const std::filesystem::path& file) {
    std::ifstream f(file, std::ios::binary | std::ios::ate);
    require(f && f.tellg() > 0 && f.tellg() <= rom_size, "invalid input");
    Bytes b(static_cast<std::size_t>(f.tellg()));
    f.seekg(0);
    require(static_cast<bool>(
                f.read(reinterpret_cast<char*>(b.data()), static_cast<std::streamsize>(b.size()))),
            "read failed");
    return b;
}
struct Map {
    Offset base, size;
    codec::MappedFile view(const Bytes& live) const {
        return {base, std::span(live).subspan(base, size)};
    }
};
struct Package {
    Bytes descriptor, language, menu;
    Map stock, forward;
};
Map stage(Bytes& live, Bytes data) {
    if (data.size() % 2)
        data.push_back(0xff);
    for (Offset p = os_end; p + data.size() <= live.size();) {
        const auto start = live.begin() + p;
        const auto end = start + static_cast<std::ptrdiff_t>(data.size());
        const auto dirty = std::find_if(start, end, [](auto x) { return x != 0xff; });
        if (dirty == end) {
            std::copy(data.begin(), data.end(), start);
            return {p, static_cast<Offset>(data.size())};
        }
        p = (static_cast<Offset>(dirty - live.begin()) + 2) & ~Offset{1};
    }
    throw std::runtime_error("no fixture extent");
}
Map find_exact(const Bytes& live, Bytes data) {
    if (data.size() % 2)
        data.push_back(0xff);
    auto p = std::search(live.begin() + os_end, live.end(), data.begin(), data.end());
    if (p == live.end()) {
        if (data.back() == 0xff) {
            data.pop_back();
            p = std::search(live.begin() + os_end, live.end(), data.begin(), data.end());
        }
    }
    require(p != live.end(), "native compressed source missing");
    return {static_cast<Offset>(p - live.begin()), static_cast<Offset>(data.size())};
}
struct Cut {
    Offset sector{};
    bool erase{};
    emu98::CutOutcome outcome{emu98::CutOutcome::partial};
    bool hit{};
};
struct Writer {
    Bytes& live;
    emu98::TimedNor nor{emu98::NorProfile{}};
    Cycle now{};
    std::uint32_t pages{};
    Cut* cut{};
    Word word(Offset p) const {
        return static_cast<Word>((std::uint16_t{live[p]} << 8) | live[p + 1]);
    }
    Error command(Offset p, Word desired, bool erase, Offset sector) {
        require(p >= os_start && p < os_end && nor.array_idle(), "unsafe NOR request");
        const auto unlock = [&] {
            nor.write(live, 0xaaa, 2, 0xaa, now);
            nor.write(live, 0x554, 2, 0x55, now);
        };
        unlock();
        nor.write(live, 0xaaa, 2, erase ? 0x80 : 0xa0, now);
        if (erase)
            unlock();
        nor.write(live, p, 2, erase ? 0x30 : desired, now);
        require(nor.status(now).busy, "NOR did not enter busy");
        if (cut && !cut->hit && cut->sector == sector && cut->erase == erase) {
            nor.cut(live, now + (nor.deadline() - now) / 2, cut->outcome);
            cut->hit = true;
            return Error::io;
        }
        now = nor.deadline();
        nor.advance(live, now);
        require(nor.array_idle() && nor.status(now).rejected == 0 &&
                    nor.read(live, p, 2, now) == desired,
                "NOR readback failed");
        return Error::ok;
    }
    static Error write(void* context, Offset sector, Offset page, bool erase,
                       std::span<const std::uint8_t, codec::page_bytes> data) {
        auto& w = *static_cast<Writer*>(context);
        require(sector % sector_size == 0 && page < 16 && (!erase || page == 0),
                "invalid page request");
        if (erase) {
            const auto e = w.command(sector, 0xffff, true, sector);
            if (e != Error::ok)
                return e;
        }
        const auto start = sector + page * page_size;
        for (Offset p = 0; p < page_size; p += 2) {
            const auto desired = static_cast<Word>((std::uint16_t{data[p]} << 8) | data[p + 1]);
            if (w.word(start + p) != desired) {
                const auto e = w.command(start + p, desired, false, sector);
                if (e != Error::ok)
                    return e;
            }
        }
        ++w.pages;
        return Error::ok;
    }
};
Error execute(Bytes& live, Package& p, Mode target, bool recovery, Writer& writer) {
    codec::ProjectionWorkspace workspace;
    codec::SplitSession session;
    auto error = session.prepare(
        reader(live), reader(p.descriptor), p.stock.view(live), p.forward.view(live),
        target == Mode::stock ? csw::Reader{} : reader(p.language),
        target == Mode::stock ? csw::Reader{} : reader(p.menu), workspace, target, recovery);
    if (error != Error::ok)
        return error;
    return session.execute(reader(live), p.stock.view(live), p.forward.view(live), workspace,
                           {&writer, Writer::write});
}
void negatives(const Bytes& stock, Package& p) {
    codec::ProjectionWorkspace w;
    codec::SplitSession s;
    auto live = stock;
    const auto prepare = [&] {
        return s.prepare(reader(live), reader(p.descriptor), p.stock.view(live),
                         p.forward.view(live), reader(p.language), reader(p.menu), w);
    };
    live[p.stock.base + 24] ^= 1;
    require(prepare() != Error::ok, "corrupted stock accepted");
    live = stock;
    live[p.forward.base + 24] ^= 1;
    require(prepare() != Error::ok, "corrupted forward accepted");
    live = stock;
    auto descriptor = p.descriptor;
    p.descriptor[188] = 0xff;
    require(prepare() != Error::ok, "protected sector accepted");
    p.descriptor = descriptor;
    require(prepare() == Error::ok, "valid compressed prepare failed");
    Writer writer{live};
    live[p.stock.base + 24] ^= 1;
    require(s.execute(reader(live), p.stock.view(live), p.forward.view(live), w,
                      {&writer, Writer::write}) != Error::ok &&
                writer.pages == 0,
            "post-confirmation drift wrote pages");
    live = stock;
    require(prepare() == Error::ok, "valid prepare before cancel");
    s.cancel();
    require(s.execute(reader(live), p.stock.view(live), p.forward.view(live), w,
                      {&writer, Writer::write}) != Error::ok &&
                writer.pages == 0,
            "cancel allowed writes");
    // A second exact copy is ambiguous and must not be used as a raw map.
    auto duplicate = Bytes(p.stock.view(live).bytes.begin(), p.stock.view(live).bytes.end());
    (void)stage(live, duplicate);
    require(prepare() != Error::ok, "duplicate archive accepted");
}
} // namespace
int main(int argc, char** argv) {
    try {
        require(argc >= 2 && argc <= 4,
                "usage: emu98-split-tests CORPUS [--deep] [NATIVE_BACKED_ROM]");
        const std::filesystem::path dir(argv[1]);
        bool deep = argc >= 3 && std::string_view(argv[2]) == "--deep";
        auto stock = load(argc == 4 ? std::filesystem::path(argv[3]) : dir / "stock.bin");
        auto bundle = load(dir / "ZH_PATCH.BIN");
        codec::PatchFile patch;
        require(patch.open(reader(bundle)) == Error::ok, "patch failed");
        const auto offset = patch.forward_offset();
        Package p{Bytes(bundle.begin(), bundle.begin() + offset),
                  load(dir / "ZH_CN.G1L"),
                  load(dir / "ZH_MENU.G1N"),
                  {},
                  {}};
        Map mapped_patch{};
        if (argc == 4) {
            p.stock = find_exact(stock, load(dir / "ZHBACKUP.BIN"));
            mapped_patch = find_exact(stock, bundle);
        } else {
            p.stock = stage(stock, load(dir / "ZHBACKUP.BIN"));
            mapped_patch = stage(stock, bundle);
        }
        p.forward = {mapped_patch.base + offset, mapped_patch.size - offset};
        auto localized = stock;
        const auto expected = load(dir / "simulation.bin");
        std::copy(expected.begin() + os_start, expected.begin() + os_end,
                  localized.begin() + os_start);
        auto live = stock;
        Writer install{live};
        require(execute(live, p, Mode::localized, false, install) == Error::ok && live == localized,
                "compressed install differs");
        Writer undo{live};
        require(execute(live, p, Mode::stock, false, undo) == Error::ok && live == stock,
                "compressed uninstall differs");
        negatives(stock, p);
        codec::SplitPlan descriptor;
        require(descriptor.open(reader(p.descriptor)) == Error::ok, "descriptor rejected");
        unsigned cuts = 0, recovered = 0;
        for (const auto target : {Mode::localized, Mode::stock}) {
            const auto& before = target == Mode::localized ? stock : localized;
            for (const auto sector : descriptor.order(target)) {
                if (!deep && sector != descriptor.order(target).front())
                    continue;
                for (const bool erase : {false, true}) {
                    for (const auto outcome :
                         {emu98::CutOutcome::partial, emu98::CutOutcome::unchanged,
                          emu98::CutOutcome::complete}) {
                        if (!deep && outcome != emu98::CutOutcome::partial)
                            continue;
                        live = before;
                        Cut cut{sector, erase, outcome, false};
                        Writer interrupted{live};
                        interrupted.cut = &cut;
                        const auto rc = execute(live, p, target, false, interrupted);
                        if (!cut.hit) {
                            require(rc == Error::ok, "unexpected cut miss failure");
                            continue;
                        }
                        require(rc != Error::ok, "cut was not detected");
                        ++cuts;
                        const auto damaged = live;
                        for (const auto recovery : {Mode::stock, Mode::localized}) {
                            live = damaged;
                            Writer repair{live};
                            require(execute(live, p, recovery, true, repair) == Error::ok &&
                                        live == (recovery == Mode::stock ? stock : localized),
                                    "compressed interrupted recovery differs");
                            ++recovered;
                        }
                    }
                }
            }
        }
        std::cout << "{\"install_pages\":" << install.pages << ",\"uninstall_pages\":" << undo.pages
                  << ",\"cuts\":" << cuts << ",\"recoveries\":" << recovered
                  << ",\"negatives\":6}\n";
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
