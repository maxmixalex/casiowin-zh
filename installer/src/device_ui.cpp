// SPDX-License-Identifier: GPL-3.0-only
#include "csw/device_ui.hpp"
#include "ui_glyphs.hpp"

#include <gint/display.h>

#include <algorithm>
#include <string_view>

namespace csw::ui {
namespace {
void text(int x, int y, std::u32string_view value, color_t color = C_BLACK) {
    for (const auto ch : value) {
        if (x + 8 > 128) {
            return;
        }
        if (ch == U' ') {
            x += 4;
            continue;
        }
        const auto it = std::find_if(glyphs.begin(), glyphs.end(),
                                     [ch](const auto& g) { return g.character == ch; });
        if (it == glyphs.end()) {
            drect(x, y, x + 6, y + 6, color);
        } else {
            for (int row = 0; row < 7; ++row) {
                for (int col = 0; col < 8; ++col) {
                    if ((it->rows[row] & (0x80u >> col)) != 0) {
                        dpixel(x + col, y + row, color);
                    }
                }
            }
        }
        x += 9;
    }
}
void begin() {
    dclear(C_WHITE);
    drect(0, 0, 127, 10, C_BLACK);
    dtext(3, 1, C_WHITE, "CASIOWIN zh-CN");
}
void key(unsigned index, std::u32string_view label) {
    const int x = static_cast<int>(index * 21);
    drect(x, 55, x + 19, 63, C_BLACK);
    text(x + 1, 56, label, C_WHITE);
}
std::u32string_view action(Mode mode) {
    return mode == Mode::stock ? U"安装中文" : U"卸载中文";
}
void row(int y, std::u32string_view value) {
    text(4, y, value);
}
} // namespace

void home(bool virtual_only) {
    begin();
    row(16, U"简体中文安装程序");
    row(29, U"安装或卸载自动选择");
    row(42, virtual_only ? U"仅供测试" : U"请检查备份");
    key(0, U"开始");
    key(1, U"检查");
    key(5, U"退出");
    dupdate();
}
void checking() {
    begin();
    row(17, U"正在检查文件");
    row(31, U"校验系统及备份");
    row(45, U"请耐心等待");
    dupdate();
}
void confirm(Mode mode, bool virtual_only) {
    begin();
    row(14, action(mode));
    row(25, U"检查通过");
    row(36, U"请勿断电或重启");
    row(46, virtual_only ? U"仅供测试" : U"请确认电量充足");
    key(0, U"确认");
    key(5, U"取消");
    dupdate();
}
void checked(Mode mode) {
    begin();
    row(15, mode == Mode::stock ? U"原版系统" : U"已安装中文");
    row(29, U"检查通过");
    row(42, U"未写入数据");
    key(0, U"开始");
    key(1, U"检查");
    key(5, U"退出");
    dupdate();
}
void progress(Mode mode, unsigned completed) {
    begin();
    row(16, action(mode));
    row(29, U"请勿断电或重启");
    for (unsigned i = 0; i < 5; ++i) {
        const int x = 4 + static_cast<int>(i * 24);
        drect(x, 43, x + 21, 51, C_BLACK);
        if (i >= completed) {
            drect(x + 1, 44, x + 20, 50, C_WHITE);
        }
    }
    dupdate();
}
void finished(Mode mode, bool success) {
    begin();
    row(17, success ? (mode == Mode::stock ? U"安装完成" : U"卸载完成") : U"写入停止");
    row(31, success ? U"校验通过" : U"请勿断电或重启");
    row(44, success ? U"请重新启动" : U"保存备份文件");
    dupdate();
}
void rejected(Error error) {
    begin();
    row(15, U"检查失败");
    switch (error) {
    case Error::firmware:
        row(29, U"系统版本不匹配");
        break;
    case Error::resource:
    case Error::io:
        row(29, U"文件读取错误");
        break;
    default:
        row(29, U"备份数据错误");
        break;
    }
    row(42, U"未写入数据");
    key(1, U"检查");
    key(5, U"退出");
    dupdate();
}
void unsupported() {
    begin();
    row(16, U"不支持本机");
    row(30, U"未写入数据");
    key(5, U"退出");
    dupdate();
}
void unarmed() {
    begin();
    row(16, U"仅供测试");
    row(30, U"未写入数据");
    key(1, U"检查");
    key(5, U"退出");
    dupdate();
}
void hardware_rejected() {
    begin();
    row(16, U"芯片或看门狗不匹配");
    row(30, U"未写入数据");
    key(5, U"退出");
    dupdate();
}
} // namespace csw::ui
