# SPDX-License-Identifier: GPL-3.0-only
"""Portable help resource and native Mini layout regressions."""

import os
import unittest
from pathlib import Path

from casiowin_zh.build import OS_END, OS_START, ROM_SIZE, build_localization
from casiowin_zh.catalog import (
    CONTEXT_GAP_CODE,
    LOCALE,
    TARGET,
    encode_text,
    load_glyphs,
    load_int_list,
    load_object,
    object_dict,
    text_value,
    text_width,
)
from casiowin_zh.firmware_matrix import inspect_firmware
from casiowin_zh.mini import MINI_LABEL_SITES, legacy_sensor_records
from casiowin_zh.native import COUNTS, HEADER_SIZE, read_native, sha256
from casiowin_zh.portable_grid_mini import (
    SH3_BOUND_ROUTES,
    discover_sh3_bounds,
    discover_sh3_grid_mini,
)
from casiowin_zh.portable_messages import LINK_OPTION_PREFIXES, reviewed_message_entries
from casiowin_zh.portable_mini import (
    build_mini_experiment,
    discover_layout,
    discover_legacy_expert,
    discover_legacy_prompt,
    discover_sh3_interval,
    discover_sh3_preview,
    discover_sh3_sensor_labels,
    discover_sh3_viewer,
    select_sources,
    source_offsets,
)
from casiowin_zh.portable_renderer import literal_address, locate, read_literal
from casiowin_zh.porting import discover_tables, english_table
from casiowin_zh.renderer import BASE
from casiowin_zh.sh3_audit_rows import CATEGORY_FRAMES, bind_audit_rows, bind_scan_rows
from casiowin_zh.sh3_context import (
    ERROR_PREFIX,
    GRAPH_HEADING_OFFSETS,
    GRAPH_HEADING_SOURCE,
    INFERENCE_FIELDS,
    INFERENCE_FORM,
    INFERENCE_TITLE,
    MATRIX_ROW_PARENT,
    REGRESSION_FRAME,
    REGRESSION_HEADERS,
    RESULT_ONE_FRAME,
    RESULT_TITLE,
    SETUP_FRAME,
    SETUP_TAIL,
    SHEET_CHART_FIELDS,
    SHEET_STAT_TABLE,
    STAT_CALLS,
    STAT_FRAMES,
    bind_dialog_rows,
    bind_econ_context,
    bind_econ_extra_context,
    bind_econ_form_context,
    bind_econ_sensor_context,
    bind_setup_context,
    bind_stat_context,
    combine_econ_context,
    discover_econ_form_parents,
    discover_econ_probe_parents,
    discover_econ_sensor_table,
    discover_econ_sites,
    discover_error_rows,
    discover_fixed_sites,
    discover_inference_titles,
    discover_setup_sites,
    discover_stat_sites,
    result_titles,
)
from casiowin_zh.sh3_finance import (
    COMPOUND_RESULT_HEADER,
    COST_RESULT_ROW,
    DATE_MONTH,
    DATE_MONTH_LATE,
    MENU_ONE,
    ROW_HELPER,
    SIMPLE_RESULT_TITLE,
    bind_finance_context,
)
from casiowin_zh.sh3_link import (
    LINK_DIALOG_FRAME,
    LINK_FRAME,
    MEMORY_EMPTY,
    MEMORY_FOLDER,
    MEMORY_FREE_FRAME,
    MEMORY_FREE_TAIL,
    MEMORY_ROOT,
    MEMORY_SEARCH,
    MEMORY_TITLE,
    MEMORY_WAIT,
    bind_link_context,
    bind_memory_context,
    shared_main_memory,
)
from casiowin_zh.sh3_math import (
    CONIC_SELECT,
    EACT_NAME,
    EQUA_MENU,
    EQUA_MENU_GII,
    GRAPH_TABLE,
    GRAPH_TABLE_GII,
    LIST_NUMBER_DIALOG,
    LIST_NUMBER_RANGE,
    LIST_NUMBER_TITLE,
    MATRIX_CLEAR,
    MATRIX_CLEAR_LATE,
    MATRIX_DELETE,
    MATRIX_DELETE_LATE,
    MATRIX_DIMENSION,
    MATRIX_LIST_EARLY,
    MATRIX_LIST_LATE,
    MATRIX_ROW_HELPER,
    NUMBER_DIALOG,
    NUMBER_RANGES,
    NUMBER_TITLE,
    NUMBER_TITLES,
    RECUR_SETTINGS,
    ROW_OP_EARLY,
    ROW_OP_LABELS,
    ROW_OP_LATE,
    SHEET_CLEAR_ALL,
    SHEET_CLEAR_ALL_LATE,
    SHEET_DELETE,
    SHEET_GOTO,
    SHEET_GOTO_LATE,
    SHEET_LIST,
    SHEET_NAME,
    SHEET_SEQUENCE,
    SHEET_SEQUENCE_LATE,
    SHEET_TRANSFER,
    SHEET_TRANSFER_LATE,
    TABLE_TITLE,
    VIEW_ROW_FRAME,
    VIEW_TITLE,
    bind_math_context,
)
from casiowin_zh.sh3_program import PROGRAM_DELETE, PROGRAM_LIST, bind_program_context


