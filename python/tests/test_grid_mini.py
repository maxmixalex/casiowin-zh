# SPDX-License-Identifier: GPL-3.0-only
"""Validate caller scoping, native geometry and stock fallback allocation."""

import tempfile
import unittest
from pathlib import Path

from casiowin_zh.catalog import LOCALE, load_glyphs
from casiowin_zh.grid_mini import (
    GRAPH_CALLER,
    GRID_MINI_CODE_LIMIT,
    GRID_MINI_STOCK,
    GRID_MINI_SUPPORT,
    GRID_MINI_SUPPORT_LIMIT,
    GRID_MINI_TABLE_LIMIT,
    GRID_RECORD,
    GRID_SITES,
    STAT_CALLER,
    compile_grid_mini,
    grid_mini_code,
    grid_mini_support,
)


class GridMiniTest(unittest.TestCase):
    def test_exact_sites_and_fields(self) -> None:
        base = 0x8022F000
        table, pool, count = compile_grid_mini(load_glyphs(), base)
        self.assertEqual(count, 19)
        self.assertEqual(len(table), (count + 1) * GRID_RECORD.size)
        self.assertLessEqual(len(table), GRID_MINI_TABLE_LIMIT)
        self.assertEqual(table[-GRID_RECORD.size :], bytes(GRID_RECORD.size))
        seen: set[tuple[int, int, int, int, bytes]] = set()
        for caller, x, y, mode, draw_x, source, translated in GRID_RECORD.iter_unpack(
            table[: -GRID_RECORD.size]
        ):
            source_end = pool.index(0, source - base) + 1
            seen.add((caller, x, y, mode, pool[source - base : source_end]))
            self.assertGreaterEqual(translated, base)
            self.assertLess(translated, base + len(pool))
            translated_end = pool.index(0, translated - base)
            width = (translated_end - (translated - base)) * 4
            self.assertEqual(draw_x, {GRAPH_CALLER: 128, STAT_CALLER: 12}[caller] - width)
            self.assertGreaterEqual(draw_x, 4 * (x - 1))
        self.assertEqual(seen, GRID_SITES)

    def test_catalog_rejects_unscoped_and_overwide(self) -> None:
        data = (LOCALE / "grid-mini-labels.tsv").read_text(encoding="utf-8")
        glyphs = load_glyphs()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "grid-mini-labels.tsv"
            for invalid in (
                data.replace("8013592A", "8013592C", 1),
                data.replace("\t10\t2020524f4f5400", "\t20\t2020524f4f5400", 1),
                data.replace("\t53554200\t名", "\t53554200\t名称", 1),
                data.replace("\t2020524f4f5400", "\t524f4f5400", 1),
            ):
                path.write_text(invalid, encoding="utf-8")
                with self.assertRaises(ValueError):
                    compile_grid_mini(glyphs, 0x8022F000, path)

    def test_stock_prologue_and_slot_bounds(self) -> None:
        support = grid_mini_support(30416)
        start = GRID_MINI_STOCK - GRID_MINI_SUPPORT
        self.assertEqual(support[start : start + 12], bytes.fromhex("4f222f7645084500440875fa"))
        self.assertLessEqual(len(support), GRID_MINI_SUPPORT_LIMIT)
        self.assertLessEqual(len(grid_mini_code(0x8022F000)), GRID_MINI_CODE_LIMIT)

    def test_dispatch_table_address_bounds(self) -> None:
        for address in (0x8022AFFF, 0x8022B001, 0x80230000, 0x80225270):
            with self.subTest(address=address), self.assertRaises(ValueError):
                grid_mini_code(address)
