// SPDX-License-Identifier: GPL-3.0-only
#include "csw/device_ui.hpp"
#include "ui_glyphs.hpp"
#include <gint/display.h>

#include <algorithm>
#include <array>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <limits>
#include <string>
#include <string_view>

namespace {
constexpr int width = 128;
constexpr int height = 64;
using Frame = std::array<std::uint8_t, width * height>;
Frame pixels{};
unsigned updates = 0;
std::filesystem::path output;

void require(bool condition, std::string_view message) {
    if (!condition) {
        std::cerr << message << '\n';
        std::exit(1);
    }
}

std::uint8_t at(int x, int y) {
    return pixels[static_cast<std::size_t>(y * width + x)];
}

// The first raster row is the stock CASIOWIN 19-pixel solid label; unused
// slots and the two-pixel separators must remain white in every state.
void check_keys(unsigned enabled) {
    for (int x = 0; x < width; ++x) {
        require(at(x, 55) == 0, "Softkey top margin");
        const int slot = (x - 2) / 21;
        const bool active = x >= 2 && slot < 6 && (x - 2) % 21 < 19 &&
                            (enabled & (1u << static_cast<unsigned>(slot))) != 0;
        require(at(x, 56) == static_cast<unsigned>(active), "Native softkey bounds");
        if (!active) {
            for (int y = 57; y < height; ++y) {
                require(at(x, y) == 0, "Unexpected visible action");
            }
        }
    }
}

enum class Footer { keys, passive, warning, restart };

void check_instruction(std::u32string_view message, bool inverse) {
    const int left = (width - static_cast<int>(message.size()) * 8 + 1) / 2;
    for (int y = 54; y < height; ++y) {
        for (int x = 0; x < width; ++x) {
            bool ink = false;
            if (y >= 56 && y < 63 && x >= left) {
                const auto index = static_cast<std::size_t>((x - left) / 8);
                if (index < message.size()) {
                    const auto ch = message[index];
                    const auto it = std::find_if(csw::ui::glyphs.begin(), csw::ui::glyphs.end(),
                                                 [ch](const auto& g) { return g.character == ch; });
                    require(it != csw::ui::glyphs.end(), "Missing instruction glyph");
                    ink = (it->rows[static_cast<std::size_t>(y - 56)] &
                           (0x80u >> ((x - left) % 8))) != 0;
                }
            }
            require(at(x, y) == static_cast<unsigned>(ink != inverse),
                    "Instruction raster mismatch");
        }
    }
}

void capture(std::string_view name, unsigned enabled = 0, Footer footer = Footer::keys) {
    require(updates == 1, "Each screen must publish exactly one frame");
    updates = 0;
    for (int x = 0; x < width; ++x) {
        require(at(x, 0) == 0, "Unexpected top bar");
        require(at(x, 53) == 0, "Missing footer margin");
    }
    if (footer == Footer::keys) {
        check_keys(enabled);
    } else {
        require(enabled == 0, "Passive footer cannot advertise keys");
        switch (footer) {
        case Footer::passive:
            check_instruction(U"请勿断电", false);
            break;
        case Footer::warning:
            check_instruction(U"请勿断电或重启", true);
            break;
        case Footer::restart:
            check_instruction(U"请重新启动", true);
            break;
        case Footer::keys:
            break;
        }
    }
    // Exact host framebuffer, rendered by the production UI source.
    if (!output.empty()) {
        std::ofstream file(output / (std::string(name) + ".pbm"), std::ios::binary);
        file << "P4\n128 64\n";
        for (std::size_t i = 0; i < pixels.size(); i += 8) {
            std::uint8_t byte = 0;
            for (std::size_t j = 0; j < 8; ++j) {
                byte = static_cast<std::uint8_t>((byte << 1u) | pixels[i + j]);
            }
            file.put(static_cast<char>(byte));
        }
        require(static_cast<bool>(file), "Unable to save framebuffer");
    }
}

// Independent expectations for the right-aligned diagnostic counters.
void check_counter(int y, std::string_view expected) {
    constexpr std::array<std::array<unsigned, 7>, 10> digits{{
        {14, 17, 19, 21, 25, 17, 14}, {4, 12, 4, 4, 4, 4, 14},
        {14, 17, 1, 2, 4, 8, 31},     {30, 1, 1, 14, 1, 1, 30},
        {2, 6, 10, 18, 31, 2, 2},     {31, 16, 16, 30, 1, 1, 30},
        {14, 16, 16, 30, 17, 17, 14}, {31, 1, 2, 4, 8, 8, 8},
        {14, 17, 17, 14, 17, 17, 14}, {14, 17, 17, 15, 1, 1, 14},
    }};
    constexpr std::array<unsigned, 7> slash{1, 1, 2, 4, 8, 16, 16};
    constexpr std::array<unsigned, 7> bytes{30, 17, 17, 30, 17, 17, 30};
    int x = 124;
    for (const auto ch : expected) {
        x -= ch == ' ' ? 4 : 6;
    }
    for (const auto ch : expected) {
        const int columns = ch == ' ' ? 4 : 6;
        for (int row = 0; row < 7; ++row) {
            unsigned bits = 0;
            if (ch >= '0' && ch <= '9') {
                bits = digits[static_cast<std::size_t>(ch - '0')][static_cast<std::size_t>(row)];
            } else if (ch == '/') {
                bits = slash[static_cast<std::size_t>(row)];
            } else if (ch == 'B') {
                bits = bytes[static_cast<std::size_t>(row)];
            }
            for (int col = 0; col < columns; ++col) {
                const bool ink = col < 5 && (bits & (16u >> col)) != 0;
                require(at(x + col, y + row) == static_cast<unsigned>(ink),
                        "Diagnostic counter raster mismatch");
            }
        }
        x += columns;
    }
    require(x == 124, "Diagnostic counter alignment");
}

void check_phase(unsigned active) {
    constexpr std::array<int, 3> centers{16, 64, 112};
    for (unsigned i = 0; i < centers.size(); ++i) {
        const int x = centers[i];
        require(at(x, 14) == 1 && at(x, 22) == 1, "Missing phase marker");
        require(at(x, 18) == static_cast<unsigned>(i <= active), "Wrong phase status");
        require(at(x - 3, 15) == static_cast<unsigned>(i < active), "Wrong completed marker");
    }
}

void check_progress(unsigned completed) {
    for (unsigned i = 0; i < 5; ++i) {
        const int x = 4 + static_cast<int>(i * 24u);
        require(at(x, 48) == 1 && at(x + 21, 48) == 1, "Missing segment outline");
        for (int y = 47; y <= 50; ++y) {
            for (int dx = 2; dx <= 19; ++dx) {
                require(at(x + dx, y) == (i < completed ? 1 : 0), "False progress");
            }
        }
    }
}
} // namespace

