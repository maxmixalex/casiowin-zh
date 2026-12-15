# SPDX-License-Identifier: GPL-3.0-only
"""Test the audit evidence classifier without needing proprietary ROMs."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from portable_ui_audit import Row, cells, corpus, observations, replay_batches, visible_words


class PortableUIAuditTests(unittest.TestCase):
    def test_only_visible_unchanged_words_count(self) -> None:
        # Non-uniform test pixels in the native rendered row; no OCR or
        # assumption about font shape is used by the evidence comparison.
        rendered = bytes([0xAA, 0x55] * 64)
        row = Row(0x80010000, 0, 2, 1, 21, b"Hello World\0", rendered)
        stock = bytearray(1024)
        stock[256:384] = rendered
        self.assertEqual(
            visible_words(row, bytes(stock), bytes(stock)), [("Hello", 0, 5), ("World", 6, 11)]
        )
        changed = bytearray(stock)
        changed[256] ^= 0x80
        self.assertEqual(visible_words(row, bytes(stock), bytes(changed)), [("World", 6, 11)])
        self.assertEqual(visible_words(row, bytes(1024), bytes(stock)), [])
        self.assertEqual(visible_words(row, bytes(stock), bytes(1024)), [])
        uniform = Row(row.caller, 0, 0, 1, 21, row.source, bytes(128))
        self.assertEqual(visible_words(uniform, bytes(1024), bytes(1024)), [])

    def test_cells_and_bounds(self) -> None:
        self.assertEqual(cells(b"\xf9\xc9\xf9\xc9ABC\0"), b"  ABC")
        row = Row(0x80010000, 0, 0, 11, 4, b"First Second\0", bytes([0xAA] * 128))
        screen = row.rendered + bytes(896)
        self.assertEqual(visible_words(row, screen, screen), [("Firs", 0, 4)])
        with self.assertRaises(ValueError):
            visible_words(row, bytes(100), screen)

    def test_short_confirmation_word_and_source_origin(self) -> None:
        row = Row(0x80010000, 0, 0, 0, 0, b"No :[F6]\0", bytes([0xAA] * 128), 4)
        frame = row.rendered + bytes(896)
        self.assertEqual(visible_words(row, frame, frame), [("No", 0, 2)])
        line = "UIROW 80010000 0 0 0 0 4e6f00 " + "aa" * 128 + " 4"
        self.assertEqual(Row.parse(line).source_origin, 4)

    def test_trace_parsing_and_per_page_deduplication(self) -> None:
        line = "UIROW 80010000 0 0 1 15 48656c6c6f00 " + "aa" * 128
        row = Row.parse(line)
        self.assertEqual(row.source, b"Hello\0")
        with self.assertRaises(ValueError):
            Row.parse(line[:-2])
        with self.assertRaises(ValueError):
            Row.parse(line.replace(" 1 15 ", " 2 15 "))
        with TemporaryDirectory() as directory:
            path = Path(directory) / "trace"
            path.write_text(
                f"{line}\n{line}\nUIPAGE one.raw\nUIPAGE two.raw\n{line}\nUIPAGE three.raw\n"
            )
            self.assertEqual(observations(path), {"one": [row], "two": [], "three": [row]})

    def test_batch_boundaries_and_busy_progress(self) -> None:
        routes = {"first": ("1",), "eact-file-optimize": ("3", "F1"), "next": ("2",)}
        (n1, first), (n2, second) = replay_batches(routes, ["boot"], 2)
        self.assertEqual((n1, n2), (2, 1))
        self.assertEqual(first[:2], ["boot", "snapshot-save start.snap"])
        self.assertEqual(first.count("snapshot-load start.snap"), 2)
        self.assertEqual(second[0], "snapshot-load start.snap")
        self.assertNotIn("snapshot-save start.snap", second)
        self.assertEqual(
            first[-4:],
            [
                "frame eact-file-optimize.raw",
                "wait 500000000",
                "frame optimize-settled.raw",
                "status",
            ],
        )
        self.assertEqual(second[-2:], ["frame next.raw", "status"])
        with self.assertRaisesRegex(RuntimeError, "batch size"):
            list(replay_batches(routes, [], 0))

    def test_route_corpus(self) -> None:
        paths = corpus(include_econ=False)
        self.assertGreaterEqual(len(paths), 500)
        self.assertEqual(len(paths), len(set(paths.values())))
        self.assertIn("deep-catalog-category-13", paths)
        self.assertIn("modern-app-econ", paths)
        self.assertIn("apps-memory-optimize", paths)
        self.assertEqual(paths["system-power-60-unselected"], ("G", "F2", "F2", "DOWN"))
        self.assertEqual(
            paths["system-power-always-unselected"], ("G", "F2", "DOWN", "DOWN", "F3", "UP")
        )
        self.assertGreater(len(corpus()), len(paths))
