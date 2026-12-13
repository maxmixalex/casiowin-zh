// SPDX-License-Identifier: GPL-3.0-only
#include "csw/device_ui.hpp"
#include "csw/ram_worker.hpp"
#include "csw/portable.hpp"
#include "ui_glyphs.hpp"
#include <gint/display.h>

#include <algorithm>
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

enum class Footer { keys, passive, warning, restart, install, uninstall, exit };

int text_width(std::u32string_view value) {
    int result = 0;
    for (const auto ch : value) {
        result += ch == U' ' ? 4 : ch < 128 ? 6 : 8;
    }
    return result;
}

// Independent glyph expectations for mixed-script status and restart text.
unsigned row_bits(char32_t ch, int row) {
    constexpr std::array<std::array<unsigned, 7>, 10> digits{{
        {14, 17, 19, 21, 25, 17, 14},
        {4, 12, 4, 4, 4, 4, 14},
        {14, 17, 1, 2, 4, 8, 31},
        {30, 1, 1, 14, 1, 1, 30},
        {2, 6, 10, 18, 31, 2, 2},
        {31, 16, 16, 30, 1, 1, 30},
        {14, 16, 16, 30, 17, 17, 14},
        {31, 1, 2, 4, 8, 8, 8},
        {14, 17, 17, 14, 17, 17, 14},
        {14, 17, 17, 15, 1, 1, 14},
    }};
    const auto index = static_cast<std::size_t>(row);
    if (ch >= U'0' && ch <= U'9') {
        return digits[static_cast<std::size_t>(ch - U'0')][index] << 3u;
    }
    if (ch == U' ') {
        return 0;
    }
    if (ch < 128) {
        struct Latin {
            char32_t ch;
            std::array<unsigned, 7> rows;
        };
        constexpr Latin latin[] = {
            {U'/', {1, 1, 2, 4, 8, 16, 16}},      {U'.', {0, 0, 0, 0, 0, 4, 4}},
            {U'A', {14, 17, 17, 31, 17, 17, 17}}, {U'B', {30, 17, 17, 30, 17, 17, 30}},
            {U'E', {31, 16, 16, 30, 16, 16, 31}}, {U'H', {17, 17, 17, 31, 17, 17, 17}},
            {U'R', {30, 17, 17, 30, 20, 18, 17}}, {U'S', {15, 16, 16, 14, 1, 1, 30}},
            {U'T', {31, 4, 4, 4, 4, 4, 4}},       {U'X', {17, 17, 10, 4, 10, 17, 17}},
            {U'[', {14, 8, 8, 8, 8, 8, 14}},      {U']', {14, 2, 2, 2, 2, 2, 14}},
            {U'P', {30, 17, 17, 30, 16, 16, 16}}, {U'U', {17, 17, 17, 17, 17, 17, 14}},
            {U'I', {14, 4, 4, 4, 4, 4, 14}},      {U'K', {17, 18, 20, 24, 20, 18, 17}},
            {U'i', {4, 0, 12, 4, 4, 4, 14}},      {U'f', {6, 8, 8, 30, 8, 8, 8}},
            {U'x', {0, 0, 17, 10, 4, 10, 17}},    {U'-', {0, 0, 0, 14, 0, 0, 0}},
            {U'G', {14, 17, 16, 23, 17, 17, 14}}, {U'O', {14, 17, 17, 17, 17, 17, 14}},
            {U'C', {14, 17, 16, 16, 16, 17, 14}}, {U'Z', {31, 1, 2, 4, 8, 16, 31}},
            {U'_', {0, 0, 0, 0, 0, 0, 31}},       {U'N', {17, 25, 21, 19, 17, 17, 17}},
        };
        for (const auto& glyph : latin) {
            if (glyph.ch == ch) {
                return glyph.rows[index] << 3u;
            }
        }
        require(false, "Missing Latin expectation");
        return 0;
    }
    const auto it = std::find_if(csw::ui::glyphs.begin(), csw::ui::glyphs.end(),
                                 [ch](const auto& g) { return g.character == ch; });
    require(it != csw::ui::glyphs.end(), "Missing expected Chinese glyph");
    return it->rows[index];
}

