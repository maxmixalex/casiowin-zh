# SPDX-License-Identifier: GPL-3.0-only
"""Public synthetic checks and optional locally owned firmware port tests."""

import os
import unittest
from pathlib import Path

from casiowin_zh.bitmap import menu_icon
from casiowin_zh.build import OS_START, build_menu
from casiowin_zh.catalog import LOCALE, load_glyphs
from casiowin_zh.native import Entries, pack_native, sha256, unpack_resource
from casiowin_zh.porting import (
    NativeTable,
    build_menu_only,
    discover_tables,
    english_table,
    inventory,
    retain_native_menu,
    reviewed_menu_entries,
    same_entries,
)


class PortingTest(unittest.TestCase):
    def fixture(self) -> bytes:
        message: Entries = [b"English\0", b"Test\0", b"Next\0"] + [None] * 97
        menu: Entries = [b"English\0", bytes(range(24)), bytes(range(24))] + [None] * 97
        return (
            b"CASIOWIN"
            + pack_native(message, "message", identity=(b"GY363\0\0\0", 2, 1))
            + pack_native(menu, "menu", identity=(b"PowerUSB", 2, 0))
        )

    def test_resource_discovery_and_bootcode_independence(self) -> None:
        data = self.fixture()
        tables = discover_tables(data)
        self.assertEqual([t.kind for t in tables], ["message", "menu"])
        self.assertEqual(len(english_table(tables, "menu").entries), 100)
        self.assertEqual(discover_tables(bytes([0xA5]) * OS_START + data), tables)
        self.assertEqual(inventory(data)["installable"], False)

    def test_unknown_menu_not_generated(self) -> None:
        with self.assertRaisesRegex(ValueError, "not been audited"):
            build_menu_only(self.fixture())

    def test_alignment_excludes_absent_entries(self) -> None:
        self.assertEqual(same_entries([b"a", None, b"b"], [b"a", b"x", None, b"b"]), {0: 0, 2: 3})

    def test_preserve_numeric_menu_not_go(self) -> None:
        numeric = bytes.fromhex("ffffe0800000839c00821400839400829400839c00800000")
        go = bytes.fromhex("ffffe08000008e0c009012009612009212008c0c00800000")
        self.assertTrue(retain_native_menu(994, numeric))
        self.assertFalse(retain_native_menu(965, go))
        with self.assertRaisesRegex(ValueError, "Numeric menu source"):
            retain_native_menu(994, go)

    def test_owned_202(self) -> None:
        path = os.environ.get("CASIOWIN_TEST_PORT_ROM")
        if not path:
            self.skipTest("CASIOWIN_TEST_PORT_ROM not supplied")
        rom = Path(path).read_bytes()
        data, profile, count = build_menu_only(rom)
        table = english_table(discover_tables(rom), "menu")
        self.assertEqual(
            (profile, count), ("casio-menu-0202", 625 + len(reviewed_menu_entries(table)))
        )
        entries = unpack_resource(data, "menu", count=1102, identity=table.identity)
        self.assertEqual(entries[0], b"Chinese\0")
        self.assertEqual(entries[994], table.entries[994])
        self.assertNotEqual(entries[965], table.entries[965])
        self.assertEqual(
            sum(a != b for a, b in zip(entries[1:], table.entries[1:], strict=True)), count
        )
        self.assertEqual(build_menu_only(rom[OS_START:])[0], data)
        self.assertEqual(build_menu_only(bytes([0xA5]) * OS_START + rom[OS_START:])[0], data)
        self.assertIsNone(inventory(rom)["full_patch_target"])

    def test_owned_205_unchanged(self) -> None:
        path = os.environ.get("CASIOWIN_TEST_ROM")
        if not path:
            self.skipTest("CASIOWIN_TEST_ROM not supplied")
        rom = Path(path).read_bytes()
        data, profile, count = build_menu_only(rom)
        table = english_table(discover_tables(rom), "menu")
        additions = reviewed_menu_entries(table)
        self.assertEqual((profile, count), ("casio-menu-0205", 637 + len(additions)))
        fixed = build_menu(rom, LOCALE, load_glyphs(LOCALE / "glyphs.json"))
        self.assertEqual(
            sha256(fixed), "f618c58a7a0964fc06c947c0f9f856e5df0465769006bd86056b54d7f805f828"
        )
        old, new = (
            unpack_resource(payload, "menu", count=len(table.entries), identity=table.identity)
            for payload in (fixed, data)
        )
        self.assertEqual(
            {i for i, (a, b) in enumerate(zip(old, new, strict=True)) if a != b},
            {994, *(entry.index for entry in additions)},
        )

    def test_portable_direction_and_guide_menu_labels(self) -> None:
        originals = {
            122: "ffffe0800000a48880a44900bccb80a54900a4a900800000",
            124: "ffffe0800000a0c440a12440a12540a12540b8c280800000",
            564: "ffffe08000009e23e0a04080a6f880a210809e2080800000",
            957: "ffffe0800000969080a49080a692a0a491c096d880800000",
            958: "ffffe0800000969080a491c0a692a0a4908096d880800000",
            959: "ffffe0800000969080a49040a693e0a4904096d880800000",
            960: "ffffe0800000969080a49100a693e0a4910096d880800000",
            1026: "fffff0fa8ac0fabab0c98ad0aabde0aabd90aa8de0ffffc0",
            1027: "ffffe0800000a25d40a29140ab1c80a29080a25c80800000",
        }
        expected = {
            122: "半",
            124: "低",
            564: "图文",
            957: "下移",
            958: "上移",
            959: "右移",
            960: "左移",
            1026: "多键",
            1027: "单键",
        }
        entries: Entries = [None] * 1119
        for index, raster in originals.items():
            entries[index] = bytes.fromhex(raster)
        table = NativeTable(0, 0, "menu", (b"PowerUSB", 2, 5), entries, "")
        selected = reviewed_menu_entries(table)
        self.assertEqual({entry.index: entry.translation for entry in selected}, expected)
        glyphs = load_glyphs()
        for entry in selected:
            original = entries[entry.index]
            assert original is not None
            rendered = menu_icon(original, entry.translation, glyphs)
            self.assertNotEqual(original, rendered)
            self.assertEqual(rendered[:3], original[:3])
            self.assertTrue(all((rendered[y] & 31) == (original[y] & 31) for y in range(2, 24, 3)))
            if entry.index == 1026:
                # Filled labels retain seven glyph rows; their last row
                # may lose pixels to the glyph, but must not extend the
                # original filled silhouette into its reserved bevel.
                self.assertEqual(rendered[-1] & 0x20, original[-1] & 0x20)
                self.assertEqual(
                    int.from_bytes(rendered[-3:], "big") & ~int.from_bytes(original[-3:], "big"),
                    0,
                )
        # Similar English text must never admit a different native bitmap.
        entries[957] = entries[958]
        self.assertNotIn(957, {entry.index for entry in reviewed_menu_entries(table)})

    def test_reviewed_menu_addition_requires_exact_native_bitmap(self) -> None:
        original = bytes.fromhex("ffffe0800000c5d120ed1b50d5d550c51150c5d120800000")
        entries: Entries = [None] * 1102
        entries[1054] = original
        table = NativeTable(0, 0, "menu", (b"PowerUSB", 2, 0), entries, "")
        self.assertEqual(
            [
                (entry.index, entry.source, entry.translation)
                for entry in reviewed_menu_entries(table)
            ],
            [(1054, "MEMO", "明细")],
        )
        self.assertNotEqual(menu_icon(original, "明细", load_glyphs()), original)
        entries[1054] = original[:-1] + b"\x01"
        self.assertEqual(reviewed_menu_entries(table), [])
