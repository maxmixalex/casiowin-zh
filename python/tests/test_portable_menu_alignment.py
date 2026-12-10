# SPDX-License-Identifier: GPL-3.0-only
"""SH literal alignment at original native menu hook sites."""

import unittest

from casiowin_zh.portable_menu import header_jump
from casiowin_zh.portable_renderer import read_literal
from casiowin_zh.renderer import BASE


class PortableMenuAlignmentTest(unittest.TestCase):
    def test_both_native_word_alignments(self) -> None:
        target = 0x223100
        for hook, size in ((0x60000, 12), (0x60002, 10)):
            with self.subTest(hook=hook):
                data = header_jump(hook, target)
                self.assertEqual(len(data), size)
                self.assertEqual(data[2:6], b"\x40\x2b\x00\x09")
                rom = bytes(hook) + data
                self.assertEqual(read_literal(rom, hook), BASE + target)

    def test_reject_invalid_alignment(self) -> None:
        for hook, target in ((0x60001, 0x223100), (0x60000, 0x223101), (0, 0x223100)):
            with self.assertRaises(ValueError):
                header_jump(hook, target)