bool text_ink(std::u32string_view value, int col, int row) {
    if (col < 0 || row < 0 || row >= 7) {
        return false;
    }
    for (const auto ch : value) {
        const int advance = ch == U' ' ? 4 : ch < 128 ? 6 : 8;
        if (col < advance) {
            return (row_bits(ch, row) & (0x80u >> col)) != 0;
        }
        col -= advance;
    }
    return false;
}

void check_text(int x, int y, std::u32string_view value) {
    for (int row = 0; row < 7; ++row) {
        for (int col = 0; col < text_width(value); ++col) {
            require(at(x + col, y + row) == static_cast<unsigned>(text_ink(value, col, row)),
                    "Status text raster mismatch");
        }
    }
}

void check_right(int y, std::u32string_view value) {
    check_text(124 - text_width(value), y, value);
}

void check_instruction(std::u32string_view message, bool inverse) {
    const int left = (width - text_width(message) + 1) / 2;
    for (int y = 54; y < height; ++y) {
        for (int x = 0; x < width; ++x) {
            const bool ink = text_ink(message, x - left, y - 56);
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
            check_instruction(U"请勿断电或重启", false);
            break;
        case Footer::warning:
            check_instruction(U"请勿断电或重启", true);
            break;
        case Footer::restart:
            check_instruction(U"按机背 RESTART", true);
            break;
        case Footer::install:
            check_instruction(U"按 [EXE] 以安装", false);
            break;
        case Footer::uninstall:
            check_instruction(U"按 [EXE] 以卸载", false);
            break;
        case Footer::exit:
            check_instruction(U"按 [EXIT] 退出", false);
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

void check_counter(int y, std::string_view expected) {
    std::u32string value;
    for (const auto ch : expected) {
        value += static_cast<char32_t>(ch);
    }
    check_right(y, value);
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

void check_progress(unsigned written, unsigned hashed) {
    for (unsigned i = 0; i < 5; ++i) {
        const int x = 4 + static_cast<int>(i * 24u);
        require(at(x, 48) == 1 && at(x + 21, 48) == 1, "Missing segment outline");
        for (int y = 47; y <= 50; ++y) {
            for (unsigned col = 0; col < 18; ++col) {
                const auto position = i * 18u + col;
                const bool ink = position < hashed ||
                                 (position < written && (static_cast<unsigned>(y) + col) % 2 == 0);
                require(at(x + 2 + static_cast<int>(col), y) == static_cast<unsigned>(ink),
                        "False progress");
            }
        }
    }
}

enum class StatusMark { yes, no, empty };

void check_status(int y, StatusMark mark) {
    constexpr std::array<int, 7> check_rows{3, 4, 5, 4, 3, 2, 1};
    for (int dx = 0; dx < 7; ++dx) {
        for (int dy = 0; dy < 7; ++dy) {
            const bool ink =
                mark == StatusMark::yes  ? dy == check_rows[static_cast<std::size_t>(dx)]
                : mark == StatusMark::no ? dx == dy || dx + dy == 6
                                         : ((dy == 0 || dy == 6) && dx > 0 && dx < 6) ||
                                               ((dx == 0 || dx == 6) && dy > 0 && dy < 6);
            require(at(117 + dx, y + dy) == static_cast<unsigned>(ink), "Status icon mismatch");
        }
    }
}

void check_centered(int y, std::u32string_view value) {
    check_text((width - text_width(value) + 1) / 2, y, value);
}

void check_home(csw::Mode mode, bool sh3, bool supported, std::u32string_view version) {
    for (int y = 4; y < 20; ++y) {
        for (int x = 0; x < 24; ++x) {
            const bool ink = x >= 4 && x <= 19 && !text_ink(U"中", x - 9, y - 9);
            require(at(x, y) == static_cast<unsigned>(ink), "Home logo raster mismatch");
        }
    }
    const std::u32string_view arch = sh3 ? U"SH3" : U"SH4A";
    const std::u32string_view status = mode == csw::Mode::stock       ? U"未安装"
                                       : mode == csw::Mode::localized ? U"已安装"
                                                                      : U"未知";
    check_text(26, 4, U"fx-9860G 系列");
    check_text(26, 14, U"简体中文汉化管理器");
    check_text(112 - text_width(version), 26, version);
    check_text(112 - text_width(arch), 35, arch);
    check_text(112 - text_width(status), 44, status);
    check_status(26, mode == csw::Mode::unknown ? StatusMark::no : StatusMark::yes);
    check_status(35, supported ? StatusMark::yes : StatusMark::no);
    check_status(44, mode == csw::Mode::stock       ? StatusMark::empty
                     : mode == csw::Mode::localized ? StatusMark::yes
                                                    : StatusMark::no);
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
    home(false, Mode::stock, false, true, {0x02, 0x05, 0x0201, true});
    check_home(Mode::stock, false, true, U"02.05.0201");
    capture("home", 0x23);
    home(false, Mode::localized, false, true, {});
    check_home(Mode::localized, false, true, U"02.05.0201");
    capture("home-installed", 0x23);
    home(false, Mode::unknown, false, true, {0x02, 0x05, 0x0201, true});
    check_home(Mode::unknown, false, true, U"02.05.0201");
    capture("home-unknown", 0x20);
    home(false, Mode::unknown, true, false, {0x02, 0x04, 0x0000, true});
    check_home(Mode::unknown, true, false, U"02.04.0000");
    capture("home-sh3", 0x20);
    home(false, Mode::unknown, false, false, {0x02, 0xfa, 0, true});
    check_home(Mode::unknown, false, false, U"未知");
    capture("home-unsupported", 0x20);
    home(true, Mode::stock, false, true, {});
    check_home(Mode::stock, false, true, U"02.05.0201");
    capture("home-test", 0x23);
    home(false, Mode::localized, false, true, {0x02, 0x05, 0x0201, true}, true);
    check_text(112 - text_width(U"需要重启"), 44, U"需要重启");
    capture("home-restart", 0, Footer::restart);
    Languages stock_languages;
    stock_languages.rows.fill({Language::english, true, false});
    settings(Mode::stock, stock_languages, 0);
    capture("settings-stock", 0x22);
    Languages localized_languages;
    localized_languages.rows = {{{Language::chinese, true, true}, {Language::english, true, true}}};
    settings(Mode::localized, localized_languages, 0);
    capture("settings-message", 0x23);
    settings(Mode::localized, localized_languages, 1);
    capture("settings-menu", 0x23);
    settings(Mode::localized, localized_languages, 1, true);
    capture("settings-failed", 0x23);
    settings(Mode::localized, {}, 0);
    capture("settings-missing", 0x20);
    constexpr std::array<std::u32string_view, help_topics> titles{U"消息语言", U"菜单语言",
                                                                  U"固件补丁", U"使用指南"};
    for (unsigned topic = 0; topic < help_topics; ++topic) {
        require(help_line_count(topic) > help_visible_lines, "Short help topic");
        Frame previous{};
        for (unsigned offset = 0; offset <= help_line_count(topic) - help_visible_lines; ++offset) {
            help(topic, offset);
            check_right(4, titles[topic]);
            capture("help-" + std::to_string(topic) + "-" + std::to_string(offset), 0x2f);
            if (offset != 0) {
                for (int y = 14; y < 46; ++y) {
                    for (int x = 0; x < 124; ++x) {
                        require(at(x, y) == previous[static_cast<std::size_t>((y + 8) * width + x)],
                                "Help scroll did not retain lines");
                    }
                }
            }
            previous = pixels;
        }
        help(topic, 1000);
        require(pixels == previous, "Help scroll exceeds end of document");
        capture("help-end-" + std::to_string(topic), 0x2f);
    }
    for (unsigned offset = 0; offset <= help_line_count(3, true) - help_visible_lines; ++offset) {
        help(3, offset, true);
        capture("portable-help-" + std::to_string(offset), 0x2f);
    }
    for (unsigned i = 0; i < 4; ++i) {
        checking(i);
        constexpr std::u32string_view label = U"预检中...";
        const int x = (width - text_width(label) + 1) / 2;
        check_text(x, 44, label.substr(0, 3 + i));
        for (int dx = text_width(label.substr(0, 3 + i)); dx < text_width(label); ++dx) {
            for (int y = 44; y < 51; ++y) {
                require(at(x + dx, y) == 0, "Unexpected animation dot");
            }
        }
        capture("preflight-" + std::to_string(i));
    }
    for (auto mode : {Mode::stock, Mode::localized}) {
        const std::string suffix = mode == Mode::stock ? "-install" : "-uninstall";
        checked(mode);
        // Assert a filled check silhouette rather than a decorative frame.
        require(at(5, 4) == 0 && at(20, 16) == 0 && at(12, 13) == 1,
                "Unexpected check icon silhouette");
        check_centered(28, mode == Mode::stock ? U"准备安装中文补丁" : U"准备卸载中文补丁");
        check_centered(40, U"请勿断电或重启");
        capture("checked" + suffix, 0x21);
        for (unsigned sector = 0; sector < 5; ++sector) {
            progress(mode, sector, 0, true);
            check_progress(sector * 18u, 0);
            check_right(36, U"准备中");
            capture("prepare" + suffix + "-" + std::to_string(sector), 0, Footer::passive);
            for (unsigned page = 0; page <= csw::ram::page_count; ++page) {
                progress(mode, sector, page);
                check_progress(sector * 18u + page * 18u / 16u, 0);
                check_phase(1);
                check_counter(36, std::to_string((sector * csw::ram::page_count + page) *
                                                 csw::ram::page_size) +
                                      "/327680 B");
                check_text(4, 3, mode == Mode::stock ? U"正在安装" : U"正在卸载");
                check_text(4, 36, U"写入中");
                capture("progress" + suffix + "-" + std::to_string(sector) + "-" +
                            std::to_string(page),
                        0, Footer::passive);
            }
        }
        // Every 32 KiB hash checkpoint plus the final complete digest.
        for (unsigned kib = 0; kib <= 2304; kib += 32) {
            verifying(mode, kib * 1024u);
            check_progress(90, kib * 90u / 2304u);
            check_phase(2);
            check_text(4, 36, U"校验中");
            check_counter(36, std::to_string(kib) + "/2304 KiB");
            capture("verifying" + suffix + "-" + std::to_string(kib), 0, Footer::passive);
        }
        finished(mode, true);
        capture("success" + suffix, 0, Footer::restart);
        finished(mode, false);
        capture("failed" + suffix, 0, Footer::warning);
    }
    // Keep the original five-sector fixtures above, then exercise every
    // descriptor size with the same UI, including the actual six-sector plans.
    home(true, Mode::stock, false, true, {0x02, 0x11, 0x0000, true}, false, false);
    capture("portable-home", 0x21);
    for (unsigned sectors = 1; sectors <= csw::portable::max_sectors; ++sectors) {
        const auto total = sectors * csw::ram::sector_size;
        const auto name = std::to_string(sectors);
        for (auto mode : {Mode::stock, Mode::localized}) {
            const auto suffix = mode == Mode::stock ? "-install" : "-uninstall";
            for (unsigned sector : {0u, sectors - 1, sectors}) {
                const auto pages = sector == sectors ? 0u : csw::ram::page_count / 2;
                const auto bytes = sector * csw::ram::sector_size + pages * csw::ram::page_size;
                progress(mode, sector, pages, false, sectors);
                const auto divisor = total < 1000000 ? 1u : 1024u;
                check_text(4, 36, U"写入中");
                check_counter(36, std::to_string(bytes / divisor) + "/" +
                                      std::to_string(total / divisor) +
                                      (divisor == 1 ? " B" : " KiB"));
                check_phase(1);
                capture("dynamic-" + name + suffix + "-" + std::to_string(sector), 0,
                        Footer::passive);
            }
            verifying(mode, csw::profile::os_size / 2, sectors);
            check_counter(36, "1152/2304 KiB");
            check_phase(2);
            capture("dynamic-verify-" + name + suffix, 0, Footer::passive);
        }
    }
    for (auto error : {Error::io, Error::firmware, Error::resource, Error::packet, Error::source,
                       Error::target}) {
        rejected(error);
        check_text(25, 7, U"检查失败");
        capture("rejected-" + std::to_string(static_cast<int>(error)), 0x20);
    }
    for (unsigned offset = 0; offset <= help_line_count(3, true, true) - help_visible_lines;
         ++offset) {
        help(3, offset, true, true);
        capture("compressed-help-" + std::to_string(offset), 0x2f);
    }
    for (auto mode : {Mode::stock, Mode::localized}) {
        const auto suffix = mode == Mode::stock ? "-install" : "-uninstall";
        checked(mode, true);
        check_text(25, 7, U"预检通过");
        capture("quick-checked" + std::string(suffix), 0x21);
        for (auto stage :
             {BackupStage::system, BackupStage::measure, BackupStage::write, BackupStage::verify}) {
            const auto label = stage == BackupStage::system    ? U"校验系统"
                               : stage == BackupStage::measure ? U"准备备份"
                               : stage == BackupStage::write   ? U"备份中"
                                                               : U"校验备份";
            const std::uint32_t total = stage == BackupStage::system    ? csw::profile::os_size
                                        : stage == BackupStage::verify  ? csw::profile::rom_size
                                        : stage == BackupStage::measure ? 393216u
                                                                        : 175346u;
            for (auto done : {0u, total / 2, total}) {
                backup_progress(mode, stage, done, total);
                check_phase(0);
                check_text(4, 3, mode == Mode::stock ? U"正在安装" : U"正在卸载");
                check_text(4, 36, label);
                const auto divisor = total < 1000000 ? 1u : 1024u;
                check_counter(36, std::to_string(done / divisor) + "/" +
                                      std::to_string(total / divisor) +
                                      (divisor == 1 ? " B" : " KiB"));
                const auto filled = done * 114u / total;
                for (unsigned col = 0; col < 114; ++col) {
                    for (int y = 47; y <= 50; ++y) {
                        const bool solid =
                            stage == BackupStage::system || stage == BackupStage::verify;
                        const bool ink =
                            col < filled && (solid || (static_cast<unsigned>(y) + col) % 2 == 0);
                        require(at(6 + static_cast<int>(col), y) == static_cast<unsigned>(ink),
                                "Incorrect backup progress fill");
                    }
                }
                capture("backup-" + std::to_string(static_cast<int>(stage)) + suffix + "-" +
                            std::to_string(done),
                        0, Footer::passive);
            }
        }
    }
    rejected(Error::io, true);
    check_centered(28, U"文件读写错误");
    capture("compressed-io-rejected", 0x20);
    rejected(Error::source, true);
    check_centered(40, U"ZHBACKUP.BIN");
    capture("compressed-rejected", 0x20);
    for (auto error : {Error::io, Error::firmware, Error::resource, Error::packet, Error::source,
                       Error::target}) {
        rejected(error, true);
        capture("compressed-all-rejected-" + std::to_string(static_cast<int>(error)), 0x20);
    }
    unsupported();
    capture("unsupported", 0x20);
    unarmed();
    capture("unarmed", 0x20);
    hardware_rejected();
    capture("hardware-rejected", 0x20);
    std::cout << "All installer UI layouts and progress states passed\n";
}
