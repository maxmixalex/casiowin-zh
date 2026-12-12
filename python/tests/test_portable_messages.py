# SPDX-License-Identifier: GPL-3.0-only
"""Resource compilation is independent of unrelated ROM data."""

import os
import unittest
from pathlib import Path

from casiowin_zh.build import build_language
from casiowin_zh.catalog import LOCALE, TARGET, load_glyphs, load_int_list, load_menus, load_object
from casiowin_zh.native import NATIVE_HEADER, unpack_resource
from casiowin_zh.portable_messages import compile_messages
from casiowin_zh.porting import (
    build_menu_only,
    discover_tables,
    english_table,
    reviewed_menu_entries,
)


class PortableResourcesTest(unittest.TestCase):
    def test_owned_resources(self) -> None:
        path = os.environ.get("CASIOWIN_TEST_ROM")
        if not path:
            self.skipTest("CASIOWIN_TEST_ROM not supplied")
        rom = Path(path).read_bytes()
        message = compile_messages(rom)
        ids = load_int_list(load_object(TARGET)["active_ids"])
        self.assertEqual(
            (message.language, message.matches, message.table_length),
            build_language(
                rom,
                ids,
                load_object(LOCALE / "messages.json"),
                load_glyphs(LOCALE / "glyphs.json"),
            ),
        )
        table = english_table(discover_tables(rom), "menu")
        additions = reviewed_menu_entries(table)
        menu_ids = {x.index for x in (*load_menus(), *additions)}
        index = next(
            i for i, x in enumerate(table.entries) if i and i not in menu_ids and x is not None
        )
        body = table.offset + NATIVE_HEADER.size + 2 * len(table.entries)
        at = table.offset + NATIVE_HEADER.size + 2 * index
        pos = body + int.from_bytes(rom[at : at + 2], "big")
        variant = bytearray(rom)
        variant[pos] ^= 1
        payload, _, count = build_menu_only(bytes(variant))
        self.assertEqual(count, 638 + len(additions))
        entries = unpack_resource(
            payload, "menu", count=len(table.entries), identity=table.identity
        )
        self.assertEqual(entries[index], bytes(variant[pos : pos + 24]))
        # A changed translated entry must not silently receive a stale translation.
        index = min(menu_ids)
        at = table.offset + NATIVE_HEADER.size + 2 * index
        pos = body + int.from_bytes(rom[at : at + 2], "big")
        variant[pos] ^= 1
        with self.assertRaisesRegex(ValueError, "differ from the audited catalog"):
            build_menu_only(bytes(variant))

    def test_owned_legacy(self) -> None:
        path = os.environ.get("CASIOWIN_TEST_PORT_ROM")
        if not path:
            self.skipTest("CASIOWIN_TEST_PORT_ROM not supplied")
        result = compile_messages(Path(path).read_bytes())
        self.assertEqual((result.body_offset, result.translated_count), (1814, 41))
