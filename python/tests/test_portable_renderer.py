# SPDX-License-Identifier: GPL-3.0-only
"""Host-only bounds, anchor and exact reverse-range tests."""

import os
import unittest
from pathlib import Path

from casiowin_zh.build import CHECKSUM, OS_END, OS_START, ROM_SIZE
from casiowin_zh.portable_renderer import (
    GRID_ANCHOR,
    build_experiment,
    candidate_base,
    discover_abi,
    literal_address,
    locate,
)


class PortableRendererTest(unittest.TestCase):
    def test_ambiguous_and_missing_anchors(self) -> None:
        rom = bytearray(ROM_SIZE)
        with self.assertRaises(ValueError):
            locate(bytes(rom), GRID_ANCHOR)
        rom[OS_START : OS_START + len(GRID_ANCHOR)] = GRID_ANCHOR
        self.assertEqual(locate(bytes(rom), GRID_ANCHOR), OS_START)
        other = OS_START + 0x100
        rom[other : other + len(GRID_ANCHOR)] = GRID_ANCHOR
        with self.assertRaises(ValueError):
            locate(bytes(rom), GRID_ANCHOR)
        with self.assertRaises(ValueError):
            discover_abi(bytes(rom))

    def test_literal_and_allocation_bounds(self) -> None:
        rom = bytearray(ROM_SIZE)
        rom[OS_START : OS_START + 2] = b"\xd1\x02"
        self.assertEqual(literal_address(bytes(rom), OS_START), OS_START + 12)
        with self.assertRaises(ValueError):
            literal_address(bytes(rom), OS_END)
        with self.assertRaises(ValueError):
            candidate_base(bytes(rom))
        rom[0x21F000:0x223000] = b"\xff" * 0x4000
        self.assertEqual(candidate_base(bytes(rom)), 0x220000)
        rom[0x220000:0x220100] = b"\x00" * 0x100
        self.assertEqual(candidate_base(bytes(rom)), 0x220100)

    def test_local_experiments(self) -> None:
        paths = [os.environ.get(name) for name in ("CASIOWIN_TEST_ROM", "CASIOWIN_TEST_PORT_ROM")]
        if not all(paths):
            self.skipTest("requires local 2.05 and 2.02 ROMs")
        for path in paths:
            assert path is not None
            rom = Path(path).read_bytes()
            with self.subTest(path=path):
                result = build_experiment(rom)
                self.assertEqual(result.image[:OS_START], rom[:OS_START])
                self.assertEqual(result.image[OS_END:], rom[OS_END:])
                restored = bytearray(result.image)
                for offset, before, after in result.ranges:
                    self.assertEqual(restored[offset : offset + len(after)], after)
                    restored[offset : offset + len(before)] = before
                self.assertEqual(bytes(restored), rom)
                self.assertEqual(
                    int.from_bytes(result.image[CHECKSUM : CHECKSUM + 4], "big"),
                    sum(result.image[OS_START:CHECKSUM]) & 0xFFFFFFFF,
                )
                damaged = bytearray(rom)
                damaged[result.abi.grid + 64] ^= 1
                with self.assertRaises(ValueError):
                    discover_abi(bytes(damaged))


if __name__ == "__main__":
    unittest.main()
