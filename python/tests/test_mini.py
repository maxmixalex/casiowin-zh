# SPDX-License-Identifier: GPL-3.0-only
"""Auxiliary language data, compact glyph scope, and native viewer line layout."""

import os
import struct
import unittest
from pathlib import Path

from casiowin_zh.build import build_localization
from casiowin_zh.catalog import LOCALE, encode_text, load_glyphs
from casiowin_zh.mini import (
    MINI_LIMIT,
    MINI_MAGIC,
    compile_mini,
    load_mini_glyphs,
    mini_text_width,
    native_help_lines,
)
from casiowin_zh.native import COUNTS, HEADER_SIZE, read_native, unpack_resource


class MiniTest(unittest.TestCase):
    def test_native_help_wrapping(self) -> None:
        self.assertEqual(
            native_help_lines(b"A" * 30 + b"|B|"),
            [(0, 29, b"A" * 30), (0, 30, b""), (1, 32, b"B"), (2, 33, b"")],
        )
        self.assertEqual(native_help_lines(b"X" * 31), [(0, 29, b"X" * 30), (0, 31, b"X")])

    def test_mini_font_is_native_five_by_seven(self) -> None:
        glyphs = load_mini_glyphs(LOCALE / "mini-glyphs.json")
        self.assertEqual(len(glyphs), 350)
        self.assertEqual(glyphs["传"], bytes.fromhex("5078d0f850485800"))
        self.assertEqual(glyphs["采"], bytes.fromhex("18e0a810f870a800"))
        self.assertEqual(mini_text_width("采样(EA)"), 36)
        for rows in glyphs.values():
            self.assertEqual(len(rows), 8)
            self.assertEqual(rows[-1], 0)
            self.assertTrue(all(not row & 7 for row in rows))

    def test_help_only_glyphs_rejected_in_body(self) -> None:
        glyphs = load_glyphs()
        extra = [char for char, glyph in glyphs.items() if glyph.scope == "help"]
        self.assertEqual(len(extra), 106)
        for char in extra:
            with self.assertRaisesRegex(ValueError, "eligible text glyph"):
                encode_text(char, glyphs, context=True)
            self.assertEqual(len(encode_text(char, glyphs, context=True, help_text=True)), 3)

    def test_owned_rom_auxiliary_resource(self) -> None:
        path = os.environ.get("CASIOWIN_TEST_ROM")
        if not path:
            self.skipTest("CASIOWIN_TEST_ROM not supplied")
        rom = Path(path).read_bytes()
        language = build_localization(rom).language
        entries, end = read_native(language, HEADER_SIZE, "message", COUNTS["message"])
        table_len = end - HEADER_SIZE
        code, trailer, text, glyphs, count, documents, lines = compile_mini(
            rom, LOCALE / "help-text.json", load_glyphs(), table_len
        )
        self.assertLessEqual(len(code), MINI_LIMIT)
        self.assertEqual(trailer.lstrip(b"\0")[:4], MINI_MAGIC)
        self.assertEqual((count, documents, lines), (350, 14, 359))
        self.assertEqual(text - glyphs, 3510)
        source = load_glyphs()
        mini = load_mini_glyphs(LOCALE / "mini-glyphs.json")
        expected = bytearray()
        for char, rows in sorted(mini.items()):
            code_value = source[char].code
            assert code_value is not None
            expected.extend(struct.pack(">H", code_value) + rows)
        expected.extend(bytes(10))
        self.assertEqual(language[HEADER_SIZE + glyphs : HEADER_SIZE + text], bytes(expected))
        line_base = glyphs - 359 * 4
        group_base = line_base - 15 * 8
        for index in range(14):
            document, begin, finish = struct.unpack_from(
                ">IHH", language, HEADER_SIZE + group_base + index * 8
            )
            self.assertLess(begin, finish)
            terminal, _ = struct.unpack_from(">HH", language, HEADER_SIZE + line_base + finish - 4)
            if document == 0x801F41BC:  # final model name intentionally stays native
                self.assertNotEqual(terminal, 0xFFFF)
            else:
                self.assertEqual(terminal, 0xFFFF)
        self.assertEqual(language[end:], trailer)
        self.assertEqual(unpack_resource(language, "message", expected_trailer=trailer), entries)
        damaged = bytearray(rom)
        damaged[0x1DCA64] ^= 1
        with self.assertRaisesRegex(ValueError, "source digest"):
            compile_mini(bytes(damaged), LOCALE / "help-text.json", load_glyphs(), table_len)