void dpixel(int x, int y, color_t color) {
    require(x >= 0 && x < width && y >= 0 && y < height, "Out-of-bounds UI pixel");
    require(color == C_BLACK || color == C_WHITE, "Unsupported display color");
    pixels[static_cast<std::size_t>(y * width + x)] = static_cast<std::uint8_t>(color);
}

void drect(int x1, int y1, int x2, int y2, color_t color) {
    require(x1 <= x2 && y1 <= y2, "Invalid UI rectangle");
    for (int y = y1; y <= y2; ++y) {
        for (int x = x1; x <= x2; ++x) {
            dpixel(x, y, color);
        }
    }
}

void dclear(color_t color) {
    pixels.fill(static_cast<std::uint8_t>(color));
}

void dupdate() {
    ++updates;
}

int main(int argc, char** argv) {
    using csw::Error;
    using csw::Mode;
    using namespace csw::ui;
    if (argc == 2) {
        output = argv[1];
        std::filesystem::create_directories(output);
    }
    home(false);
    capture("home", 0x23);
    home(true);
    capture("home-test", 0x23);
    checking(CheckStage::files);
    capture("check-files");
    checking(CheckStage::simulation);
    capture("check-simulation");
    checking(CheckStage::recheck);
    capture("check-again");
    csw::RuntimePlan example;
    constexpr std::array<std::uint32_t, 5> changed{47084, 22, 13, 49, 4};
    for (std::size_t i = 0; i < changed.size(); ++i) {
        example.sectors[i].changed = changed[i];
        example.sectors[i].erase = i != 0;
    }
    const auto install = summarize(example);
    require(install.changed_bytes == 47172 && install.erase_count == 4, "Plan summary");
    example.sectors[0].erase = true;
    const auto restore = summarize(example);
    require(restore.changed_bytes == 47172 && restore.erase_count == 5, "Restore summary");
    for (auto mode : {Mode::stock, Mode::localized}) {
        const auto summary = mode == Mode::stock ? install : restore;
        const std::string suffix = mode == Mode::stock ? "-install" : "-restore";
        checked(mode, summary);
        check_counter(29, "47172 B");
        check_counter(40, mode == Mode::stock ? "4/5" : "5/5");
        capture("checked" + suffix, 0x23);
        for (bool virtual_only : {false, true}) {
            confirm(mode, virtual_only, summary);
            check_counter(18, "47172 B");
            check_counter(28, mode == Mode::stock ? "4/5" : "5/5");
            capture("confirm" + suffix + (virtual_only ? "-test" : ""), 0x21);
        }
        for (unsigned i = 0; i <= 5; ++i) {
            progress(mode, i);
            check_progress(i);
            check_phase(1);
            check_counter(36, std::to_string(i) + "/5");
            capture("progress" + suffix + "-" + std::to_string(i), 0, Footer::passive);
        }
        verifying(mode);
        check_progress(5);
        check_phase(2);
        check_counter(36, "5/5");
        capture("verifying" + suffix, 0, Footer::passive);
        finished(mode, true);
        capture("success" + suffix, 0, Footer::restart);
        finished(mode, false);
        capture("failed" + suffix, 0, Footer::warning);
    }
    checked(Mode::stock, {});
    check_counter(29, "0 B");
    check_counter(40, "0/5");
    capture("checked-zero", 0x23);
    checked(Mode::localized, {std::numeric_limits<std::uint32_t>::max(), 5});
    check_counter(29, "4294967295 B");
    check_counter(40, "5/5");
    capture("checked-max", 0x23);
    for (auto error : {Error::io, Error::firmware, Error::resource, Error::packet, Error::source,
                       Error::target}) {
        rejected(error);
        capture("rejected-" + std::to_string(static_cast<int>(error)), 0x22);
    }
    unsupported();
    capture("unsupported", 0x20);
    unarmed();
    capture("unarmed", 0x22);
    hardware_rejected();
    capture("hardware-rejected", 0x20);
    std::cout << "All installer UI layouts and progress states passed\n";
}
