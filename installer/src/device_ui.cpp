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
    {U'T', {31, 4, 4, 4, 4, 4, 4}},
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

void field(int y, std::u32string_view name, std::u32string_view value) {
    text(4, y, name);
    right(y, value);
}

void divider(int y) {
    drect(4, y, 123, y, C_BLACK);
}

// Decimal formatting uses a fixed local buffer; no allocator or OS calls.
void changed_field(int y, std::uint32_t changed) {
    std::array<char32_t, 12> buffer{};
    auto pos = buffer.size();
    buffer[--pos] = U'B';
    buffer[--pos] = U' ';
    do {
        buffer[--pos] = U'0' + changed % 10u;
        changed /= 10u;
    } while (changed != 0);
    field(y, U"改动", {buffer.data() + pos, buffer.size() - pos});
}

void sector_field(int y) {
    field(y, U"写入区", U"5");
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

void home_keys(Mode mode) {
    if (mode != Mode::unknown) {
        key(0, mode == Mode::stock ? U"安装" : U"还原");
    }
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

void progress_bar(unsigned sector, unsigned pages) {
    for (unsigned i = 0; i < sector_count; ++i) {
        const int x = 4 + static_cast<int>(i * 24u);
        outline(x, 45, 22, 8);
        unsigned filled = 0;
        if (i < sector) {
            filled = 18;
        } else if (i == sector) {
            filled = std::min<unsigned>(pages, ram::page_count) * 18u / ram::page_count;
        }
        if (filled != 0) {
            drect(x + 2, 47, x + 1 + static_cast<int>(filled), 50, C_BLACK);
        }
    }
}

void page_counter(unsigned sector, unsigned pages, bool preparing) {
    const std::array<char32_t, 5> label{U'区', U' ', U'0' + std::min(sector + 1, sector_count),
                                        U'/', U'5'};
    text(4, 36, {label.data(), label.size()});
    if (preparing) {
        right(36, U"准备中");
        return;
    }
    std::array<char32_t, 15> value{};
    constexpr std::u32string_view suffix = U"/65536 B";
    auto pos = value.size() - suffix.size();
    std::copy(suffix.begin(), suffix.end(), value.begin() + static_cast<std::ptrdiff_t>(pos));
    auto bytes = std::min<unsigned>(pages, ram::page_count) * ram::page_size;
    do {
        value[--pos] = U'0' + bytes % 10u;
        bytes /= 10u;
    } while (bytes != 0);
    right(36, {value.data() + pos, value.size() - pos});
}

} // namespace

void home(bool virtual_only, Mode mode) {
    dclear(C_WHITE);
    brand();
    text(26, 4, U"CASIOWIN");
    text(26, 14, U"简体中文");
    if (virtual_only) {
        right(14, U"模拟");
    }
    divider(23);
    field(26, U"OS", mode == Mode::unknown ? U"未知" : U"02.05.0201");
    field(35, U"处理器", U"SH7305");
    const auto status = mode == Mode::stock       ? U"未安装"
                        : mode == Mode::localized ? U"已安装"
                                                  : U"未知";
    field(44, U"状态", status);
    home_keys(mode);
    dupdate();
}

void checking(CheckStage stage) {
    dclear(C_WHITE);
    if (stage == CheckStage::identity) {
        brand();
        text(26, 9, U"CASIOWIN");
        divider(23);
        centered(36, U"检查系统");
        dupdate();
        return;
    }
    text(4, 4, stage == CheckStage::recheck ? U"再次检查" : U"检查中");
    const bool simulation = stage == CheckStage::simulation;
    divider(14);
    step(9, 23, simulation ? 2u : 1u);
    text(21, 24, U"系统与备份");
    step(9, 37, simulation ? 1u : 0u);
    text(21, 38, U"模拟写入");
    dupdate();
}

void confirm(Mode mode, bool virtual_only, PlanSummary summary) {
    dclear(C_WHITE);
    text(4, 4, action(mode));
    divider(14);
    changed_field(18, summary.changed_bytes);
    sector_field(28);
    warning(4, 38);
    text(24, 38, virtual_only ? U"仅供模拟测试" : U"确认电量充足");
    text(24, 46, U"请勿断电或重启");
    key(0, U"确认");
    key(5, U"取消");
    dupdate();
}

void checked(Mode mode, PlanSummary summary) {
    dclear(C_WHITE);
    checkmark(5, 5, C_BLACK);
    text(17, 4, U"检查通过");
    right(4, mode == Mode::stock ? U"未安装" : U"已安装");
    divider(14);
    field(18, U"OS", U"02.05.0201");
    changed_field(29, summary.changed_bytes);
    sector_field(40);
    key(0, mode == Mode::stock ? U"安装" : U"还原");
    key(1, U"检查");
    key(5, U"退出");
    dupdate();
}

void progress(Mode mode, unsigned sector, unsigned completed_pages, bool preparing) {
    dclear(C_WHITE);
    text(4, 3, action(mode));
    phase(1);
    page_counter(sector, completed_pages, preparing);
    progress_bar(sector, completed_pages);
    centered(56, U"请勿断电");
    dupdate();
}

void verifying(Mode mode) {
    dclear(C_WHITE);
    text(4, 3, action(mode));
    phase(2);
    centered(36, U"系统完整性");
    progress_bar(sector_count, 0);
    centered(56, U"请勿断电");
    dupdate();
}

void finished(Mode mode, bool success) {
    dclear(C_WHITE);
    if (success) {
        outline(55, 3, 18, 18);
        for (int i = 0; i < 4; ++i) {
            drect(59 + i, 10 + i, 59 + i, 11 + i, C_BLACK);
        }
        for (int i = 0; i < 7; ++i) {
            drect(62 + i, 13 - i, 62 + i, 14 - i, C_BLACK);
        }
        centered(24, mode == Mode::stock ? U"安装完成" : U"还原完成");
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
