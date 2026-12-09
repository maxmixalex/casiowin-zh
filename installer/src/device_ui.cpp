// SPDX-License-Identifier: GPL-3.0-only
#include "csw/device_ui.hpp"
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
constexpr unsigned sector_count = static_cast<unsigned>(profile::install_order.size());
static_assert(sector_count == 5);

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
};

int width(std::u32string_view value) {
    int result = 0;
    for (const auto ch : value) {
        result += ch == U' ' ? 4 : ch < 128 ? 6 : 8;
    }
    return result;
}

// Scale the same audited bitmap glyphs for emphasis, not a second font.
void text(int x, int y, std::u32string_view value, color_t color = C_BLACK, int scale = 1) {
#ifdef CSW_UI_LAYOUT_TEST
    if (scale < 1 || scale > 2 || x < 0 || x + width(value) * scale > screen_width || y < 0 ||
        y + 7 * scale > 64) {
        std::abort();
    }
#endif
    const auto dot = [scale, color](int px, int py) {
        if (scale == 1) {
            dpixel(px, py, color);
        } else {
            drect(px, py, px + scale - 1, py + scale - 1, color);
        }
    };
    for (const auto ch : value) {
        if (ch == U' ') {
            x += 4 * scale;
            continue;
        }
        const auto n = (ch < 128 ? 6 : 8) * scale;
        if (x < 0 || x + n > screen_width || y < 0 || y + 7 * scale > 64) {
            return;
        }
        if (ch < 128) {
            const auto* it = std::find_if(std::begin(latin), std::end(latin),
                                          [ch](const auto& g) { return g.character == ch; });
            if (it != std::end(latin)) {
                for (int row = 0; row < 7; ++row) {
                    for (int col = 0; col < 5; ++col) {
                        if ((it->rows[static_cast<std::size_t>(row)] & (16u >> col)) != 0) {
                            dot(x + col * scale, y + row * scale);
                        }
                    }
                }
            } else {
#ifdef CSW_UI_LAYOUT_TEST
                std::abort();
#endif
                drect(x, y, x + 5 * scale - 1, y + 7 * scale - 1, color);
            }
        } else {
            const auto it = std::find_if(glyphs.begin(), glyphs.end(),
                                         [ch](const auto& g) { return g.character == ch; });
            if (it == glyphs.end()) {
#ifdef CSW_UI_LAYOUT_TEST
                std::abort();
#endif
                drect(x, y, x + 7 * scale - 1, y + 7 * scale - 1, color);
            } else {
                for (int row = 0; row < 7; ++row) {
                    for (int col = 0; col < 7; ++col) {
                        if ((it->rows[static_cast<std::size_t>(row)] & (0x80u >> col)) != 0) {
                            dot(x + col * scale, y + row * scale);
                        }
                    }
                }
            }
        }
        x += n;
    }
}

void centered(int y, std::u32string_view value, int scale = 1, color_t color = C_BLACK) {
    text((screen_width - width(value) * scale + 1) / 2, y, value, color, scale);
}

void outline(int x, int y, int w, int h) {
    drect(x + 1, y, x + w - 2, y, C_BLACK);
    drect(x + 1, y + h - 1, x + w - 2, y + h - 1, C_BLACK);
    drect(x, y + 1, x, y + h - 2, C_BLACK);
    drect(x + w - 1, y + 1, x + w - 1, y + h - 2, C_BLACK);
}

// Each screen has its own visual hierarchy. There is no shared title bar.
void checkmark(int x, int y, color_t color, int scale = 1) {
    constexpr std::array<int, 7> rows{2, 3, 4, 3, 2, 1, 0};
    for (int i = 0; i < 7; ++i) {
        const int px = x + i * scale;
        const int py = y + rows[static_cast<std::size_t>(i)] * scale;
        drect(px, py, px + scale - 1, py + scale - 1, color);
    }
}

void disk(int cx, int cy, int radius, color_t color) {
    for (int y = -radius; y <= radius; ++y) {
        int x = radius;
        while (x * x + y * y > radius * radius) {
            --x;
        }
        drect(cx - x, cy + y, cx + x, cy + y, color);
    }
}

