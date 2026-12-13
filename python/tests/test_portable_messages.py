# SPDX-License-Identifier: GPL-3.0-only
"""Resource compilation is independent of unrelated ROM data."""

import os
import unittest
from pathlib import Path

from casiowin_zh.build import build_language
from casiowin_zh.catalog import (
    LOCALE,
    TARGET,
    load_glyphs,
    load_int_list,
    load_menus,
    load_object,
    text_width,
)
from casiowin_zh.native import NATIVE_HEADER, unpack_resource
from casiowin_zh.portable_messages import (
    RESET_BANNER_SOURCE,
    compile_messages,
    portable_message_text,
)
from casiowin_zh.porting import (
    build_menu_only,
    discover_tables,
    english_table,
    reviewed_menu_entries,
)


class PortableResourcesTest(unittest.TestCase):
    def test_reset_banner_layout(self) -> None:
        translations = load_object(LOCALE / "messages.json")
        layouts = load_object(LOCALE / "messages-portable.json")
        banner = portable_message_text(334, RESET_BANNER_SOURCE, translations, layouts)
        self.assertEqual(banner, "*****    重置    *****")
        self.assertEqual(text_width(banner), 124)
        self.assertLessEqual(text_width(banner), 21 * 6)
        self.assertEqual(
            portable_message_text(334, RESET_BANNER_SOURCE, translations, {}), "重置设置"
        )
        with self.assertRaisesRegex(ValueError, "Unreviewed message layout"):
            portable_message_text(334, b"RESET\0", translations, layouts)
        with self.assertRaisesRegex(ValueError, "preserve its original decorations"):
            portable_message_text(334, RESET_BANNER_SOURCE, translations, {"334": "重置"})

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
                {
                    **load_object(LOCALE / "messages.json"),
                    **load_object(LOCALE / "messages-portable.json"),
                },
                load_glyphs(LOCALE / "glyphs.json"),
                mixed_spacing=True,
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
        self.assertEqual(count, 637 + len(additions))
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
