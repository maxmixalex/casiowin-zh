# SPDX-License-Identifier: GPL-3.0-only
"""Offline checks for route identity, coverage totals and the published evidence."""

import json
import unittest
from pathlib import Path

from casiowin_zh.catalog import LOCALE, load_portable_glyphs
from portable_matrix_integration import (
    APPS,
    ENTRY_GOLDENS,
    LINK_LABELS,
    LINK_MENU,
    STATES,
    check_entry,
    check_link,
    survey,
)
from portable_ui_audit import corpus

DOCS = Path(__file__).resolve().parents[2] / "docs"


class CoverageTests(unittest.TestCase):
    def test_menu_routes_and_golden_scope(self) -> None:
        routes = survey()
        self.assertEqual(len(APPS), 16)
        self.assertEqual(len(set(APPS.values())), len(APPS))
        self.assertEqual(routes["run"], ("1",))
        for name, key in APPS.items():
            if name != "run":
                self.assertEqual(routes[name], ("MENU", key))
            self.assertIn(name, ENTRY_GOLDENS)
            with self.assertRaisesRegex(RuntimeError, "Unreviewed Chinese"):
                check_entry(name, bytes(1024))
        self.assertEqual(
            set(ENTRY_GOLDENS) - set(APPS), {"menu", "setup", "help", "backup", "link-send"}
        )
        self.assertEqual(len(routes) * len(STATES), 104)
        self.assertEqual(len(LINK_MENU) * len(STATES), 48)

    def test_invisible_link_label(self) -> None:
        for arch in ("sh3", "sh4a"):
            glyphs = load_portable_glyphs(LOCALE, arch)
            frame = bytearray(1024)
            for row, (title, value) in enumerate(
                zip(LINK_LABELS, ("", "开", "主存"), strict=True), 2
            ):
                for start, text in [(0, title), (84 if arch == "sh3" else 80, value)]:
                    for col, char in enumerate(text):
                        for dy, bits in enumerate(glyphs[char].rows):
                            x = start + 8 * col
                            offset = (row * 8 + dy) * 16 + x // 8
                            frame[offset] |= bits >> (x % 8)
                            if x % 8:
                                frame[offset + 1] |= (bits << (8 - x % 8)) & 255
            check_link({"link": bytes(frame)}, arch, False)
            for row, title in enumerate(LINK_LABELS, 2):
                missing = bytearray(frame)
                for y in range(8 * row, 8 * row + 7):
                    missing[y * 16 : y * 16 + 4] = bytes(4)
                with self.assertRaisesRegex(RuntimeError, title):
                    check_link({"link": bytes(missing)}, arch, False)

    def test_published_matrix(self) -> None:
        page = (DOCS / "index.html").read_text(encoding="utf-8")
        raw = page.split('<script id="coverage-data" type="application/json">', 1)[1].split(
            "</script>", 1
        )[0]
        data = json.loads(raw)
        ids = [b["id"] for b in data["builds"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(set(ids).isdisjoint(b["id"] for b in data["pending"]))
        for k in ("offline", "nor"):
            self.assertEqual(len(set(data[k])), len(data[k]))
            self.assertLessEqual(set(data[k]), set(ids))
        features = {"menu", "messages", "softkeys", "setup", "help", *APPS}
        for build in data["builds"]:
            keys = build["partial"] + build["full"]
            self.assertEqual(len(keys), len(set(keys)), build["id"])
            self.assertEqual(set(keys), features, build["id"])
        report = json.loads((DOCS / "portable-coverage-20261216.json").read_text(encoding="utf-8"))
        rows = {b["id"]: b for b in data["builds"]}
        self.assertEqual(set(report["apps"]), set(APPS))
        self.assertEqual(len(report["samples"]), 17)
        surveyed = {b["id"] for b in data["builds"] if b.get("survey") == "20261216"}
        self.assertEqual(len(surveyed), len(report["samples"]))
        self.assertEqual(surveyed, {s["os_sha256"][:12] for s in report["samples"]})
        self.assertEqual(report["states"], list(STATES))
        self.assertEqual(report["checkpoints"], list(survey()))
        self.assertEqual({o["id"] for o in report["options"]}, {"21e8993c44da", "2d83b0e190eb"})
        for option in report["options"]:
            self.assertEqual(option["frames"], len(STATES) * len(LINK_MENU))
        for sample in report["samples"]:
            digest = sample["os_sha256"]
            row = rows[digest[:12]]
            self.assertEqual((row["arch"].lower(), row["stamp"]), (sample["arch"], sample["stamp"]))
            self.assertEqual(row["header"], sample["header"])
            self.assertEqual(sample["frames"], len(STATES) * len(survey()))
            self.assertTrue(sample["exact_inverse"] and sample["native_cold_readback"])
        deep = json.loads((DOCS / "portable-deep-20261216.json").read_text(encoding="utf-8"))
        self.assertEqual(deep["emulator"], report["emulator"])
        selected = deep["route_groups"]
        available = corpus()
        keys = [key for group in selected.values() for key in group]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertLessEqual(set(keys), set(available))
        images = {s["os_sha256"]: s["localized_os_sha256"] for s in report["samples"]}
        for run in deep["focused"]:
            self.assertEqual(run["localized_os_sha256"], images[run["os_sha256"]])
            self.assertEqual(run["paths"], sum(len(selected[g]) for g in run["groups"]))
            self.assertEqual(run["fields_checked"], run["fields_passed"])
            self.assertEqual(run["english_differences"], 0)
        self.assertEqual(sum(run["paths"] for run in deep["focused"]), 314)
        self.assertEqual(sum(run["fields_passed"] for run in deep["focused"]), 1145)
        self.assertEqual(len(deep["extended_nor"]), 3)
        for run in deep["extended_nor"]:
            self.assertIn(run["os_sha256"], images)
            nor = run["timed_nor"]
            self.assertGreater(nor["cut_cases"], 6)
            self.assertEqual(nor["recovery_runs"], nor["cut_cases"] * 2)

        self.assertEqual(len({r["os_sha256"] for r in report["transactions"]}), 21)
        for run in report["transactions"]:
            for step in (
                "install",
                "uninstall",
                "recover_stock",
                "recover_localized",
                "preserve_boot_storage",
            ):
                self.assertIs(run[step], True)
            self.assertGreaterEqual(run["rejected"], 1)
            key = run["os_sha256"][:12]
            self.assertIn(key, data["offline"])
            self.assertIn(key, data["nor"])
            # Three cut outcomes at the first operation in each direction.
            self.assertEqual(6, run["timed_nor"]["cut_cases"])
            self.assertEqual(2 * run["timed_nor"]["cut_cases"], run["timed_nor"]["recovery_runs"])


if __name__ == "__main__":
    unittest.main()
