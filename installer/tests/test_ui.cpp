// SPDX-License-Identifier: GPL-3.0-only
#include "csw/device_ui.hpp"
#include <gint/display.h>

#include <array>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iostream>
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

void capture(std::string_view name, unsigned enabled = 0) {
    require(updates == 1, "Each screen must publish exactly one frame");
    updates = 0;
    require(at(0, 0) == 1 && at(127, 10) == 1, "Missing header");
    require(at(0, 12) == 0 && at(127, 52) == 0, "Missing content margin");
    check_keys(enabled);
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
    // No active-looking buttons during the write or final verification.
    for (int y = 54; y < height; ++y) {
        for (int x = 0; x < width; ++x) {
            require(at(x, y) == 0, "Unexpected action during write");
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
    for (auto mode : {Mode::stock, Mode::localized}) {
        const std::string suffix = mode == Mode::stock ? "-install" : "-restore";
        checked(mode);
        capture("checked" + suffix, 0x23);
        for (bool virtual_only : {false, true}) {
            confirm(mode, virtual_only);
            capture("confirm" + suffix + (virtual_only ? "-test" : ""), 0x21);
        }
        for (unsigned i = 0; i <= 5; ++i) {
            progress(mode, i);
            check_progress(i);
            capture("progress" + suffix + "-" + std::to_string(i));
        }
        verifying(mode);
        check_progress(5);
        capture("verifying" + suffix);
        finished(mode, true);
        capture("success" + suffix);
        finished(mode, false);
        capture("failed" + suffix);
    }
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
