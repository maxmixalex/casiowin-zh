# SPDX-License-Identifier: GPL-3.0-only
"""Erased-space allocation and reversible local transaction regressions."""

import os
import unittest
from pathlib import Path

from casiowin_zh.build import OS_END, OS_START, build_localization, firmware_digest
from casiowin_zh.relocation import (
    CAVE_END,
    PAYLOAD_START,
    allocate_erased,
    local_package,
    relocate,
    rewrite_checksum,
    undo,
)


class RelocationTest(unittest.TestCase):
    def test_allocator(self) -> None:
        data = b"\xff" * 8 + b"\0" * 4 + b"\xff" * 20
        self.assertEqual(allocate_erased(data, 12, 0, len(data)), 12)
        self.assertEqual(allocate_erased(data, 4, 1, 8), 4)
        with self.assertRaisesRegex(ValueError, "Insufficient contiguous"):
            allocate_erased(data, 24, 0, len(data))
        with self.assertRaises(ValueError):
            allocate_erased(data, 4, 0, len(data) + 1)

    def test_owned_rom(self) -> None:
        path = os.environ.get("CASIOWIN_TEST_ROM")
        if not path:
            self.skipTest("CASIOWIN_TEST_ROM not supplied")
        reference = Path(path).read_bytes()
        original, _, _, report = relocate(reference, reference)
        self.assertEqual(
            firmware_digest(original[:OS_END]),
            build_localization(reference).manifest["firmware_sha256"],
        )
        self.assertEqual(undo(original, report), reference)
        variant = bytearray(reference)
        variant[PAYLOAD_START : PAYLOAD_START + 256] = b"\xa5" * 256
        variant[OS_END + 10] ^= 1
        rewrite_checksum(variant)
        local = bytes(variant)
        image, language, menu, report = relocate(reference, local)
        self.assertEqual(report["payload_base"], PAYLOAD_START + 256)
        self.assertGreater(int(str(report["relocation_count"])), 100)
        self.assertEqual(image[:OS_START], local[:OS_START])
        self.assertEqual(image[OS_END:], local[OS_END:])
        self.assertEqual(image[PAYLOAD_START : PAYLOAD_START + 256], b"\xa5" * 256)
        self.assertEqual(undo(image, report), local)
        self.assertIn("host-profile.json", local_package(local, image, language, menu, report))
        blocked = bytearray(local)
        blocked[PAYLOAD_START:CAVE_END] = b"\0" * (CAVE_END - PAYLOAD_START)
        rewrite_checksum(blocked)
        with self.assertRaisesRegex(ValueError, "Insufficient contiguous"):
            relocate(reference, bytes(blocked))
        changed = bytearray(local)
        changed[0x14BF30] ^= 1
        rewrite_checksum(changed)
        with self.assertRaisesRegex(ValueError, "unaudited code/data ABI"):
            relocate(reference, bytes(changed))
