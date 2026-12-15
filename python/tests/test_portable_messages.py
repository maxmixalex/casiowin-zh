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
    load_portable_glyphs,
    object_dict,
    text_value,
    text_width,
)
from casiowin_zh.native import NATIVE_HEADER, unpack_resource
from casiowin_zh.portable_messages import (
    PORTABLE_LANGUAGE_NAME,
    RESET_BANNER_SOURCE,
    check_promoted_codes,
    compile_messages,
    portable_message_cells,
    portable_message_text,
    reviewed_message_entries,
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

    def test_version_heading_native_field_width(self) -> None:
        self.assertEqual(portable_message_cells(646, b"Message              \0"), 20)
        self.assertEqual(portable_message_cells(647, b"Menu                 \0"), 20)
        self.assertEqual(portable_message_cells(649, b"User Name            \0"), 20)
        with self.assertRaisesRegex(ValueError, "Unreviewed native version heading"):
            portable_message_cells(646, b"Other\0")

    def test_reviewed_message_source_binding(self) -> None:
        rows = load_object(LOCALE / "messages-portable-extra.json")
        entries: list[bytes | None] = [None] * 1050
        for key, value in rows.items():
            row = object_dict(value)
            entries[int(key)] = text_value(row["source"]).encode("ascii") + b"\0"
        ids = load_int_list(load_object(TARGET)["active_ids"])
        selected = reviewed_message_entries(entries, ids)
        self.assertEqual(len(selected), 84)
        # The stock getter appends USB/3pin, On/Off and the capture destination
        # before the full-row translator sees the buffer.
        self.assertTrue({553, 554, 555}.isdisjoint([*ids, *selected]))
        self.assertEqual(selected[163], "行变换")
        entries[163] = b"Different source\0"
        self.assertNotIn(163, reviewed_message_entries(entries, ids))
        self.assertEqual(len(reviewed_message_entries(entries[:900], ids)), 77)
        entries[537] = b"Different warning line\0"
        self.assertTrue(
            all(i not in reviewed_message_entries(entries, ids) for i in range(536, 542))
        )
        self.assertEqual(load_glyphs()["启"].scope, "menu")
        self.assertEqual(load_glyphs()["视"].scope, "context")
        glyphs = load_portable_glyphs(LOCALE, "sh4a")
        self.assertEqual(glyphs["行"].scope, "message")
        self.assertEqual(glyphs["启"].rows, load_glyphs()["启"].rows)
        self.assertEqual(glyphs["启"].scope, "message")
        self.assertEqual(glyphs["教"].scope, "message")
        self.assertNotIn("教", load_glyphs())
        self.assertEqual(glyphs["视"].scope, "context")
        code = glyphs["行"].code
        assert code is not None
        entries[500] = code.to_bytes(2, "big") + b"\0"
        with self.assertRaisesRegex(ValueError, "collides with native resource"):
            check_promoted_codes(entries, glyphs)

    def test_owned_resources(self) -> None:
        path = os.environ.get("CASIOWIN_TEST_ROM")
        if not path:
            self.skipTest("CASIOWIN_TEST_ROM not supplied")
        rom = Path(path).read_bytes()
        message = compile_messages(rom)
        ids = load_int_list(load_object(TARGET)["active_ids"])
        stock_messages = english_table(discover_tables(rom), "message")
        message_additions = reviewed_message_entries(stock_messages.entries, ids)
        self.assertEqual(message.translated_count, len(ids) + len(message_additions))
        reference_language, reference_matches, reference_length = build_language(
            rom,
            ids + sorted(message_additions),
            {
                **load_object(LOCALE / "messages.json"),
                **load_object(LOCALE / "messages-portable.json"),
                **{str(i): text for i, text in message_additions.items()},
            },
            load_portable_glyphs(LOCALE, "sh4a"),
            mixed_spacing=True,
            language_name=PORTABLE_LANGUAGE_NAME,
        )
        self.assertEqual(
            (message.language, message.table_length), (reference_language, reference_length)
        )
        expected_matches = bytearray(reference_matches)
        for position, index in enumerate(ids + sorted(message_additions)):
            if index in (646, 647, 649):
                expected_matches[4 * position + 2] = 20
        self.assertEqual(message.matches, bytes(expected_matches))
        self.assertEqual(len(message.matches), 4 * message.translated_count)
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
        rom = Path(path).read_bytes()
        result = compile_messages(rom)
        table = english_table(discover_tables(rom), "message")
        ids = load_int_list(load_object(TARGET)["active_ids"])
        self.assertEqual(result.body_offset, 1814)
        self.assertEqual(
            result.translated_count, len(ids) + len(reviewed_message_entries(table.entries, ids))
        )
