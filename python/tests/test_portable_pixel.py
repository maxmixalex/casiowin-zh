# SPDX-License-Identifier: GPL-3.0-only
"""Exact native Print call binding and fail-closed pixel-label selection."""

import unittest
from dataclasses import replace

from casiowin_zh.build import OS_START, ROM_SIZE
from casiowin_zh.catalog import load_pixel_labels
from casiowin_zh.portable_pixel import (
    FIRST,
    PRINT_PREFIX,
    SECOND,
    select_pixel_labels,
    verified_call,
)
from casiowin_zh.portable_renderer import NativeABI, literal_address
from casiowin_zh.renderer import BASE


class PortablePixelTest(unittest.TestCase):
    def fixture(self) -> tuple[bytearray, NativeABI, dict[int, int]]:
        rom = bytearray(ROM_SIZE)
        entry = BASE + OS_START + 0x800
        pos = entry - BASE
        rom[pos : pos + len(PRINT_PREFIX)] = PRINT_PREFIX
        first, second = OS_START + 0x100, OS_START + 0x200
        rom[first - 8 : first] = bytes.fromhex("d20f65d3420b0009")
        rom[second - 10 : second] = bytes.fromhex("da0f6473db104a0b65d3")
        for load in (first - 8, second - 10):
            at = literal_address(bytes(rom), load)
            rom[at : at + 4] = entry.to_bytes(4, "big")
        abi = NativeABI(0, entry, 0, 0, 0, 0, 0, False)
        return rom, abi, {FIRST: BASE + first, SECOND: BASE + second}

    def test_call_targets_and_prologue(self) -> None:
        rom, abi, callers = self.fixture()
        rules = load_pixel_labels()
        self.assertEqual(len(select_pixel_labels(bytes(rom), abi, rules, callers)), 10)
        self.assertEqual(
            select_pixel_labels(bytes(rom), replace(abi, legacy=True), rules, callers), []
        )
        rom[abi.print_entry - BASE] ^= 1
        self.assertEqual(select_pixel_labels(bytes(rom), abi, rules, callers), [])

    def test_changed_target_or_argument_sequence_stays_native(self) -> None:
        rom, abi, callers = self.fixture()
        first, second = callers[FIRST], callers[SECOND]
        self.assertTrue(verified_call(bytes(rom), FIRST, first, abi.print_entry))
        self.assertTrue(verified_call(bytes(rom), SECOND, second, abi.print_entry))
        self.assertFalse(verified_call(bytes(rom), FIRST, second, abi.print_entry))
        self.assertFalse(verified_call(bytes(rom), FIRST, first + 1, abi.print_entry))
        self.assertFalse(verified_call(b"", FIRST, first, abi.print_entry))
        at = literal_address(bytes(rom), first - BASE - 8)
        rom[at : at + 4] = (abi.print_entry + 2).to_bytes(4, "big")
        rules = select_pixel_labels(bytes(rom), abi, load_pixel_labels(), callers)
        self.assertEqual({r.caller for r in rules}, {second})
        rom[second - BASE - 8] ^= 1
        self.assertEqual(select_pixel_labels(bytes(rom), abi, load_pixel_labels(), callers), [])
