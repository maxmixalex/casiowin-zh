# SPDX-License-Identifier: GPL-3.0-only
"""Host-side Mini and bitmap audit evidence checks."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from portable_secondary_ui_audit import MiniRow, menu_raster, mini_observations, softkey_raster


class SecondaryUIAuditTests(unittest.TestCase):
    def test_mini_return_and_delta(self) -> None:
        for extent in ("return", "delta", "grid-delta"):
            raster = bytes([0xA5, 0x5A] * 56)
            line = f"UIMINI 80010000 0 8 10 c 4 4e6f00 {raster.hex()} {extent}"
            row = MiniRow.parse(line)
            self.assertEqual(row.extent, extent)
            self.assertTrue(row.retained(bytes(128) + raster + bytes(784)))
            self.assertFalse(row.retained(bytes(1024)))
            with self.assertRaises(ValueError):
                MiniRow.parse(line.replace(" 10 c ", " 10 81 "))
            with self.assertRaises(ValueError):
                MiniRow.parse(line.replace(extent, "unknown"))
            with TemporaryDirectory() as folder:
                path = Path(folder) / "trace"
                path.write_text(f"{line}\n{line}\nUIPAGE a.raw\nUIPAGE b.raw\n")
                self.assertEqual(mini_observations(path), {"a": [row], "b": []})

    def test_softkey_exact_slot_pixels(self) -> None:
        values = tuple(0x55555 ^ (i * 17) for i in range(8))
        packed = b"".join(((v << 5) | 31).to_bytes(3, "big") for v in values)
        self.assertEqual(menu_raster(packed), values)
        for slot in range(6):
            shift = 128 - 19 - (2 + 21 * slot)
            frame = bytes(896) + b"".join((v << shift).to_bytes(16, "big") for v in values)
            self.assertEqual(softkey_raster(frame, slot), values)
            self.assertTrue(all(not any(softkey_raster(frame, i)) for i in range(6) if i != slot))
        with self.assertRaises(ValueError):
            menu_raster(bytes(23))
        with self.assertRaises(ValueError):
            softkey_raster(bytes(1024), 6)
