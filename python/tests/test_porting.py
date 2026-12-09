# SPDX-License-Identifier: GPL-3.0-only
"""Public synthetic checks and optional locally owned firmware port tests."""

import os
import unittest
from pathlib import Path

from casiowin_zh.build import OS_START, build_menu
from casiowin_zh.catalog import LOCALE, load_glyphs
from casiowin_zh.native import Entries, pack_native, unpack_resource
from casiowin_zh.porting import (
    build_menu_only,
    discover_tables,
    english_table,
    inventory,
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
        self.assertEqual(
            same_entries([b"a", None, b"b"], [b"a", b"x", None, b"b"]), {0: 0, 2: 3}
        )

    def test_owned_202(self) -> None:
        path = os.environ.get("CASIOWIN_TEST_PORT_ROM")
        if not path:
            self.skipTest("CASIOWIN_TEST_PORT_ROM not supplied")
        rom = Path(path).read_bytes()
        data, profile, count = build_menu_only(rom)
        self.assertEqual((profile, count), ("casio-menu-0202", 625))
        table = english_table(discover_tables(rom), "menu")
        entries = unpack_resource(data, "menu", count=1102, identity=table.identity)
        self.assertEqual(entries[0], b"Chinese\0")
        self.assertEqual(
            sum(a != b for a, b in zip(entries[1:], table.entries[1:], strict=True)), 625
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
        self.assertEqual((profile, count), ("casio-menu-0205", 638))
        self.assertEqual(data, build_menu(rom, LOCALE, load_glyphs(LOCALE / "glyphs.json")))
