# SPDX-License-Identifier: GPL-3.0-only
"""Exercise actual SH3 Grid with scoped LINK/MEMORY/FINANCE caller and buffer fixtures."""

import argparse
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from casiowin_zh.build import ROM_SIZE
from casiowin_zh.catalog import (CONTEXT_GAP_CODE, CONTEXT_GAP_WIDTH, LOCALE, load_glyphs, mixed_script_boundary, text_width)
from casiowin_zh.native import HEADER_SIZE
from casiowin_zh.portable_mini import build_mini_experiment
from casiowin_zh.portable_renderer import locate
from casiowin_zh.porting import discover_tables, english_table
from casiowin_zh.renderer import BASE
from casiowin_zh.sh3_context import (
    GRAPH_HEADING_SOURCE,
    MATRIX_ROW_PARENT,
    MEMORY_HEADER_OFFSETS,
    MEMORY_HEADER_SOURCE,
    SHEET_ROW_OFFSETS,
    SHEET_ROW_SOURCE,
    SHEET_STAT_PREFIXES,
    STAT_STACK_BASE,
    bind_stat_context,
    bind_econ_sensor_context,
)
from casiowin_zh.sh3_finance import bind_finance_context
from casiowin_zh.sh3_link import bind_link_context, bind_memory_context
from casiowin_zh.sh3_math import (
    SHEET_DELETE, SHEET_GOTO, SHEET_GOTO_LATE, SHEET_TRANSFER, SHEET_TRANSFER_LATE, bind_math_context,
    SHEET_CLEAR_ALL, SHEET_CLEAR_ALL_LATE, LIST_NUMBER_DIALOG, NUMBER_DIALOG,
)
from casiowin_zh.sh3_program import bind_program_context


