# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic SH4 reference and draw-trace checks without a proprietary ROM."""

import os
import struct
import unittest
from pathlib import Path

from casiowin_zh.audit import (
    CatalogIndex,
    Reference,
    context_matches,
    normalized_source,
    parse_trace,
    static_references,
    text_candidate,
    text_preview,
    uncovered_context_source,
)
from casiowin_zh.build import OS_START, require_rom
from casiowin_zh.catalog import ContextRule, load_context
from casiowin_zh.renderer import BASE, PRINT_GRID


class AuditTest(unittest.TestCase):
    def test_context_grammar(self) -> None:
        self.assertTrue(context_matches(b"List\x01\x01\0", b"List 5\0"))
        self.assertTrue(context_matches(b"Mat \x03\0", b"Mat Z\0"))
        self.assertTrue(context_matches(b"Value=\x02", b"Value=123\0"))
        self.assertFalse(context_matches(b"Mat \x03\0", b"Mat z\0"))
        self.assertFalse(context_matches(b"List\x01\x01\0", b"List10X\0"))
        self.assertFalse(context_matches(b"A  B\0", b"A B\0"))
        self.assertFalse(context_matches(b"A\0", b"AB\0"))
        self.assertFalse(context_matches(b"A\0", b"A"))
        self.assertTrue(context_matches(b"\xf9\xc9Done\0", b"\xf9\xc9Done\0"))
        self.assertFalse(context_matches(b"\xf9\xc9Done\0", b"  Done\0"))

    def test_native_root_is_not_a_user_directory(self) -> None:
        rules = [rule for rule in load_context() if rule.caller == 0x80113BF6]
        self.assertEqual(len(rules), 1)
        self.assertEqual(rules[0].translation, "根目录")
        self.assertEqual((rules[0].x, rules[0].bound), (2, 19))
        self.assertTrue(context_matches(rules[0].pattern, b" ROOT".ljust(21) + b"\0"))
        for name in (b" DATA", b" ROAD", b" ROOT2"):
            self.assertFalse(context_matches(rules[0].pattern, name.ljust(21) + b"\0"))
        self.assertFalse(any(rule.caller == 0x80113C00 for rule in load_context()))

    def test_numeric_unit_fields_preserve_values(self) -> None:
        rules = load_context()
        for caller in (0x800CEEB0, 0x800CEEBC):
            group = [rule for rule in rules if rule.caller == caller]
            for prefix, number, suffix, padding, translated in (
                (b" Interval  :", b"0.02", b"sec", b"", "秒"),
                (b" Interval  :", b"1.25", b"sec", b"", "秒"),
                (b" Interval  :", b"5", b"min", b"", "分钟"),
                (b" Timer    :", b"123", b"sec", b"", "秒"),
                (b" Warm-up  :", b"0", b"sec", b"      ", "秒"),
            ):
                raw = prefix + number + suffix + padding + b"\0"
                match = next(rule for rule in group if context_matches(rule.pattern, raw))
                self.assertEqual(match.secondary_translation, translated)
                self.assertTrue(match.numeric_unit_gap)
                self.assertEqual(match.secondary_start, len(prefix + number))
                self.assertEqual(match.secondary_end, len(prefix + number + suffix))
                residual = uncovered_context_source(match, raw)
                self.assertIn(number, residual)
                self.assertNotIn(suffix, residual)
            for raw in (b" Interval  :testsec\0", b" Timer    :7seconds\0"):
                match = next(rule for rule in group if context_matches(rule.pattern, raw))
                self.assertFalse(match.secondary_translation)

    def test_microsecond_grid_cells(self) -> None:
        self.assertEqual(text_preview(b"20\xe6Ksec\0"), "20µsec")
        self.assertEqual(text_preview(b"\xe5\xe6Ksec\0"), "Ksec")
        prefix = b" Interval  :"
        for caller in (0x800CEEB0, 0x800CEEBC):
            group = [rule for rule in load_context() if rule.caller == caller]
            for number in (b"1", b"20", b"100", b"12.5", b"12345"):
                raw = prefix + number + b"\xe6Ksec\0"
                match = next(rule for rule in group if context_matches(rule.pattern, raw))
                self.assertEqual(match.secondary_translation, "微秒")
                self.assertTrue(match.numeric_unit_gap)
                self.assertEqual(match.secondary_start, len(prefix) + len(number))
                self.assertEqual(match.secondary_end, len(prefix) + len(number) + 4)
                self.assertIn(number, uncovered_context_source(match, raw))
                self.assertNotIn(b"sec", uncovered_context_source(match, raw))

    def test_sampling_duration_patterns(self) -> None:
        rules = [rule for rule in load_context() if rule.duration_layout]
        self.assertEqual(len(rules), 59)
        for source in (
            b"[0h00m02s]",
            b"[0h00m00.1s]",
            b"[0h00m19.96s]",
            b"[20h00m00s]",
            b"[3d11h10m00s]",
            b"[34d17h10m00s]",
            b"[0h00m00.000001s]",
            b"[12345d23h59m59s]",
        ):
            raw = source.rjust(21) + b"\0"
            matches = [rule for rule in rules if context_matches(rule.pattern, raw)]
            self.assertEqual(len(matches), 1)
            self.assertEqual(uncovered_context_source(matches[0], raw), b"")
        for source in (b"[0h00m02s]X", b"[0h00m02]", b"[0h00m02sec]", b"[x h00m02s]"):
            raw = source.rjust(21) + b"\0"
            self.assertFalse(any(context_matches(rule.pattern, raw) for rule in rules))

    def test_sampling_dialogs_and_interest_results(self) -> None:
        rules = load_context()
        for caller, x, prefix, suffix, translated in (
            (0x801AE1D0, 4, b"0.0005-299 ", b"sec", "秒"),
            (0x801AE1E0, 4, b"0.2-299 ", b"sec", "秒"),
            (0x801AE1F0, 7, b"5-240 ", b"min", "分钟"),
            (0x801AE190, 6, b"20-500 ", b"\xe6Ksec", "微秒"),
            (0x801AE1A0, 6, b"20-27 ", b"\xe6Ksec", "微秒"),
        ):
            raw = prefix + suffix + b"\0"
            matches = [
                rule
                for rule in rules
                if (rule.caller, rule.x, rule.bound) == (caller, x, 0)
                and context_matches(rule.pattern, raw)
            ]
            self.assertEqual(len(matches), 1)
            self.assertEqual(matches[0].translation, translated)
            self.assertEqual(matches[0].start, x + len(prefix))
            self.assertEqual(uncovered_context_source(matches[0], raw), prefix.strip())
            self.assertFalse(context_matches(matches[0].pattern, raw[:-1] + b"s\0"))
        for raw, translated in ((b"SI =\x875\0", "利息"), (b"SFV=\x87105\0", "本息")):
            matches = [
                rule
                for rule in rules
                if (rule.caller, rule.x, rule.bound) == (0x801763B0, 0, 21)
                and context_matches(rule.pattern, raw)
            ]
            self.assertEqual(len(matches), 1)
            self.assertEqual(matches[0].translation, translated)
            self.assertEqual(uncovered_context_source(matches[0], raw), raw[3:-1])

    def test_partial_context_retains_uncovered_cells(self) -> None:
        rule = ContextRule(1, 0, 21, 0, 7, b" CH 1  :\x02", " 通道1", 0, 0, "")
        raw = b" CH 1  :Photogate\0"
        self.assertEqual(uncovered_context_source(rule, raw), b":Photogate")
        complete = ContextRule(1, 0, 21, 0, 7, raw, " 通道1", 8, 21, "光电门")
        self.assertEqual(uncovered_context_source(complete, raw), b":")
        native = ContextRule(1, 2, 0, 3, 6, b"\x02", "名", 0, 0, "")
        self.assertEqual(uncovered_context_source(native, b"\xf9\xc9ABCDEF\0"), b"\xf9\xc9   DEF")

    def test_normalization_is_only_a_lookup_key(self) -> None:
        self.assertEqual(normalized_source(b"\xf9\xc9\xf9\xc9  Conductivity  \0"), b"Conductivity")
        self.assertEqual(normalized_source(b"CO\xe5\xcf Gas\0"), b"CO\xe5\xcf Gas")
        self.assertNotEqual(normalized_source(b"A  B\0"), normalized_source(b"A B\0"))
        self.assertFalse(text_candidate(b"\xe5A\xe5B\xe5C\0"))
        self.assertTrue(text_candidate(b"\xf9\xc9Data\0"))

    def test_delay_slot_argument_and_table_reference(self) -> None:
        rom = bytearray(b"\xff" * (OS_START + 0x100))
        # mov.l @(7,pc),r0 ; jsr @r0 ; mov.l @(7,pc),r5 (delay slot)
        struct.pack_into(">HHH", rom, OS_START, 0xD007, 0x400B, 0xD507)
        struct.pack_into(">II", rom, OS_START + 0x20, BASE + PRINT_GRID, BASE + OS_START + 0x60)
        # An independent literal reference to an aligned pointer table.
        struct.pack_into(">H", rom, OS_START + 0x08, 0xD108)
        struct.pack_into(">I", rom, OS_START + 0x2C, BASE + OS_START + 0x40)
        struct.pack_into(
            ">II", rom, OS_START + 0x40, BASE + OS_START + 0x60, BASE + OS_START + 0x70
        )
        rom[OS_START + 0x60 : OS_START + 0x67] = b"Delete\0"
        rom[OS_START + 0x70 : OS_START + 0x77] = b"Cancel\0"
        refs = static_references(bytes(rom))
        self.assertIn(
            Reference(OS_START + 0x60, BASE + OS_START + 2, "grid", BASE + OS_START + 6),
            refs,
        )
        self.assertIn(
            Reference(OS_START + 0x70, BASE + OS_START + 8, "pointer-table", via=OS_START + 0x44),
            refs,
        )

    def test_unknown_instruction_and_branch_kill_stale_call_target(self) -> None:
        for blocker in (0xFFFF, 0x8900):
            rom = bytearray(b"\xff" * (OS_START + 0x100))
            struct.pack_into(">HHHH", rom, OS_START, 0xD007, blocker, 0x400B, 0xD507)
            struct.pack_into(">II", rom, OS_START + 0x20, BASE + PRINT_GRID, BASE + OS_START + 0x60)
            rom[OS_START + 0x60 : OS_START + 0x67] = b"Delete\0"
            self.assertFalse(any(ref.caller is not None for ref in static_references(bytes(rom))))

    def test_trace_register_conventions_and_validation(self) -> None:
        row = parse_trace("T 8014be42 8013dedc 1 88022a68 13 e6 0 2 456e74657200")
        assert row is not None
        self.assertEqual(
            (row.kind, row.pointer, row.coords, row.r6), ("grid", 0x88022A68, (0, 2), 19)
        )
        row = parse_trace("T 8014c408 8013592a 1b 7 88022aa8 10 13 3 20555050455200")
        assert row is not None
        self.assertEqual((row.kind, row.pointer, row.coords), ("grid-mini", 0x88022AA8, (27, 7)))
        for invalid in (
            "T 8014be42 8013dedc 1 88022a68 13 e6 0 2 456e746572",
            "T 8014be42 8013dedc 1 88022a68 13 e6 0 2 45006e00",
            "T 8014be42 8013dedc 1 88022a68 13 e6 0 2 zz00",
            "T 80100000 8013dedc 1 88022a68 13 e6 0 2 456e74657200",
            "T 8014be42 -1 1 88022a68 13 e6 0 2 456e74657200",
            "elapsed_ms=20",
        ):
            self.assertIsNone(parse_trace(invalid))

    @unittest.skipUnless(os.environ.get("CASIOWIN_TEST_ROM"), "requires owned ROM")
    def test_catalog_matches_only_exact_sites(self) -> None:
        rom = Path(os.environ["CASIOWIN_TEST_ROM"]).read_bytes()
        require_rom(rom)
        catalog = CatalogIndex(rom)
        matched = parse_trace("T 8014c408 8013592a 1b 7 88022aa8 10 13 3 20555050455200")
        other = parse_trace("T 8014c408 8013592c 1b 7 88022aa8 10 13 3 20555050455200")
        assert matched is not None and other is not None
        self.assertEqual(catalog.classify(matched), ("grid-mini-rule", "上限"))
        self.assertEqual(catalog.classify(other)[0], "known-source-new-site")
        self.assertIn("电导率", catalog.known_source(b"Conductivity\0"))
        partial = parse_trace(
            "T 8014be42 800ceeb0 b 88022a68 15 0 0 1 204348203120203a50686f746f6761746500"
        )
        assert partial is not None
        self.assertEqual(catalog.classify(partial), ("context-rule", " 通道"))
        rule = catalog.matching_context(partial)
        assert rule is not None
        self.assertEqual(rule.secondary_translation, "光电门")
        # The original custom-probe name field is padded, unlike the built-in strings.
        for caller in ("800ceeb0", "800ceebc"):
            for channel in (1, 2, 3):
                raw = f" CH {channel}  :UVA".encode() + b"\0"
                event = parse_trace(f"T 8014be42 {caller} b 88022a68 15 0 0 1 {raw.hex()}")
                assert event is not None
                match = catalog.matching_context(event)
                assert match is not None
                self.assertEqual(match.secondary_translation, "UVA 紫外线")
                custom = raw[:-1].ljust(24, b" ") + b"\0"
                event = parse_trace(f"T 8014be42 {caller} b 88022a68 15 0 0 1 {custom.hex()}")
                assert event is not None
                match = catalog.matching_context(event)
                assert match is not None
                self.assertEqual(match.secondary_translation, "")
        for caller, mode, y, source, expected in (
            ("800ceebc", "1", "4", b"[0h00m02s]", True),
            ("800ceebc", "1", "4", b"[34d17h10m00s]", True),
            ("800ceeb0", "1", "4", b"[0h00m02s]", False),
            ("800ceebc", "1", "3", b"[0h00m02s]", False),
            ("800ceebc", "b", "4", b"[0h00m02s]", False),
            ("800ceebc", "1", "4", b"[0h0 m02s]", False),
        ):
            raw = source.rjust(21) + b"\0"
            event = parse_trace(f"T 8014be42 {caller} {mode} 88023334 15 0 0 {y} {raw.hex()}")
            assert event is not None
            rule = catalog.matching_context(event)
            self.assertEqual(rule is not None and rule.duration_layout, expected)
        bound = parse_trace("T 8014c408 80136aa0 1 7 88022aa8 20 0 0 4c4f5745523d2d312e3500")
        assert bound is not None
        self.assertEqual(catalog.classify(bound), ("grid-bound-rule", "下限"))
        user_data = parse_trace("T 8014be42 80112998 1 88022a68 15 0 0 2 5b444154415d00")
        assert user_data is not None
        self.assertEqual(catalog.classify(user_data)[0], "unmatched")
        # New trace marker proves the interval source is the caller's own scratch buffer.
        for caller, marker, result in (
            ("800ce900", "0", "mini-interval-unit"),
            ("800ce900", "-", "unmatched"),
            ("800ce838", "0", "unmatched"),
        ):
            event = parse_trace(
                f"T2 8014c438 {caller} 37 22 88023408 10 14 6 3230e64b73656300 {marker} - -"
            )
            assert event is not None
            self.assertEqual(catalog.classify(event)[0], result)


if __name__ == "__main__":
    unittest.main()