void magnifier() {
    disk(61, 16, 9, C_BLACK);
    disk(61, 16, 7, C_WHITE);
    for (int i = 0; i < 7; ++i) {
        drect(67 + i, 22 + i, 69 + i, 23 + i, C_BLACK);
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

void arrow() {
    drect(56, 30, 69, 31, C_BLACK);
    for (int i = 0; i < 5; ++i) {
        drect(65 + i, 26 + i, 65 + i, 35 - i, C_BLACK);
    }
}

void version_card(int x, std::u32string_view label, bool destination) {
    outline(x, 20, 44, 22);
    if (destination) {
        drect(x + 2, 22, x + 41, 39, C_BLACK);
    }
    text(x + (44 - width(label) * 2 + 1) / 2, 24, label, destination ? C_WHITE : C_BLACK, 2);
}

// This band is a passive instruction, never a softkey or a restart action.
void instruction(std::u32string_view value) {
    drect(0, 54, 127, 63, C_BLACK);
    centered(56, value, 1, C_WHITE);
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

void home_keys() {
    key(0, U"开始");
    key(1, U"检查");
    key(5, U"退出");
}

void retry_keys() {
    key(1, U"重试");
    key(5, U"退出");
}

std::u32string_view action(Mode mode) {
    return mode == Mode::stock ? U"安装中文" : U"还原原版";
}

void progress_bar(unsigned completed) {
    completed = std::min(completed, sector_count);
    // Each segment is filled only after the verified sector worker returns.
    for (unsigned i = 0; i < sector_count; ++i) {
        const int x = 4 + static_cast<int>(i * 24u);
        outline(x, 45, 22, 8);
        if (i < completed) {
            drect(x + 2, 47, x + 19, 50, C_BLACK);
        }
    }
}

} // namespace

void home(bool virtual_only) {
    dclear(C_WHITE);
    centered(4, U"CASIOWIN");
    drect(20, 7, 32, 7, C_BLACK);
    drect(95, 7, 107, 7, C_BLACK);
    centered(17, U"简体中文", 2);
    centered(35, U"02.05.0201");
    centered(46, virtual_only ? U"仅供模拟测试" : U"请备份数据");
    home_keys();
    dupdate();
}

void checking(CheckStage stage) {
    dclear(C_WHITE);
    magnifier();
    switch (stage) {
    case CheckStage::files:
        centered(37, U"检查文件");
        break;
    case CheckStage::simulation:
        centered(37, U"模拟写入");
        break;
    case CheckStage::recheck:
        centered(37, U"再次检查");
        break;
    }
    dupdate();
}

void confirm(Mode mode, bool virtual_only) {
    dclear(C_WHITE);
    centered(5, action(mode), 2);
    outline(4, 25, 120, 26);
    warning(9, 31);
    text(30, 29, virtual_only ? U"仅供模拟测试" : U"确认电量充足");
    text(30, 40, U"请勿断电或重启");
    key(0, U"确认");
    key(5, U"取消");
    dupdate();
}

void checked(Mode mode) {
    dclear(C_WHITE);
    checkmark(40, 6, C_BLACK);
    text(51, 5, U"检查通过");
    const bool install = mode == Mode::stock;
    version_card(7, install ? U"原版" : U"中文", false);
    arrow();
    version_card(77, install ? U"中文" : U"原版", true);
    key(0, install ? U"安装" : U"还原");
    key(1, U"检查");
    key(5, U"退出");
    dupdate();
}

void progress(Mode mode, unsigned completed) {
    dclear(C_WHITE);
    const std::array<char32_t, 3> counter{U'0' + std::min(completed, sector_count), U'/', U'5'};
    centered(4, action(mode));
    centered(17, {counter.data(), counter.size()}, 2);
    centered(35, U"写入中");
    progress_bar(completed);
    centered(56, U"请勿断电");
    dupdate();
}

void verifying(Mode mode) {
    dclear(C_WHITE);
    centered(4, action(mode));
    centered(17, U"最终校验", 2);
    progress_bar(sector_count);
    centered(56, U"请勿断电");
    dupdate();
}

void finished(Mode mode, bool success) {
    dclear(C_WHITE);
    if (success) {
        disk(64, 13, 10, C_BLACK);
        checkmark(57, 9, C_WHITE, 2);
        centered(27, mode == Mode::stock ? U"安装完成" : U"还原完成", 2);
        if (mode == Mode::stock) {
            centered(44, U"重启后选择中文");
        }
        instruction(U"请重新启动");
    } else {
        centered(5, U"写入停止", 2);
        centered(28, U"系统可能不完整");
        centered(40, U"请保存备份");
        instruction(U"请勿断电或重启");
    }
    dupdate();
}

void rejected(Error error) {
    dclear(C_WHITE);
    switch (error) {
    case Error::firmware:
        error_title(U"系统不匹配");
        centered(30, U"仅支持 02.05.0201");
        break;
    case Error::resource:
        error_title(U"语言文件不匹配");
        centered(24, U"ZH_CN.G1L");
        centered(34, U"ZH_MENU.G1N");
        centered(46, U"请重新复制");
        break;
    case Error::io:
        error_title(U"文件读取错误");
        centered(30, U"检查存储空间");
        break;
    case Error::source:
        error_title(U"备份不匹配");
        centered(26, U"ZH_PAGE.BIN");
        centered(40, U"重新准备备份");
        break;
    default:
        error_title(U"备份校验失败");
        centered(26, U"ZH_PAGE.BIN");
        centered(40, U"重新准备备份");
        break;
    }
    retry_keys();
    dupdate();
}

void unsupported() {
    dclear(C_WHITE);
    error_title(U"不支持本机");
    centered(30, U"机型不匹配");
    key(5, U"退出");
    dupdate();
}

void unarmed() {
    dclear(C_WHITE);
    error_title(U"写入未启用");
    centered(30, U"仅供模拟测试");
    key(1, U"检查");
    key(5, U"退出");
    dupdate();
}

void hardware_rejected() {
    dclear(C_WHITE);
    error_title(U"本机检查失败");
    centered(30, U"芯片或看门狗");
    key(5, U"退出");
    dupdate();
}
} // namespace csw::ui