def pixel(frame: bytes, x: int, y: int) -> bool:
    return bool(frame[y * 16 + x // 8] & (128 >> (x % 8)))


def verify(
    path: Path, harness: Path, math_only: bool = False, transfer_only: bool = False,
    navigation_only: bool = False, clear_only: bool = False, matrix_rows_only: bool = False,
    mixed_spacing_only: bool = False, list_number_only: bool = False,
    number_dialog_only: bool = False, misc_only: bool = False, econ_sensor_only: bool = False,
) -> dict[str, object]:
    raw = path.read_bytes()
    rom = raw.ljust(ROM_SIZE, b"\xff")
    result = build_mini_experiment(rom).render
    abi = result.abi
    link, lg = bind_link_context(rom, abi)
    memory, mg = bind_memory_context(rom, abi)
    finance, fg = bind_finance_context(rom, abi)
    program, pg = bind_program_context(rom, abi)
    math, math_guards = bind_math_context(rom, abi)
    stat, stat_guards = bind_stat_context(rom, abi)
    sheet_stats = [
        r for r in stat if r.pattern[:-1] in SHEET_STAT_PREFIXES and r.pattern.endswith(b"\x02")
    ]
    sheet_callers = {r.caller for r in sheet_stats}
    math += sheet_stats
    math_guards += [g for g in stat_guards if g.caller in sheet_callers]
    rules = math if math_only else link + memory + finance + program
    selected_guards = math_guards if math_only else lg + mg + fg + pg
    if transfer_only:
        frame = SHEET_TRANSFER if rom.count(SHEET_TRANSFER) == 1 else SHEET_TRANSFER_LATE
        title = BASE + locate(rom, frame) + len(frame)
        rules = [r for r in rules if title <= r.caller <= title + 0x206]
        callers = {r.caller for r in rules}
        if len(callers) != 8 or len(rules) not in (32, 38):
            raise ValueError("Missing spreadsheet transfer sites")
        selected_guards = [g for g in selected_guards if g.caller in callers]
    if navigation_only:
        jump = SHEET_GOTO if rom.count(SHEET_GOTO) == 1 else SHEET_GOTO_LATE
        jump_caller = BASE + locate(rom, jump) + 0x28
        delete_caller = BASE + locate(rom, SHEET_DELETE) + 0x28
        dialog_callers = {jump_caller, delete_caller, delete_caller + 0x20, delete_caller + 0x30}
        graph_rules = [r for r in stat if r.pattern.startswith((b"Graph Type:", b"XCellRange:",
                            b"YCellRange:", b"Frequency :", b"Mark Type :", b"Outliers  :"))]
        rules = [r for r in math if r.caller in dialog_callers] + graph_rules
        callers = {r.caller for r in rules}
        if len(rules) != 42:
            raise ValueError("Missing spreadsheet navigation rules")
        selected_guards = [g for g in (*math_guards, *stat_guards) if g.caller in callers]
    if clear_only:
        frame = SHEET_CLEAR_ALL if rom.count(SHEET_CLEAR_ALL) == 1 else SHEET_CLEAR_ALL_LATE
        base = BASE + locate(rom, frame)
        callers = {base + delta for delta in (0x26, 0x42, 0x5E)}
        rules = [r for r in rules if r.caller in callers]
        if len(rules) != 3:
            raise ValueError("Missing clear-all-cells rules")
        selected_guards = [g for g in selected_guards if g.caller in callers]
    if matrix_rows_only:
        callers = {g.caller for g in math_guards if g.source == MATRIX_ROW_PARENT}
        rules = [r for r in math if r.caller in callers]
        selected_guards = [g for g in math_guards if g.caller in callers]
        if len(rules) != (11 if rom.count(SHEET_TRANSFER_LATE) == 1 else 6) or len(callers) != 2:
            raise ValueError("Missing SH3 matrix rows")
    if list_number_only:
        base = BASE + locate(rom, LIST_NUMBER_DIALOG)
        callers = {base + 0x38, base + 0x84}
        rules = [r for r in math if r.caller in callers]
        selected_guards = [g for g in math_guards if g.caller in callers]
        if len(rules) != 2:
            raise ValueError("Missing list-number dialog rules")
    if number_dialog_only:
        base = BASE + locate(rom, NUMBER_DIALOG)
        callers = {base + 0x48, base + 0x6A, base + 0xA2}
        rules = [r for r in math if r.caller in callers]
        selected_guards = [g for g in math_guards if g.caller in callers]
        if len(rules) != 10:
            raise ValueError("Missing numeric selector rules")
    if misc_only:
        rules = [
            r for r in math + memory
            if r.pattern.startswith((
                b"Graph Func", b"Table Func", b"Dynamic Func", b"Select Equation",
                b"eActivity Name", b"eAct List", b"     No Files", b"Storage Mem[",
                b"Main Mem ", b"       No Data",
            ))
        ]
        callers = {r.caller for r in rules}
        selected_guards = [g for g in math_guards + mg if g.caller in callers]
        if len(rules) != 15:
            raise ValueError(f"Missing shared misc rules: {len(rules)}")
    if econ_sensor_only:
        rules, selected_guards = bind_econ_sensor_context(rom, abi)
        if len(rules) != 82 or len(selected_guards) != 2:
            raise ValueError("Missing E-CON sensor list rows")
    if mixed_spacing_only:
        rules = [r for r in rules if r.mixed_spacing]
        callers = {r.caller for r in rules}
        selected_guards = [g for g in selected_guards if g.caller in callers]
        if not rules:
            raise ValueError("Missing mixed-script math rules")
    # The row-operation descriptions have exact ROM pointer guards rather
    # than the ordinary stack-buffer ABI. Exercise the real source; a copy
    # with identical bytes must never trigger the replacement.
    exact_sources = {}
    for g in selected_guards:
        if g.source == 0:
            end = rom.index(0, g.value - BASE)
            exact_sources.setdefault(g.caller, {})[rom[g.value - BASE:end + 1]] = g.value
    graph_origins = {}
    for g in selected_guards:
        if g.source == GRAPH_HEADING_SOURCE:
            graph_origins.setdefault(g.caller, []).append(g.value)
    matrix_parents = {g.caller: g.value for g in selected_guards if g.source == MATRIX_ROW_PARENT}
    columns = {r.caller: r.x for r in rules}
    guards = {g.caller: 0 if g.source == STAT_STACK_BASE else g.source for g in selected_guards}
    table = english_table(discover_tables(rom), "message")
    glyphs = load_glyphs(supplement=LOCALE / "glyphs-sh3.json")
    cases = [
        (r, r.pattern.replace(b"\x01", b"7").replace(b"\x02", b"        ]\0"))
        for r in rules
        if not r.date_layout
    ]
    date_cases = [
        (r, r.pattern.replace(b"\x01\x01M\x01\x01D\x01\x01\x01\x01Y", date))
        for r in rules
        if r.date_layout
        for date in (b"12M31D2024Y", b"02M09D1997Y")
    ]
    cases.extend((r, b"Storage Mem[ TEST   ]\0") for r in rules if r.pattern == b"Storage Mem[\x02")
    # For both capacity units, exercise a second numeric value at every width.
    cases.extend(
        (r, r.pattern.replace(b"\x01", b"0"))
        for r in rules
        if b"\x01" in r.pattern and not r.date_layout
    )
    cases.extend(date_cases)
    if math_only or misc_only:
        cases = [(r, r.pattern) for r in rules if not r.pattern.endswith(b"\x02")]
        for r in rules:
            if not r.pattern.endswith(b"\x02"):
                continue
            if r.pattern.startswith(b"Graph Type:"):
                suffixes = (b"Sinusoidal\0", b"Exp\0", b"Unknown\0")
            elif r.pattern.startswith((b"XCellRange:", b"YCellRange:")):
                suffixes = (b"A1:A5\0", b"B1:B3\0", b"C12\0")
            elif r.pattern.startswith(b"Mark Type :"):
                suffixes = (b"\xe5\xa5\0", b"\xe5\xa6\0", b"\xe5\xa7\0")
            elif r.pattern.startswith(b"Outliers  :"):
                suffixes = (b"Unknown\0",)
            elif r.pattern.startswith((b"Graph Func", b"Table Func", b"Dynamic Func")):
                # Param has its own exact rule and must not be tested as an
                # untranslated prefix suffix.
                suffixes = (b"Y=\0", b"r=\0", b"Unknown\0")
            elif r.pattern.startswith((b"Storage Mem[", b"eAct List")):
                suffixes = (b"        ]\0", b" TEST   ]\0")
            elif r.pattern.startswith((b"Mat ", b"Vct ")) and b":None" in r.pattern:
                suffixes = (b"    \0",)
            elif r.pattern.startswith(b"Table Setting"):
                suffixes = (b"n\0", b"n+1\0", b"n+2\0")
            elif b"Cell:" in r.pattern or r.pattern.startswith(
                (b"Cell      :", b"Cell Range:", b"1st Cell  :")
            ):
                suffixes = (b"A1:A5\0", b"B1:B3\0", b"C12\0")
            elif r.pattern.startswith(
                (b" Expr", b" Var", b" Formula", b"Var Name", b"Mat Name", b"Vct Name")
            ):
                suffixes = (b"X\0", b"X+2\0", b"A\0")
            else:
                suffixes = (b"1         \0", b"\x872.5      \0", b"0.125     \0")
            cases.extend((r, r.pattern[:-1].replace(b"\x03", b"A") + suffix) for suffix in suffixes)
    invalid_dates = [(r, s[:4] + b"X" + s[5:]) for r, s in date_cases[::2]]
    unknown = b"Unrelated label\0"
    raw_gap = b"A" + CONTEXT_GAP_CODE.to_bytes(2, "big") + b"B\0"
    texts = sorted({s for _, s in cases + invalid_dates} | {unknown, raw_gap})
    pointers = {s: BASE + 0x350000 + i * 64 for i, s in enumerate(texts)}
    with TemporaryDirectory(prefix="csw-sh3-apps-") as folder:
        work = Path(folder)
        for tag, image in (("stock", rom), ("en", result.image), ("zh", result.image)):
            data = bytearray(image)
            if tag == "zh":
                resource = result.language[HEADER_SIZE:]
                data[0x270000 : 0x270000 + len(resource)] = resource
            for s, addr in pointers.items():
                data[addr - BASE : addr - BASE + len(s)] = s
            (work / f"{tag}.bin").write_bytes(data)
        runs = 0

        def run(
            tag: str,
            caller: int,
            bound: int,
            s: bytes,
            kind: str = "context-stat-direct",
            reverse: bool = False,
        ) -> bytes:
            nonlocal runs
            active = BASE + table.offset if tag != "zh" else 0xA0270000
            stop = caller + 2 if kind == "context-stat-wrong-caller" else caller
            buffer = guards[caller]
            if buffer == MEMORY_HEADER_SOURCE:
                buffer = MEMORY_HEADER_OFFSETS[int(s.startswith((b"Storage Mem[", b"eAct List")))]
            if buffer == GRAPH_HEADING_SOURCE:
                buffer = sorted(graph_origins[caller])[int(s.startswith(b"Dynamic Func"))]
            if buffer == SHEET_ROW_SOURCE:
                buffer = SHEET_ROW_OFFSETS[int(s.startswith((b"1st Cell  :", b"Cell Range:")))]
            parent = matrix_parents.get(caller)
            if parent is not None:
                buffer = 0x80
            address = pointers[s]
            args = [hex(buffer), *([hex(parent)] if parent is not None else [])]
            if caller in exact_sources:
                if kind != "context-stat-direct-wrong-buffer":
                    address = exact_sources[caller].get(s, address)
                kind = "context-grid"
                args = []
            cmd = [
                str(harness),
                kind,
                str(work / f"{tag}.bin"),
                *map(
                    hex,
                    (
                        BASE + abi.grid,
                        stop,
                        abi.active,
                        active,
                        abi.cursor,
                        abi.vram,
                        address,
                        int(bool(bound)) + (10 if reverse else 0),
                        bound | (columns[caller] << 8),
                    ),
                ),
                str(work / "frame.bin"),
                *args,
            ]
            p = subprocess.run(cmd, capture_output=True, timeout=20)
            if p.returncode:
                raise ValueError((path.name, tag, hex(caller), s, kind, p.stderr))
            runs += 1
            return (work / "frame.bin").read_bytes()

        negative = glyph_pixels = preserved_pixels = 0
        positive = [(rule, s, econ_sensor_only and rule.caller == min(guards)) for rule, s in cases]
        positive.extend((rule, s, True) for rule, s in date_cases)
        if math_only:
            positive.extend(
                (rule, s, True)
                for rule, s in cases
                if rule.mixed_spacing or rule.pattern.startswith(
                    (
                        b"Mat ",
                        b"Vct ",
                        b" Start:",
                        b" End  :",
                        b" Step :",
                        b"Xmin  :",
                        b"Ymin  :",
                        b" max  :",
                        b" scale:",
                        b" dot  :",
                        b" Expr   :",
                        b" Var    :",
                        b" Start  :",
                        b" End    :",
                        b" Incre  :",
                        b"1st Cell:",
                        b"1Var XCell:",
                        b"1Var Freq :",
                        b"2Var XCell:",
                        b"2Var YCell:",
                        b"2Var Freq :",
                        b"Cell      :",
                        b"Cell Range:",
                        b"1st Cell  :",
                        b"Var Name  :",
                        b"List[1~26]:",
                        b"File[1~6] :",
                        b"Mat Name  :",
                        b"Vct Name  :",
                        b" Formula  :",
                        b"Graph Type:",
                        b"XCellRange:",
                        b"YCellRange:",
                        b"Frequency :",
                        b"Mark Type :",
                        b"Outliers  :",
                    )
                )
            )
        for rule, s, reverse in positive:
            original, en, zh = (
                run(tag, rule.caller, rule.bound, s, reverse=reverse)
                for tag in ("stock", "en", "zh")
            )
            if len(zh) != 1033 or original != en or original[1024:] != zh[1024:] or zh == en:
                raise ValueError((path.name, rule, s, "Native frame or state mismatch"))
            if rule.date_layout:
                for before, after, width in ((60, 24, 24), (24, 56, 12), (42, 76, 12)):
                    for y in range(16, 23):
                        for dx in range(width):
                            if pixel(en, before + dx, y) != pixel(zh, after + dx, y):
                                raise ValueError((path.name, rule, s, "Date digits changed"))
                for x, text in ((48, "年"), (68, "月"), (88, "日"), (102, rule.translation)):
                    for char in text:
                        for y, raster in enumerate(glyphs[char].rows[:7]):
                            for dx in range(8):
                                if pixel(zh, x + dx, 16 + y) != (
                                    bool(raster & (128 >> dx)) ^ reverse
                                ):
                                    raise ValueError(
                                        (path.name, rule, s, "Date glyph", char, reverse, dx, y)
                                    )
                                glyph_pixels += 1
                        x += 8
                fields = [(4, 21, "")]
            else:
                fields = [(rule.start, rule.end, rule.translation)]
            if rule.secondary_translation:
                fields.append(
                    (rule.secondary_start, rule.secondary_end, rule.secondary_translation)
                )
            for lo, hi, text in fields:
                x = lo * 6
                for i, char in enumerate(text):
                    if rule.mixed_spacing and i and mixed_script_boundary(text[i - 1], char):
                        for y in range(16, 24):
                            for dx in range(CONTEXT_GAP_WIDTH):
                                if pixel(zh, x + dx, y) != reverse:
                                    raise ValueError((path.name, rule, "Mixed-script spacing"))
                                glyph_pixels += 1
                        x += CONTEXT_GAP_WIDTH
                    if ord(char) >= 128:
                        for y, raster in enumerate(glyphs[char].rows[:7]):
                            for dx in range(8):
                                if pixel(zh, x + dx, 16 + y) != (
                                    bool(raster & (128 >> dx)) ^ reverse
                                ):
                                    raise ValueError(
                                        (path.name, rule, s, char, "Glyph mismatch", dx, y)
                                    )
                                glyph_pixels += 1
                    x += text_width(char)
                if x > hi * 6:
                    raise ValueError("Translation overflow")
            for y in range(64):
                for x in range(128):
                    if 16 <= y < 24 and any(lo * 6 <= x < hi * 6 for lo, hi, _ in fields):
                        continue
                    if pixel(en, x, y) != pixel(zh, x, y):
                        raise ValueError((path.name, rule, s, "Outside field", x, y))
                    preserved_pixels += 1
            invalid_source = ("context-stat-direct-wrong-parent" if rule.caller in matrix_parents
                              else "context-stat-direct-wrong-buffer")
            for kind in (invalid_source, "context-stat-wrong-caller"):
                if run("en", rule.caller, rule.bound, s, kind, reverse) != run(
                    "zh", rule.caller, rule.bound, s, kind, reverse
                ):
                    raise ValueError((path.name, rule, kind, "Invalid source translated"))
                negative += 1
        for rule, s in invalid_dates:
            if run("en", rule.caller, rule.bound, s) != run("zh", rule.caller, rule.bound, s):
                raise ValueError("Malformed date translated")
            negative += 1
        for caller in guards:
            bound = next(r.bound for r in rules if r.caller == caller)
            if run("en", caller, bound, unknown) != run("zh", caller, bound, unknown):
                raise ValueError("Unknown string translated")
            negative += 1
            if mixed_spacing_only:
                if run("en", caller, bound, raw_gap) != run("zh", caller, bound, raw_gap):
                    raise ValueError("Reserved spacing token escaped its context pool")
                negative += 1
    if raw != path.read_bytes():
        raise ValueError("Original input modified")
    return {
        "sample": path.name,
        "math_rules": len(math) if math_only else 0,
        "link_rules": 0 if math_only else len(link),
        "memory_rules": 0 if math_only else len(memory),
        "finance_rules": 0 if math_only else len(finance),
        "program_rules": 0 if math_only else len(program),
        "positive_cases": len(positive),
        "date_cases": 2 * len(date_cases),
        "negative_cases": negative,
        "cpu_runs": runs,
        "glyph_pixels": glyph_pixels,
        "outside_pixels": preserved_pixels,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--harness", type=Path, required=True)
    parser.add_argument("--math-only", action="store_true")
    parser.add_argument("--sheet-transfer-only", action="store_true")
    parser.add_argument("--sheet-navigation-only", action="store_true")
    parser.add_argument("--sheet-clear-only", action="store_true")
    parser.add_argument("--matrix-rows-only", action="store_true")
    parser.add_argument("--mixed-spacing-only", action="store_true")
    parser.add_argument("--list-number-only", action="store_true")
    parser.add_argument("--number-dialog-only", action="store_true")
    parser.add_argument("--misc-only", action="store_true")
    parser.add_argument("--econ-sensor-only", action="store_true")
    parser.add_argument("rom", type=Path, nargs="+")
    args = parser.parse_args()
    with ThreadPoolExecutor(max_workers=4) as pool:
        for row in pool.map(
            lambda p: verify(
                p,
                args.harness.resolve(),
                (
                    args.math_only or args.sheet_transfer_only or args.sheet_navigation_only
                    or args.sheet_clear_only or args.matrix_rows_only or args.mixed_spacing_only
                    or args.list_number_only or args.number_dialog_only
                ),
                args.sheet_transfer_only,
                args.sheet_navigation_only,
                args.sheet_clear_only,
                args.matrix_rows_only,
                args.mixed_spacing_only,
                args.list_number_only,
                args.number_dialog_only,
                args.misc_only,
                args.econ_sensor_only,
            ),
            args.rom,
        ):
            print(json.dumps(row), flush=True)
