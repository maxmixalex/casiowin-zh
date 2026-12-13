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
