# SPDX-License-Identifier: GPL-3.0-only
"""Portable help resource and native Mini layout regressions."""

import os
import unittest
from pathlib import Path

from casiowin_zh.build import OS_END, OS_START, ROM_SIZE, build_localization
from casiowin_zh.catalog import (
    LOCALE,
    encode_text,
    load_glyphs,
    load_object,
    object_dict,
    text_value,
    text_width,
)
from casiowin_zh.mini import MINI_LABEL_SITES
from casiowin_zh.native import sha256
from casiowin_zh.portable_mini import (
    build_mini_experiment,
    discover_layout,
    select_sources,
    source_offsets,
)


class PortableMiniTest(unittest.TestCase):
    def test_source_requires_complete_digest(self) -> None:
        source = b"HELP|reviewed text\0"
        rom = bytearray(ROM_SIZE)
        rom[OS_START : OS_START + len(source)] = source
        rom[OS_START + 100 : OS_START + 100 + len(source)] = source
        signature = {"prefix": source[:2].hex(), "size": len(source)}
        self.assertEqual(
            source_offsets(bytes(rom), sha256(source), signature), [OS_START, OS_START + 100]
        )
        rom[OS_START + 8] ^= 1
        self.assertEqual(source_offsets(bytes(rom), sha256(source), signature), [OS_START + 100])
        with self.assertRaises(ValueError):
            source_offsets(bytes(rom), sha256(source), {"prefix": "01", "size": 4097})

    def test_old_document_catalog_width_and_glyphs(self) -> None:
        variants = load_object(LOCALE / "help-legacy-variants.json")["documents"]
        assert isinstance(variants, list)
        self.assertEqual(len(variants), 5)
        glyphs = load_glyphs()
        for item in variants:
            lines = object_dict(item)["lines"]
            assert isinstance(lines, list)
            for line in lines:
                if line is not None:
                    text = text_value(line)
                    self.assertLessEqual(text_width(text), 128)
                    encode_text(text, glyphs, context=True, help_text=True)

    def test_owned_205_full_mini_port(self) -> None:
        path = os.environ.get("CASIOWIN_TEST_ROM")
        if not path:
            self.skipTest("CASIOWIN_TEST_ROM not supplied")
        rom = Path(path).read_bytes()
        _, callers = discover_layout(rom)
        selected = select_sources(rom, callers)
        self.assertEqual(selected.labels.keys(), MINI_LABEL_SITES)
        result = build_mini_experiment(rom)
        self.assertEqual(
            (result.labels, result.documents, result.lines, result.glyphs), (118, 14, 359, 101)
        )
        self.assertEqual(result.render.language, build_localization(rom).language)
        self.assertEqual(result.render.image[:OS_START], rom[:OS_START])
        self.assertEqual(result.render.image[OS_END:], rom[OS_END:])
        restored = bytearray(result.render.image)
        for offset, before, after in result.render.ranges:
            self.assertEqual(restored[offset : offset + len(after)], after)
            restored[offset : offset + len(before)] = before
        self.assertEqual(bytes(restored), rom)

    def test_owned_202_source_variants_and_unverified_abi(self) -> None:
        path = os.environ.get("CASIOWIN_TEST_PORT_ROM")
        if not path:
            self.skipTest("CASIOWIN_TEST_PORT_ROM not supplied")
        rom = Path(path).read_bytes()
        selection = select_sources(rom, {})
        self.assertEqual(len(selection.documents), 14)
        original = load_object(LOCALE / "help-text.json")["documents"]
        assert isinstance(original, list)
        digests = {text_value(object_dict(row)["sha256"]) for row in original}
        self.assertEqual(
            sum(
                text_value(row["sha256"]) not in digests for _, row in selection.documents.values()
            ),
            5,
        )
        with self.assertRaisesRegex(ValueError, "Unverified Mini caller ABI"):
            discover_layout(rom)
