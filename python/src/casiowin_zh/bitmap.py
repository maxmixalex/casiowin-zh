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


def menu_icon(original: bytes, label: str, glyphs: dict[str, Glyph]) -> bytes:
    image = Bitmap(24, 8, original)
    top = int.from_bytes(original[:3], "big")
    shape = int.from_bytes(original[-3:], "big") & 0xFFFFE0
    # Some unfilled labels (e.g. PgUp/PgDn) use the last row for descenders.
    # Recognize only the full-width open frame with a blank first content row.
    descender = (
        shape not in (0xFFFF00, 0xFFFFE0, 0xFFFF80, 0x800000, 0, 0x800040, 0x800080, 0x801000)
        and top == 0xFFFFE0
        and original[3:6] == b"\x80\0\0"
        and all(original[y * 3] & 0x80 for y in range(1, 8))
        and all(not original[y * 3 + 2] & 31 for y in range(1, 8))
    )
    if shape in (0xFFFF00, 0xFFFFE0, 0xFFFF80):
        bg = True
    elif descender or shape in (0x800000, 0, 0x800040, 0x800080, 0x801000):
        bg = False
    else:
        raise ValueError("Unrecognized original icon style")
    if not 1 <= len(label) <= 2:
        raise ValueError("Menu label must be one or two characters")
    for y in range(1, 7):
        end = 18 if top == 0xFFFFC0 else 19
        for x in range(0 if top == 0 else 1, end):
            bevel = (shape == 0xFFFF80 and x >= 19 - max(0, y - 3)) or (
                shape == 0xFFFF00 and x >= 19 - max(0, y - 4)
            )
            image.put(x, y, bg and not bevel)
    image.fill(1, 7, 19 if descender or shape in (0x800040, 0x800080, 0x801000) else 16, 8, bg)
    image.paint(label, 1 + (15 - (8 * len(label) - 1)) // 2, 1, glyphs, bg)
    result = bytes(image.data)
    if (
        result[:3] != original[:3]
        or any((result[y * 3 + 2] & 31) != (original[y * 3 + 2] & 31) for y in range(8))
        or result[-3] & 128 != original[-3] & 128
    ):
        raise ValueError("Menu rendering modifies protected padding")
    if descender and any(result[y * 3] & 0x80 != original[y * 3] & 0x80 for y in range(1, 8)):
        raise ValueError("Menu rendering modifies the open frame")
    if not descender and shape not in (0x800040, 0x800080, 0x801000) and result[-1] != original[-1]:
        raise ValueError("Menu rendering modifies the bottom bevel")
    return result


def main_menu(rom: bytes, locale: MainMenu, glyphs: dict[str, Glyph]) -> tuple[bytes, bytes, bytes]:
    if not 1 <= len(locale.header) <= 7 or any(not 1 <= len(label) <= 2 for label in locale.labels):
        raise ValueError("Main menu label exceeds its allocation")
    header = Bitmap(128, 7, rom[0x1D46F8:0x1D4768])
    header.fill(35, 0, 92, 7, False)
    header.paint(
        locale.header,
        52 if len(locale.header) == 3 else (128 - (8 * len(locale.header) - 1)) // 2,
        0,
        glyphs,
        False,
    )
    bitmap = bytearray()
    table = bytearray(rom[0x1D4000:0x1D4100])
    for i, label in enumerate(locale.labels):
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
        struct.pack_into(">I", table, 16 * i, 0x80225400 + len(bitmap))
        bitmap.extend(image.data)
    return bytes(header.data), bytes(table), bytes(bitmap)
