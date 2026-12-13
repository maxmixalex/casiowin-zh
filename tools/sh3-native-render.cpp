// SPDX-License-Identifier: GPL-3.0-only
// Isolated native SuperH rendering tests; not an SH3 machine or Flash writer.
#include "emu98/cpu.hpp"

#include <algorithm>
#include <array>
#include <fstream>
#include <iostream>
#include <string_view>
#include <vector>

using namespace emu98;

namespace {
constexpr u32 ram_base = 0x88000000;
constexpr u32 ram_end = ram_base + 0x40000;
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
        if (argc != 13 && argc != 14 && argc != 15 && argc != 16)
            throw Fault("usage: harness kind rom entry stop active table cursor vram source mode cells out");
        const std::string_view kind(argv[1]);
        const auto n = [&](int i) { return u32(std::stoul(argv[i], nullptr, 0)); };
        FlatPort bus;
        bus.rom = load(argv[2]);
        const u32 entry = n(3), stop = n(4), active = n(5), table = n(6), cursor = n(7),
                  vram = n(8), source = n(9), mode = n(10), cells = n(11);
        if (kind == "message-inventory") {
            if (argc != 13 || !source || source > 6025)
                throw Fault("invalid native message inventory count");
            constexpr u32 output = ram_base + 0x10000, size = 1024, margin = 16;
            constexpr u32 stack = ram_end - 0x100;
            bus.write(active, 4, table);
            std::ofstream out(argv[12], std::ios::binary);
            for (u32 id = 0; id < source; ++id) {
                const auto begin = bus.ram.begin() + output - ram_base - margin;
                std::fill_n(begin, size + 2 * margin, 0xa5);
                CpuState get;
                CpuPipeline pipe;
                get.sr = MD;
                get.pc = entry;
                get.pr = returned;
                get.r[15] = stack;
                get.r[4] = id;
                get.r[5] = output;
                Sh4Executor<FlatPort> executor(get, pipe, bus);
                while (get.pc != returned && get.cycles < 3000000)
                    executor.execute_next();
                if (get.pc != returned || get.exceptions || get.illegal || get.r[15] != stack)
                    throw Fault("native getter failed at ID " + std::to_string(id));
                if (!std::all_of(begin, begin + margin, [](u8 b) { return b == 0xa5; }) ||
                    !std::all_of(begin + margin + size, begin + 2 * margin + size,
                                 [](u8 b) { return b == 0xa5; }))
                    throw Fault("native getter exceeded output buffer");
                out.write(reinterpret_cast<const char*>(bus.ram.data() + output - ram_base), size);
                for (int shift = 24; shift >= 0; shift -= 8)
                    out.put(char(get.r[0] >> shift));
            }
            if (!out)
                throw Fault("message inventory output write failed");
            return 0;
        }
        const bool setup = kind == "context-setup" || kind == "context-setup-wrong-buffer";
        const bool error = kind == "context-error" || kind == "context-error-wrong-buffer" ||
                           kind == "context-error-wrong-caller";
        const bool error_site = error && kind != "context-error-wrong-caller";
        const bool result_title = kind == "context-stat-result-title";
        const bool stat_title = kind == "context-stat-title" || result_title;
        const bool stat_tail = kind == "context-stat-result-tail";
        const bool stat_first = kind == "context-stat-result-first" || stat_tail;
        const bool econ_form = kind == "context-econ-form" || kind == "context-econ-form-wrong-parent" ||
                               kind == "context-econ-form-wrong-buffer";
        const bool stat_direct = econ_form || kind == "context-stat-direct" ||
                                 kind == "context-stat-direct-wrong-buffer" ||
                                 kind == "context-stat-direct-wrong-parent" ||
                                 kind == "context-stat-wrong-caller";
        const bool stat = kind == "context-stat" || kind == "context-stat-wrong-buffer" || stat_direct;
        const bool stat_site = stat && !stat_direct;
        const bool site = kind == "context-site" || setup || error_site || stat_site || stat_first;
        const bool econ = kind == "context-econ" || kind == "context-econ-ram";
        const bool context = site || econ || error || stat || stat_title || kind == "context-grid" || kind == "context-ram";
        const bool preview = kind == "mini-preview" || kind == "mini-preview-bad" ||
                             kind == "mini-preview-ram";
        const bool interval = kind == "mini-interval" || kind == "mini-interval-ram";
        const bool interval_format = kind == "interval-format";
        const bool integral_site = kind == "mini-integral-site";
        const bool integral = integral_site || kind == "mini-integral" || kind == "mini-integral-ram";
        const bool extended_app_buffer = stat_direct && argc >= 14 && n(13) > 0xc0;
        const u32 stack = ram_end - (setup ? 0x800 : (integral || extended_app_buffer) ? 0x400 : 0x100);
        std::array<u8, 24> interval_before{};
        std::array<u8, 52> stat_before{};
        u32 interval_buffer = 0;
        const bool mini = interval || integral || kind == "mini-grid" || kind == "mini-pixel" ||
                          kind == "mini-pixel-ram" || preview;
        const bool help = kind == "help-view";
        const bool sensor_name = kind == "sensor-name" || kind == "sensor-copy";
        constexpr u32 sensor_out = ram_end - 0x2000;
        const u32 column = context ? cells >> 8 : 0;
        const u32 bound = context ? cells & 255 : cells;
        if (context && (column > 20 || bound > 21 || cursor == 0))
            throw Fault("invalid context fixture coordinates");
        bus.write(active, 4, table);
        if (cursor) {
            bus.write(cursor, 1, column);
            bus.write(cursor + 1, 1, stat_first ? 0 : 2);
            bus.write(cursor + 2, 2, 0);
            bus.write(cursor + 4, 1, 0);
        }
        if (vram < ram_base || u64(vram) + 1024 > ram_end)
            throw Fault("output out of RAM");
        std::fill_n(bus.ram.begin() + vram - ram_base, 1024, help ? 0x00 : 0x55);
        CpuState cpu;
        CpuPipeline pipeline;
        cpu.sr = MD;
        cpu.pc = entry;
        cpu.pr = (context && !site) || mini ? stop : returned;
        cpu.r[15] = stack;
        for (int i = 8; i <= 14; ++i)
            cpu.r[i] = 0x12345000u + unsigned(i);
        u32 error_buffer = 0;
        std::array<u8, 48> error_before{};
        if (error) {
            if (argc != 15 || source > 65535)
                throw Fault("error fixture needs native getter and Grid wrapper");
            error_buffer = stack + (kind == "context-error-wrong-buffer" ? 64 : 32);
            CpuState get;
            CpuPipeline get_pipeline;
            get.sr = MD;
            get.pc = n(13);
            get.pr = returned;
            get.r[15] = stack;
            get.r[4] = source; // original native message ID
            get.r[5] = error_buffer;
            Sh4Executor<FlatPort> get_executor(get, get_pipeline, bus);
            while (get.pc != returned && get.cycles < 3000000)
                get_executor.execute_next();
            if (get.pc != returned || get.exceptions || get.illegal || get.r[15] != stack ||
                get.r[0] != error_buffer)
                throw Fault("native error message getter failed");
            std::copy_n(bus.ram.begin() + error_buffer - ram_base, error_before.size(),
                        error_before.begin());
            // R13 holds the original Grid tail target. The real row call's
            // delay slot moves R0 to R4 (or NOP for the third ordinary row).
            cpu.r[0] = error_buffer;
            cpu.r[4] = error_site ? error_buffer : 0;
            cpu.r[5] = error_buffer;
            cpu.r[6] = 0;
            cpu.r[13] = n(14);
        } else if (stat_title) {
            if (argc != 13 || !source || source > 255)
                throw Fault("invalid STAT title type");
            cpu.r[4] = source; // run complete native message-ID title helper
        } else if (stat_first) {
            if (argc != 15)
                throw Fault("result title fixture needs native getter and Grid wrapper");
            if (stat_tail) {
                cpu.r[4] = source; // Mode/1-Variable: native result count is not seeded
                cpu.r[5] = stack + 4;
                cpu.r[12] = n(13);
                cpu.r[13] = n(14);
            } else {
                cpu.r[8] = stack + 4;
                cpu.r[9] = n(13);
                cpu.r[12] = n(14);
            }
        } else if (stat) {
            const bool matrix = stat_direct && argc == 15 && !econ_form;
            if ((!matrix && !econ_form && argc != 14) || (n(13) != 0 && n(13) != 4 && n(13) != 0x10 && n(13) != 0x68 && n(13) != 0x50 && n(13) != 0x98 && n(13) != 0x18 && n(13) != 0x44 && n(13) != 0x64 && n(13) != 0x3c &&
                                !(stat_direct && n(13) <= 0x2f4 && (n(13) & 3) == 0)))
                throw Fault("invalid STAT fixture buffer offset");
            if (matrix) {
                if (n(13) != 0x80 || n(14) < 0x80010000 || n(14) >= 0x80250000)
                    throw Fault("invalid native matrix parent fixture");
                bus.write(stack + 4, 4, n(14) + (kind == "context-stat-direct-wrong-parent" ? 2 : 0));
            }
            if (econ_form) {
                if (argc != 15 || n(14) < 0x80010000 || n(14) >= 0x80250000)
                    throw Fault("invalid E-CON parent fixture");
                bus.write(stack + 16, 4, n(14) + (kind == "context-econ-form-wrong-parent" ? 2 : 0));
            }
            interval_buffer = stack + n(13) + ((kind == "context-stat-wrong-buffer" || kind == "context-stat-direct-wrong-buffer" || kind == "context-econ-form-wrong-buffer") ? 4 : 0);
            unsigned len = 0;
            while (len < stat_before.size() && bus.read(source + len, 1)) {
                bus.write(interval_buffer + len, 1, bus.read(source + len, 1));
                ++len;
            }
            if (len == stat_before.size())
                throw Fault("unterminated STAT row");
            bus.write(interval_buffer + len, 1, 0);
            std::copy_n(bus.ram.begin() + interval_buffer - ram_base, stat_before.size(),
                        stat_before.begin());
            cpu.r[14] = interval_buffer;
            if (!stat_site) {
                cpu.r[4] = mode;
                cpu.r[5] = interval_buffer;
                cpu.r[6] = bound;
            }
        } else if (setup) {
            if (argc != 16 || (n(13) != 0x208 && n(13) != 0x1d4))
                throw Fault("setup fixture needs buffer offset, original label pointer and native copy");
            const u32 offset = n(13);
            const u32 target = stack + offset + (kind == "context-setup-wrong-buffer" ? 0x300 : 0);
            const auto copy_text = [&](u32 dst, u32 src) {
                // The original SET UP routine copies the selected table entry
                // using this native bounded string copy with a count of 48.
                CpuState copy;
                CpuPipeline copy_pipeline;
                copy.sr = MD;
                copy.pc = n(15);
                copy.pr = returned;
                copy.r[15] = stack;
                copy.r[4] = dst;
                copy.r[5] = src;
                copy.r[6] = 48;
                Sh4Executor<FlatPort> copy_executor(copy, copy_pipeline, bus);
                while (copy.pc != returned && copy.cycles < 3000000)
                    copy_executor.execute_next();
                if (copy.pc != returned || copy.exceptions || copy.illegal ||
                    copy.r[15] != stack || copy.r[0] != dst)
                    throw Fault("native setup copy failed");
                for (unsigned i = 0; i < 48; ++i) {
                    const u32 ch = bus.read(src + i, 1);
                    if (ch != bus.read(dst + i, 1))
                        throw Fault("native setup copy text differs");
                    if (!ch)
                        return;
                }
                throw Fault("unterminated native setup text");
            };
            copy_text(target, source);
            if (offset == 0x208) {
                cpu.r[12] = target;
            } else {
                copy_text(stack + 0x208, n(14));
                cpu.r[13] = target;
            }
        } else if (econ) {
            // Execute the complete original row helper, including Locate,
            // selection branch, Grid call, and increment of the row counter.
            constexpr u32 row = sensor_out + 0x100;
            bus.write(row, 4, 3);
            cpu.r[4] = row;
            cpu.r[5] = 1;
            cpu.r[6] = (mode & 8) ? 1 : 2;
            cpu.r[7] = source;
            if (kind == "context-econ-ram") {
                bool terminated = false;
                for (unsigned i = 0; i < 22; ++i) {
                    const u32 ch = bus.read(source + i, 1);
                    bus.write(sensor_out + i, 1, ch);
                    if (!ch) {
                        terminated = true;
                        break;
                    }
                }
                if (!terminated)
                    throw Fault("unterminated E-CON fixture label");
                cpu.r[7] = sensor_out;
            }
        } else if (site) {
            // Execute the actual native argument loads, JSR and delay slot.
        } else if (context) {
            cpu.r[4] = mode;
            cpu.r[5] = source;
            cpu.r[6] = bound;
            if (kind == "context-ram") {
                constexpr u32 copy = ram_end - 0x2000;
                cpu.r[5] = copy;
                bool terminated = false;
                for (unsigned i = 0; i < 22; ++i) {
                    const u32 value = bus.read(source + i, 1);
                    bus.write(copy + i, 1, value);
                    if (value == 0) {
                        terminated = true;
                        break;
                    }
                }
                if (!terminated)
                    throw Fault("unterminated fixture source");
            }
        } else if (help) {
            // Enter the real viewer's post-clear render loop, not its UI setup
            // or key dispatcher. Seed only the live native frame inputs.
            if (cells == 0 || cells > 1000 || source < 0x80010000 || source >= 0x80250000)
                throw Fault("invalid help fixture arguments");
            bus.write(stack, 4, 2u - cells); // row index: 1, 0, -1, ...
            bus.write(stack + 28, 4, source);
            cpu.r[10] = 1;
            cpu.r[14] = 0;
        } else if (interval_format) {
            // The original suffix formatter appends to a caller-provided number.
            if (argc != 14)
                throw Fault("interval formatter fixture needs a selector");
            unsigned len = 0;
            while (len < 24 && bus.read(source + len, 1)) {
                bus.write(sensor_out + len, 1, bus.read(source + len, 1));
                ++len;
            }
            if (len == 24)
                throw Fault("unterminated interval number");
            bus.write(sensor_out + len, 1, 0);
            cpu.r[4] = sensor_out;
            cpu.r[5] = n(13);
        } else if (sensor_name) {
            cpu.r[4] = kind == "sensor-copy" ? source : sensor_out;
            cpu.r[5] = kind == "sensor-copy" ? sensor_out : source;
            cpu.r[6] = kind == "sensor-copy" ? 10 : 0;
            cpu.r[7] = 1;
        } else if (mini) {
            cpu.r[4] = cells >> 8;
            cpu.r[5] = cells & 255;
            cpu.r[6] = source;
            cpu.r[7] = mode;
            if (integral) {
                if (argc != 14 || (n(13) != 12 && n(13) != 76 && n(13) != 268))
                    throw Fault("integral fixture needs an audited buffer offset");
                const u32 buffer = kind == "mini-integral-ram" ? sensor_out : stack + n(13);
                unsigned len = 0;
                while (len < 24 && bus.read(source + len, 1)) {
                    bus.write(buffer + len, 1, bus.read(source + len, 1));
                    ++len;
                }
                if (len == 24)
                    throw Fault("unterminated integral text");
                bus.write(buffer + len, 1, 0);
                cpu.r[6] = buffer;
                interval_buffer = buffer;
                std::copy_n(bus.ram.begin() + buffer - ram_base, interval_before.size(),
                            interval_before.begin());
                if (integral_site) {
                    // Run the actual five native argument-load/JSR instructions.
                    // The only seeded live registers are the native buffer and target.
                    cpu.pc = stop - 10;
                    cpu.pr = returned;
                    cpu.r[n(13) == 268 ? 9 : 14] = buffer;
                    cpu.r[n(13) == 12 ? 9 : 8] = entry;
                    std::fill_n(cpu.r.begin() + 4, 4, 0u);
                }
            }
            if (interval) {
                if (argc != 14 || (n(13) != 28 && n(13) != 52))
                    throw Fault("interval fixture needs an audited buffer offset");
                const u32 buffer = kind == "mini-interval-ram" ? sensor_out : stack + n(13);
                unsigned len = 0;
                while (len < 24 && bus.read(source + len, 1)) {
                    bus.write(buffer + len, 1, bus.read(source + len, 1));
                    ++len;
                }
                if (len == 24)
                    throw Fault("unterminated interval text");
                bus.write(buffer + len, 1, 0);
                cpu.r[6] = buffer;
                interval_buffer = buffer;
                std::copy_n(bus.ram.begin() + buffer - ram_base, interval_before.size(),
                            interval_before.begin());
            }
            if (preview || kind == "mini-pixel-ram") {
                const u32 buffer = preview ? stack + (kind == "mini-preview-ram" ? 40 : 28)
                                           : sensor_out;
                const unsigned limit = preview ? 10 : 32;
                unsigned length = 0, cells_used = 0;
                const bool padded = preview && argc == 15 && n(14);
                while (cells_used < limit) {
                    const u32 byte = bus.read(source + length, 1);
                    if (byte == 0)
                        break;
                    bus.write(buffer + length++, 1, byte);
                    if (padded && byte == 0xe5) {
                        const u32 tail = bus.read(source + length, 1);
                        if (!tail)
                            throw Fault("truncated stock sensor token");
                        bus.write(buffer + length++, 1, tail);
                    }
                    ++cells_used;
                }
                if (padded) {
                    while (cells_used++ < limit)
                        bus.write(buffer + length++, 1, ' ');
                }
                bus.write(buffer + length, 1, 0);
                if (kind == "mini-preview-bad")
                    bus.write(buffer, 1, 'X');
                if (preview) {
                    if (argc < 14)
                        throw Fault("preview fixture needs a selector");
                    const u32 selector = n(13);
                    bus.write(stack, 4, selector);
                    bus.write(stack + 4, 4, selector != 0 ? 1 : 0);
                }
                cpu.r[6] = buffer;
            }
        } else if (kind == "grid") {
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
        std::array<u8, 0x600> setup_before{};
        if (setup)
            std::copy_n(bus.ram.begin() + stack - ram_base, setup_before.size(), setup_before.begin());
        std::array<u32, 7> saved{};
        std::copy_n(cpu.r.begin() + 8, saved.size(), saved.begin());
        bool reached_site = false;
        Sh4Executor<FlatPort> executor(cpu, pipeline, bus);
        while (cpu.pc != stop && cpu.cycles < 3000000) {
            if (site && cpu.pc == stop - 4) {
                std::copy_n(cpu.r.begin() + 8, saved.size(), saved.begin());
                reached_site = true;
            }
            executor.execute_next();
        }
        if (site && !reached_site)
            throw Fault("native call instruction not reached");
        if (cpu.pc != stop || cpu.exceptions || cpu.illegal || cpu.r[15] != stack)
            throw Fault("return or CPU state mismatch");
        if (kind == "grid" || kind == "raw" || context || mini || sensor_name || interval_format) {
            for (int i = 8; i <= 14; ++i)
                if (cpu.r[i] != saved[unsigned(i - 8)])
                    throw Fault("callee register clobbered");
        }
        if ((interval || integral) && !std::equal(interval_before.begin(), interval_before.end(),
                                     bus.ram.begin() + interval_buffer - ram_base))
            throw Fault("dynamic source buffer modified");
        if (stat && !std::equal(stat_before.begin(), stat_before.end(),
                                bus.ram.begin() + interval_buffer - ram_base))
            throw Fault("STAT source buffer modified");
        if (econ && bus.read(sensor_out + 0x100, 4) != 4)
            throw Fault("native E-CON row counter changed");
        if (error && !std::equal(error_before.begin(), error_before.end(),
                                 bus.ram.begin() + error_buffer - ram_base))
            throw Fault("native error message buffer modified");
        if (setup && !std::equal(setup_before.begin(), setup_before.end(), bus.ram.begin() + stack - ram_base))
            throw Fault("native setup buffer modified");
        std::ofstream out(argv[12], std::ios::binary);
        if (sensor_name || interval_format) {
            out.write(reinterpret_cast<const char*>(bus.ram.data() + sensor_out - ram_base), 64);
            for (int shift = 24; shift >= 0; shift -= 8)
                out.put(char(cpu.r[0] >> shift));
        } else if (kind == "icon") {
            const auto ptr = bus.read(stack, 4);
            if (ptr < 0x80010000 || u64(ptr) + 68 > 0x80250000)
                throw Fault("icon pointer outside OS");
            out.write(reinterpret_cast<const char*>(bus.rom.data() + ptr - 0x80000000), 68);
        } else {
            out.write(reinterpret_cast<const char*>(bus.ram.data() + vram - ram_base), 1024);
        }
        if (context || mini) {
            // Return value and complete native cursor state are observable too.
            for (int shift = 24; shift >= 0; shift -= 8)
                out.put(char(cpu.r[0] >> shift));
            if (context)
                out.write(reinterpret_cast<const char*>(bus.ram.data() + cursor - ram_base), 5);
        }
        if (stat_title)
            out.write(reinterpret_cast<const char*>(bus.ram.data() + stack - (result_title ? 0x48 : 0x40) - ram_base), 32);
        if (stat_first)
            out.write(reinterpret_cast<const char*>(bus.ram.data() + stack + 4 - ram_base), 32);
        if (error)
            out.write(reinterpret_cast<const char*>(error_before.data()), error_before.size());
        if (help) {
            const auto eof = bus.read(stack + 32, 4);
            const auto index = bus.read(stack + 8, 4);
            for (const auto word : {eof, index, cpu.r[13]})
                for (int shift = 24; shift >= 0; shift -= 8)
                    out.put(char(word >> shift));
        }
        if (!out)
            throw Fault("output write failed");
        return 0;
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
