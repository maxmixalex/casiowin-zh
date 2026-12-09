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
constexpr int footer_y = 53;
constexpr unsigned sector_count = static_cast<unsigned>(profile::install_order.size());
static_assert(sector_count == 5);

// Small, fixed-width Latin glyphs for version labels, filenames and counters.
// Chinese text uses the existing Fusion Pixel 7x7 subset.
struct LatinGlyph {
    char32_t character;
    std::array<std::uint8_t, 7> rows;
};
constexpr LatinGlyph latin[] = {
    {U'0', {14, 17, 19, 21, 25, 17, 14}},
    {U'1', {4, 12, 4, 4, 4, 4, 14}},
    {U'2', {14, 17, 1, 2, 4, 8, 31}},
    {U'3', {30, 1, 1, 14, 1, 1, 30}},
    {U'4', {2, 6, 10, 18, 31, 2, 2}},
    {U'5', {31, 16, 16, 30, 1, 1, 30}},
    {U'6', {14, 16, 16, 30, 17, 17, 14}},
    {U'7', {31, 1, 2, 4, 8, 8, 8}},
    {U'8', {14, 17, 17, 14, 17, 17, 14}},
    {U'9', {14, 17, 17, 15, 1, 1, 14}},
    {U'A', {14, 17, 17, 31, 17, 17, 17}},
    {U'B', {30, 17, 17, 30, 17, 17, 30}},
    {U'C', {14, 17, 16, 16, 16, 17, 14}},
    {U'E', {31, 16, 16, 30, 16, 16, 31}},
    {U'G', {14, 17, 16, 23, 17, 17, 14}},
    {U'H', {17, 17, 17, 31, 17, 17, 17}},
    {U'I', {14, 4, 4, 4, 4, 4, 14}},
    {U'L', {16, 16, 16, 16, 16, 16, 31}},
    {U'M', {17, 27, 21, 21, 17, 17, 17}},
    {U'N', {17, 25, 21, 19, 17, 17, 17}},
    {U'O', {14, 17, 17, 17, 17, 17, 14}},
    {U'P', {30, 17, 17, 30, 16, 16, 16}},
    {U'S', {15, 16, 16, 14, 1, 1, 30}},
    {U'U', {17, 17, 17, 17, 17, 17, 14}},
    {U'W', {17, 17, 17, 21, 21, 27, 17}},
    {U'Z', {31, 1, 2, 4, 8, 16, 31}},
    {U'-', {0, 0, 0, 14, 0, 0, 0}},
    {U'.', {0, 0, 0, 0, 0, 4, 4}},
    {U'/', {1, 1, 2, 4, 8, 16, 16}},
    {U'_', {0, 0, 0, 0, 0, 0, 31}},
};

int width(std::u32string_view value) {
    int result = 0;
    for (const auto ch : value) {
        result += ch == U' ' ? 4 : ch < 128 ? 6 : 8;
    }
    return result;
}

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
                        if ((it->rows[row] & (16u >> col)) != 0) {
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
                        if ((it->rows[row] & (0x80u >> col)) != 0) {
                            dpixel(x + col, y + row, color);
                        }
                    }
                }
            }
        }
        x += n;
    }
}

void outline(int x, int y, int w, int h) {
    drect(x + 1, y, x + w - 2, y, C_BLACK);
    drect(x + 1, y + h - 1, x + w - 2, y + h - 1, C_BLACK);
    drect(x, y + 1, x, y + h - 2, C_BLACK);
    drect(x + w - 1, y + 1, x + w - 1, y + h - 2, C_BLACK);
}

void checkmark(int x, int y, color_t color) {
    dpixel(x, y + 2, color);
    dpixel(x + 1, y + 3, color);
    dpixel(x + 2, y + 4, color);
    dpixel(x + 3, y + 3, color);
    dpixel(x + 4, y + 2, color);
    dpixel(x + 5, y + 1, color);
    dpixel(x + 6, y, color);
}

enum class Icon { package, search, warning, success, writing };

void icon(Icon kind) {
    constexpr int x = 4;
    constexpr int y = 15;
    outline(x, y, 17, 17);
    switch (kind) {
    case Icon::package:
        drect(x + 4, y + 4, x + 12, y + 12, C_BLACK);
        text(x + 5, y + 5, U"中", C_WHITE);
        break;
    case Icon::search:
        outline(x + 3, y + 3, 9, 9);
        drect(x + 10, y + 10, x + 12, y + 12, C_BLACK);
        dpixel(x + 13, y + 13, C_BLACK);
        break;
    case Icon::warning:
        drect(x + 7, y + 3, x + 9, y + 9, C_BLACK);
        drect(x + 7, y + 12, x + 9, y + 13, C_BLACK);
        break;
    case Icon::success:
        drect(x + 2, y + 2, x + 14, y + 14, C_BLACK);
        checkmark(x + 5, y + 6, C_WHITE);
        break;
    case Icon::writing:
        drect(x + 4, y + 4, x + 12, y + 5, C_BLACK);
        drect(x + 4, y + 8, x + 12, y + 9, C_BLACK);
        drect(x + 4, y + 12, x + 12, y + 13, C_BLACK);
        break;
    }
}

void begin(std::u32string_view section) {
    dclear(C_WHITE);
    drect(0, 0, 127, 10, C_BLACK);
    text(3, 2, U"CASIOWIN", C_WHITE);
    text(screen_width - width(section) - 3, 2, section, C_WHITE);
}

void heading(Icon kind, std::u32string_view title, std::u32string_view detail) {
    icon(kind);
    text(26, 15, title);
    text(26, 25, detail);
}

