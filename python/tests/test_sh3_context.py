# SPDX-License-Identifier: GPL-3.0-only
"""Verify the conservative fixed SH3 call-site decoder."""

import struct
import unittest
from unittest.mock import patch

from casiowin_zh.build import ROM_SIZE
from casiowin_zh.portable_renderer import NativeABI
from casiowin_zh.renderer import BASE
from casiowin_zh.sh3_context import (
    ECON_FORM_SOURCE,
    ERROR_BUFFER,
    GRAPH_HEADING_OFFSETS,
    GRAPH_HEADING_SOURCE,
    MATRIX_ROW_PARENT,
    MEMORY_HEADER_SOURCE,
    SETUP_LEFT,
    SETUP_RIGHT,
    SHEET_ROW_SOURCE,
    STAT_BUFFERS,
    ContextGuard,
    FixedSite,
    bind_dialog_rows,
    compile_context_guards,
    discover_fixed_sites,
    immediate,
)


class Sh3ContextTest(unittest.TestCase):
    def test_immediate(self) -> None:
        self.assertEqual(immediate(b"", 0, 0xE4FF), (4, -1))
        self.assertIsNone(immediate(b"", 0, 0xEF00))
        self.assertIsNone(immediate(b"", 0, 0x0009))

    def test_literal_call_and_delay_slot(self) -> None:
        abi = NativeABI(0x14000, 0, 0, 0, 0, 0, 0, False, "sh3")
        image = bytearray(ROM_SIZE)
        struct.pack_into(">4H", image, 0x11000, 0xD307, 0xD408, 0x430B, 9)
        struct.pack_into(">2I", image, 0x11020, BASE + abi.grid + 0xD2, BASE + 0x12000)
        image[0x12000:0x1200A] = b"Progress:\0"
        expected = FixedSite(BASE + 0x11008, BASE + 0x11000, BASE + 0x12000, 0, 0, b"Progress:\0")
        with patch("casiowin_zh.sh3_context.discover_abi", return_value=abi):
            self.assertEqual(discover_fixed_sites(bytes(image), abi), [expected])
            # Replacing the source register in the delay slot must invalidate it.
            struct.pack_into(">H", image, 0x11006, 0xE400)
            self.assertEqual(discover_fixed_sites(bytes(image), abi), [])
            struct.pack_into(">H", image, 0x11006, 9)
            image[0x12000] = 0xFF
            self.assertEqual(discover_fixed_sites(bytes(image), abi), [])

    def test_dialog_register_reuse(self) -> None:
        abi = NativeABI(0x14000, 0, 0, 0, 0, 0, 0, False, "sh3")
        image = bytearray(ROM_SIZE)
        # Original dialog: Locate in R12, Grid in R13. Later rows reuse both.
        start = 0x11008
        texts = (b"Optimization was\0", b"stopped.\0", b" Continue  :[F1]\0", b" Initialize:[F6]\0")
        sources = [BASE + 0x12000 + i * 32 for i in range(4)]

        def literal(pos: int, register: int, dest: int, value: int) -> None:
            displacement = (dest - ((pos + 4) & ~3)) // 4
            struct.pack_into(">H", image, pos, 0xD000 + (register << 8) + displacement)
            struct.pack_into(">I", image, dest, value)

        literal(start - 8, 12, 0x11100, BASE + abi.grid - 0x34)
        struct.pack_into(">3H", image, start - 6, 0xE502, 0x4C0B, 0xE403)
        literal(start, 13, 0x11104, BASE + abi.grid + 0xD2)
        literal(start + 2, 4, 0x11108, sources[0])
        struct.pack_into(">2H", image, start + 4, 0x4D0B, 9)
        for i, row in enumerate((3, 5, 6), 1):
            pos = start + 8 + (i - 1) * 12
            struct.pack_into(">3H", image, pos, 0xE500 + row, 0x4C0B, 0xE403)
            literal(pos + 6, 4, 0x11108 + i * 4, sources[i])
            struct.pack_into(">2H", image, pos + 8, 0x4D0B, 9)
        for source, text in zip(sources, texts, strict=True):
            image[source - BASE : source - BASE + len(text)] = text
        first = FixedSite(BASE + start + 8, BASE + start, sources[0], 0, 0, texts[0])
        rules, sites = bind_dialog_rows(bytes(image), abi, [first])
        self.assertEqual(
            [rule.translation for rule in rules], ["存储优化", "已停止", "继续", "初始化"]
        )
        self.assertEqual([site.call_register for site in sites.values()], [None, 13, 13, 13])
        self.assertEqual((rules[2].start, rules[2].end), (3, 13))
        # A corrupt reused register or wrong original source invalidates the group.
        for pos in (start + 16, 0x11108):
            damaged = bytearray(image)
            damaged[pos] ^= 1
            self.assertEqual(bind_dialog_rows(bytes(damaged), abi, [first]), ([], {}))

    def test_guard_index_and_pair_validation(self) -> None:
        fixed, left, right = BASE + 0x11000, BASE + 0x12000, BASE + 0x13000
        label, value = BASE + 0x14000, BASE + 0x14010
        rows = [
            ContextGuard(right, SETUP_RIGHT, label, value),
            ContextGuard(fixed, label),
            ContextGuard(left, SETUP_LEFT),
            ContextGuard(right, SETUP_RIGHT, label, value + 4),
        ]
        expected = struct.pack(
            ">13I",
            fixed,
            label,
            0,
            left,
            SETUP_LEFT,
            0,
            right,
            SETUP_RIGHT,
            16,
            label,
            value,
            label,
            value + 4,
        ) + bytes(12)
        self.assertEqual(compile_context_guards(rows), expected)
        with self.assertRaisesRegex(ValueError, "duplicate SET UP"):
            compile_context_guards([*rows, rows[0]])
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            compile_context_guards([*rows, ContextGuard(right, SETUP_LEFT)])
        with self.assertRaisesRegex(ValueError, "Invalid or duplicate"):
            compile_context_guards([ContextGuard(right, SETUP_RIGHT, label, 0)])

    def test_stat_frame_guards(self) -> None:
        for offset in set(STAT_BUFFERS):
            caller = BASE + 0x11000
            self.assertEqual(
                compile_context_guards([ContextGuard(caller, offset)]),
                struct.pack(">3I", caller, offset, 0) + bytes(12),
            )
            with self.assertRaisesRegex(ValueError, "Invalid context guard source"):
                compile_context_guards([ContextGuard(caller, offset + 2)])

    def test_error_frame_guard(self) -> None:
        caller = BASE + 0x11000
        self.assertEqual(
            compile_context_guards([ContextGuard(caller, ERROR_BUFFER)]),
            struct.pack(">3I", caller, ERROR_BUFFER, 0) + bytes(12),
        )
        with self.assertRaisesRegex(ValueError, "Invalid unconditional"):
            compile_context_guards([ContextGuard(caller, ERROR_BUFFER, value=BASE + 0x12000)])

    def test_shared_rom_pointer_guard(self) -> None:
        caller, source = BASE + 0x11000, BASE + 0x12000
        rows = [ContextGuard(caller, 0, value=source + 4), ContextGuard(caller, 0, value=source)]
        self.assertEqual(
            compile_context_guards(rows),
            struct.pack(">5I", caller, 0, 8, source, source + 4) + bytes(12),
        )
        for invalid in (
            [*rows, rows[0]],
            [ContextGuard(caller, 0, value=0)],
            [ContextGuard(caller, 0, left=source, value=source)],
        ):
            with self.assertRaisesRegex(ValueError, "Invalid or duplicate shared ROM source"):
                compile_context_guards(invalid)

    def test_matrix_parent_guard(self) -> None:
        caller, parent = BASE + 0x11000, BASE + 0x12000
        rows = [
            ContextGuard(caller, MATRIX_ROW_PARENT, value=parent + 4),
            ContextGuard(caller, MATRIX_ROW_PARENT, value=parent),
        ]
        self.assertEqual(
            compile_context_guards(rows),
            struct.pack(">5I", caller, MATRIX_ROW_PARENT, 8, parent, parent + 4) + bytes(12),
        )
        for invalid in (
            [*rows, rows[0]],
            [ContextGuard(caller, MATRIX_ROW_PARENT)],
            [ContextGuard(caller, MATRIX_ROW_PARENT, left=parent, value=parent)],
            [ContextGuard(caller, MATRIX_ROW_PARENT, value=0x88000000)],
        ):
            with self.assertRaisesRegex(
                ValueError, "Invalid or duplicate shared ROM source/parent"
            ):
                compile_context_guards(invalid)

    def test_memory_header_guard(self) -> None:
        caller = BASE + 0x11000
        guard = ContextGuard(caller, MEMORY_HEADER_SOURCE)
        self.assertEqual(
            compile_context_guards([guard]),
            struct.pack(">3I", caller, MEMORY_HEADER_SOURCE, 0) + bytes(12),
        )
        for invalid in ([guard, guard], [ContextGuard(caller, MEMORY_HEADER_SOURCE, value=1)]):
            with self.assertRaisesRegex(ValueError, "Invalid unconditional"):
                compile_context_guards(invalid)

    def test_sheet_normal_row_guard(self) -> None:
        caller = BASE + 0x11000
        guard = ContextGuard(caller, SHEET_ROW_SOURCE)
        self.assertEqual(
            compile_context_guards([guard]),
            struct.pack(">3I", caller, SHEET_ROW_SOURCE, 0) + bytes(12),
        )
        for invalid in ([guard, guard], [ContextGuard(caller, SHEET_ROW_SOURCE, value=1)]):
            with self.assertRaisesRegex(ValueError, "Invalid unconditional"):
                compile_context_guards(invalid)

    def test_shared_graph_heading_stack_guard(self) -> None:
        caller = BASE + 0x11000
        for a, b in GRAPH_HEADING_OFFSETS:
            rows = [
                ContextGuard(caller, GRAPH_HEADING_SOURCE, value=b),
                ContextGuard(caller, GRAPH_HEADING_SOURCE, value=a),
            ]
            self.assertEqual(
                compile_context_guards(rows),
                struct.pack(">5I", caller, GRAPH_HEADING_SOURCE, 8, a, b) + bytes(12),
            )
            for invalid in (
                rows[:1],
                [rows[0], rows[0]],
                [*rows, rows[0]],
                [rows[0], ContextGuard(caller, GRAPH_HEADING_SOURCE, value=a + 4)],
            ):
                with self.assertRaisesRegex(ValueError, "Invalid graph heading stack origins"):
                    compile_context_guards(invalid)

    def test_econ_form_source_pairs(self) -> None:
        caller, source, parent = BASE + 0x11000, BASE + 0x12000, BASE + 0x13000
        rows = [
            ContextGuard(caller, ECON_FORM_SOURCE, value=source),
            ContextGuard(caller, ECON_FORM_SOURCE, left=parent, value=0x1C4),
        ]
        self.assertEqual(
            compile_context_guards(rows),
            struct.pack(">7I", caller, ECON_FORM_SOURCE, 16, 0x1C4, parent, source, 0) + bytes(12),
        )
        for invalid in (
            [*rows, rows[0]],
            [ContextGuard(caller, ECON_FORM_SOURCE, value=0x1C4)],
            [ContextGuard(caller, ECON_FORM_SOURCE, left=parent, value=0x1C8)],
            [ContextGuard(caller, ECON_FORM_SOURCE, left=parent, value=source)],
        ):
            with self.assertRaisesRegex(ValueError, "Invalid or duplicate E-CON form source"):
                compile_context_guards(invalid)