class PortableMiniTest(unittest.TestCase):
    def test_source_requires_complete_digest(self) -> None:
        source = b"HELP|reviewed text\0"
        rom = bytearray(ROM_SIZE)
        rom[OS_START : OS_START + len(source)] = source
        rom[OS_START + 100 : OS_START + 100 + len(source)] = source
        signature = {"prefix": source[:2].hex(), "size": len(source)}
        self.assertEqual(
            source_offsets(bytes(rom), sha256(source), signature), [OS_START, OS_START + 100]
        )
        rom[OS_START + 8] ^= 1
        self.assertEqual(source_offsets(bytes(rom), sha256(source), signature), [OS_START + 100])
        with self.assertRaises(ValueError):
            source_offsets(bytes(rom), sha256(source), {"prefix": "01", "size": 4097})

    def test_old_document_catalog_width_and_glyphs(self) -> None:
        variants = load_object(LOCALE / "help-legacy-variants.json")["documents"]
        assert isinstance(variants, list)
        self.assertEqual(len(variants), 5)
        glyphs = load_glyphs()
        for item in variants:
            lines = object_dict(item)["lines"]
            assert isinstance(lines, list)
            for line in lines:
                if line is not None:
                    text = text_value(line)
                    self.assertLessEqual(text_width(text), 128)
                    encode_text(text, glyphs, context=True, help_text=True)

    def test_owned_205_full_mini_port(self) -> None:
        path = os.environ.get("CASIOWIN_TEST_ROM")
        if not path:
            self.skipTest("CASIOWIN_TEST_ROM not supplied")
        rom = Path(path).read_bytes()
        _, callers = discover_layout(rom)
        selected = select_sources(rom, callers)
        self.assertEqual(selected.labels.keys(), MINI_LABEL_SITES)
        result = build_mini_experiment(rom)
        self.assertEqual(
            (result.labels, result.documents, result.lines, result.glyphs), (118, 14, 359, 101)
        )
        self.assertEqual(result.pixel_labels, 10)
        self.assertEqual(result.legacy_context_rules, 0)
        # Portable reset banner keeps the original decoration. Frozen fixed
        # production packets remain reproducible, including their old header.
        fixed, _ = read_native(
            build_localization(rom).language, HEADER_SIZE, "message", COUNTS["message"]
        )
        portable, _ = read_native(result.render.language, HEADER_SIZE, "message", COUNTS["message"])
        original = english_table(discover_tables(rom), "message").entries
        ids = load_int_list(load_object(TARGET)["active_ids"])
        extras = reviewed_message_entries(original, ids)
        self.assertEqual(
            [i for i, (a, b) in enumerate(zip(fixed, portable, strict=True)) if a != b],
            sorted([0, 334, 565, 658, *extras]),
        )
        self.assertEqual(portable[0], b"Chinese\0")
        for index in (565, 658):
            # USB and SD carry one explicit two-pixel gap before the Han text.
            gap = CONTEXT_GAP_CODE.to_bytes(2, "big")
            text = portable[index]
            assert text is not None
            self.assertEqual(text.count(gap), 1)
            self.assertEqual(text.replace(gap, b""), fixed[index])
        for index in LINK_OPTION_PREFIXES:
            self.assertEqual(portable[index], original[index])
        self.assertEqual(
            portable[334],
            encode_text("*****    重置    *****", load_glyphs(LOCALE / "glyphs.json")),
        )
        self.assertEqual(result.render.image[:OS_START], rom[:OS_START])
        self.assertEqual(result.render.image[OS_END:], rom[OS_END:])
        restored = bytearray(result.render.image)
        for offset, before, after in result.render.ranges:
            self.assertEqual(restored[offset : offset + len(after)], after)
            restored[offset : offset + len(before)] = before
        self.assertEqual(bytes(restored), rom)

    def test_legacy_expert_exact_call_and_source(self) -> None:
        rom = bytearray(b"\xff" * ROM_SIZE)
        entry = OS_START + 0x800
        source = OS_START + 0x900
        rom[source : source + 11] = b"for EXPERT\0"

        def emit(pos: int) -> None:
            code = bytes.fromhex("410be515d200e710d600e502420be457")
            rom[pos : pos + len(code)] = code
            for load, reg, value in ((pos + 4, 2, BASE + entry), (pos + 8, 6, BASE + source)):
                rom[load : load + 2] = bytes((0xD0 | reg, 0x20))
                literal = literal_address(bytes(rom), load)
                rom[literal : literal + 4] = value.to_bytes(4, "big")

        pos = OS_START + 0x100
        emit(pos)
        self.assertEqual(discover_legacy_expert(bytes(rom), entry), BASE + pos + 16)
        self.assertIsNone(discover_legacy_expert(bytes(rom), entry + 2))
        rom[source] ^= 1
        self.assertIsNone(discover_legacy_expert(bytes(rom), entry))
        rom[source] ^= 1
        rom[pos + 15] ^= 1
        self.assertIsNone(discover_legacy_expert(bytes(rom), entry))
        rom[pos + 15] ^= 1
        emit(pos + 0x200)
        self.assertIsNone(discover_legacy_expert(bytes(rom), entry))

    def test_owned_202_legacy_viewer_and_sources(self) -> None:
        path = os.environ.get("CASIOWIN_TEST_PORT_ROM")
        if not path:
            self.skipTest("CASIOWIN_TEST_PORT_ROM not supplied")
        rom = Path(path).read_bytes()
        selection = select_sources(rom, {})
        self.assertEqual(len(selection.documents), 14)
        original = load_object(LOCALE / "help-text.json")["documents"]
        assert isinstance(original, list)
        digests = {text_value(object_dict(row)["sha256"]) for row in original}
        self.assertEqual(
            sum(
                text_value(row["sha256"]) not in digests for _, row in selection.documents.values()
            ),
            5,
        )
        layout, callers = discover_layout(rom)
        self.assertTrue(layout.legacy_viewer)
        expert = discover_legacy_expert(rom, layout.entry)
        records = legacy_sensor_records(rom)
        self.assertEqual(set(records), {15, 16, 17, 18, 19, 20, 30, 89})
        self.assertEqual(legacy_sensor_records(rom[:OS_END]), records)
        for first, group, length in ((15, set(range(15, 21)), 336), (30, {30, 89}, 192)):
            first_row = records[first] - 48
            changed = bytearray(rom)
            changed[first_row + length - 1] ^= 1
            self.assertEqual(set(legacy_sensor_records(bytes(changed))), records.keys() - group)
            duplicate = bytearray(rom)
            duplicate[0x20000 : 0x20000 + length] = rom[first_row : first_row + length]
            self.assertEqual(set(legacy_sensor_records(bytes(duplicate))), records.keys() - group)
        prompt = discover_legacy_prompt(rom, layout.entry)
        self.assertEqual(set(prompt), {0x801AEF1C, 0x801AEF26, 0x801AEF30})
        self.assertEqual(len(callers), 14 + int(expert is not None))
        start_prompt = prompt[0x801AEF1C] - BASE - 10
        self.assertFalse(discover_legacy_prompt(rom, layout.entry + 2))
        for pos in (
            start_prompt - 2,
            start_prompt + 5,
            start_prompt + 12,
            start_prompt + 29,
            *(read_literal(rom, start_prompt + 10 * i) - BASE for i in range(3)),
        ):
            altered = bytearray(rom)
            altered[pos] ^= 1
            self.assertFalse(discover_legacy_prompt(bytes(altered), layout.entry))
        if expert is not None:
            self.assertEqual(callers[0x801BF39E], expert)
        self.assertNotEqual(layout.sensor_caller, 0)
        self.assertNotEqual(layout.interval_caller, 0)
        self.assertEqual(layout.sensor_buffer_offset, 0)
        result = build_mini_experiment(rom)
        self.assertEqual(
            (result.labels, result.documents, result.lines), (62 + int(expert is not None), 14, 354)
        )
        self.assertEqual(result.legacy_documents, 5)
        self.assertEqual(result.pixel_labels, 0)
        self.assertEqual(result.legacy_context_rules, 126)
        self.assertEqual(result.compat_context_rules, 937)
        self.assertEqual(result.render.image[:OS_START], rom[:OS_START])
        self.assertEqual(result.render.image[OS_END:], rom[OS_END:])
        restored = bytearray(result.render.image)
        for offset, before, after in result.render.ranges:
            self.assertEqual(restored[offset : offset + len(after)], after)
            restored[offset : offset + len(before)] = before
        self.assertEqual(bytes(restored), rom)
        damaged = bytearray(rom)
        start = layout.help_callers[0] - 0x80000000 - 0xD0
        damaged[start + 0x30] ^= 1
        with self.assertRaisesRegex(ValueError, "Unverified legacy help viewer"):
            discover_layout(bytes(damaged))
        damaged_preview = bytearray(rom)
        preview_start = layout.sensor_caller - 0x80000000 - 0x114
        damaged_preview[preview_start + 0x82] ^= 1
        fallback, sites = discover_layout(bytes(damaged_preview))
        self.assertTrue(fallback.legacy_viewer)
        self.assertEqual(len(sites), 7 + int(expert is not None))
        self.assertEqual((fallback.sensor_caller, fallback.interval_caller), (0, 0))

    def test_sh3_help_port(self) -> None:
        path = os.environ.get("CASIOWIN_TEST_SH3_ROM")
        if not path:
            self.skipTest("CASIOWIN_TEST_SH3_ROM not supplied")
        data = Path(path).read_bytes()
        self.assertIn(len(data), (OS_END, 0x270000, ROM_SIZE))
        rom = data.ljust(ROM_SIZE, b"\xff")
        layout, callers = discover_sh3_viewer(rom)
        self.assertTrue(layout.sh3)
        self.assertEqual(len(callers), 4)
        result = build_mini_experiment(rom)
        self.assertEqual(
            (result.labels, result.documents, result.lines, result.glyphs), (70, 14, 354, 102)
        )
        self.assertEqual(result.legacy_documents, 5)
        self.assertEqual(result.preview_interval_units, 6)
        self.assertEqual(result.integral_bound_sites, 6)
        self.assertEqual((result.fixed_mini_labels, result.preview_sensor_selectors), (11, 59))
        self.assertEqual(result.render.image[:OS_START], rom[:OS_START])
        self.assertEqual(result.render.image[OS_END:], rom[OS_END:])
        restored = bytearray(result.render.image)
        for offset, before, after in result.render.ranges:
            self.assertEqual(restored[offset : offset + len(after)], after)
            restored[offset : offset + len(before)] = before
        self.assertEqual(bytes(restored), rom)
        report = inspect_firmware(rom, compile_mini=True)
        self.assertTrue(report["virtual_build_passed"])
        self.assertFalse(report["runtime_tested"])
        self.assertFalse(report["installable"])
        components = report["components"]
        assert isinstance(components, dict)
        combined = components["combined"]
        self.assertEqual(combined["mini_labels_scope"], "fixed-and-preview")
        self.assertEqual(combined["help_documents"], 14)
        self.assertEqual(combined["mini_preview_time_units"], 6)
        self.assertTrue(combined["integral_bounds"])
        self.assertEqual(combined["integral_bound_sites"], 6)
        self.assertEqual(combined["setup_context_sites"], 4)
        self.assertEqual(combined["setup_context_rules"], 192)
        self.assertEqual(combined["econ_context_sites"], 33)
        self.assertEqual(combined["econ_context_rules"], 613)
        errors = discover_error_rows(rom, result.render.abi)
        self.assertIn(len(errors), (56, 59))
        self.assertIn(len({row.rule.caller for row in errors}), (7, 8))
        self.assertEqual(combined["error_context_rules"], len(errors))
        stat_rules, stat_guards = bind_stat_context(rom, result.render.abi)
        self.assertEqual((len(stat_rules), len(stat_guards)), (336, 52))
        self.assertEqual(combined["stat_context_sites"], 52)
        self.assertEqual(combined["stat_context_rules"], 336)
        self.assertEqual(combined["link_context_sites"], 3)
        self.assertEqual(combined["link_context_rules"], 37)
        self.assertEqual(combined["memory_context_sites"], 13)
        self.assertEqual(combined["memory_context_rules"], 30)
        self.assertEqual(combined["finance_context_sites"], 34)
        self.assertEqual(combined["finance_context_rules"], 94)
        self.assertEqual(combined["program_context_sites"], 11)
        self.assertEqual(combined["program_context_rules"], 11)
        transfer_rules = 38 if rom.count(SHEET_TRANSFER_LATE) == 1 else 32
        vector_rules = 8 if transfer_rules == 38 else 0
        popup_rules = 2 if rom.count(LIST_NUMBER_DIALOG) == 1 else 0
        number_sites = 3 if rom.count(NUMBER_DIALOG) == 1 else 0
        number_rules = 10 if number_sites else 0
        self.assertEqual(
            combined["math_context_sites"],
            (58 if vector_rules else 55) + popup_rules + number_sites + 2,
        )
        self.assertEqual(
            combined["math_context_rules"],
            97 + transfer_rules + vector_rules + popup_rules + number_rules,
        )
        self.assertEqual(
            combined["bound_context_rules"],
            1516
            + len(bind_audit_rows(rom, result.render.abi)[0])
            + len(errors)
            + transfer_rules
            + vector_rules
            + popup_rules
            + number_rules,
        )
        math_rules, math_guards = bind_math_context(rom, result.render.abi)
        self.assertEqual(
            (len(math_rules), len(math_guards)),
            (
                97 + transfer_rules + vector_rules + popup_rules + number_rules,
                (80 if vector_rules else 74) + popup_rules + number_sites + 3,
            ),
        )
        if popup_rules:
            popup = BASE + locate(rom, LIST_NUMBER_DIALOG)
            for delta, pattern in ((0x38, LIST_NUMBER_TITLE), (0x84, LIST_NUMBER_RANGE)):
                self.assertEqual(
                    [r.pattern for r in math_rules if r.caller == popup + delta], [pattern]
                )
                self.assertTrue(
                    any(g.caller == popup + delta and g.source == 0x10 for g in math_guards)
                )
        if number_sites:
            number = BASE + locate(rom, NUMBER_DIALOG)
            for delta, buffer, patterns in (
                (0x48, 0x14, list(NUMBER_TITLES)),
                (0x6A, 0x14, [NUMBER_TITLE, b"\xf9\xc9\xf9\xc9Select           \0"]),
                (0xA2, 0x78, list(NUMBER_RANGES)),
            ):
                self.assertEqual(
                    [r.pattern for r in math_rules if r.caller == number + delta], patterns
                )
                self.assertTrue(
                    any(g.caller == number + delta and g.source == buffer for g in math_guards)
                )
        early = rom.count(GRAPH_TABLE) == 1
        graph = BASE + locate(rom, GRAPH_TABLE if early else GRAPH_TABLE_GII) + 0x2C
        self.assertEqual(
            {
                g.value
                for g in math_guards
                if g.caller == graph and g.source == GRAPH_HEADING_SOURCE
            },
            set(GRAPH_HEADING_OFFSETS[0 if early else 1]),
        )
        self.assertEqual(len([r for r in math_rules if r.caller == graph]), 6)
        abi = result.render.abi
        dimension_rules = [r for r in math_rules if b"Dimension m" in r.pattern]
        self.assertEqual([r.translation for r in dimension_rules], ["维数"])
        if vector_rules:
            listing = locate(rom, MATRIX_LIST_LATE)
            helper = locate(rom, MATRIX_ROW_HELPER)
            parents = {(g.caller, g.value) for g in math_guards if g.source == MATRIX_ROW_PARENT}
            self.assertIn((BASE + helper + 0x3C, BASE + listing + 0x4E2), parents)
            for caller in (0x3C, 0x48):
                self.assertIn((BASE + helper + caller, BASE + listing + 0x4FE), parents)
            for label in ("向量", "删除向量?", "全部向量?"):
                self.assertTrue(any(r.translation == label for r in math_rules))
            damaged = bytearray(rom)
            damaged[listing + 0x4DC] ^= 1
            with self.assertRaisesRegex(ValueError, "matrix/vector switch frame"):
                bind_math_context(bytes(damaged), abi)
        row_op = ROW_OP_EARLY if rom.count(ROW_OP_EARLY) == 1 else ROW_OP_LATE
        row_base = locate(rom, row_op)
        row_source = read_literal(rom, row_base + (0x38 if row_op == ROW_OP_EARLY else 0x36))
        row_caller = BASE + row_base + 0x44
        self.assertEqual(
            {g.value for g in math_guards if g.caller == row_caller and g.source == 0},
            {row_source + 43 * i for i in range(4)},
        )
        self.assertEqual(
            [(r.pattern, r.translation) for r in math_rules if r.caller == row_caller],
            list(ROW_OP_LABELS),
        )
        self.assertTrue(all(r.mixed_spacing for r in math_rules if r.caller == row_caller))
        damaged = bytearray(rom)
        damaged[row_source - BASE + 1] ^= 1
        with self.assertRaises(ValueError):
            bind_math_context(bytes(damaged), abi)
        finance_rules, finance_guards = bind_finance_context(rom, abi)
        self.assertEqual((len(finance_rules), len(finance_guards)), (94, 34))
        dates = [rule for rule in finance_rules if rule.date_layout]
        self.assertEqual(len(dates), 42)
        self.assertEqual({rule.date_origin for rule in dates}, {0x800B540E, 0x800B5F38, 0x8019D378})
        for binder in (bind_link_context, bind_memory_context):
            app_rules, _ = binder(rom, abi)
            main_memory = [rule for rule in app_rules if rule.pattern.startswith(b"F1:Main Memory")]
            self.assertEqual(len(main_memory), 1)
            self.assertEqual(main_memory[0].translation, shared_main_memory(LOCALE))
        for binder, app_frame, literal in (
            (bind_finance_context, MENU_ONE, 0x28),
            (bind_finance_context, ROW_HELPER, 0x36),
            (bind_finance_context, SIMPLE_RESULT_TITLE, 0x90),
            (bind_finance_context, COST_RESULT_ROW, 0x32),
            (bind_finance_context, COMPOUND_RESULT_HEADER, 20),
            (
                bind_finance_context,
                DATE_MONTH if rom.count(DATE_MONTH) == 1 else DATE_MONTH_LATE,
                0x34,
            ),
            (bind_link_context, LINK_FRAME, 0x64),
            (bind_link_context, LINK_DIALOG_FRAME, 0x2C),
            (bind_memory_context, MEMORY_ROOT, 0x18),
            (bind_memory_context, MEMORY_FREE_FRAME, 0x172),
            (bind_memory_context, MEMORY_TITLE, 0x24),
            (bind_memory_context, MEMORY_EMPTY, 0xE),
            (bind_memory_context, MEMORY_WAIT, 0x26),
            (bind_memory_context, MEMORY_SEARCH, 0xC),
            (bind_memory_context, MEMORY_FOLDER, 0xC),
            (bind_program_context, PROGRAM_LIST, 0x30),
            (bind_program_context, PROGRAM_DELETE, 0x24),
            (bind_math_context, MATRIX_ROW_HELPER, 0x14),
            (bind_math_context, MATRIX_DIMENSION, 2),
            (
                bind_math_context,
                MATRIX_LIST_LATE if rom.count(MATRIX_LIST_LATE) == 1 else MATRIX_LIST_EARLY,
                8 if rom.count(MATRIX_LIST_LATE) == 1 else 6,
            ),
            (bind_math_context, EQUA_MENU if rom.count(EQUA_MENU) == 1 else EQUA_MENU_GII, 0x28),
            (bind_math_context, CONIC_SELECT, 0x2A),
            (bind_math_context, EACT_NAME, 0xC),
            (bind_math_context, TABLE_TITLE, 0xE),
            (bind_math_context, VIEW_TITLE, 0xE),
            (bind_math_context, VIEW_ROW_FRAME, 0x40),
            (bind_math_context, RECUR_SETTINGS, 6),
            (bind_math_context, SHEET_NAME, 0xC),
            (bind_math_context, SHEET_LIST, 0xC),
            (bind_math_context, SHEET_DELETE, 0x1A),
            (
                bind_math_context,
                MATRIX_DELETE if rom.count(MATRIX_DELETE) == 1 else MATRIX_DELETE_LATE,
                0x18 if rom.count(MATRIX_DELETE) == 1 else 0x24,
            ),
            (
                bind_math_context,
                MATRIX_CLEAR if rom.count(MATRIX_CLEAR) == 1 else MATRIX_CLEAR_LATE,
                0x1E if rom.count(MATRIX_CLEAR) == 1 else 0x22,
            ),
            (
                bind_math_context,
                SHEET_CLEAR_ALL if rom.count(SHEET_CLEAR_ALL) == 1 else SHEET_CLEAR_ALL_LATE,
                0x16,
            ),
            (
                bind_math_context,
                SHEET_GOTO if rom.count(SHEET_GOTO) == 1 else SHEET_GOTO_LATE,
                0x18,
            ),
            (
                bind_math_context,
                SHEET_TRANSFER if rom.count(SHEET_TRANSFER) == 1 else SHEET_TRANSFER_LATE,
                0x18,
            ),
            (
                bind_math_context,
                SHEET_SEQUENCE if rom.count(SHEET_SEQUENCE) == 1 else SHEET_SEQUENCE_LATE,
                0x26,
            ),
        ):
            damaged = bytearray(rom)
            damaged[literal_address(rom, locate(rom, app_frame) + literal) + 3] ^= 2
            with self.assertRaises(ValueError):
                binder(bytes(damaged), abi)
        damaged = bytearray(rom)
        damaged[locate(rom, MEMORY_FREE_TAIL)] ^= 1
        with self.assertRaises(ValueError):
            bind_memory_context(bytes(damaged), abi)
        damaged = bytearray(rom)
        damaged[locate(rom, SHEET_STAT_TABLE)] ^= 1
        with self.assertRaises(ValueError):
            bind_stat_context(bytes(damaged), abi)
        for prefix, families, _, options in SHEET_CHART_FIELDS:
            damaged = bytearray(rom)
            damaged[locate(rom, prefix + b"\0")] ^= 1
            with self.assertRaises(ValueError):
                bind_stat_context(bytes(damaged), abi)
            for family in families:
                chart_sites = [
                    site for site in discover_stat_sites(rom, abi) if site.family == family
                ]
                self.assertEqual(len(chart_sites), 2)
                for site in chart_sites:
                    rows = [
                        r
                        for r in stat_rules
                        if r.caller == site.caller and r.pattern.startswith(prefix)
                    ]
                    self.assertEqual(
                        [r.pattern for r in rows],
                        [*[prefix + option + b"\0" for option in options], prefix + b"\x02"],
                    )
        stat = discover_stat_sites(rom, result.render.abi)
        self.assertEqual(
            {site.buffer for site in stat}, {0, 4, 0x18, 0x3C, 0x44, 0x50, 0x64, 0x68, 0x98}
        )
        for site in stat:
            rows = [r for r in stat_rules if r.caller == site.caller]
            if site.family == "type":
                self.assertEqual(
                    {row.pattern for row in rows[-2:]},
                    {b"Graph Type  :\x02", b"Graph Type:\x02"},
                )
                self.assertTrue(all(not r.pattern.endswith(b"\x02") for r in rows[:-2]))
                self.assertTrue(any(r.secondary_translation == "散点图" for r in rows[:-2]))
        for f, delta, _, literal, _, family in STAT_CALLS:
            if family not in ("sheet_pie_store", "sheet_bar_style"):
                continue
            damaged = bytearray(rom)
            damaged[literal_address(rom, locate(rom, STAT_FRAMES[f]) + delta + literal) + 3] ^= 2
            with self.assertRaises(ValueError):
                discover_stat_sites(bytes(damaged), abi)
        frame, delta, _, literal, _, _ = STAT_CALLS[0]
        pos = locate(rom, STAT_FRAMES[frame]) + delta
        damaged = bytearray(rom)
        damaged[literal_address(rom, pos + literal) + 3] ^= 2
        with self.assertRaisesRegex(ValueError, "Unverified SH3 STAT Grid target"):
            discover_stat_sites(bytes(damaged), result.render.abi)
        damaged = bytearray(rom)
        damaged[pos - 1] ^= 1
        with self.assertRaisesRegex(ValueError, "Unverified SH3 STAT row call"):
            discover_stat_sites(bytes(damaged), result.render.abi)
        titles = discover_inference_titles(rom, result.render.abi)
        self.assertEqual(len(titles), 41)
        self.assertEqual(len({title.code for title in titles}), 41)
        self.assertEqual(
            {t.pattern for t in titles},
            {r.pattern for r in stat_rules if r.caller == titles[0].caller},
        )
        forms = [site for site in stat if site.family == "inference_fields"]
        self.assertEqual(
            {(site.buffer, site.mode, site.bound) for site in forms},
            {(0x98, 1, 20), (0x98, 11, 20)},
        )
        self.assertTrue(any(r.translation == "分母自由度" for r in stat_rules))
        for site in forms:
            pooled = [
                r for r in stat_rules if r.caller == site.caller and r.pattern.startswith(b"Pooled")
            ]
            self.assertEqual(
                [(r.pattern, r.secondary_translation) for r in pooled],
                [(b"Pooled  :On\0", "开"), (b"Pooled  :Off\0", "关"), (b"Pooled  :\x02", "")],
            )
        form = locate(rom, INFERENCE_FORM)
        # Reverse source offset literal and native title Grid destination.
        pos = form + 0x60
        addr = pos + 4 + 2 * rom[pos + 1]
        damaged = bytearray(rom)
        damaged[addr + 1] ^= 4
        with self.assertRaisesRegex(ValueError, "Unverified SH3 STAT form target or buffer"):
            discover_stat_sites(bytes(damaged), result.render.abi)
        damaged = bytearray(rom)
        damaged[literal_address(rom, locate(rom, INFERENCE_TITLE) + 0x3C) + 3] ^= 2
        with self.assertRaisesRegex(ValueError, "Unverified SH3 STAT title targets"):
            discover_inference_titles(bytes(damaged), result.render.abi)
        damaged = bytearray(rom)
        damaged[locate(rom, INFERENCE_FIELDS)] ^= 1
        with self.assertRaises(ValueError):
            discover_stat_sites(bytes(damaged), result.render.abi)
        outputs = result_titles(rom, result.render.abi)
        self.assertEqual(len(outputs), 27)
        self.assertEqual(len({t.site.caller for t in outputs}), 13)
        self.assertEqual(len({t.pattern for t in outputs}), 15)
        self.assertEqual(sum(t.code is None for t in outputs), 12)
        self.assertEqual(sum(r.translation == "中位数" for r in stat_rules), 1)
        self.assertEqual(sum(r.translation == "Y最大" for r in stat_rules), 1)
        damaged = bytearray(rom)
        damaged[literal_address(rom, locate(rom, RESULT_TITLE) + 0x20) + 3] ^= 2
        with self.assertRaisesRegex(ValueError, "Unverified SH3 STAT result title helper"):
            result_titles(bytes(damaged), result.render.abi)
        damaged = bytearray(rom)
        pos = locate(rom, REGRESSION_FRAME) + REGRESSION_HEADERS[0][0]
        damaged[pos + 4 + 2 * rom[pos + 1] + 1] ^= 1
        with self.assertRaisesRegex(ValueError, "Unverified SH3 regression title message"):
            result_titles(bytes(damaged), result.render.abi)
        damaged = bytearray(rom)
        damaged[locate(rom, RESULT_ONE_FRAME) + 0x1B0 + 7] ^= 1
        with self.assertRaisesRegex(ValueError, "Unverified SH3 STAT result row call"):
            discover_stat_sites(bytes(damaged), result.render.abi)
        scan_rules, scan_guards = bind_scan_rows(rom)
        self.assertIn(
            (len(scan_rules), len(scan_guards)), ((100, 82), (102, 84), (103, 85), (105, 86))
        )
        grouped_rows = 128 if vector_rules else 126
        self.assertEqual(
            combined["fixed_context_coordinate_rules"], 106 + grouped_rows + len(scan_rules)
        )
        audit_rows, audit_guards = bind_audit_rows(rom, result.render.abi)
        self.assertEqual(
            (len(audit_rows), len(audit_guards)),
            (grouped_rows + len(scan_rules), 50 + len(scan_guards)),
        )
        self.assertEqual(
            sum(
                r.pattern[4:-1].strip() == b"No :[F6]"
                for r in audit_rows
                if r.caller not in {s.caller for s in scan_rules}
            ),
            8,
        )
        self.assertEqual(sum(r.translation == "选择类别" for r in audit_rows), 1)
        # Changing the original category message table invalidates only that
        # reviewed group, not the unrelated memory and reset dialogs.
        head, _, _, table_at, _, _, _ = next(f for f in CATEGORY_FRAMES if rom.count(f[0]) == 1)
        category_table = read_literal(rom, locate(rom, head) + table_at) - BASE
        damaged = bytearray(rom)
        damaged[category_table + 3] ^= 1
        retained, _ = bind_audit_rows(bytes(damaged), result.render.abi)
        self.assertEqual(len(retained), grouped_rows - 27 + len(scan_rules))
        self.assertEqual(combined["grid_mini"], 19)
        self.assertEqual(combined["raw_menu"], 34)
        self.assertEqual(next(r.rule.translation for r in errors if r.message_id == 82), "数学错误")
        self.assertEqual(next(r.rule.translation for r in errors if r.message_id == 79), "语法错误")
        self.assertEqual(
            next(r.rule.translation for r in errors if r.message_id == 1), "按[EXIT]键"
        )
        error_start = locate(rom, ERROR_PREFIX)
        damaged = bytearray(rom)
        damaged[error_start + 0x4F] ^= 1  # native stack offset
        with self.assertRaisesRegex(ValueError, "Unverified SH3 error dialog row"):
            discover_error_rows(bytes(damaged), result.render.abi)
        damaged = bytearray(rom)
        damaged[literal_address(rom, error_start + 0x46) + 3] ^= 2
        with self.assertRaisesRegex(ValueError, "Unverified SH3 error dialog display target"):
            discover_error_rows(bytes(damaged), result.render.abi)
        econ = discover_econ_sites(rom, result.render.abi)
        econ_rules, econ_guards = bind_econ_context(rom, result.render.abi)
        self.assertEqual(len(econ_rules), 78)
        self.assertEqual(len(econ_guards), 82)
        self.assertEqual({site.mode for site in econ}, {0, 1, 10, 11})
        econ_parents = discover_econ_form_parents(rom, result.render.abi)
        self.assertEqual(len(econ_parents), 23)
        form_rules, form_guards = bind_econ_form_context(rom, result.render.abi)
        self.assertEqual((len(form_rules), len(form_guards)), (412, 56))
        self.assertEqual(len(combine_econ_context(rom, result.render.abi)[0]), 531)
        probe_parents = discover_econ_probe_parents(rom, result.render.abi)
        self.assertEqual(len(probe_parents), 4)
        self.assertEqual({offset for _, offset in probe_parents}, {0x84})
        extra, extra_guards = bind_econ_extra_context(rom, result.render.abi)
        self.assertEqual((len(extra), len(extra_guards)), (45, 43))
        # The native extra bindings must not accept a damaged parent or
        # a different original UI string.
        damaged = bytearray(rom)
        damaged[probe_parents[0][0] - BASE - 2] ^= 1
        self.assertEqual(discover_econ_probe_parents(bytes(damaged), result.render.abi), [])
        title = next(r for r in extra if r.pattern == b"Setup-MEM List\0")
        damaged = bytearray(rom)
        damaged[title.caller - BASE - 2] ^= 1
        retained, _ = bind_econ_extra_context(bytes(damaged), result.render.abi)
        self.assertNotIn(title, retained)
        confirmation = next(r for r in extra if r.pattern == b"Overwrite this\0")
        damaged = bytearray(rom)
        damaged[confirmation.caller - BASE - 2] ^= 1
        retained, _ = bind_econ_extra_context(bytes(damaged), result.render.abi)
        self.assertNotIn(confirmation, retained)
        notice = next(r for r in extra if r.pattern == b"Program Name\0")
        shared = [g for g in extra_guards if g.caller == notice.caller]
        self.assertEqual(len(shared), 4)
        self.assertTrue(all(g.source == 0 and g.value for g in shared))
        damaged = bytearray(rom)
        damaged[econ_parents[0][0] - BASE - 4] ^= 1
        self.assertNotIn(
            econ_parents[0], discover_econ_form_parents(bytes(damaged), result.render.abi)
        )
        sensor_rules, sensor_guards = bind_econ_sensor_context(rom, result.render.abi)
        self.assertEqual((len(sensor_rules), len(sensor_guards)), (82, 2))
        self.assertEqual({g.source for g in sensor_guards}, {0x10})
        table = discover_econ_sensor_table(rom, result.render.abi)
        assert table is not None
        self.assertEqual(len(table[1]), 74)
        for corrupt in (table[0] + 0x20, table[1][0][0] - BASE, table[0] + 0x1F0 - 5):
            bad = bytearray(rom)
            bad[corrupt] ^= 1
            self.assertEqual(bind_econ_sensor_context(bytes(bad), result.render.abi), ([], []))

        damaged = bytearray(rom)
        address = literal_address(rom, econ[0].entry - 0x80000000 + 0x20)
        damaged[address + 3] ^= 2
        with self.assertRaisesRegex(ValueError, "Unverified SH3 E-CON row target"):
            discover_econ_sites(bytes(damaged), result.render.abi)
        fixed = discover_fixed_sites(rom, result.render.abi)
        dialogs, bindings = bind_dialog_rows(rom, result.render.abi, fixed)
        self.assertEqual(len(dialogs), 11)
        self.assertEqual(len(bindings), 11)
        self.assertEqual(sum(site.call_register is not None for site in bindings.values()), 9)
        continued = next(rule for rule in dialogs if rule.translation == "继续")
        self.assertEqual((continued.x, continued.start, continued.end), (2, 3, 13))
        # Corrupt a reused Grid JSR in the final row of the startup dialog.
        # The complete dialog must stay native, even when other text matches.
        last = next(site for site in bindings.values() if b"Initialize:" in site.pattern)
        damaged = bytearray(rom)
        damaged[last.caller - 0x80000000 - 3] ^= 0x10
        retained, _ = bind_dialog_rows(bytes(damaged), result.render.abi, fixed)
        self.assertEqual(len(retained), 7)
        self.assertNotIn("继续", {rule.translation for rule in retained})
        sites = discover_setup_sites(rom, result.render.abi)
        rules, guards = bind_setup_context(rom, result.render.abi)
        self.assertEqual(len(rules), 192)
        self.assertEqual(len(guards), 164)
        self.assertEqual(sum(g.digit_suffix for g in guards), 6)
        self.assertEqual({site.stack_offset for site in sites}, {0x208, 0x1D4})
        damaged = bytearray(rom)
        damaged[sites[0].copy - 0x80000000 + 4] ^= 1
        with self.assertRaisesRegex(ValueError, "Unverified SH3 SET UP copy"):
            discover_setup_sites(bytes(damaged), result.render.abi)
        start = locate(rom, SETUP_TAIL) - 0xB36
        self.assertEqual(rom[start : start + len(SETUP_FRAME)], SETUP_FRAME)
        pc = start + 2
        address = pc + 4 + 2 * rom[pc + 1]
        damaged = bytearray(rom)
        damaged[address + 1] ^= 1
        with self.assertRaisesRegex(ValueError, "Unverified SH3 SET UP stack"):
            discover_setup_sites(bytes(damaged), result.render.abi)
        entry, _ = discover_sh3_grid_mini(rom, result.render.abi)
        bounds = discover_sh3_bounds(rom, entry)
        self.assertEqual({offset for _, _, offset in bounds}, {12, 76, 268})
        damaged = bytearray(rom)
        damaged[bounds[0][0] - 0x80000000 - 2] ^= 1
        with self.assertRaisesRegex(ValueError, "Unverified SH3 integral caller"):
            discover_sh3_bounds(bytes(damaged), entry)
        # The stack offset is a literal outside the verified code span.
        start = locate(rom, bytes.fromhex(SH3_BOUND_ROUTES[1][0]))
        pc = start + 0x1C8
        address = pc + 4 + 2 * rom[pc + 1]
        damaged = bytearray(rom)
        damaged[address + 1] ^= 1
        with self.assertRaisesRegex(ValueError, "Unverified SH3 integral stack"):
            discover_sh3_bounds(bytes(damaged), entry)
        preview = discover_sh3_preview(rom, layout.entry)
        assert preview is not None
        preview_start, _ = preview
        damaged = bytearray(rom)
        damaged[preview_start + 0x16] ^= 1
        self.assertEqual(discover_sh3_sensor_labels(bytes(damaged), layout.entry), ())
        fallback, _ = discover_layout(bytes(damaged))
        self.assertEqual(fallback.sensor_caller, 0)
        self.assertEqual(fallback.interval_caller, 0)
        interval = discover_sh3_interval(rom, layout.entry)
        assert interval is not None
        caller, offset, formatter = interval
        self.assertIn(offset, (28, 52))
        self.assertGreater(caller, 0x80010000)
        damaged = bytearray(rom)
        damaged[formatter - 0x80000000 + 2] ^= 1
        self.assertIsNone(discover_sh3_interval(bytes(damaged), layout.entry))
        fallback, _ = discover_layout(bytes(damaged))
        self.assertEqual(fallback.interval_caller, 0)
        self.assertNotEqual(fallback.sensor_caller, 0)
        damaged = bytearray(rom)
        start = layout.help_callers[-1] - 0x80000000 - 0x14E
        damaged[start + 0x120] ^= 1
        with self.assertRaisesRegex(ValueError, "Unverified SH3 help viewer"):
            discover_sh3_viewer(bytes(damaged))
        damaged = bytearray(rom)
        damaged[layout.entry + 4] ^= 1
        with self.assertRaisesRegex(ValueError, "Unverified SH3 Mini wrapper"):
            discover_sh3_viewer(bytes(damaged))
