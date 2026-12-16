# SPDX-License-Identifier: GPL-3.0-only
"""Offline distribution and placement invariants, independent of private ROMs."""

import hashlib
import json
import unittest
from dataclasses import replace
from pathlib import Path

from casiowin_zh.catalog import (
    CONTEXT_RECORD,
    ContextRule,
    compile_context,
    context_leading_padding,
    load_glyphs,
    portable_context_label,
)


class ManagerTests(unittest.TestCase):
    def test_single_file_distribution(self) -> None:
        root = Path(__file__).parents[2]
        catalog = (root / "installer/assets/catalog.dat").read_bytes()
        app = (root / "download/ZHINST.G1A").read_bytes()
        self.assertEqual(bytes(b ^ 255 for b in app[:8]), b"USBPower")
        self.assertLessEqual(len(app), 500 * 1024)
        self.assertEqual(app[0x10000 : 0x10000 + len(catalog)], catalog)
        self.assertIn(hashlib.sha256(catalog).hexdigest().encode(), app[:0x10000])
        for readme in ["README.md", "README.zh-CN.md"]:
            self.assertIn("download/ZHINST.G1A", (root / readme).read_text(encoding="utf-8"))

    def test_installer_catalog_covers_every_workflow(self) -> None:
        fixtures = Path(__file__).parent / "data"
        report = json.loads((fixtures / "portable-workflows-20261216.json").read_bytes())
        data = (Path(__file__).parents[2] / "installer/assets/catalog.dat").read_bytes()
        self.assertEqual(data[:4], b"CZ37")
        count = int.from_bytes(data[4:8], "big")
        self.assertEqual(count, len(report["samples"]))
        entries = {
            data[p : p + 32].hex(): data[p : p + 153] for p in range(8, 8 + 153 * count, 153)
        }
        for row in report["samples"]:
            entry = entries[row["os_sha256"]]
            self.assertEqual(entry[32:64].hex(), row["localized_os_sha256"])
            self.assertIn(entry[128], (5, 6))
            self.assertEqual(sorted(entry[129:135]), sorted(entry[135:141]))
            self.assertEqual(entry[128 + entry[128]], 36)
            self.assertEqual(entry[134 + entry[128]], 36)
            offset = int.from_bytes(entry[147:150], "big")
            spans = data[offset - 12 : offset]
            blocks = 1 + sum(
                end - start for start, end in zip(spans[::2], spans[1::2], strict=True)
            )
            sizes = [
                int.from_bytes(data[p : p + 2], "big")
                for p in (int.from_bytes(entry[i : i + 3], "big") for i in (141, 144))
            ]
            self.assertGreater(min(sizes), 0)
            self.assertLess(blocks * 1024 + sum(sizes) + 500 * 1024, 1024 * 1024)

    def test_field_offset_is_scoped_to_the_portable_renderer(self) -> None:
        glyphs = load_glyphs()
        base = ContextRule(0x80010000, 0, 21, 1, 7, b" Lower=\2", "下限=", 0, 0, "")
        for rule, pixels in [
            (base, 14),
            (replace(base, pattern=b" Upper=\2", translation="上限="), 14),
            (replace(base, pattern=b"Eq:\2", translation="式:", start=0, end=3), 4),
            (replace(base, pattern=b"Lft=\2", translation="左式=", start=0, end=4), 2),
            (replace(base, pattern=b"Rgt=\2", translation="右式=", start=0, end=4), 2),
        ]:
            fixed, _, _ = compile_context([rule], glyphs)
            portable, _, _ = compile_context([rule], glyphs, mixed_spacing=True)
            self.assertEqual(CONTEXT_RECORD.unpack_from(fixed)[-1], 0)
            self.assertEqual(CONTEXT_RECORD.unpack_from(portable)[-1], pixels)
            self.assertEqual(context_leading_padding(replace(rule, x=1), mixed_spacing=True), 0)
        dialog = replace(
            base,
            bound=0,
            start=2,
            end=19,
            pattern=b"\xf9\xc9" * 2 + b" Ma ERROR        \0",
            translation="数学错误",
        )
        for start in (2, 3):
            centered = portable_context_label(replace(dialog, start=start))
            self.assertTrue(centered.centered)
            self.assertEqual(context_leading_padding(centered, mixed_spacing=True), 36)
            row, _, _ = compile_context([centered], glyphs, mixed_spacing=True)
            self.assertEqual(CONTEXT_RECORD.unpack_from(row)[-1], 36)
        split = replace(base, secondary_translation="式", secondary_start=9, secondary_end=12)
        row, _, _ = compile_context([split], glyphs, mixed_spacing=True)
        self.assertEqual(CONTEXT_RECORD.unpack_from(row)[-2:], (9, 12))
