// SPDX-License-Identifier: GPL-3.0-only
// Actual SH decoder and page NOR writer using compressed data in mapped
// virtual storage; the session runs on the host. No OS hooks or device I/O.
#include "csw/split_session.hpp"
#include "csw/ram_worker.hpp"
#include "emu98/machine.hpp"
#include "portable_fixture.hpp"
#include <filesystem>
#include <fstream>
#include <stdexcept>

namespace {
using namespace csw_test;
using csw::Error;
using csw::Mode;
namespace codec = csw::compression;
namespace ram = csw::ram;
Bytes load(const std::filesystem::path& f) {
    std::ifstream in(f, std::ios::binary | std::ios::ate);
    require(in && in.tellg() > 0 && in.tellg() <= rom_size, "invalid input");
    Bytes data(static_cast<std::size_t>(in.tellg()));
    in.seekg(0);
    require(static_cast<bool>(in.read(reinterpret_cast<char*>(data.data()),
                                      static_cast<std::streamsize>(data.size()))),
            "read failed");
    return data;
}
struct Mapping {
    std::uint32_t base, size;
    codec::MappedFile view(std::span<const std::uint8_t> live) const {
        return {base, live.subspan(base, size)};
    }
};
Mapping map(Bytes& live, Bytes data, bool staged) {
    if (!staged && data.size() % 2)
        data.push_back(0xff);
    if (staged) {
        const auto pos = std::search(live.begin() + os_end, live.end(), data.begin(), data.end());
        require(pos != live.end(), "source missing");
        return {static_cast<std::uint32_t>(pos - live.begin()),
                static_cast<std::uint32_t>(data.size())};
    }
    for (auto pos = os_end; pos + data.size() <= live.size();) {
        auto start = live.begin() + pos;
        const auto end = start + static_cast<std::ptrdiff_t>(data.size());
        const auto dirty = std::find_if(start, end, [](auto b) { return b != 0xff; });
        if (dirty == end) {
            std::copy(data.begin(), data.end(), start);
            return {pos, static_cast<std::uint32_t>(data.size())};
        }
        pos = (static_cast<std::uint32_t>(dirty - live.begin()) + 2) & ~1u;
    }
    throw std::runtime_error("no space");
}
csw::Reader read_machine(emu98::Machine& m) {
    return {&m, rom_size, [](void* c, std::uint32_t pos, std::span<std::uint8_t> out) {
                const auto b = static_cast<emu98::Machine*>(c)->flash_image();
                std::copy_n(b.begin() + pos, out.size(), out.begin());
                return true;
            }};
}
struct Writer {
    emu98::Machine& m;
    const codec::SplitPlan& plan;
    Mapping stock, forward;
    std::size_t code_size;
    Mode target;
    std::uint32_t pages{};
    std::uint64_t cycles{};
    static Error page(void* c, std::uint32_t sector, std::uint32_t index, bool erase,
                      std::span<const std::uint8_t, codec::page_bytes> expected) {
        auto& self = *static_cast<Writer*>(c);
        auto& m = self.m;
        const auto logical = static_cast<std::uint32_t>(self.plan.page_index(sector, index));
        const std::array<std::uint32_t, 9> job{self.stock.base,
                                               self.stock.size,
                                               self.forward.base,
                                               self.forward.size,
                                               logical,
                                               sector,
                                               index,
                                               self.target == Mode::localized ? 1u : 0u,
                                               erase ? 1u : 0u};
        for (std::size_t i = 0; i < job.size(); ++i)
            m.write(ram::job_address + static_cast<std::uint32_t>(i * 4), 4, job[i]);
        m.cpu.pc = ram::entry;
        m.cpu.pr = ram::return_address;
        m.set_sr(emu98::MD | emu98::IMASK | emu98::BL);
        m.cpu.r[4] = ram::job_address;
        m.cpu.r[15] = ram::stack_address;
        const auto start = m.cpu.cycles;
        while (m.cpu.pc != ram::return_address) {
            require(m.cpu.pc >= ram::entry && m.cpu.pc - ram::entry + 4 <= self.code_size,
                    "worker executed outside guest RAM");
            require(m.cpu.cycles - start < 30'000'000, "worker timeout");
            m.step();
            require(m.cpu.illegal == 0 && m.cpu.exceptions == 0 && m.cpu.interrupts == 0,
                    "SH fault");
        }
        require(m.cpu.r[15] == ram::stack_address && m.cpu.r[0] == 0 && m.nor_status() &&
                    !m.nor_status()->busy && m.nor_status()->rejected == 0 &&
                    m.unknown_mmio().empty(),
                "worker failure");
        for (std::uint32_t i = 0; i < expected.size(); ++i)
            require(m.peek(0xa800a000 + i, 1) == expected[i], "SH decoder output differs");
        ++self.pages;
        self.cycles += m.cpu.cycles - start;
        return Error::ok;
    }
};
} // namespace
int main(int argc, char** argv) {
    try {
        require(argc == 4 || argc == 5,
                "usage: emu98-split-guest-tests WORKER CORPUS PROFILE [NATIVE_BACKED_ROM]");
        const auto code = load(argv[1]);
        const std::filesystem::path dir(argv[2]);
        auto original = load(argc == 5 ? std::filesystem::path(argv[4]) : dir / "stock.bin");
        require(code.size() < ram::job_address - ram::entry, "worker size");
        auto stock = map(original, load(dir / "ZHBACKUP.BIN"), argc == 5);
        auto bundle = load(dir / "ZH_PATCH.BIN");
        codec::PatchFile patch;
        require(patch.open(reader(bundle)) == Error::ok, "patch failed");
        const auto offset = patch.forward_offset();
        const auto mapped_patch = map(original, bundle, argc == 5);
        const Mapping forward{mapped_patch.base + offset, mapped_patch.size - offset};
        auto localized = original;
        const auto expected = load(dir / "simulation.bin");
        std::copy(expected.begin() + os_start, expected.begin() + os_end,
                  localized.begin() + os_start);
        Bytes descriptor(bundle.begin(), bundle.begin() + offset);
        auto language = load(dir / "ZH_CN.G1L"), menu = load(dir / "ZH_MENU.G1N");
        codec::SplitPlan plan;
        require(plan.open(reader(descriptor)) == Error::ok, "invalid split descriptor");
        emu98::Machine m(original, true, emu98::NorProfile{}, argv[3]);
        for (std::size_t i = 0; i < code.size(); ++i)
            m.write(ram::entry + static_cast<std::uint32_t>(i), 1, code[i]);
        for (const auto target : {Mode::localized, Mode::stock}) {
            codec::SplitSession session;
            codec::ProjectionWorkspace workspace;
            const auto raw = read_machine(m);
            require(session.prepare(raw, reader(descriptor), stock.view(m.flash_image()),
                                    forward.view(m.flash_image()),
                                    target == Mode::localized ? reader(language) : csw::Reader{},
                                    target == Mode::localized ? reader(menu) : csw::Reader{},
                                    workspace, target) == Error::ok,
                    "session rejected");
            Writer writer{m, plan, stock, forward, code.size(), target};
            require(session.execute(raw, stock.view(m.flash_image()), forward.view(m.flash_image()),
                                    workspace, {&writer, Writer::page}) == Error::ok,
                    "compressed native transaction failed");
            const auto& endpoint = target == Mode::localized ? localized : original;
            require(std::ranges::equal(endpoint, m.flash_image()), "endpoint differs");
            std::cout << "{\"target\":\"" << (target == Mode::localized ? "localized" : "stock")
                      << "\",\"pages\":" << writer.pages << ",\"cycles\":" << writer.cycles << "}\n"
                      << std::flush;
        }
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 1;
    }
}
