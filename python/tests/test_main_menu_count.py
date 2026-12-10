# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic bounds and ambiguity tests for reduced native menu tables."""

import unittest

from casiowin_zh.build import OS_END, OS_START
from casiowin_zh.portable_menu import ICON_PREFIX, locate_icon_hook


class MainMenuCountTest(unittest.TestCase):
    def test_native_count_variants(self) -> None:
        for count in (12, 13, 14, 15, 16):
            with self.subTest(count=count):
                rom = bytearray(OS_END)
                prefix = ICON_PREFIX[:9] + bytes((count,)) + ICON_PREFIX[10:]
                rom[OS_START : OS_START + len(prefix)] = prefix
                self.assertEqual(locate_icon_hook(bytes(rom)), (OS_START + len(prefix), count))

    def test_ambiguous_count(self) -> None:
        rom = bytearray(OS_END)
        for offset, count in ((OS_START, 14), (OS_START + 32, 16)):
            prefix = ICON_PREFIX[:9] + bytes((count,)) + ICON_PREFIX[10:]
            rom[offset : offset + len(prefix)] = prefix
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            locate_icon_hook(bytes(rom))

    def test_unrecognized_count(self) -> None:
        rom = bytearray(OS_END)
        prefix = ICON_PREFIX[:9] + b"\x11" + ICON_PREFIX[10:]
        rom[OS_START : OS_START + len(prefix)] = prefix
        with self.assertRaisesRegex(ValueError, "Missing"):
            locate_icon_hook(bytes(rom))