void row(int y, std::u32string_view value) {
    text(4, y, value);
}

void key(unsigned index, std::u32string_view value, bool primary = false) {
    const int x = static_cast<int>(index * 21u) + 1;
    constexpr int w = 20;
    if (primary) {
        drect(x, footer_y, x + w - 1, 63, C_BLACK);
    } else {
        outline(x, footer_y, w, 11);
    }
    text(x + (w - width(value) + 1) / 2, footer_y + 2, value, primary ? C_WHITE : C_BLACK);
}

void home_keys() {
    key(0, U"开始", true);
    key(1, U"检查");
    key(5, U"退出");
}

void retry_keys() {
    key(1, U"重试", true);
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

void status(std::u32string_view value, bool passed) {
    if (passed) {
        checkmark(5, 39, C_BLACK);
    } else {
        outline(5, 37, 8, 8);
    }
    text(17, 37, value);
}
} // namespace

void home(bool virtual_only) {
    begin(U"ZH-CN");
    heading(Icon::package, U"简体中文", U"安装与还原");
    row(37, U"请检查系统与备份");
    row(45, virtual_only ? U"测试模式" : U"请备份重要数据");
    home_keys();
    dupdate();
}

void checking(CheckStage stage) {
    begin(U"检查 1/3");
    switch (stage) {
    case CheckStage::files:
        heading(Icon::search, U"检查文件", U"系统与备份");
        status(U"正在校验", false);
        break;
    case CheckStage::simulation:
        heading(Icon::search, U"检查写入数据", U"模拟校验");
        status(U"文件校验通过", true);
        break;
    case CheckStage::recheck:
        heading(Icon::search, U"再次检查", U"重新校验文件");
        status(U"未写入系统", false);
        break;
    }
    row(45, U"请耐心等待");
    dupdate();
}

void confirm(Mode mode, bool virtual_only) {
    begin(U"确认 2/3");
    heading(Icon::warning, action(mode), U"检查通过");
    row(36, U"请勿断电或重启");
    row(45, virtual_only ? U"仅供模拟测试" : U"请确认电量充足");
    key(0, U"确认", true);
    key(5, U"取消");
    dupdate();
}

void checked(Mode mode) {
    begin(U"检查 1/3");
    heading(Icon::success, U"检查通过",
            mode == Mode::stock ? U"当前为原版系统" : U"当前已安装中文");
    status(U"未写入系统", true);
    row(45, mode == Mode::stock ? U"开始后确认安装" : U"开始后确认还原");
    home_keys();
    dupdate();
}

void progress(Mode mode, unsigned completed) {
    begin(U"写入 3/3");
    const std::array<char32_t, 3> counter{U'0' + std::min(completed, sector_count), U'/',
                                          U'5'};
    heading(Icon::writing, action(mode), U"正在写入系统");
    row(36, U"请勿断电");
    text(104, 36, {counter.data(), counter.size()});
    progress_bar(completed);
    dupdate();
}

void verifying(Mode mode) {
    begin(U"写入 3/3");
    heading(Icon::search, action(mode), U"最终校验");
    status(U"全部写入完成", true);
    progress_bar(sector_count);
    dupdate();
}

void finished(Mode mode, bool success) {
    begin(success ? U"完成" : U"错误");
    if (success) {
        heading(Icon::success, mode == Mode::stock ? U"安装完成" : U"还原完成",
                U"系统校验通过");
        row(38, mode == Mode::stock ? U"重启后选择中文语言" : U"已还原原版系统");
        drect(0, 54, 127, 63, C_BLACK);
        text((screen_width - width(U"请重新启动")) / 2, 56, U"请重新启动", C_WHITE);
    } else {
        heading(Icon::warning, U"写入停止", U"系统可能不完整");
        row(37, U"保存备份并联系维护者");
        drect(0, 54, 127, 63, C_BLACK);
        text((screen_width - width(U"请勿断电或重启")) / 2, 56, U"请勿断电或重启", C_WHITE);
    }
    dupdate();
}

void rejected(Error error) {
    begin(U"检查失败");
    switch (error) {
    case Error::firmware:
        heading(Icon::warning, U"系统版本不匹配", U"仅支持指定版本");
        row(37, U"请检查系统版本");
        break;
    case Error::resource:
        heading(Icon::warning, U"语言文件不匹配", U"请重新复制文件");
        row(37, U"ZH_CN.G1L ZH_MENU.G1N");
        break;
    case Error::io:
        heading(Icon::warning, U"文件读取错误", U"请检查文件与内存");
        row(37, U"请检查存储空间");
        break;
    case Error::source:
        heading(Icon::warning, U"备份数据不匹配", U"请重新准备备份");
        row(37, U"ZH_PAGE.BIN");
        break;
    default:
        heading(Icon::warning, U"备份校验失败", U"请重新准备备份");
        row(37, U"ZH_PAGE.BIN");
        break;
    }
    row(45, U"未写入系统");
    retry_keys();
    dupdate();
}

void unsupported() {
    begin(U"检查失败");
    heading(Icon::warning, U"不支持本机", U"机型不匹配");
    row(42, U"未写入系统");
    key(5, U"退出");
    dupdate();
}

void unarmed() {
    begin(U"测试模式");
    heading(Icon::warning, U"仅供模拟测试", U"写入未启用");
    row(42, U"未写入系统");
    key(1, U"检查", true);
    key(5, U"退出");
    dupdate();
}

void hardware_rejected() {
    begin(U"检查失败");
    heading(Icon::warning, U"本机检查失败", U"芯片或看门狗");
    row(42, U"未写入系统");
    key(5, U"退出");
    dupdate();
}
} // namespace csw::ui
