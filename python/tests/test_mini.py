# SPDX-License-Identifier: GPL-3.0-only
"""Auxiliary language data, compact glyph scope, and native viewer line layout."""

import os
import struct
import unittest
from pathlib import Path

from casiowin_zh.build import build_localization
from casiowin_zh.catalog import (
    LOCALE,
    encode_text,
    load_glyphs,
    load_object,
    object_dict,
    text_value,
    text_width,
)
from casiowin_zh.mini import (
    MINI_LIMIT,
    MINI_MAGIC,
    PREVIEW_SENSOR_CALLER,
    PREVIEW_SENSOR_OFFSETS,
    compile_mini,
    native_help_lines,
    preview_interval_translation,
)
from casiowin_zh.native import COUNTS, HEADER_SIZE, read_native, unpack_resource


class MiniTest(unittest.TestCase):
    def test_native_help_wrapping(self) -> None:
        self.assertEqual(
            native_help_lines(b"A" * 30 + b"|B|"),
            [(0, 29, b"A" * 30), (0, 30, b""), (1, 32, b"B"), (2, 33, b"")],
        )
        self.assertEqual(native_help_lines(b"X" * 31), [(0, 29, b"X" * 30), (0, 31, b"X")])

    def test_preview_interval_unit_grammar(self) -> None:
        for raw, unit in (
            (b"0.02sec\0", "秒"),
            (b"123.456sec\0", "秒"),
            (b"1min\0", "分钟"),
            (b"12min\0", "分钟"),
            (b"20\xe6Ksec\0", "微秒"),
        ):
            self.assertEqual(preview_interval_translation(raw), unit)
        for raw in (
            b"TRIGGER\0",
            b"sec\0",
            b".2sec\0",
            b"12seconds\0",
            b"12345678sec\0",
            b"12min",
            b"12min\0x",
            b"20\xe6Jsec\0",
            b"20\xe6Kmin\0",
            b"20msec\0",
            b"-2sec\0",
            b"1e3sec\0",
        ):
            self.assertIsNone(preview_interval_translation(raw))

    def test_help_uses_full_size_shared_glyphs(self) -> None:
        self.assertEqual(text_width("采样(EA)"), 40)
        catalog = load_object(LOCALE / "help-text.json")
        labels, documents = catalog["labels"], catalog["documents"]
        assert isinstance(labels, list) and isinstance(documents, list)
        for label in map(object_dict, labels):
            x = label["draw_x"]
            assert type(x) is int
            self.assertLessEqual(x + text_width(text_value(label["translation"])), 128)
        for document in map(object_dict, documents):
            lines = document["lines"]
            assert isinstance(lines, list)
            for line in lines:
                if line is not None:
                    self.assertLessEqual(text_width(text_value(line)), 128)

    def test_preview_title_decoration_and_sensor_identity(self) -> None:
        catalog = load_object(LOCALE / "help-text.json")
        labels = catalog["labels"]
        assert isinstance(labels, list)
        titles = [row for row in map(object_dict, labels) if row["caller"] == "800CE80E"]
        self.assertEqual(len(titles), 2)
        for row in titles:
            text = text_value(row["translation"])
            self.assertTrue(text.startswith("= ") and text.endswith(" ="))
            self.assertEqual(row["draw_x"], (128 - text_width(text)) // 2)
        sensors = {
            row["sensor_id"]: int(text_value(row["offset"]), 16)
            for row in map(object_dict, labels)
            if int(text_value(row["caller"]), 16) == PREVIEW_SENSOR_CALLER
        }
        self.assertEqual(sensors, PREVIEW_SENSOR_OFFSETS)
        self.assertEqual(len(sensors), 107)
        self.assertTrue(all(not 2001 <= sensor_id <= 2099 for sensor_id in PREVIEW_SENSOR_OFFSETS))

    def test_sensor_mixed_script_padding(self) -> None:
        labels = load_object(LOCALE / "help-text.json")["labels"]
        assert isinstance(labels, list)
        names = {
            row["sensor_id"]: text_value(row["translation"])
            for row in map(object_dict, labels)
            if "sensor_id" in row
        }
        for sensor_id, text in (
            (31, "pH 值"),
            (342, "pH 值"),
            (353, "UVA 紫外线"),
            (354, "UVB 紫外线"),
        ):
            self.assertEqual(names[sensor_id], text)
            self.assertLessEqual(text_width(text), 60)

    def test_preview_retains_sensor_variant(self) -> None:
        labels = load_object(LOCALE / "help-text.json")["labels"]
        assert isinstance(labels, list)
        names = {
            row["sensor_id"]: text_value(row["translation"])
            for row in map(object_dict, labels)
            if "sensor_id" in row
        }
        for variants in (
            (7, 8),
            (11, 12, 90, 91),
            (23, 24),
            (28, 29, 92, 93),
            (58, 59, 60, 61, 62, 63),
            (302, 303, 304, 305, 306),
            (30, 89),
            (343, 344),
            (313, 314, 315),
            (316, 317),
            (335, 336, 337),
        ):
            self.assertEqual(len({names[variant] for variant in variants}), len(variants))
            self.assertTrue(all(text_width(names[variant]) <= 60 for variant in variants))

    def test_help_only_glyphs_rejected_in_body(self) -> None:
        glyphs = load_glyphs()
        extra = [char for char, glyph in glyphs.items() if glyph.scope == "help"]
        self.assertEqual(len(extra), 102)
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
        code, trailer, text, glyphs, count, documents, lines, detached = compile_mini(
            rom, LOCALE / "help-text.json", load_glyphs(), table_len
        )
        self.assertEqual(detached, b"")
        self.assertLessEqual(len(code), MINI_LIMIT)
        self.assertEqual(trailer.lstrip(b"\0")[:4], MINI_MAGIC)
        self.assertEqual((count, documents, lines), (101, 14, 359))
        self.assertEqual(text - glyphs, 1020)
        source = load_glyphs()
        catalog = load_object(LOCALE / "help-text.json")
        labels, documents_catalog = catalog["labels"], catalog["documents"]
        assert isinstance(labels, list) and isinstance(documents_catalog, list)
        strings = [text_value(object_dict(label)["translation"]) for label in labels]
        for document in map(object_dict, documents_catalog):
            translated_lines = document["lines"]
            assert isinstance(translated_lines, list)
            strings.extend(text_value(line) for line in translated_lines if line is not None)
        used = {char for value in strings for char in value if ord(char) >= 128}
        self.assertEqual(len(used), 375)
        expected = bytearray()
        help_only = {char for char in used if source[char].scope == "help"}
        self.assertEqual(len(help_only), 101)
        for char in sorted(help_only):
            code_value = source[char].code
            assert code_value is not None
            expected.extend(struct.pack(">H", code_value) + source[char].rows)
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
