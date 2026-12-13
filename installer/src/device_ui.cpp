// SPDX-License-Identifier: GPL-3.0-only
#include "csw/device_ui.hpp"
#include "csw/ram_worker.hpp"
#include "csw/portable.hpp"
#include "ui_glyphs.hpp"

#include <gint/display.h>

#include <algorithm>
#include <array>
#ifdef CSW_UI_LAYOUT_TEST
#include <cstdlib>
#endif
#include <iterator>
#include <string_view>

namespace csw::ui {
namespace {
constexpr int screen_width = 128;
constexpr int footer_y = 56;
static_assert(ram::sector_size == 65536);

// Small, fixed-width Latin glyphs for version labels, filenames and counters.
// Chinese text uses the existing Fusion Pixel 7x7 subset.
struct LatinGlyph {
    char32_t character;
    std::array<std::uint8_t, 7> rows;
};
constexpr LatinGlyph latin[] = {
    {U'0', {14, 17, 19, 21, 25, 17, 14}}, {U'1', {4, 12, 4, 4, 4, 4, 14}},
    {U'2', {14, 17, 1, 2, 4, 8, 31}},     {U'3', {30, 1, 1, 14, 1, 1, 30}},
    {U'4', {2, 6, 10, 18, 31, 2, 2}},     {U'5', {31, 16, 16, 30, 1, 1, 30}},
    {U'6', {14, 16, 16, 30, 17, 17, 14}}, {U'7', {31, 1, 2, 4, 8, 8, 8}},
    {U'8', {14, 17, 17, 14, 17, 17, 14}}, {U'9', {14, 17, 17, 15, 1, 1, 14}},
    {U'A', {14, 17, 17, 31, 17, 17, 17}}, {U'B', {30, 17, 17, 30, 17, 17, 30}},
    {U'C', {14, 17, 16, 16, 16, 17, 14}}, {U'E', {31, 16, 16, 30, 16, 16, 31}},
    {U'G', {14, 17, 16, 23, 17, 17, 14}}, {U'H', {17, 17, 17, 31, 17, 17, 17}},
    {U'I', {14, 4, 4, 4, 4, 4, 14}},      {U'L', {16, 16, 16, 16, 16, 16, 31}},
    {U'M', {17, 27, 21, 21, 17, 17, 17}}, {U'N', {17, 25, 21, 19, 17, 17, 17}},
    {U'O', {14, 17, 17, 17, 17, 17, 14}}, {U'P', {30, 17, 17, 30, 16, 16, 16}},
    {U'S', {15, 16, 16, 14, 1, 1, 30}},   {U'U', {17, 17, 17, 17, 17, 17, 14}},
    {U'W', {17, 17, 17, 21, 21, 27, 17}}, {U'Z', {31, 1, 2, 4, 8, 16, 31}},
    {U'-', {0, 0, 0, 14, 0, 0, 0}},       {U'.', {0, 0, 0, 0, 0, 4, 4}},
    {U'/', {1, 1, 2, 4, 8, 16, 16}},      {U'_', {0, 0, 0, 0, 0, 0, 31}},
    {U'R', {30, 17, 17, 30, 20, 18, 17}}, {U'K', {17, 18, 20, 24, 20, 18, 17}},
    {U'T', {31, 4, 4, 4, 4, 4, 4}},       {U'X', {17, 17, 10, 4, 10, 17, 17}},
    {U'[', {14, 8, 8, 8, 8, 8, 14}},      {U']', {14, 2, 2, 2, 2, 2, 14}},
    {U'F', {31, 16, 16, 30, 16, 16, 16}}, {U'D', {28, 18, 17, 17, 17, 18, 28}},
    {U'Y', {17, 17, 10, 4, 4, 4, 4}},     {U'f', {6, 8, 8, 30, 8, 8, 8}},
    {U'x', {0, 0, 17, 10, 4, 10, 17}},    {U'i', {4, 0, 12, 4, 4, 4, 14}},
    {U'h', {16, 16, 22, 25, 17, 17, 17}}, {U'n', {0, 0, 22, 25, 17, 17, 17}},
    {U'e', {0, 0, 14, 17, 31, 16, 14}},   {U's', {0, 0, 15, 16, 14, 1, 30}},
    {U'g', {0, 0, 15, 17, 15, 1, 14}},    {U'l', {12, 4, 4, 4, 4, 4, 14}},
};

int width(std::u32string_view value) {
    int result = 0;
    for (const auto ch : value) {
        result += ch == U' ' ? 4 : ch < 128 ? 6 : 8;
    }
    return result;
}

// Native-size 7x7 Chinese and 5x7 Latin glyphs; no doubled text.
void text(int x, int y, std::u32string_view value, color_t color = C_BLACK) {
#ifdef CSW_UI_LAYOUT_TEST
    if (x < 0 || x + width(value) > screen_width || y < 0 || y + 7 > 64) {
        std::abort();
    }
#endif
    for (const auto ch : value) {
        if (ch == U' ') {
            x += 4;
            continue;
        }
        const auto n = ch < 128 ? 6 : 8;
        if (x < 0 || x + n > screen_width || y < 0 || y + 7 > 64) {
            return;
        }
        if (ch < 128) {
            const auto* it = std::find_if(std::begin(latin), std::end(latin),
                                          [ch](const auto& g) { return g.character == ch; });
            if (it != std::end(latin)) {
                for (int row = 0; row < 7; ++row) {
                    for (int col = 0; col < 5; ++col) {
                        if ((it->rows[static_cast<std::size_t>(row)] & (16u >> col)) != 0) {
                            dpixel(x + col, y + row, color);
                        }
                    }
                }
            } else {
#ifdef CSW_UI_LAYOUT_TEST
                std::abort();
#endif
                drect(x, y, x + 4, y + 6, color);
            }
        } else {
            const auto it = std::find_if(glyphs.begin(), glyphs.end(),
                                         [ch](const auto& g) { return g.character == ch; });
            if (it == glyphs.end()) {
#ifdef CSW_UI_LAYOUT_TEST
                std::abort();
#endif
                drect(x, y, x + 6, y + 6, color);
            } else {
                for (int row = 0; row < 7; ++row) {
                    for (int col = 0; col < 7; ++col) {
                        if ((it->rows[static_cast<std::size_t>(row)] & (0x80u >> col)) != 0) {
                            dpixel(x + col, y + row, color);
                        }
                    }
                }
            }
        }
        x += n;
    }
}

void centered(int y, std::u32string_view value, color_t color = C_BLACK) {
    text((screen_width - width(value) + 1) / 2, y, value, color);
}

void right(int y, std::u32string_view value) {
    text(124 - width(value), y, value);
}

void divider(int y) {
    drect(4, y, 123, y, C_BLACK);
}

void outline(int x, int y, int w, int h) {
    drect(x + 1, y, x + w - 2, y, C_BLACK);
    drect(x + 1, y + h - 1, x + w - 2, y + h - 1, C_BLACK);
    drect(x, y + 1, x, y + h - 2, C_BLACK);
    drect(x + w - 1, y + 1, x + w - 1, y + h - 2, C_BLACK);
}

// Status icons, rather than enlarged text, establish the visual hierarchy.
void checkmark(int x, int y, color_t color) {
    constexpr std::array<int, 7> rows{2, 3, 4, 3, 2, 1, 0};
    for (int i = 0; i < 7; ++i) {
        dpixel(x + i, y + rows[static_cast<std::size_t>(i)], color);
    }
}

void bold_check(int x, int y) {
    // Original compact 16x13 check silhouette, with a heavier rising stroke.
    constexpr std::array<std::uint16_t, 13> mask{0x0003, 0x0007, 0x000f, 0x001e, 0x003c,
                                                 0xc078, 0xe0f0, 0xf1e0, 0x7fc0, 0x3f80,
                                                 0x1f00, 0x0e00, 0x0400};
    for (int row = 0; row < 13; ++row) {
        for (int col = 0; col < 16; ++col) {
            if ((mask[static_cast<std::size_t>(row)] & (0x8000u >> col)) != 0) {
                dpixel(x + col, y + row, C_BLACK);
            }
        }
    }
}

void brand() {
    drect(4, 4, 19, 19, C_BLACK);
    text(9, 9, U"中", C_WHITE);
}

// Filled/checkmarked = finished, outlined with dot = active, empty = pending.
void step(int cx, int y, unsigned state) {
    outline(cx - 4, y, 9, 9);
    if (state == 2) {
        drect(cx - 3, y + 1, cx + 3, y + 7, C_BLACK);
        checkmark(cx - 3, y + 2, C_WHITE);
    } else if (state == 1) {
        drect(cx - 1, y + 3, cx + 1, y + 5, C_BLACK);
    }
}

void phase(unsigned active) {
    constexpr std::array<int, 3> centers{16, 64, 112};
    constexpr std::array<std::u32string_view, 3> labels{U"检查", U"写入", U"校验"};
    for (unsigned i = 0; i < centers.size(); ++i) {
        const int x = centers[i];
        if (i + 1 < centers.size()) {
            if (i < active) {
                drect(x + 5, 18, centers[i + 1] - 5, 18, C_BLACK);
            } else {
                for (int dot = x + 6; dot < centers[i + 1] - 4; dot += 3) {
                    dpixel(dot, 18, C_BLACK);
                }
            }
        }
        step(x, 14, i < active ? 2u : i == active ? 1u : 0u);
        text(x - width(labels[i]) / 2, 25, labels[i]);
    }
}

void warning(int x, int y) {
    // A 15x13 pictogram, shared only by warning/error panels.
    for (int row = 0; row < 13; ++row) {
        const int half = row * 7 / 12;
        drect(x + 7 - half, y + row, x + 7 + half, y + row, C_BLACK);
    }
    drect(x + 7, y + 4, x + 7, y + 8, C_WHITE);
    dpixel(x + 7, y + 10, C_WHITE);
}

// This band is a passive instruction, never a softkey or a restart action.
void instruction(std::u32string_view value) {
    drect(0, 54, 127, 63, C_BLACK);
    centered(56, value, C_WHITE);
}

void error_title(std::u32string_view title) {
    warning(5, 4);
    text(25, 7, title);
    drect(5, 20, 122, 20, C_BLACK);
}

// Stock CASIOWIN menu slots: x=2+21*n, 19 pixels wide, y=56..63.
void key(unsigned index, std::u32string_view value) {
    const int x = static_cast<int>(index * 21u) + 2;
    constexpr int w = 19;
    drect(x, footer_y, x + w - 1, 63, C_BLACK);
    text(x + (w - width(value) + 1) / 2, footer_y + 1, value, C_WHITE);
}

void status_icon(int x, int y, bool compatible) {
    if (compatible) {
        checkmark(x, y + 1, C_BLACK);
    } else {
        for (int i = 0; i < 7; ++i) {
            dpixel(x + i, y + i, C_BLACK);
            dpixel(x + 6 - i, y + i, C_BLACK);
        }
    }
}

void status_field(int y, std::u32string_view label, std::u32string_view value, bool compatible) {
    text(4, y, label);
    text(112 - width(value), y, value);
    status_icon(117, y, compatible);
}

void magnifier() {
    // Two-pixel stroke, drawn at native LCD resolution.
    for (int y = -10; y <= 10; ++y) {
        for (int x = -10; x <= 10; ++x) {
            const int radius = x * x + y * y;
            if (radius >= 72 && radius <= 108) {
                dpixel(61 + x, 19 + y, C_BLACK);
            }
        }
    }
    for (int i = 0; i < 9; ++i) {
        drect(68 + i, 26 + i, 70 + i, 28 + i, C_BLACK);
    }
}

void failure_title() {
    error_title(U"检查失败");
}

std::u32string_view action(Mode mode) {
    return mode == Mode::stock ? U"正在安装" : U"正在卸载";
}

// Retain the original 120-pixel bar, including the exact five-sector raster.
// For large plans group progress into at most 12 visible cells rather than
// draw unreadable one-pixel segments. Counters always use the real total.
constexpr unsigned bar_width = 120;
constexpr unsigned max_segments = 12;
unsigned segments(unsigned sectors) {
    return std::min(sectors, max_segments);
}
unsigned bar_columns(unsigned sectors) {
    const auto cells = segments(sectors);
    return cells == 0 ? 0 : bar_width - 6u * cells;
}
void progress_bar(unsigned sectors, unsigned written, unsigned hashed) {
    const auto cells = segments(sectors);
    unsigned position = 0;
    for (unsigned i = 0; i < cells; ++i) {
        const auto begin = i * bar_width / cells;
        const auto end = (i + 1) * bar_width / cells;
        const auto w = end - begin - 2;
        const int x = 4 + static_cast<int>(begin);
        outline(x, 45, static_cast<int>(w), 8);
        for (unsigned col = 0; col < w - 4; ++col, ++position) {
            for (int y = 47; y <= 50; ++y) {
                if (position < hashed ||
                    (position < written && (static_cast<unsigned>(y) + col) % 2u == 0)) {
                    dpixel(x + 2 + static_cast<int>(col), y, C_BLACK);
                }
            }
        }
    }
}

std::uint32_t write_bytes(unsigned sector, unsigned pages, unsigned sectors) {
    return std::min(std::min(sector, sectors) * ram::page_count +
                        std::min<unsigned>(pages, ram::page_count),
                    sectors * ram::page_count) *
           ram::page_size;
}

void counter(std::uint32_t value, std::uint32_t total, std::u32string_view unit) {
    std::array<char32_t, 24> buffer{};
    auto pos = buffer.size() - unit.size();
    std::copy(unit.begin(), unit.end(), buffer.begin() + static_cast<std::ptrdiff_t>(pos));
    const auto digits = [&](std::uint32_t number) {
        do {
            buffer[--pos] = U'0' + number % 10u;
            number /= 10u;
        } while (number != 0);
    };
    digits(total);
    buffer[--pos] = U'/';
    digits(value);
    right(36, {buffer.data() + pos, buffer.size() - pos});
}

} // namespace

void home(bool virtual_only, Mode mode, bool sh3, bool hardware_supported, OsVersion version,
          bool restart_required, bool settings_available) {
    dclear(C_WHITE);
    brand();
    text(26, 4, U"fx-9860G 系列");
    text(26, 14, U"简体中文汉化管理器");
    if (virtual_only) {
        // Preserve the simulation-only distinction without crowding the title.
        right(4, U"模拟");
    }
    divider(23);
    // Known endpoint hashes establish the exact version even if a read-only
    // query failed; unknown endpoints may report a version but are not admitted.
    if (!version.valid && mode != Mode::unknown && settings_available) {
        version = {0x02, 0x05, 0x0201, true};
    }
    std::array<char32_t, 10> number{};
    const auto digit = [&version](unsigned value) {
        if (value > 9) {
            version.valid = false;
        }
        return U'0' + value;
    };
    number = {digit(version.major >> 4u),
              digit(version.major & 15u),
              U'.',
              digit(version.minor >> 4u),
              digit(version.minor & 15u),
              U'.',
              digit(version.release >> 12u),
              digit((version.release >> 8u) & 15u),
              digit((version.release >> 4u) & 15u),
              digit(version.release & 15u)};
    status_field(26, U"OS",
                 version.valid ? std::u32string_view(number.data(), number.size()) : U"未知",
                 mode != Mode::unknown);
    status_field(35, U"CPU", sh3 ? U"SH3" : U"SH4A", hardware_supported);
    const auto status = restart_required          ? U"需要重启"
                        : mode == Mode::stock     ? U"未安装"
                        : mode == Mode::localized ? U"已安装"
                                                  : U"未知";
    text(4, 44, U"状态");
    text(112 - width(status), 44, status);
    if (restart_required) {
        outline(117, 44, 7, 7);
        drect(120, 45, 120, 47, C_BLACK);
        dpixel(120, 49, C_BLACK);
    } else if (mode == Mode::stock) {
        outline(117, 44, 7, 7);
    } else {
        status_icon(117, 44, mode == Mode::localized);
    }
    if (restart_required) {
        instruction(U"按机背 RESTART");
    } else {
        if (hardware_supported && mode != Mode::unknown) {
            key(0, mode == Mode::stock ? U"安装" : U"卸载");
            if (settings_available) {
                key(1, U"设置");
            }
        }
        key(5, U"帮助");
    }
    dupdate();
}

void checking(unsigned frame) {
    dclear(C_WHITE);
    magnifier();
    constexpr std::u32string_view label = U"预检中...";
    // Keep the text anchor fixed while the ellipsis advances.
    text((screen_width - width(label) + 1) / 2, 44, label.substr(0, 3u + frame % 4u));
    dupdate();
}

void checked(Mode mode, bool quick) {
    dclear(C_WHITE);
    bold_check(5, 4);
    text(25, 7, quick ? U"预检通过" : U"检查通过");
    divider(20);
    centered(28, mode == Mode::stock ? U"准备安装中文补丁" : U"准备卸载中文补丁");
    centered(40, U"请勿断电或重启");
    key(0, U"确认");
    key(5, U"取消");
    dupdate();
}

void backup_progress(Mode mode, BackupStage stage, std::uint32_t done, std::uint32_t total) {
    dclear(C_WHITE);
    text(4, 3, action(mode));
    phase(0);
    const auto label = stage == BackupStage::system    ? U"校验系统"
                       : stage == BackupStage::measure ? U"准备备份"
                       : stage == BackupStage::write   ? U"备份中"
                                                       : U"校验备份";
    text(4, 36, label);
    done = std::min(done, total);
    // Keep exact byte counts for small files; all scan totals are page-aligned.
    if (total < 1000000)
        counter(done, total, U" B");
    else
        counter(done / 1024u, total / 1024u, U" KiB");
    const auto columns = total == 0 ? 0u : done * bar_columns(1) / total;
    progress_bar(1, columns,
                 stage == BackupStage::verify || stage == BackupStage::system ? columns : 0);
    centered(56, U"请勿断电或重启");
    dupdate();
}

void progress(Mode mode, unsigned sector, unsigned completed_pages, bool preparing,
              unsigned sectors) {
    dclear(C_WHITE);
    text(4, 3, action(mode));
    phase(1);
    text(4, 36, U"写入中");
    const auto count = std::min<unsigned>(sectors, portable::max_sectors);
    const auto bytes = write_bytes(sector, completed_pages, count);
    const auto total = count * ram::sector_size;
    if (preparing) {
        right(36, U"准备中");
    } else if (total < 1000000) {
        counter(bytes, total, U" B");
    } else {
        // Every reported write boundary is a 4 KiB page. The conversion is
        // exact and keeps the label clear even at the largest supported plan.
        counter(bytes / 1024u, total / 1024u, U" KiB");
    }
    progress_bar(count, total == 0 ? 0 : bytes * bar_columns(count) / total, 0);
    centered(56, U"请勿断电或重启");
    dupdate();
}

void verifying(Mode mode, std::uint32_t hashed_bytes, unsigned sectors) {
    dclear(C_WHITE);
    text(4, 3, action(mode));
    phase(2);
    text(4, 36, U"校验中");
    const auto bytes = std::min(hashed_bytes, profile::os_size);
    const auto count = std::min<unsigned>(sectors, portable::max_sectors);
    const auto columns = bar_columns(count);
    counter(bytes / 1024u, profile::os_size / 1024u, U" KiB");
    progress_bar(count, columns, bytes * columns / profile::os_size);
    centered(56, U"请勿断电或重启");
    dupdate();
}

void finished(Mode mode, bool success) {
    dclear(C_WHITE);
    if (success) {
        bold_check(56, 5);
        centered(24, mode == Mode::stock ? U"安装完成" : U"卸载完成");
        centered(34, U"系统校验通过");
        if (mode == Mode::stock) {
            centered(45, U"重启后选择中文");
        }
        instruction(U"按机背 RESTART");
    } else {
        error_title(U"写入停止");
        centered(28, U"系统可能不完整");
        centered(40, U"请保存备份");
        instruction(U"请勿断电或重启");
    }
    dupdate();
}

namespace {
std::u32string_view language_name(Language language) {
    switch (language) {
    case Language::english:
        return U"English";
    case Language::chinese:
        return U"简体中文";
    case Language::other:
        return U"其他";
    default:
        return U"未知";
    }
}

// Wrap text by glyph advance at compile time. Keep ASCII tokens together
// when they fit, and avoid beginning a line with Chinese closing punctuation.
struct HelpDocument {
    std::array<std::u32string_view, 64> lines{};
    unsigned count{};
};

constexpr int help_width = 120;
constexpr int advance(char32_t ch) {
    return ch == U' ' ? 4 : ch < 128 ? 6 : 8;
}

constexpr bool ascii_token(char32_t ch) {
    return ch < 128 && ch != U' ';
}

constexpr bool closing(char32_t ch) {
    return ch == U'。' || ch == U'，' || ch == U'、' || ch == U'！' || ch == U'？';
}

template <std::size_t N>
consteval HelpDocument wrap_help(const std::array<std::u32string_view, N>& paragraphs) {
    HelpDocument result;
    for (auto paragraph : paragraphs) {
        while (!paragraph.empty()) {
            unsigned count = 0;
            int used = 0;
            while (count < paragraph.size() && used + advance(paragraph[count]) <= help_width) {
                used += advance(paragraph[count++]);
            }
            if (count < paragraph.size() && count != 0) {
                if (ascii_token(paragraph[count - 1]) && ascii_token(paragraph[count])) {
                    auto split = count;
                    while (split != 0 && ascii_token(paragraph[split - 1])) {
                        --split;
                    }
                    if (split != 0) {
                        count = split;
                    }
                } else if (closing(paragraph[count]) && count > 1) {
                    --count;
                }
            }
            auto line = paragraph.substr(0, count);
            while (!line.empty() && line.back() == U' ') {
                line.remove_suffix(1);
            }
            result.lines[result.count++] = line;
            paragraph.remove_prefix(count);
            while (!paragraph.empty() && paragraph.front() == U' ') {
                paragraph.remove_prefix(1);
            }
        }
    }
    return result;
}

constexpr auto message_help = wrap_help(std::array<std::u32string_view, 6>{
    U"G1L 是消息语言资源。它保存原厂应用中的提示、错误消息及部分对话框。",
    U"本项目的中文字形和帮助文档也存放在该文件内。",
    U"文件名 ZH_CN.G1L",
    U"安装补丁后，进入设置，选择消息语言为简体中文。",
    U"只修改消息语言不会改变底部功能键的菜单语言。",
    U"缺少资源时请重新传入。",
});
constexpr auto menu_help = wrap_help(std::array<std::u32string_view, 6>{
    U"G1N 是功能菜单资源。屏幕底部六个功能键的文字和图标由它提供。",
    U"文件名 ZH_MENU.G1N",
    U"安装后在设置中选择菜单语言为简体中文。",
    U"该选项独立于消息语言。",
    U"公式、变量及程序命令仍使用原厂规定的符号。",
    U"卸载前恢复英文菜单。",
});
constexpr auto patch_help = wrap_help(std::array<std::u32string_view, 6>{
    U"系统补丁修改原厂系统，提供内置文字、主菜单及动态字段的中文绘制。",
    U"不会修改引导代码或用户存储区。设备识别码和引导代码不作为安装限制。",
    U"预检核对系统代码和资源，确认各区的数据来源。",
    U"写入后逐页回读，再校验完整系统，确认补丁正确。",
    U"点阵表示已写入并回读，纯黑表示最终校验进度。",
    U"校验通过才可重启。不同版本需要适用补丁。",
});
constexpr auto usage_help = wrap_help(std::array<std::u32string_view, 8>{
    U"先保存电脑端完整备份。传入管理器、G1L、G1N 和 ZH_PAGE.BIN。",
    U"选择安装并通过预检，确认后请勿断电或重启。",
    U"完成时按机背 RESTART。",
    U"再次进入管理器的设置，分别选择两项中文语言。",
    U"如需卸载，先切换两项语言为英文，再选卸载。",
    U"完成并重启后可删除 G1L 和 G1N 资源。",
    U"请保留恢复文件和备份。",
    U"写入失败时不要断电，保留备份并检查原因。",
});

constexpr auto portable_usage_help = wrap_help(std::array<std::u32string_view, 8>{
    U"模拟测试。先保存电脑端完整备份。",
    U"传入管理器、G1L、G1N、ZH_PAGE.BIN 和 ZH_PLAN.BIN。",
    U"选择安装并通过预检，确认后请勿断电或重启。",
    U"完成时按机背 RESTART。",
    U"重启后在原厂系统的语言设置中选择两项中文语言。",
    U"如需卸载，先切换两项语言为英文，再选卸载。",
    U"请保留恢复文件和备份。",
    U"写入失败时不要断电，保留备份并检查原因。",
});

constexpr auto compressed_usage_help = wrap_help(std::array<std::u32string_view, 12>{
    U"模拟测试。先保存电脑端完整备份。",
    U"传入管理器、ZH_PATCH.BIN、G1L 和 G1N。",
    U"确认后生成或校验本机 ZHBACKUP.BIN。",
    U"空间不足时停止。取消时不写入备份。",
    U"确认后请勿断电或重启。完成时按机背 RESTART。",
    U"重启并确认汉化正常后，管理器、补丁、备份可保存到电脑或 SD 卡，再删除本机文件。",
    U"请保留完整备份。",
    U"使用汉化时请保留 G1L 和 G1N 在原位置。",
    U"再次安装或卸载前，将管理器、补丁和备份传回存储根目录。",
    U"先切换两项语言为英文，再选卸载。",
    U"卸载成功并重启后可删除汉化文件。",
    U"写入失败时不要断电，保留备份并检查原因。",
});
std::span<const std::u32string_view> help_lines(unsigned topic, bool portable, bool compressed) {
    switch (topic) {
    case 0:
        return std::span(message_help.lines).first(message_help.count);
    case 1:
        return std::span(menu_help.lines).first(menu_help.count);
    case 2:
        return std::span(patch_help.lines).first(patch_help.count);
    default:
        if (compressed)
            return std::span(compressed_usage_help.lines).first(compressed_usage_help.count);
        return portable ? std::span(portable_usage_help.lines).first(portable_usage_help.count)
                        : std::span(usage_help.lines).first(usage_help.count);
    }
}
} // namespace

void settings(Mode mode, const Languages& languages, unsigned selected, bool failed) {
    dclear(C_WHITE);
    text(4, 4, U"语言设置");
    divider(15);
    selected = std::min(selected, 1u);
    constexpr std::array<std::u32string_view, 2> labels{U"消息语言", U"菜单语言"};
    for (unsigned i = 0; i < labels.size(); ++i) {
        const int y = 21 + static_cast<int>(i) * 14;
        const bool focus = i == selected;
        const auto color = focus ? C_WHITE : C_BLACK;
        if (focus) {
            drect(4, y - 2, 123, y + 9, C_BLACK);
        }
        text(8, y, labels[i], color);
        const auto value = language_name(languages.rows[i].current);
        text(120 - width(value), y, value, color);
    }
    if (failed) {
        centered(46, U"切换失败");
    }
    if (mode == Mode::localized && languages.rows[selected].chinese_available) {
        key(0, U"中文");
    }
    if (languages.rows[selected].english_available) {
        key(1, U"英文");
    }
    key(5, U"返回");
    dupdate();
}

unsigned help_line_count(unsigned topic, bool portable, bool compressed) {
    return static_cast<unsigned>(
        help_lines(std::min(topic, help_topics - 1), portable, compressed).size());
}

void help(unsigned topic, unsigned offset, bool portable, bool compressed) {
    dclear(C_WHITE);
    topic = std::min(topic, help_topics - 1);
    text(4, 4, U"汉化帮助");
    constexpr std::array<std::u32string_view, help_topics> titles{U"消息语言", U"菜单语言",
                                                                  U"固件补丁", U"使用指南"};
    constexpr std::array<std::u32string_view, help_topics> tabs{U"消息", U"菜单", U"补丁", U"使用"};
    right(4, titles[topic]);
    divider(12);
    const auto lines = help_lines(topic, portable, compressed);
    const auto max_offset = lines.size() > help_visible_lines
                                ? static_cast<unsigned>(lines.size()) - help_visible_lines
                                : 0u;
    offset = std::min(offset, max_offset);
    for (unsigned i = 0; i < help_visible_lines && offset + i < lines.size(); ++i) {
        text(4, 14 + static_cast<int>(i) * 8, lines[offset + i]);
    }
    // A narrow track and thumb communicate that UP/DOWN scroll the document.
    constexpr int track = 39;
    const auto thumb = std::min(track, static_cast<int>(help_visible_lines * track / lines.size()));
    const auto top = max_offset == 0 ? 14
                                     : 14 + static_cast<int>(offset) * (track - thumb) /
                                                static_cast<int>(max_offset);
    for (int y = 14; y < 14 + track; y += 2) {
        dpixel(126, y, C_BLACK);
    }
    drect(125, top, 127, top + thumb - 1, C_BLACK);
    for (unsigned i = 0; i < help_topics; ++i) {
        key(i, tabs[i]);
    }
    key(5, U"返回");
    dupdate();
}

void rejected(Error error, bool compressed) {
    dclear(C_WHITE);
    failure_title();
    switch (error) {
    case Error::firmware:
        centered(28, U"系统不匹配");
        centered(40, U"无适用系统补丁");
        break;
    case Error::resource:
        centered(24, U"语言文件不匹配");
        centered(34, U"ZH_CN.G1L");
        centered(44, U"ZH_MENU.G1N");
        break;
    case Error::io:
        centered(28, compressed ? U"文件读写错误" : U"文件读取错误");
        centered(40, U"检查存储空间");
        break;
    case Error::source:
        centered(28, U"备份不匹配");
        centered(40, compressed ? U"ZHBACKUP.BIN" : U"ZH_PAGE.BIN");
        break;
    default:
        centered(28, U"备份校验失败");
        centered(40, compressed ? U"ZHBACKUP.BIN" : U"ZH_PAGE.BIN");
        break;
    }
    key(5, U"返回");
    dupdate();
}

void unsupported() {
    dclear(C_WHITE);
    failure_title();
    centered(28, U"不支持本机");
    centered(40, U"机型不匹配");
    key(5, U"返回");
    dupdate();
}

void unarmed() {
    dclear(C_WHITE);
    failure_title();
    centered(28, U"写入未启用");
    centered(40, U"仅供模拟测试");
    key(5, U"返回");
    dupdate();
}

void hardware_rejected() {
    dclear(C_WHITE);
    failure_title();
    centered(28, U"本机检查失败");
    centered(40, U"芯片或看门狗");
    key(5, U"返回");
    dupdate();
}
} // namespace csw::ui
