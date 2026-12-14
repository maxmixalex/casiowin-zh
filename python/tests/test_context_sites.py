# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic anchor binding and directory preservation regressions."""

import unittest
from dataclasses import replace

from casiowin_zh.catalog import CONTEXT_GROUP, DATA, LOCALE, ContextRule, load_context
from casiowin_zh.context_sites import (
    ContextAnchor,
    SharedAlias,
    bind_index,
    load_anchors,
    load_shared_aliases,
    masked,
)
from casiowin_zh.portable_context import merge_legacy_rules, merge_shared_aliases, remap_directory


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
        self.assertEqual(len(anchors), 384)
        self.assertEqual(len({a.caller for a in anchors}), 384)
        self.assertEqual({a.caller for a in anchors if a.window == 8}, {0x801AEC08, 0x801AEC16})

    def test_legacy_catalog(self) -> None:
        rules = load_context(LOCALE / "context-legacy.tsv")
        sites = load_anchors(DATA / "targets" / "legacy-context-sites.tsv")
        self.assertEqual(len(rules), 126)
        self.assertEqual(len(sites), 83)
        self.assertEqual({r.caller for r in rules}, {a.caller for a in sites})
        self.assertEqual(len({(r.caller, r.x, r.bound, r.pattern) for r in rules}), len(rules))
        self.assertTrue(all(not r.date_layout and not r.duration_layout for r in rules))
        self.assertTrue(all(not r.numeric_unit_gap for r in rules))

    def test_portable_math_catalog(self) -> None:
        source = load_context()
        extra = load_context(LOCALE / "context-portable.tsv")
        anchors = {a.caller for a in load_anchors()}
        self.assertEqual(len(extra), 83)
        self.assertTrue({r.caller for r in extra} <= anchors)
        math = [r for r in extra if r.caller in (0x8016C5D8, 0x8016C5E4)]
        self.assertEqual({r.translation for r in math}, {"最小", "最大", "步长"})
        self.assertTrue(all((r.x, r.bound, r.start, r.end) == (0, 21, 2, 6) for r in math))
        stat = [r for r in extra if r.caller == 0x8006F884]
        self.assertEqual(len(stat), 8)
        self.assertEqual(
            [replace(r, caller=0x8006F890) for r in stat],
            [r for r in extra if r.caller == 0x8006F890],
        )
        self.assertEqual(
            [(r.pattern, r.secondary_translation) for r in stat if r.pattern.startswith(b"Pooled")],
            [(b"Pooled  :On\0", "开"), (b"Pooled  :Off\0", "关"), (b"Pooled  :\x02", "")],
        )
        # New portable call sites reuse the audited wording/field allocations.
        for caller, old, pattern in (
            (0x80070FEA, 0x8006EECA, b"ANOVA                \0"),
            (0x80071962, 0x80169BE0, b"\xf9\xc9\xf9\xc9Select List No.  \0"),
            (0x800719B0, 0x80169C3A, b"  List[1~26]:    \0"),
        ):
            base = next(r for r in source if r.caller == old and r.pattern == pattern)
            rule = next(r for r in extra if r.caller == caller)
            self.assertEqual(rule, replace(base, caller=caller, pattern=rule.pattern))
        info = [r for r in extra if r.caller == 0x8014DDC2]
        self.assertEqual(len(info), 20)
        self.assertEqual(
            [replace(r, caller=0x8014DE66) for r in info],
            [r for r in extra if r.caller == 0x8014DE66],
        )
        self.assertTrue(all((r.x, r.bound, r.start, r.end) == (0, 0, 0, 21) for r in info))
        keys = [(r.caller, r.x, r.bound, r.pattern) for r in (*source, *extra)]
        self.assertEqual(len(keys), len(set(keys)))

    def test_legacy_conflicts_preserve_shared_groups(self) -> None:
        def rule(caller: int) -> ContextRule:
            return ContextRule(caller, 0, 21, 0, 4, b"Eq:\x02", "式:", 0, 0, "")

        shared = [rule(1)]
        legacy = [rule(c) for c in (1, 2, 3, 4, 5)]
        rows, callers, count = merge_legacy_rules(
            shared, {1: 10}, legacy, {1: 11, 2: 10, 3: 12, 4: 12, 5: 13}
        )
        self.assertEqual(rows, [rule(1), rule(5)])
        self.assertEqual(callers, {1: 10, 5: 13})
        self.assertEqual(count, 1)

    def test_shared_alias_catalog(self) -> None:
        aliases = load_shared_aliases()
        source = load_context() + load_context(LOCALE / "context-portable.tsv")
        self.assertEqual(len(aliases), 197)
        self.assertEqual(sum(a.allow_date for a in aliases), 2)
        self.assertEqual(sum(a.ordinary_only for a in aliases), 0)
        self.assertEqual(sum(a.allow_econ for a in aliases), 2)
        for alias in aliases:
            with self.subTest(caller=hex(alias.anchor.caller)):
                rows = [
                    r
                    for r in source
                    if r.caller == alias.source and r.pattern.startswith(alias.prefix)
                ]
                if alias.ordinary_only:
                    self.assertTrue(any(r.duration_layout or r.numeric_unit_gap for r in rows))
                    rows = [
                        r
                        for r in rows
                        if not (r.date_layout or r.duration_layout or r.numeric_unit_gap)
                    ]
                self.assertTrue(rows)
                self.assertEqual(
                    any(r.duration_layout or r.numeric_unit_gap for r in rows), alias.allow_econ
                )
                self.assertEqual(any(r.date_layout for r in rows), alias.allow_date)

    def test_date_alias_requires_explicit_layout_and_preserves_origin(self) -> None:
        source = [r for r in load_context() if r.caller == 0x800B540E]
        anchor = ContextAnchor(2, 0, bytes(16))
        alias = SharedAlias(anchor, 0x800B540E, b"")
        with self.assertRaisesRegex(ValueError, "special-layout"):
            merge_shared_aliases([], {}, source, [alias], {2: 0x800B34FE})
        rows, callers, count = merge_shared_aliases(
            [], {}, source, [replace(alias, allow_date=True)], {2: 0x800B34FE}
        )
        self.assertEqual(count, 15)
        self.assertEqual(sum(row.date_layout for row in rows), 14)
        for row in rows:
            self.assertEqual(callers[row.caller], 0x800B34FE)
            if row.date_layout:
                self.assertEqual(row.date_origin, 0x800B540E)
                self.assertFalse(replace(row, date_origin=0).date_layout)
        with self.assertRaisesRegex(ValueError, "special-layout"):
            merge_shared_aliases(
                [], {}, source, [replace(alias, allow_date=True, prefix=b"Days")], {2: 0x800B34FE}
            )

    def test_ordinary_alias_excludes_special_layouts(self) -> None:
        source = [r for r in load_context() if r.caller == 0x800CEEBC]
        alias = SharedAlias(ContextAnchor(2, 0, bytes(16)), 0x800CEEBC, b"")
        with self.assertRaisesRegex(ValueError, "special-layout"):
            merge_shared_aliases([], {}, source, [alias], {2: 0x80012340})
        rows, _, count = merge_shared_aliases(
            [], {}, source, [replace(alias, ordinary_only=True)], {2: 0x80012340}
        )
        self.assertGreater(count, 0)
        self.assertEqual(count, len(rows))
        self.assertTrue(
            all(not (r.date_layout or r.duration_layout or r.numeric_unit_gap) for r in rows)
        )
        with self.assertRaisesRegex(ValueError, "Conflicting shared alias"):
            merge_shared_aliases(
                [],
                {},
                source,
                [replace(alias, allow_date=True, ordinary_only=True)],
                {2: 0x80012340},
            )

    def test_econ_alias_requires_explicit_layout_and_preserves_origin(self) -> None:
        for caller, target, expected_duration in (
            (0x800CEEB0, 0x800CD60C, 0),
            (0x800CEEBC, 0x800CD618, 59),
        ):
            source = [r for r in load_context() if r.caller == caller]
            alias = SharedAlias(ContextAnchor(2, 0, bytes(16)), caller, b"")
            with self.assertRaisesRegex(ValueError, "special-layout"):
                merge_shared_aliases([], {}, source, [alias], {2: target})
            rows, callers, count = merge_shared_aliases(
                [], {}, source, [replace(alias, allow_econ=True)], {2: target}
            )
            self.assertEqual(count, len(source))
            self.assertEqual(sum(row.numeric_unit_gap for row in rows), 39)
            self.assertEqual(sum(row.duration_layout for row in rows), expected_duration)
            for row in rows:
                self.assertEqual(callers[row.caller], target)
                if row.numeric_unit_gap or row.duration_layout:
                    self.assertEqual(row.econ_origin, caller)
                    unreviewed = replace(row, econ_origin=0)
                    self.assertFalse(unreviewed.numeric_unit_gap or unreviewed.duration_layout)
                else:
                    self.assertEqual(row.econ_origin, 0)
            with self.assertRaisesRegex(ValueError, "special-layout"):
                merge_shared_aliases(
                    [], {}, source, [replace(alias, allow_econ=True, prefix=b" Graph")], {2: target}
                )
            with self.assertRaisesRegex(ValueError, "Conflicting shared alias"):
                merge_shared_aliases(
                    [],
                    {},
                    source,
                    [replace(alias, allow_econ=True, ordinary_only=True)],
                    {2: target},
                )

    def test_shared_alias_merges_without_duplicate_or_conflicting_rules(self) -> None:
        first = ContextRule(1, 0, 21, 0, 4, b"Eq:\x02", "式:", 0, 0, "")
        second = replace(first, pattern=b"Name\x00", translation="名称")
        source = [first, second]
        anchor = ContextAnchor(2, 0, bytes(16))
        alias = SharedAlias(anchor, 1, b"Name")
        selected = [replace(first, caller=3)]
        rows, callers, count = merge_shared_aliases(
            selected, {3: 0x80012340}, source, [alias], {2: 0x80012340}
        )
        self.assertEqual(rows, [*selected, replace(second, caller=3)])
        self.assertEqual(callers, {3: 0x80012340})
        self.assertEqual(count, 1)
        self.assertEqual(
            merge_shared_aliases(rows, callers, source, [alias], {2: 0x80012340}),
            (rows, callers, 0),
        )
        self.assertEqual(
            merge_shared_aliases(selected, {3: 0x80012340}, source, [alias], {}),
            (selected, {3: 0x80012340}, 0),
        )
        with self.assertRaisesRegex(ValueError, "Conflicting shared alias translation"):
            merge_shared_aliases(
                [*selected, replace(second, caller=3, translation="命名")],
                callers,
                source,
                [alias],
                {2: 0x80012340},
            )
        new_rows, new_callers, added = merge_shared_aliases(
            selected, callers, source, [alias], {2: 0x80012342}
        )
        self.assertEqual(added, 1)
        self.assertEqual(new_callers[new_rows[-1].caller], 0x80012342)
        self.assertEqual(new_rows[-1].translation, second.translation)
