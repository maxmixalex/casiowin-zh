# SPDX-License-Identifier: GPL-3.0-only
import json
import os
import shutil
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from casiowin_zh.bitmap import menu_icon
from casiowin_zh.build import (
    LANG_SHA256,
    MANIFEST_SHA256,
    MENU_SHA256,
    ROM_SIZE,
    build_localization,
    require_rom,
)
from casiowin_zh.catalog import (
    CONTEXT_POOL_LIMIT,
    CONTEXT_RECORD,
    CONTEXT_RECORD_LIMIT,
    GLYPH_RECORD_SIZE,
    GLYPH_TABLE_LIMIT,
    LOCALE,
    TARGET,
    compile_context,
    compile_glyphs,
    encode_text,
    load_context,
    load_glyphs,
    load_menus,
    load_object,
)
from casiowin_zh.native import sha256


class BuildTest(unittest.TestCase):
    def test_menu_catalog(self) -> None:
        catalog = load_menus()
        self.assertEqual(len(catalog), 471)
        self.assertEqual(len({row.index for row in catalog}), 471)
        glyphs = load_glyphs()
        self.assertTrue(all(c in glyphs for row in catalog for c in row.translation))
        by_id = {row.index: row.translation for row in catalog}
        self.assertEqual(by_id[755], "坐标")
        self.assertEqual(by_id[757], "轴")
        self.assertEqual(by_id[816], "期初")
        self.assertEqual(by_id[817], "期末")
        self.assertEqual(by_id[697], "每年")
        self.assertEqual(by_id[707], "半年")
        self.assertEqual(by_id[708], "交集")
        self.assertEqual(by_id[709], "并集")
        for first, second in ((8, 461), (9, 462), (21, 455), (22, 456), (26, 443), (30, 432)):
            self.assertEqual(by_id[first], by_id[second])

    def test_message_inventory(self) -> None:
        glyphs = load_glyphs()
        self.assertEqual(len(load_object(LOCALE / "messages.json")), 80)
        self.assertEqual(sum(g.code is not None for g in glyphs.values()), 370)
        self.assertEqual(sum(g.scope == "context" for g in glyphs.values()), 186)

    def test_context_tables(self) -> None:
        rules = load_context()
        glyphs = load_glyphs()
        self.assertEqual(len(rules), 801)
        self.assertEqual(sum(bool(r.secondary_translation) for r in rules), 66)
        records, pool = compile_context(rules, glyphs)
        self.assertEqual(len(records), 12832)
        self.assertEqual(len(pool), 11599)
        self.assertEqual(len(compile_glyphs(glyphs)), 3710)

    def test_setup_digit_fields_preserve_original_digit(self) -> None:
        rules = load_context()
        for caller in (0x8016AB2A, 0x8016AB56):
            for prefix, translation in ((b"Fix", "定点"), (b"Sci", "科学")):
                matching = [
                    rule
                    for rule in rules
                    if rule.caller == caller and rule.pattern.startswith(prefix)
                ]
                self.assertEqual(len(matching), 1)
                rule = matching[0]
                self.assertEqual(rule.pattern, prefix + b"\x01\0")
                self.assertEqual((rule.x, rule.bound, rule.start, rule.end), (13, 20, 13, 16))
                self.assertEqual(rule.translation, translation)

    def test_statistics_fields_preserve_values(self) -> None:
        rules = load_context()
        labels = {
            (b"Data    :\x02", 8, "数据"),
            (b"List\x02", 4, "列表"),
            (b"Freq\x02", 4, "频数"),
            (b"Save Res:\x02", 8, "保存结果"),
            (b"C-Level :\x02", 8, "置信度"),
            (b"Execute".ljust(21) + b"\0", 20, "执行"),
        }
        for caller in (0x8006F884, 0x8006F890):
            actual = {
                (rule.pattern, rule.end, rule.translation)
                for rule in rules
                if rule.caller == caller and (rule.x, rule.bound, rule.start) == (0, 20, 0)
            }
            self.assertLessEqual(labels, actual)

    def test_central_tail_precedes_generic_rule(self) -> None:
        menus = {row.index: row.translation for row in load_menus()}
        self.assertEqual(menus[91], "中心")
        self.assertEqual(menus[566], "比例")
        self.assertEqual(menus[1080], "上页")
        self.assertEqual(menus[1081], "下页")
        rules = load_context()
        for caller in (0x8006F884, 0x8006F890):
            matching = [
                rule for rule in rules if rule.caller == caller and rule.pattern.startswith(b"Tail")
            ]
            exact = next(rule for rule in matching if rule.pattern == b"Tail    :Central\0")
            generic = next(rule for rule in matching if rule.pattern == b"Tail    :\x02")
            self.assertLess(matching.index(exact), matching.index(generic))
            self.assertEqual(exact.secondary_translation, "中心")
            self.assertEqual((exact.secondary_start, exact.secondary_end), (9, 20))

    def test_open_frame_descenders(self) -> None:
        glyphs = load_glyphs()
        stock = bytes.fromhex("ffffe08000009f0000800000800000800000800000818080")
        rendered = menu_icon(stock, "上页", glyphs)
        self.assertEqual(rendered[:3], stock[:3])
        self.assertEqual(rendered, menu_icon(stock[:-3] + bytes.fromhex("800000"), "上页", glyphs))
        for y in range(1, 8):
            self.assertEqual(rendered[3 * y] & 0x80, stock[3 * y] & 0x80)
            self.assertEqual(rendered[3 * y + 2] & 31, stock[3 * y + 2] & 31)
        # A graphic or an unknown frame must not be treated as a plain label.
        graphic = bytearray(stock)
        graphic[3] |= 0x40
        with self.assertRaises(ValueError):
            menu_icon(bytes(graphic), "上页", glyphs)

    def test_compact_context_round_trip(self) -> None:
        rules = load_context()
        glyphs = load_glyphs()
        records, pool = compile_context(rules, glyphs)
        self.assertEqual(CONTEXT_RECORD.size, 16)
        self.assertEqual(records[-CONTEXT_RECORD.size :], bytes(CONTEXT_RECORD.size))
        for index, rule in enumerate(rules):
            caller, pattern, first, x, bound, start, end, second, s_start, s_end = (
                CONTEXT_RECORD.unpack_from(records, index * CONTEXT_RECORD.size)
            )
            self.assertEqual(
                (caller, x, bound, start, end, s_start, s_end),
                (
                    rule.caller,
                    rule.x,
                    rule.bound,
                    rule.start,
                    rule.end,
                    rule.secondary_start,
                    rule.secondary_end,
                ),
            )
            self.assertGreater(pattern, 0)
            self.assertEqual(pool[pattern : pattern + len(rule.pattern)], rule.pattern)
            text = encode_text(rule.translation, glyphs, context=True)
            self.assertGreater(first, 0)
            self.assertEqual(pool[first : first + len(text)], text)
            if rule.secondary_translation:
                text = encode_text(rule.secondary_translation, glyphs, context=True)
                self.assertGreater(second, 0)
                self.assertEqual(pool[second : second + len(text)], text)
            else:
                self.assertEqual(second, 0)
        self.assertEqual(compile_context(rules, glyphs), (records, pool))

    def test_compact_glyph_round_trip(self) -> None:
        glyphs = load_glyphs()
        encoded = compile_glyphs(glyphs)
        self.assertEqual(GLYPH_RECORD_SIZE, 10)
        expected = []
        for _, glyph in sorted(glyphs.items()):
            if glyph.code is not None:
                expected.append(
                    glyph.code.to_bytes(2, "big")
                    + glyph.rows[:7]
                    + bytes([int(glyph.scope == "context")])
                )
        self.assertEqual(encoded, b"".join(expected) + bytes(GLYPH_RECORD_SIZE))
        self.assertLessEqual(len(encoded), GLYPH_TABLE_LIMIT)

    def test_compact_capacity_and_overflow(self) -> None:
        rules = load_context()
        glyphs = load_glyphs()
        rule = rules[0]
        capacity = CONTEXT_RECORD_LIMIT // CONTEXT_RECORD.size - 1
        self.assertEqual(capacity, 959)
        synthetic = [
            replace(rule, pattern=f"UNIQUE-FIELD-{i:04d}-END".encode() + b"\0") for i in range(750)
        ]
        records, pool = compile_context(synthetic, glyphs)
        self.assertLessEqual(len(records), CONTEXT_RECORD_LIMIT)
        self.assertGreater(len(pool), 0x3000)
        self.assertLessEqual(len(pool), CONTEXT_POOL_LIMIT)
        with self.assertRaisesRegex(ValueError, "rule table"):
            compile_context([rule] * (capacity + 1), glyphs)
        with self.assertRaisesRegex(ValueError, "text pool"):
            compile_context([replace(rule, pattern=b"A" * CONTEXT_POOL_LIMIT + b"\0")], glyphs)

    def test_statistics_catalog(self) -> None:
        rules = load_context()
        headings = [rule for rule in rules if rule.caller == 0x8006EECA]
        self.assertEqual(len(headings), 41)
        self.assertEqual(len({rule.pattern for rule in headings}), 41)
        menus = {row.index: row.translation for row in load_menus()}
        self.assertEqual(menus[824], "方差")
        self.assertEqual(menus[831], "单样")
        self.assertEqual(menus[836], "密度")
        self.assertEqual(menus[846], "累计")
        self.assertEqual(menus[1082], "拟合")

    def test_setup_fields_and_list_bank_digits(self) -> None:
        rules = load_context()
        fields = {
            b"Dynamic Type\0": "动态类型",
            b"Locus\0": "轨迹",
            b"Auto Calc\0": "自动计算",
            b"Show Cell\0": "单元格显示",
            b"Q1Q3 Type\0": "四分位算法",
        }
        for caller in (0x8016AADA, 0x8016AAE8):
            actual = {
                rule.pattern: rule.translation
                for rule in rules
                if rule.caller == caller and (rule.x, rule.bound) == (0, 12)
            }
            for pattern, translation in fields.items():
                self.assertEqual(actual[pattern], translation)
        for caller in (0x8016AB2A, 0x8016AB56):
            matching = [
                rule
                for rule in rules
                if rule.caller == caller and rule.pattern.startswith(b"File")
            ]
            self.assertEqual(len(matching), 6)
            for digit, rule in enumerate(matching, 1):
                self.assertEqual(rule.pattern, f"File{digit}".encode() + b"\0")
                self.assertEqual((rule.x, rule.bound, rule.start, rule.end), (13, 20, 13, 20))
                self.assertEqual(rule.translation, f"文件{digit}")
        self.assertFalse(any(rule.pattern.startswith(b"List\x01") for rule in rules))

    def test_extended_context_codes_are_scoped(self) -> None:
        glyphs = load_glyphs()
        extra = [
            glyph
            for glyph in glyphs.values()
            if glyph.code is not None and 0xE6C0 <= glyph.code <= 0xE6DE
        ]
        self.assertEqual(len(extra), 13)
        self.assertTrue(all(glyph.scope == "context" for glyph in extra))

    def test_overlay_identity(self) -> None:
        recipe = load_object(TARGET)
        self.assertIs(recipe["simulation_only"], True)
        self.assertIs(recipe["mini_experiment"], False)
        self.assertEqual(recipe["dynamic_rule_count"], 801)
        self.assertEqual(recipe["menu_count"], 471)
        self.assertEqual(recipe["dynamic_record_version"], 4)
        self.assertEqual(recipe["glyph_record_version"], 2)
        self.assertNotIn("xor_hex", TARGET.read_text(encoding="utf-8"))

    def test_source_label_changes_bitmap(self) -> None:
        glyphs = load_glyphs()
        stock = bytes(24)
        a = menu_icon(stock, "计算", glyphs)
        b = menu_icon(stock, "统计", glyphs)
        self.assertNotEqual(a, b)
        self.assertEqual(a[:3], stock[:3])
        with self.assertRaises(ValueError):
            menu_icon(stock, "计算器", glyphs)

    def test_scoped_codes_rejected_outside_context(self) -> None:
        glyphs = load_glyphs()
        char = next(c for c, glyph in glyphs.items() if glyph.scope == "context")
        with self.assertRaises(ValueError):
            encode_text(char, glyphs)
        self.assertEqual(len(encode_text(char, glyphs, context=True)), 3)
        with self.assertRaises(ValueError):
            encode_text("\U0001f600", glyphs)

    def test_rom_rejects_wrong_length(self) -> None:
        with self.assertRaises(ValueError):
            require_rom(b"bad")

    def test_rom_rejects_wrong_fingerprint(self) -> None:
        with self.assertRaises(ValueError):
            require_rom(bytes(ROM_SIZE))

    def test_owned_rom_reproduction(self) -> None:
        path = os.environ.get("CASIOWIN_TEST_ROM")
        if not path:
            self.skipTest("CASIOWIN_TEST_ROM not supplied")
        rom_path = Path(path)
        original = rom_path.read_bytes()
        result = build_localization(original)
        self.assertEqual(sha256(result.language), LANG_SHA256)
        self.assertEqual(sha256(result.menu), MENU_SHA256)
        self.assertEqual(
            sha256((json.dumps(result.manifest, indent=2) + "\n").encode()),
            MANIFEST_SHA256,
        )
        self.assertEqual(rom_path.read_bytes(), original)

    def test_edited_locale_is_preview_only(self) -> None:
        path = os.environ.get("CASIOWIN_TEST_ROM")
        if not path:
            self.skipTest("CASIOWIN_TEST_ROM not supplied")
        rom = Path(path).read_bytes()
        with tempfile.TemporaryDirectory() as tmp:
            locale = Path(tmp) / "locale"
            shutil.copytree(LOCALE, locale)
            file = locale / "menus.tsv"
            lines = file.read_text(encoding="utf-8").splitlines()
            fields = lines[1].split("\t")
            fields[2] = "统计" if fields[2] != "统计" else "计算"
            lines[1] = "\t".join(fields)
            file.write_text("\n".join(lines) + "\n", encoding="utf-8")
            result = build_localization(rom, locale, preview=True)
            self.assertIs(result.manifest["preview_only"], True)
            self.assertNotEqual(sha256(result.menu), MENU_SHA256)
            with self.assertRaises(ValueError):
                build_localization(rom, locale)
