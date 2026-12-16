# SPDX-License-Identifier: GPL-3.0-only
"""Negative and consistency checks for the stock / en / zh / back replays."""

import json
import tempfile
import unittest
from pathlib import Path

from portable_matrix_integration import APPS, STATES
from portable_workflow_integration import (
    EXTRA,
    PAGES,
    ROUTES,
    UNCHANGED,
    check_footer,
    check_pair,
    check_reference,
    check_status,
    commands,
    compact_receipt,
    digest_json,
)


class WorkflowTests(unittest.TestCase):
    def test_routes_and_native_menu_variants(self) -> None:
        self.assertEqual(set(ROUTES), {*APPS, *EXTRA, "menu", "help", "lang", "setup"})
        self.assertEqual(len(PAGES), 130)
        self.assertEqual(len(set(PAGES)), len(PAGES))
        for key, shortcut in APPS.items():
            self.assertEqual(ROUTES[key][0], shortcut)
        for tag in STATES:
            stock = commands(tag, factory=False, sh3=True, french=False)
            slim = commands(tag, factory=False, sh3=True, french=False, slim=True)
            french = commands(tag, factory=True, sh3=False, french=True)
            self.assertEqual(slim.count("tap DOWN"), stock.count("tap DOWN") + 1)
            self.assertEqual(french.count("tap UP"), stock.count("tap UP") + 3)
            self.assertEqual(french[0], "usb-enable")
            for steps in (stock, slim, french):
                self.assertEqual(steps.count("snapshot-save start.snap"), 1)
                self.assertEqual(steps.count("snapshot-load start.snap"), len(ROUTES))
                self.assertEqual(steps.count("status"), len(PAGES))
                self.assertEqual(
                    [s for s in steps if s.startswith("frame ")][1:],
                    [f"frame {page}.raw" for page in PAGES],
                )
        with self.assertRaises(ValueError):
            commands("missing", factory=False, sh3=True, french=False)

    def test_reject_partial_or_incorrect_lcd(self) -> None:
        plain = bytes(1024)
        delta = b"X" + plain[1:]
        check_pair("menu-0", plain, plain, delta, plain)
        for name in UNCHANGED:
            with self.assertRaisesRegex(RuntimeError, "Unexpected translation"):
                check_pair(name, plain, plain, delta, plain)
        with self.assertRaisesRegex(RuntimeError, "Unexpected translation"):
            check_pair("solver-1", plain, plain, plain, plain)
        for tag in ("en", "back"):
            with self.assertRaisesRegex(RuntimeError, "English fallback"):
                check_pair(
                    "menu-0",
                    plain,
                    delta if tag == "en" else plain,
                    delta,
                    delta if tag == "back" else plain,
                )
        with self.assertRaisesRegex(RuntimeError, "Truncated"):
            check_pair("menu-0", plain, plain, delta[:-1], plain)
        with self.assertRaisesRegex(RuntimeError, "Changed result"):
            check_pair("equa-4", plain, plain, delta, plain)
        with self.assertRaisesRegex(RuntimeError, "Unexpected X=2"):
            check_pair("compare-0", plain, plain, delta, plain)
        with self.assertRaisesRegex(RuntimeError, "Solver number"):
            check_pair("linear-0", plain, plain, plain[:341] + b"1" + plain[342:], plain)

    def test_footer_keys_borders_and_overlays(self) -> None:
        blank = bytes(1024)
        src: tuple[int, ...] = (1 << 18,) * 8
        out: tuple[int, ...] = (1 << 17,) * 8
        left = blank[:896] + ((1 << 125).to_bytes(16, "big") * 8)
        right = blank[:896] + ((1 << 124).to_bytes(16, "big") * 8)
        keys = {src: {out}}
        self.assertEqual(check_footer("run-0", left, right, keys, {src}), (1, 0))
        self.assertEqual(check_footer("run-0", left, right, keys, set()), (0, 1))
        with self.assertRaisesRegex(RuntimeError, "Softkey row"):
            check_footer("run-0", left, right[:-1] + bytes([1]), keys, {src})
        with self.assertRaisesRegex(RuntimeError, "Ambiguous"):
            check_footer("run-0", left, right, {src: {out, src}}, {src})
        with self.assertRaisesRegex(RuntimeError, "overlay"):
            check_footer("help-2", left, right, keys, {src})

    def test_reject_missing_status_and_new_mmio(self) -> None:
        row: dict[str, object] = {
            "illegal": 0,
            "exceptions": 0,
            "lcd_display_enabled": True,
            "nor": {"rejected_commands": 0, "busy": False},
            "unknown_mmio": {},
        }
        states = {tag: [row] * (len(PAGES) + 1) for tag in STATES}
        check_status(states, "sh3")
        check_status(states, "sh4a")
        for key, value in (
            ("illegal", 1),
            ("exceptions", 1),
            ("lcd_display_enabled", False),
            ("nor", {"rejected_commands": 0, "busy": True}),
            ("unknown_mmio", {"new": 1}),
        ):
            states["zh"][6] = {**row, key: value}
            with self.assertRaises(RuntimeError):
                check_status(states, "sh4a")
            states["zh"][6] = row
        states["back"].pop()
        with self.assertRaisesRegex(RuntimeError, "Missing or inconsistent"):
            check_status(states, "sh4a")

    def test_changed_digest_or_reference_order(self) -> None:
        result: dict[str, object] = {
            "os_sha256": "a",
            "localized_os_sha256": "b",
            "boot_sha256": "c",
            "arch": "sh3",
            "model": "model",
            "factory": False,
            "french": False,
            "frames": 520,
            "glyph_pixels": 7056,
            "footer_rows": 130,
            "g1n_slots": 403,
            "raw_slots": 16,
            "overlay_rows": 12,
            "native_cold_readback": True,
            "exact_inverse": True,
            "resource_sha256": ["a", "b"],
            "workflows": dict.fromkeys([*APPS, "menu", "lang", "setup", "help"]),
            "state_sha256": {t: "b" if t == "zh" else "a" for t in STATES},
        }
        item = compact_receipt(result)
        ref = {
            "routes_sha256": digest_json(ROUTES),
            "states": STATES,
            "pages": PAGES,
            "samples": [item],
        }
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "reference.json"
            path.write_text(json.dumps(ref))
            check_reference(result, path)
            with self.assertRaisesRegex(RuntimeError, "Reference mismatch"):
                check_reference({**result, "localized_os_sha256": "other"}, path)
            path.write_text(json.dumps({**ref, "pages": PAGES[::-1]}))
            with self.assertRaisesRegex(RuntimeError, "sequence changed"):
                check_reference(result, path)

    def test_published_workflows(self) -> None:
        """Every full cell has the same measured, four-state build as the recovery test."""
        docs = Path(__file__).resolve().parents[2] / "docs"
        matrix = json.loads(
            (docs / "index.html")
            .read_text(encoding="utf-8")
            .split('<script id="coverage-data" type="application/json">', 1)[1]
            .split("</script>", 1)[0]
        )
        report = json.loads((docs / "portable-workflows-20261216.json").read_text(encoding="utf-8"))
        self.assertEqual(report["routes_sha256"], digest_json(ROUTES))
        self.assertEqual(report["states"], list(STATES))
        self.assertEqual(report["pages"], list(PAGES))
        self.assertEqual(report["apps"], list(APPS))
        self.assertEqual(report["foundations"], ["menu", "messages", "softkeys", "setup", "help"])
        self.assertEqual(report["fields_per_sample"], 45)
        self.assertEqual(report["reconstructed"], ["8f42899d8752"])
        self.assertRegex(report["emulator"], r"^[0-9a-f]{40}$")
        rows = {row["id"]: row for row in matrix["builds"]}
        samples = report["samples"]
        self.assertEqual(len(rows), 51)
        self.assertEqual(len(samples), len(rows))
        self.assertEqual(set(rows), {r["os_sha256"][:12] for r in samples})
        self.assertLessEqual(set(report["reconstructed"]), set(rows))
        self.assertEqual(set(matrix["offline"]), set(rows))
        self.assertEqual(set(matrix["nor"]), set(rows))
        self.assertIn({"arch": "SH3", "version": "02.06"}, matrix["missing"])
        features = set(report["foundations"]) | set(APPS)
        self.assertEqual(set(matrix["workflowNotes"]), features)
        digests = (
            "os_sha256",
            "localized_os_sha256",
            "boot_sha256",
            "stock",
            "zh",
            "resources_sha256",
            "workflows_sha256",
            "tx_sha256",
        )
        for sample in samples:
            h = sample["os_sha256"][:12]
            with self.subTest(os=h):
                b = rows[h]
                self.assertEqual(set(b["full"]), features)
                self.assertFalse(b["partial"])
                self.assertEqual(sample["arch"], b["arch"].lower())
                self.assertEqual(sample["frames"], len(STATES) * len(PAGES))
                self.assertEqual(sample["glyph_pixels"], 7056)
                self.assertEqual(sample["footer_rows"], len(PAGES))
                self.assertEqual(sample["overlay_rows"], 12)
                self.assertEqual(sample["raw_slots"], 16)
                self.assertGreaterEqual(sample["g1n_slots"], 400)
                self.assertLessEqual(
                    sample["g1n_slots"] + sample["raw_slots"], 6 * (len(PAGES) - 12)
                )
                self.assertTrue(sample["exact_inverse"] and sample["native_cold_readback"])
                self.assertEqual(sample["rejected"], 9)
                self.assertEqual(sample["cuts"], 6)
                self.assertEqual(sample["recoveries"], 12)
                self.assertIn(sample["sectors"], (5, 6))
                self.assertNotEqual(sample["stock"], sample["zh"])
                self.assertNotEqual(sample["os_sha256"], sample["localized_os_sha256"])
                for k in digests:
                    self.assertRegex(sample[k], r"^[0-9a-f]{64}$")
        observed = {s["os_sha256"]: s["localized_os_sha256"] for s in samples}
        extended = report["extended_nor"]
        self.assertEqual(len(extended), 5)
        self.assertEqual(len({r["os_sha256"] for r in extended}), len(extended))
        for sample in extended:
            self.assertEqual(observed[sample["os_sha256"]], sample["localized_os_sha256"])
            self.assertRegex(sample["tx_sha256"], r"^[0-9a-f]{64}$")
            self.assertGreater(sample["cuts"], 6)
            self.assertEqual(sample["recoveries"], 2 * sample["cuts"])
