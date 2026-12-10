# SPDX-License-Identifier: GPL-3.0-only
"""Pack native monochrome labels from source glyphs without font dependencies."""

import struct

from casiowin_zh.catalog import Glyph, MainMenu


class Bitmap:
    def __init__(self, width: int, height: int, data: bytes) -> None:
        if width % 8 or len(data) != width * height // 8:
            raise ValueError("Invalid bitmap geometry")
        self.width = width
        self.height = height
        self.data = bytearray(data)

    def get(self, x: int, y: int) -> bool:
        if not (0 <= x < self.width and 0 <= y < self.height):
            raise ValueError("Bitmap coordinate outside image")
        return bool(self.data[y * (self.width // 8) + x // 8] & (128 >> (x % 8)))

    def put(self, x: int, y: int, value: bool) -> None:
        if not (0 <= x < self.width and 0 <= y < self.height):
            raise ValueError("Bitmap coordinate outside image")
        index = y * (self.width // 8) + x // 8
        bit = 128 >> (x % 8)
        self.data[index] = (self.data[index] | bit) if value else (self.data[index] & ~bit)

    def fill(self, left: int, top: int, right: int, bottom: int, value: bool) -> None:
        for y in range(top, bottom):
            for x in range(left, right):
                self.put(x, y, value)

    def paint(self, text: str, x: int, y: int, glyphs: dict[str, Glyph], bg: bool) -> None:
        for j, char in enumerate(text):
            if char not in glyphs:
                raise ValueError(f"No bitmap for {char!r}")
            for v in range(7):
                for u in range(7):
                    ink = bool(glyphs[char].rows[v] & (128 >> u))
                    self.put(x + 8 * j + u, y + v, bg != ink)


def _squeeze(lines: list[int]) -> list[int]:
    """Remove a pixel row by combining the most similar neighbouring rows."""
    index = min(
        range(len(lines) - 1),
        key=lambda i: (
            (lines[i] ^ lines[i + 1]).bit_count(),
            (lines[i] | lines[i + 1]).bit_count(),
        ),
    )
    return [*lines[:index], lines[index] | lines[index + 1], *lines[index + 2 :]]


def _transpose(lines: list[int], width: int) -> list[int]:
    return [
        sum(((line >> (width - 1 - x)) & 1) << (len(lines) - 1 - y) for y, line in enumerate(lines))
        for x in range(width)
    ]


def menu_glyph(glyph: Glyph, width: int, *, filled: bool = False) -> list[int]:
    """Derive compact menu-only rasters; preserve the native seven-row body font."""
    rows = [value >> 1 for value in glyph.rows[:7]]
    if not filled:
        rows = _squeeze(rows)
    if width == 6:
        rows = _transpose(_squeeze(_transpose(rows, 7)), len(rows))
    return rows


def menu_icon(original: bytes, label: str, glyphs: dict[str, Glyph]) -> bytes:
    image = Bitmap(24, 8, original)
    top = int.from_bytes(original[:3], "big")
    shape = int.from_bytes(original[-3:], "big") & 0xFFFFE0
    filled = shape in (0xFFFF00, 0xFFFFE0, 0xFFFF80)
    outline = (
        top in (0xFFFFE0, 0xFFFFC0, 0xFFFFE4)
        and original[3:6] == b"\x80\0\0"
        and all(original[y * 3] & 0x80 for y in range(1, 8))
    )
    free = top == shape == 0
    if not (filled or outline or free):
        raise ValueError("Unrecognized original icon style")
    if not 1 <= len(label) <= 2:
        raise ValueError("Menu label must be one or two characters")

    # Open frames retain the original solid top and left edges. The first
    # content row and the column beside the left edge are always blank.
    # Filled labels keep all seven glyph rows; ink may touch the bottom.
    # Side padding and the bevel above the last row are still protected.
    right = 18 if top == 0xFFFFC0 else 19
    bevel = filled and shape != 0xFFFFE0
    for y in range(1, 8 if not filled else 7):
        edge = right
        if bevel:
            edge -= max(0, y - (3 if shape == 0xFFFF80 else 4))
        for x in range(1 if outline else 0, right):
            image.put(x, y, filled and x < edge)
    # Only the steep bevel needs six columns for a two-glyph label.
    steep = bevel and shape == 0xFFFF80
    width = 6 if steep and len(label) == 2 else 7
    span = len(label) * (width + 1) - 1
    left = 1 if bevel or free else 2
    safe_right = right - (4 if steep else 3 if bevel else 1)
    x0 = left + (safe_right - left - span) // 2
    if x0 < left:
        raise ValueError("Menu label exceeds padded content area")
    y0 = 1 if filled or free else 2
    for index, char in enumerate(label):
        if char not in glyphs:
            raise ValueError(f"No bitmap for {char!r}")
        for y, row in enumerate(menu_glyph(glyphs[char], width, filled=filled)):
            for x in range(width):
                if row & (1 << (width - 1 - x)):
                    image.put(x0 + index * (width + 1) + x, y0 + y, not filled)

    result = bytes(image.data)
    if (
        result[:3] != original[:3]
        or any((result[y * 3 + 2] & 31) != (original[y * 3 + 2] & 31) for y in range(8))
        or (filled and result[-3] & 128 != original[-3] & 128)
        or (filled and int.from_bytes(result[-3:], "big") & ~int.from_bytes(original[-3:], "big"))
    ):
        raise ValueError("Menu rendering modifies protected frame or padding")
    if outline and any(result[y * 3] & 0x80 != original[y * 3] & 0x80 for y in range(1, 8)):
        raise ValueError("Menu rendering modifies the open frame")
    return result


def main_menu(
    rom: bytes,
    locale: MainMenu,
    glyphs: dict[str, Glyph],
    *,
    header_offset: int = 0x1D46F8,
    table_offset: int = 0x1D4000,
    bitmap_address: int = 0x80225400,
    icon_indices: tuple[int | None, ...] | None = None,
) -> tuple[bytes, bytes, bytes]:
    if not 1 <= len(locale.header) <= 7 or any(not 1 <= len(label) <= 2 for label in locale.labels):
        raise ValueError("Main menu label exceeds its allocation")
    header = Bitmap(128, 7, rom[header_offset : header_offset + 112])
    header.fill(35, 0, 92, 7, False)
    header.paint(
        locale.header,
        52 if len(locale.header) == 3 else (128 - (8 * len(locale.header) - 1)) // 2,
        0,
        glyphs,
        False,
    )
    bitmap = bytearray()
    indices = tuple(range(len(locale.labels))) if icon_indices is None else icon_indices
    if not 1 <= len(indices) <= 16 or any(
        index is not None and not 0 <= index < len(locale.labels) for index in indices
    ):
        raise ValueError("Invalid main menu icon mapping")
    table = bytearray(rom[table_offset : table_offset + 16 * len(indices)])
    if len(table) != 16 * len(indices):
        raise ValueError("Truncated native main menu table")
    for i, index in enumerate(indices):
        if index is None:
            continue  # preserve the original raster pointer and application metadata
        label = locale.labels[index]
        ptr = struct.unpack_from(">I", table, 16 * i)[0] - 0x80000000
        original = rom[ptr : ptr + 68]
        src = Bitmap(32, 17, original)
        image = Bitmap(32, 17, original)
        image.fill(0, 0, 29, 7, False)
        image.fill(0, 7, 22, 8, False)
        for y in range(8, 16):
            lo = 6 + (y - 8) * 10 // 8
            hi = 6 + (y - 7) * 10 // 8
            for x in range(22):
                image.put(x, y, any(src.get(x, v) for v in range(lo, hi)))
        image.paint(label, 7, 0, glyphs, False)
        struct.pack_into(">I", table, 16 * i, bitmap_address + len(bitmap))
        bitmap.extend(image.data)
    return bytes(header.data), bytes(table), bytes(bitmap)
