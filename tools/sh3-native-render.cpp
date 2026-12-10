// SPDX-License-Identifier: GPL-3.0-only
// Isolated native SuperH rendering tests; not an SH3 machine or Flash writer.
#include "emu98/cpu.hpp"

#include <algorithm>
#include <fstream>
#include <iostream>
#include <string_view>
#include <vector>

using namespace emu98;

namespace {
constexpr u32 ram_base = 0x88000000;
constexpr u32 ram_end = ram_base + 0x40000;
constexpr u32 stack = ram_end - 0x100;
constexpr u32 returned = 0xdead0000;

struct FlatPort {
    std::vector<u8> rom;
    std::vector<u8> ram = std::vector<u8>(ram_end - ram_base);

    const u8* range(u32 address, unsigned width) {
        if ((width != 1 && width != 2 && width != 4) || address % width)
            throw Fault("invalid bus read");
        if (address >= ram_base && u64(address) + width <= ram_end)
            return ram.data() + address - ram_base;
        for (const u32 base : {0x80000000u, 0xa0000000u}) {
            if (address >= base && u64(address) + width <= u64(base) + rom.size())
                return rom.data() + address - base;
        }
        throw Fault("read out of range");
    }
    u32 read(u32 address, unsigned width) {
        u32 value = 0;
        const auto* data = range(address, width);
        for (unsigned i = 0; i < width; ++i)
            value = (value << 8) | data[i];
        return value;
    }
    u16 fetch(u32 address) { return u16(read(address, 2)); }
    void write(u32 address, unsigned width, u32 value) {
        if ((width != 1 && width != 2 && width != 4) || address % width || address < ram_base ||
            u64(address) + width > ram_end)
            throw Fault("write outside RAM");
        for (unsigned i = 0; i < width; ++i)
            ram[address - ram_base + i] = u8(value >> (8 * (width - i - 1)));
    }
    void load_tlb() { throw Fault("TLB operation in fixture"); }
    bool translation_enabled() const { return false; }
    void record_mmu_fault(const MmuFault&) { throw Fault("MMU fault"); }
};

std::vector<u8> load(const char* name) {
    std::ifstream file(name, std::ios::binary | std::ios::ate);
    if (!file || file.tellg() != 0x400000)
        throw Fault("expected full 4 MiB fixture");
    std::vector<u8> data(0x400000);
    file.seekg(0);
    file.read(reinterpret_cast<char*>(data.data()), data.size());
    if (!file)
        throw Fault("fixture read failed");
    return data;
}
} // namespace

int main(int argc, char** argv) {
    try {
        if (argc != 13)
            throw Fault("usage: harness kind rom entry stop active table cursor vram source mode cells out");
        const std::string_view kind(argv[1]);
        const auto n = [&](int i) { return u32(std::stoul(argv[i], nullptr, 0)); };
        FlatPort bus;
        bus.rom = load(argv[2]);
        const u32 entry = n(3), stop = n(4), active = n(5), table = n(6), cursor = n(7),
                  vram = n(8), source = n(9), mode = n(10), cells = n(11);
        bus.write(active, 4, table);
        if (cursor) {
            bus.write(cursor, 1, 0);
            bus.write(cursor + 1, 1, 2);
            bus.write(cursor + 2, 2, 0);
            bus.write(cursor + 4, 1, 0);
        }
        if (vram < ram_base || u64(vram) + 1024 > ram_end)
            throw Fault("output out of RAM");
        std::fill_n(bus.ram.begin() + vram - ram_base, 1024, 0x55);
        CpuState cpu;
        CpuPipeline pipeline;
        cpu.sr = MD;
        cpu.pc = entry;
        cpu.pr = returned;
        cpu.r[15] = stack;
        for (int i = 8; i <= 14; ++i)
            cpu.r[i] = 0x12345000u + unsigned(i);
        if (kind == "grid") {
            cpu.r[4] = mode;
            cpu.r[5] = source;
            cpu.r[6] = cells;
        } else if (kind == "header") {
            cpu.r[14] = vram;
        } else if (kind == "icon") {
            cpu.r[14] = source; // index, not a pointer
        } else if (kind == "raw") {
            cpu.r[4] = cells; // native slot (1..24)
            cpu.r[5] = source;
        } else {
            throw Fault("unknown fixture kind");
        }
        Sh4Executor<FlatPort> executor(cpu, pipeline, bus);
        while (cpu.pc != stop && cpu.cycles < 3000000)
            executor.execute_next();
        if (cpu.pc != stop || cpu.exceptions || cpu.illegal || cpu.r[15] != stack)
            throw Fault("return or CPU state mismatch");
        if (kind == "grid" || kind == "raw") {
            for (int i = 8; i <= 14; ++i)
                if (cpu.r[i] != 0x12345000u + unsigned(i))
                    throw Fault("callee register clobbered");
        }
        std::ofstream out(argv[12], std::ios::binary);
        if (kind == "icon") {
            const auto ptr = bus.read(stack, 4);
            if (ptr < 0x80010000 || u64(ptr) + 68 > 0x80250000)
                throw Fault("icon pointer outside OS");
            out.write(reinterpret_cast<const char*>(bus.rom.data() + ptr - 0x80000000), 68);
        } else {
            out.write(reinterpret_cast<const char*>(bus.ram.data() + vram - ram_base), 1024);
        }
        if (!out)
            throw Fault("output write failed");
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
