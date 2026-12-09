// SPDX-License-Identifier: GPL-3.0-only
#include "csw/device_ui.hpp"
#include "csw/ram_worker.hpp"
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
static_assert(sector_count == 5 && ram::sector_size == 65536);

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
    constexpr std::array<std::uint16_t, 13> mask{
        0x0003, 0x0007, 0x000f, 0x001e, 0x003c, 0xc078, 0xe0f0,
        0xf1e0, 0x7fc0, 0x3f80, 0x1f00, 0x0e00, 0x0400};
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
    return mode == Mode::stock ? U"安装中文" : U"卸载中文";
}

constexpr unsigned segment_width = 18;
constexpr unsigned total_columns = sector_count * segment_width;
constexpr unsigned write_size = sector_count * ram::sector_size;

void progress_bar(unsigned written, unsigned hashed) {
    for (unsigned i = 0; i < sector_count; ++i) {
        const int x = 4 + static_cast<int>(i * 24u);
        outline(x, 45, 22, 8);
        for (unsigned col = 0; col < segment_width; ++col) {
            const unsigned position = i * segment_width + col;
            for (int y = 47; y <= 50; ++y) {
                if (position < hashed ||
                    (position < written && (static_cast<unsigned>(y) + col) % 2u == 0)) {
                    dpixel(x + 2 + static_cast<int>(col), y, C_BLACK);
                }
            }
        }
    }
}

std::uint32_t write_bytes(unsigned sector, unsigned pages) {
    return (std::min(sector, sector_count) * ram::page_count +
            std::min<unsigned>(pages, ram::page_count)) * ram::page_size;
}

void counter(std::uint32_t value, std::u32string_view suffix) {
    std::array<char32_t, 20> buffer{};
    auto pos = buffer.size() - suffix.size();
    std::copy(suffix.begin(), suffix.end(), buffer.begin() + static_cast<std::ptrdiff_t>(pos));
    do {
        buffer[--pos] = U'0' + value % 10u;
        value /= 10u;
    } while (value != 0);
    right(36, {buffer.data() + pos, buffer.size() - pos});
}

} // namespace

void home(bool virtual_only, Mode mode, bool sh3, bool hardware_supported, OsVersion version) {
    dclear(C_WHITE);
    brand();
    text(26, 4, U"fx-9860G 系");
    text(26, 14, U"简体中文汉化管理器");
    if (virtual_only) {
        // Preserve the simulation-only distinction without crowding the title.
        right(4, U"模拟");
    }
    divider(23);
    // Known endpoint hashes establish the exact version even if a read-only
    // query failed; unknown endpoints may report a version but are not admitted.
    if (mode != Mode::unknown) {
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
    const auto status = mode == Mode::stock       ? U"未安装"
                        : mode == Mode::localized ? U"已安装"
                                                  : U"未知";
    text(4, 44, U"状态");
    text(112 - width(status), 44, status);
    if (mode == Mode::stock) {
        outline(117, 44, 7, 7);
    } else {
        status_icon(117, 44, mode == Mode::localized);
    }
    if (hardware_supported && mode != Mode::unknown) {
        key(0, mode == Mode::stock ? U"安装" : U"卸载");
    }
    key(1, U"设置");
    key(5, U"帮助");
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

void checked(Mode mode) {
    dclear(C_WHITE);
    bold_check(5, 4);
    text(25, 7, U"检查通过");
    divider(20);
    centered(28, mode == Mode::stock ? U"准备安装中文补丁" : U"准备卸载中文补丁");
    centered(40, U"请勿断电或重启");
    key(0, U"确认");
    key(5, U"取消");
    dupdate();
}

void progress(Mode mode, unsigned sector, unsigned completed_pages, bool preparing) {
    dclear(C_WHITE);
    text(4, 3, action(mode));
    phase(1);
    text(4, 36, U"写入中");
    const auto bytes = write_bytes(sector, completed_pages);
    if (preparing) {
        right(36, U"准备中");
    } else {
        counter(bytes, U"/327680 B");
    }
    progress_bar(bytes * total_columns / write_size, 0);
    centered(56, U"请勿断电或重启");
    dupdate();
}

void verifying(Mode mode, std::uint32_t hashed_bytes) {
    dclear(C_WHITE);
    text(4, 3, action(mode));
    phase(2);
    text(4, 36, U"校验中");
    const auto bytes = std::min(hashed_bytes, profile::firmware_size);
    static_assert(profile::firmware_size == 2368u * 1024u);
    counter(bytes / 1024u, U"/2368 KiB");
    progress_bar(total_columns, bytes * total_columns / profile::firmware_size);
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

void settings(Mode mode, bool chinese) {
    dclear(C_WHITE);
    text(4, 4, U"语言设置");
    right(4, U"SYSTEM / LANG");
    divider(15);
    text(4, 20, U"F3 消息");
    right(20, chinese ? U"Chinese-Z10" : U"English");
    text(4, 30, U"F6 菜单");
    right(30, chinese ? U"Chinese" : U"English");
    centered(43, U"从主菜单进入");
    if (mode == Mode::localized) {
        key(0, U"中文");
    }
    key(1, U"英文");
    key(4, U"菜单");
    key(5, U"返回");
    dupdate();
}

void help(unsigned page) {
    dclear(C_WHITE);
    text(4, 4, U"汉化帮助");
    constexpr std::array<std::u32string_view, 4> page_numbers{U"1/4", U"2/4", U"3/4", U"4/4"};
    page = std::min(page, 3u);
    right(4, page_numbers[page]);
    divider(15);
    switch (page) {
    case 0:
        text(4, 20, U"G1L 消息语言");
        text(4, 30, U"系统提示及错误消息");
        text(4, 40, U"字形及帮助文档");
        break;
    case 1:
        text(4, 20, U"G1N 菜单语言");
        text(4, 30, U"底部功能键标签");
        text(4, 40, U"对应 F1-F6 菜单");
        break;
    case 2:
        text(4, 20, U"系统固件补丁");
        text(4, 30, U"主菜单及内置文字");
        text(4, 40, U"中文绘制与动态文字");
        break;
    default:
        text(4, 20, U"安装后重启并选中文");
        text(4, 30, U"卸载前切换英文");
        text(4, 40, U"保存备份及语言文件");
        break;
    }
    if (page > 0) {
        key(0, U"上页");
    }
    if (page < 3) {
        key(1, U"下页");
    }
    key(5, U"返回");
    dupdate();
}

void rejected(Error error) {
    dclear(C_WHITE);
    failure_title();
    switch (error) {
    case Error::firmware:
        centered(28, U"系统不匹配");
        centered(40, U"仅支持 02.05.0201");
        break;
    case Error::resource:
        centered(24, U"语言文件不匹配");
        centered(34, U"ZH_CN.G1L");
        centered(44, U"ZH_MENU.G1N");
        break;
    case Error::io:
        centered(28, U"文件读取错误");
        centered(40, U"检查存储空间");
        break;
    case Error::source:
        centered(28, U"备份不匹配");
        centered(40, U"ZH_PAGE.BIN");
        break;
    default:
        centered(28, U"备份校验失败");
        centered(40, U"ZH_PAGE.BIN");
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
