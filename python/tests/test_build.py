# SPDX-License-Identifier: GPL-3.0-only
import json
import os
import shutil
import tempfile
import unittest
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
        self.assertEqual(len(catalog), 374)
        self.assertEqual(len({row.index for row in catalog}), 374)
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
        self.assertEqual(sum(g.code is not None for g in glyphs.values()), 333)
        self.assertEqual(sum(g.scope == "context" for g in glyphs.values()), 149)

    def test_context_tables(self) -> None:
        rules = load_context()
        glyphs = load_glyphs()
        self.assertEqual(len(rules), 638)
        self.assertEqual(sum(bool(r.secondary_translation) for r in rules), 54)
        records, pool = compile_context(rules, glyphs)
        self.assertEqual(len(records), 15336)
        self.assertEqual(len(pool), 9382)
        self.assertEqual(len(compile_glyphs(glyphs)), 4008)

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
            self.assertEqual(actual, labels)

    def test_overlay_identity(self) -> None:
        recipe = load_object(TARGET)
        self.assertIs(recipe["simulation_only"], True)
        self.assertIs(recipe["mini_experiment"], False)
        self.assertEqual(recipe["dynamic_rule_count"], 638)
        self.assertEqual(recipe["menu_count"], 374)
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
