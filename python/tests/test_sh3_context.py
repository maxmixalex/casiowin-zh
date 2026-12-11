# SPDX-License-Identifier: GPL-3.0-only
"""Verify the conservative fixed SH3 call-site decoder."""

import struct
import unittest
from unittest.mock import patch

from casiowin_zh.build import ROM_SIZE
from casiowin_zh.portable_renderer import NativeABI
from casiowin_zh.renderer import BASE
from casiowin_zh.sh3_context import (
    SETUP_LEFT,
    SETUP_RIGHT,
    ContextGuard,
    FixedSite,
    compile_context_guards,
    discover_fixed_sites,
    immediate,
)


class Sh3ContextTest(unittest.TestCase):
    def test_immediate(self) -> None:
        self.assertEqual(immediate(b"", 0, 0xE4FF), (4, -1))
        self.assertIsNone(immediate(b"", 0, 0xEF00))
        self.assertIsNone(immediate(b"", 0, 0x0009))

    def test_literal_call_and_delay_slot(self) -> None:
        abi = NativeABI(0x14000, 0, 0, 0, 0, 0, 0, False, "sh3")
        image = bytearray(ROM_SIZE)
        struct.pack_into(">4H", image, 0x11000, 0xD307, 0xD408, 0x430B, 9)
        struct.pack_into(">2I", image, 0x11020, BASE + abi.grid + 0xD2, BASE + 0x12000)
        image[0x12000:0x1200A] = b"Progress:\0"
        expected = FixedSite(BASE + 0x11008, BASE + 0x11000, BASE + 0x12000, 0, 0, b"Progress:\0")
        with patch("casiowin_zh.sh3_context.discover_abi", return_value=abi):
            self.assertEqual(discover_fixed_sites(bytes(image), abi), [expected])
            # Replacing the source register in the delay slot must invalidate it.
            struct.pack_into(">H", image, 0x11006, 0xE400)
            self.assertEqual(discover_fixed_sites(bytes(image), abi), [])
            struct.pack_into(">H", image, 0x11006, 9)
            image[0x12000] = 0xFF
            self.assertEqual(discover_fixed_sites(bytes(image), abi), [])

    def test_guard_index_and_pair_validation(self) -> None:
        fixed, left, right = BASE + 0x11000, BASE + 0x12000, BASE + 0x13000
        label, value = BASE + 0x14000, BASE + 0x14010
        rows = [
            ContextGuard(right, SETUP_RIGHT, label, value),
            ContextGuard(fixed, label),
            ContextGuard(left, SETUP_LEFT),
            ContextGuard(right, SETUP_RIGHT, label, value + 4),
        ]
        expected = struct.pack(
            ">13I",
            fixed,
            label,
            0,
            left,
            SETUP_LEFT,
            0,
            right,
            SETUP_RIGHT,
            16,
            label,
            value,
            label,
            value + 4,
        ) + bytes(12)
        self.assertEqual(compile_context_guards(rows), expected)
        with self.assertRaisesRegex(ValueError, "duplicate SET UP"):
            compile_context_guards([*rows, rows[0]])
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            compile_context_guards([*rows, ContextGuard(right, SETUP_LEFT)])
        with self.assertRaisesRegex(ValueError, "Invalid or duplicate"):
            compile_context_guards([ContextGuard(right, SETUP_RIGHT, label, 0)])

    def test_shared_rom_pointer_guard(self) -> None:
        caller, source = BASE + 0x11000, BASE + 0x12000
        rows = [ContextGuard(caller, 0, value=source + 4), ContextGuard(caller, 0, value=source)]
        self.assertEqual(
            compile_context_guards(rows),
            struct.pack(">5I", caller, 0, 8, source, source + 4) + bytes(12),
        )
        for invalid in (
            [*rows, rows[0]],
            [ContextGuard(caller, 0, value=0)],
            [ContextGuard(caller, 0, left=source, value=source)],
        ):
            with self.assertRaisesRegex(ValueError, "Invalid or duplicate shared ROM source"):
                compile_context_guards(invalid)
