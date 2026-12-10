# SPDX-License-Identifier: GPL-3.0-only
"""Local resource binding and combined portable renderer regressions."""

import os
import unittest
from pathlib import Path

from casiowin_zh.build import OS_END, OS_START, ROM_SIZE
from casiowin_zh.native import sha256
from casiowin_zh.portable_grid_mini import (
    MODERN,
    TAIL,
    build_grid_mini_experiment,
    discover_grid_mini,
)
from casiowin_zh.portable_raw_menu import build_raw_menu_experiment, resolve_sources


class PortableSpecialTest(unittest.TestCase):
    def test_raw_source_ambiguity_and_mutation(self) -> None:
        raster = b"\xff\xff\xe0" + bytes(range(21))
        digest = sha256(raster)
        rom = bytearray(ROM_SIZE)
        rom[OS_START : OS_START + 24] = raster
        self.assertEqual(resolve_sources(bytes(rom), {7: digest}), {7: OS_START})
        rom[OS_START + 100 : OS_START + 124] = raster
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            resolve_sources(bytes(rom), {7: digest})
        rom[OS_START + 100] = 0
        rom[OS_START + 3] ^= 1
        with self.assertRaisesRegex(ValueError, "Missing"):
            resolve_sources(bytes(rom), {7: digest})

    def test_grid_entry_requires_unique_complete_shape(self) -> None:
        rom = bytearray(ROM_SIZE)
        anchor = MODERN + TAIL
        rom[OS_START : OS_START + len(anchor)] = anchor
        self.assertEqual(discover_grid_mini(bytes(rom), False), OS_START)
        with self.assertRaises(ValueError):
            discover_grid_mini(bytes(rom), True)
        other = OS_START + 256
        rom[other : other + len(anchor)] = anchor
        with self.assertRaises(ValueError):
            discover_grid_mini(bytes(rom), False)

    def test_local_full_rom_roundtrip(self) -> None:
        for variable, count, bounds in (
            ("CASIOWIN_TEST_ROM", 19, True),
            ("CASIOWIN_TEST_PORT_ROM", 18, False),
        ):
            with self.subTest(variable=variable):
                path = os.environ.get(variable)
                if not path:
                    self.skipTest(f"{variable} not supplied")
                rom = Path(path).read_bytes()
                grid = build_grid_mini_experiment(rom)
                raw = build_raw_menu_experiment(rom, context=grid.context)
                self.assertEqual((grid.labels, grid.bounds, raw.translated), (count, bounds, 34))
                result = raw.render
                self.assertEqual(result.image[:OS_START], rom[:OS_START])
                self.assertEqual(result.image[OS_END:], rom[OS_END:])
                restored = bytearray(result.image)
                for offset, before, after in result.ranges:
                    self.assertEqual(restored[offset : offset + len(after)], after)
                    restored[offset : offset + len(before)] = before
                self.assertEqual(bytes(restored), rom)
                self.assertEqual(Path(path).read_bytes(), rom)
