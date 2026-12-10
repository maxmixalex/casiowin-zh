# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic anchor binding and directory preservation regressions."""

import unittest

from casiowin_zh.catalog import CONTEXT_GROUP
from casiowin_zh.context_sites import ContextAnchor, bind_index, load_anchors, masked
from casiowin_zh.portable_context import remap_directory


class ContextSiteTests(unittest.TestCase):
    def test_local_normalization(self) -> None:
        self.assertEqual(masked(0xD13A), masked(0xD1FF))
        self.assertNotEqual(masked(0xD13A), masked(0xD23A))
        self.assertEqual(masked(0xB123), masked(0xB456))
        self.assertNotEqual(masked(0xE101), masked(0xE102))

    def test_unique_only(self) -> None:
        a, b, c = (bytes([i]) * 16 for i in range(1, 4))
        anchors = [ContextAnchor(2, 0, a), ContextAnchor(4, 0, b), ContextAnchor(6, 1, c)]
        self.assertEqual(
            bind_index({0: {a: [8], b: [10, 12]}, 1: {c: [14]}}, anchors), {2: 8, 6: 14}
        )
        self.assertEqual(bind_index({0: {a: [8], b: [8]}, 1: {c: []}}, anchors), {})
        conflict = [*anchors, ContextAnchor(2, 1, c)]
        self.assertEqual(bind_index({0: {a: [8]}, 1: {c: [14]}}, conflict), {6: 14})

    def test_directory_remap_preserves_ranges(self) -> None:
        directory = (
            CONTEXT_GROUP.pack(10, 0, 2) + CONTEXT_GROUP.pack(20, 2, 5) + bytes(CONTEXT_GROUP.size)
        )
        expected = (
            CONTEXT_GROUP.pack(30, 2, 5) + CONTEXT_GROUP.pack(40, 0, 2) + bytes(CONTEXT_GROUP.size)
        )
        self.assertEqual(remap_directory(directory, {10: 40, 20: 30}), expected)
        with self.assertRaises(ValueError):
            remap_directory(directory, {10: 40, 20: 40})
        with self.assertRaises(ValueError):
            remap_directory(directory, {10: 40})

    def test_packaged_anchors(self) -> None:
        anchors = load_anchors()
        self.assertEqual(len(anchors), 372)
        self.assertEqual(len({a.caller for a in anchors}), 372)
