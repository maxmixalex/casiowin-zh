// SPDX-License-Identifier: GPL-3.0-only
#pragma once

// Host-only monochrome display shim. The fxSDK target includes the real gint header.
using color_t = int;
constexpr color_t C_WHITE = 0;
constexpr color_t C_BLACK = 1;
void dclear(color_t color);
void drect(int x1, int y1, int x2, int y2, color_t color);
void dpixel(int x, int y, color_t color);
void dupdate();
