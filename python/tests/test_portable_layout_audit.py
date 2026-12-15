# SPDX-License-Identifier: GPL-3.0-only
"""Evidence-based geometry/raster tests, with no proprietary ROM required."""

import unittest
from dataclasses import replace
from typing import cast

from casiowin_zh.catalog import (
    ContextRule,
    load_glyphs,
    native_right_dialog,
    portable_context_label,
)
from casiowin_zh.portable_context import audit_bound_rule
from portable_layout_audit import (
    Field,
    centered_ink_offset,
    field_raster,
    fields,
    geometry_issues,
    layout_report,
)
from portable_ui_audit import Row


class PortableLayoutAuditTests(unittest.TestCase):
    def test_relocated_unit_layout_retains_compiled_gap(self) -> None:
        rule = ContextRule(
            0x800CEEB0,
            0,
            21,
            0,
            11,
            b" Interval  :\x01\x01\xe6Ksec\0",
            " 采样间隔",
            14,
            18,
            "微秒",
        )
        bound = audit_bound_rule(rule, 0x80010000)
        self.assertTrue(rule.numeric_unit_gap)
        self.assertTrue(bound.numeric_unit_gap)
        self.assertEqual(fields(bound), fields(rule))
        self.assertEqual(audit_bound_rule(bound, 0x80010002).econ_origin, rule.caller)
        frame = self.render_glyphs(86, 16, "微秒")
        self.assertEqual(
            field_raster(frame, 16, fields(bound)[1], load_glyphs(), inverse=False)[0], {}
        )
        ordinary = replace(rule, caller=0x80010004)
        self.assertFalse(audit_bound_rule(ordinary, 0x80010006).numeric_unit_gap)

    def test_copied_prefix_missing_from_final_lcd(self) -> None:
        glyphs = load_glyphs()
        code = next(g.code for g in glyphs.values() if g.scope == "message" and g.code is not None)
        rule = ContextRule(0x80010000, 0, 0, 0, 21, b"Label:USB\0", "中文", 0, 0, "")
        stock = self.render_glyphs(0, 16, "中")
        blank = bytes(1024)
        row = Row(rule.caller, 0, 2, 0, 0, rule.pattern, stock[256:384])
        missing = replace(row, source=code.to_bytes(2, "big") + b":USB\0", rendered=bytes(128))
        visible = replace(missing, rendered=stock[256:384])
        report = layout_report(
            [rule],
            glyphs,
            [
                ("lost", stock, blank, [row, row], [missing]),
                ("different-site", stock, blank, [row], [replace(missing, caller=rule.caller + 2)]),
                ("overwritten", stock, blank, [row], [visible]),
                ("visible", stock, stock, [row], [visible]),
            ],
        )
        candidates = cast(list[dict[str, object]], report["layout_candidates"])
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]["issue"], "blank-message-prefix")
        self.assertEqual(candidates[0]["routes"], ["lost"])
        counts = cast(dict[str, int], report["counts"])
        self.assertEqual(counts["review_hits"], 1)
        self.assertNotIn("fields_passed", counts)

    def test_static_geometry(self) -> None:
        rule = ContextRule(0x80010000, 0, 21, 0, 4, b"Test\0", "中A文", 0, 0, "")
        self.assertEqual(geometry_issues(rule), ("overflow",))
        self.assertEqual(geometry_issues(replace(rule, end=5)), ())
        self.assertEqual(
            geometry_issues(
                replace(rule, end=5, secondary_start=4, secondary_end=8, secondary_translation="中")
            ),
            ("overlap",),
        )
        self.assertEqual(geometry_issues(replace(rule, end=5, bound=4)), ("outside-native-bound",))

    @staticmethod
    def render_glyphs(x: int, y: int, text: str, inverse: bool = False) -> bytes:
        screen = bytearray([255 if inverse else 0] * 1024)
        glyphs = load_glyphs()
        for char in text:
            for j, row in enumerate(glyphs[char].rows[:7]):
                for i in range(8):
                    if row & (128 >> i):
                        screen[(y + j) * 16 + (x + i) // 8] ^= 128 >> ((x + i) % 8)
            x += 8
        return bytes(screen)

    def test_raster_placement_spacing_and_clipping(self) -> None:
        glyphs = load_glyphs()
        for inverse in (False, True):
            frame = self.render_glyphs(18, 8, "中", inverse)
            f = Field(18, 48, "中A", 0)
            issues, count = field_raster(frame, 8, f, glyphs, inverse=inverse)
            self.assertEqual(issues, {})
            self.assertEqual(count, 24 * 7)
            bad = bytearray(frame)
            bad[8 * 16 + 26 // 8] ^= 128 >> (26 % 8)
            issues, _ = field_raster(bytes(bad), 8, f, glyphs, inverse=inverse)
            self.assertEqual(issues["mixed-spacing"], 1)
            bad[8 * 16 + 44 // 8] ^= 128 >> (44 % 8)
            issues, _ = field_raster(bytes(bad), 8, f, glyphs, inverse=inverse)
            self.assertEqual(issues["trailing-residue"], 1)
            issues, _ = field_raster(frame, 8, Field(18, 24, "中", 0), glyphs, inverse=inverse)
            self.assertGreater(issues["clipping"], 0)

    def test_storage_heading_group_is_centered(self) -> None:
        for original, text in (
            (b"Store In", "保存到"),
            (b"Recall From", "读取自"),
            (b"     Graph Memory", "图形存储"),
            (b"     V-Win Memory", "视窗存储"),
            (b"   Picture Memory", "图片存储区"),
        ):
            rule = ContextRule(
                0x80010000,
                0,
                0,
                2,
                19,
                b"\xf9\xc9\xf9\xc9" + original.ljust(17) + b"\0",
                text,
                0,
                0,
                "",
            )
            normalized = portable_context_label(rule)
            self.assertTrue(normalized.centered)
            self.assertFalse(normalized.right_aligned)
            self.assertEqual(normalized, portable_context_label(normalized))
            self.assertEqual(geometry_issues(normalized), ())

    def test_right_alignment_preserves_native_margin_and_field_start(self) -> None:
        rule = ContextRule(
            0x80010000,
            0,
            0,
            3,
            19,
            b"\xf9\xc9\xf9\xc9    All Matrices?\0",
            "    全部矩阵?",
            0,
            0,
            "",
        )
        aligned = portable_context_label(rule)
        self.assertTrue(aligned.right_aligned)
        self.assertFalse(aligned.centered)
        self.assertEqual(aligned.start, rule.start)
        self.assertEqual(aligned.translation, "全部矩阵?")
        self.assertEqual(native_right_dialog(rule.pattern, 0, 0), 0)
        self.assertEqual(fields(aligned)[0].padding, 96 - 38)
        self.assertEqual(portable_context_label(aligned), aligned)
        self.assertFalse(portable_context_label(replace(rule, end=14)).right_aligned)
        self.assertFalse(portable_context_label(replace(rule, bound=21)).right_aligned)
        # A number/value suffix must keep its original partial-field start.
        suffix = replace(
            rule, start=12, pattern=b"\xf9\xc9\xf9\xc9           Bytes \0", translation=" 字节"
        )
        # This exact full row has explicit native trailing padding.
        right = portable_context_label(suffix)
        self.assertEqual(right.start, 12)
        self.assertTrue(right.right_aligned)
        self.assertEqual(fields(right)[0].padding, 42 - 6 - 16)

    def test_paired_centered_row_and_occluded_row(self) -> None:
        rule = portable_context_label(
            ContextRule(
                0x80010000,
                0,
                0,
                2,
                19,
                b"\xf9\xc9\xf9\xc9     No Card     \0",
                "无存储卡",
                0,
                0,
                "",
            )
        )
        f = fields(rule)[0]
        stock = self.render_glyphs(40, 16, "中")
        zh = self.render_glyphs(f.start + f.padding, 16, rule.translation)
        old = self.render_glyphs(12, 16, rule.translation)
        self.assertLessEqual(abs(cast(float, centered_ink_offset(zh, 16, inverse=False))), 2)
        row = Row(rule.caller, 0, 2, 1, 0, rule.pattern, stock[256:384])
        paired = replace(row, rendered=zh[256:384])
        before = replace(row, rendered=old[256:384])
        result = layout_report(
            [rule],
            load_glyphs(),
            [
                ("good", stock, zh, [row], [paired]),
                ("bad", stock, old, [row], [before]),
                ("occluded", stock, zh, [row], [before]),
                ("unchanged", stock, stock, [row], [row]),
            ],
        )
        counts = cast(dict[str, int], result["counts"])
        self.assertEqual(counts["centered_rows_checked"], 2)
        self.assertEqual(counts["centered_rows_passed"], 1)
        self.assertEqual(counts["unpaired_or_occluded"], 1)
        self.assertEqual(counts["unchanged_rows"], 1)
        candidates = cast(list[dict[str, object]], result["layout_candidates"])
        self.assertIn("off-center", [c["issue"] for c in candidates])
        self.assertTrue(all(c["routes"] == ["bad"] for c in candidates))
