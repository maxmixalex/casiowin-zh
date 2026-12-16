# SPDX-License-Identifier: GPL-3.0-only
"""Audited fixed-label calls on SH3; never match arbitrary user strings.

Recognize immediate PC-relative native calls, the audited SET UP drawing
frame, and the original E-CON row helpers. Require caller and source identity
plus exact text, column and bound; right-hand SET UP options also require a
reviewed left-label/value pair.
Arbitrary generated labels and user strings are not admitted.
"""

import re
import struct
from collections import defaultdict
from dataclasses import dataclass, replace
from pathlib import Path

from casiowin_zh.assembler import Assembler
from casiowin_zh.build import OS_END, OS_START
from casiowin_zh.catalog import (
    LOCALE,
    ContextRule,
    load_context,
    load_glyphs,
    portable_context_label,
    text_width,
)
from casiowin_zh.native import sha256
from casiowin_zh.portable_renderer import NativeABI, discover_abi, locate, read_literal
from casiowin_zh.porting import discover_tables, english_table
from casiowin_zh.renderer import BASE

# Short, fixed native labels. Exclude diagnostics, mathematical symbols,
# fragments of sentences, and labels whose translated field cannot fit.
FIXED_LABELS = {
    b"ANOVA\0": "方差分析",
    b"EA-200 Controller\0": "EA-200 控制器",
    b"Complete! Press EXIT\0": "完成! 按EXIT",
    b"MCS Free Size\0": "主内存可用",
    b"Sample Data Name\0": "采样数据名称",
    b"Trigger Threshold\0": "触发阈值",
    b"Store Alpha-MEM\0": "存入变量内存",
    b" Communication ERROR\0": "通信错误",
    b"Distance...\0": "距离...",
    b"STOP:[EXE] long press\0": "停止:长按[EXE]",
    b"Select FFT Range\0": "选择FFT范围",
    b"Select Channel\0": "选择通道",
    b"Progress:\0": "进度:",
    b"Velocity...\0": "速度...",
    b"Acceleration...\0": "加速度...",
}


@dataclass(frozen=True)
class FixedSite:
    caller: int
    start: int
    source: int
    mode: int
    bound: int
    pattern: bytes
    # Later dialog rows reuse a callee-saved Grid target from the first row.
    call_register: int | None = None


def immediate(rom: bytes, offset: int, word: int) -> tuple[int, int] | None:
    """Only decode side-effect-free writes to general registers, excluding SP."""
    register = (word >> 8) & 15
    if register == 15:
        return None
    if word >> 12 == 13:
        address = ((offset + 4) & ~3) + 4 * (word & 255)
        if OS_START <= address <= OS_END - 4:
            return register, int.from_bytes(rom[address : address + 4], "big")
    if word >> 12 == 14:
        value = word & 255
        return register, value - 256 if value & 128 else value
    return None


def discover_fixed_sites(rom: bytes, abi: NativeABI) -> list[FixedSite]:
    if abi.architecture != "sh3" or discover_abi(rom) != abi:
        raise ValueError("Expected audited SH3 grid ABI")
    # All four tail wrappers are contained in the checked SH3 grid digest.
    # Each tail transfers directly to Grid, preserving the caller's PR.
    targets: dict[int, tuple[int | None, int | None]] = {
        BASE + abi.grid + 0xD2: (0, 0),
        BASE + abi.grid + 0xDE: (10, 0),
        BASE + abi.grid + 0x12E: (1, None),
        BASE + abi.grid + 0x13E: (11, None),
        BASE + abi.grid: (None, None),
    }
    words = [word for (word,) in struct.iter_unpack(">H", rom[OS_START:OS_END])]
    sites: list[FixedSite] = []
    for i, word in enumerate(words[:-1]):
        offset = OS_START + 2 * i
        register: int | None
        target: int | None
        if word & 0xF0FF == 0x400B:
            register = (word >> 8) & 15
            if register in (4, 5, 6, 15):
                continue
            target = None
        elif word >> 12 == 0xB:
            displacement = word & 4095
            if displacement & 2048:
                displacement -= 4096
            target = BASE + offset + 4 + 2 * displacement
            register = None
            if target not in targets:
                continue
        else:
            continue
        values: dict[int, int] = {}
        start = i
        for j in range(i - 1, max(i - 7, -1), -1):
            load = immediate(rom, OS_START + 2 * j, words[j])
            if load is None or load[0] in values or (load[0] > 7 and load[0] != register):
                break
            values[load[0]] = load[1]
            start = j
        if register is not None:
            target = values.get(register)
        if target is None or target not in targets:
            continue
        delay = immediate(rom, offset + 2, words[i + 1])
        if delay is not None:
            if delay[0] == register or delay[0] > 7:
                continue
            values[delay[0]] = delay[1]
        elif words[i + 1] != 9:
            continue
        mode, bound = targets[target]
        if mode is None:
            mode, pointer, bound = values.get(4), values.get(5), values.get(6)
        else:
            pointer = values.get(4)
            if bound is None:
                bound = values.get(5)
        if (
            mode is None
            or mode not in (0, 1, 10, 11)
            or bound is None
            or not 0 <= bound <= 21
            or pointer is None
            or not BASE + OS_START <= pointer < BASE + OS_END
        ):
            continue
        pos = pointer - BASE
        end = rom.find(b"\0", pos, min(pos + 22, OS_END))
        if end <= pos or not all(32 <= byte <= 126 for byte in rom[pos:end]):
            continue
        sites.append(
            FixedSite(
                BASE + offset + 4,
                BASE + OS_START + 2 * start,
                pointer,
                mode,
                bound,
                rom[pos : end + 1],
            )
        )
    return sites


# Multi-line native dialogs reuse the Locate and Grid function pointers in
# callee-saved registers. Match the complete reviewed row sequence (including
# coordinates and native literals), not merely occurrences of English text.
# A translated field ends before its original colon/function-key suffix.
DIALOG_ROWS = (
    (
        (3, 2, b"Optimization was", "存储优化"),
        (3, 3, b"stopped.", "已停止"),
        (3, 5, b" Continue  :[F1]", "继续"),
        (3, 6, b" Initialize:[F6]", "初始化"),
    ),
    (
        (6, 2, b"Gate Status", "光电门开关"),
        (4, 3, b"Open -Open :[F1]", "开-开"),
        (4, 4, b"Open -Close:[F2]", "开-关"),
        (4, 5, b"Close-Open :[F3]", "关-开"),
        (4, 6, b"Close-Close:[F4]", "关-关"),
    ),
    (
        (4, 3, b"Select Channel", ""),  # already covered by the fixed catalog
        (6, 5, b"CH 1  :[F1]", "通道1"),
        (6, 6, b"SONIC :[F2]", "超声波"),
    ),
)


def bind_dialog_rows(
    rom: bytes, abi: NativeABI, fixed: list[FixedSite]
) -> tuple[list[ContextRule], dict[int, FixedSite]]:
    """Find only complete original dialogs with verified register reuse."""
    rules: list[ContextRule] = []
    bindings: dict[int, FixedSite] = {}

    def word(pos: int) -> int:
        return int.from_bytes(rom[pos : pos + 2], "big")

    for rows in DIALOG_ROWS:
        x, y, raw, _ = rows[0]
        matches: list[list[FixedSite]] = []
        for first in fixed:
            if first.pattern != raw + b"\0" or first.mode or first.bound:
                continue
            start = first.caller - BASE - 8
            if not OS_START + 8 <= start <= OS_END - 8 - 12 * (len(rows) - 1):
                continue
            # The first row loads Grid into R8-R14 and the source into R4.
            op = word(start)
            grid = (op >> 8) & 15
            if not (
                op >> 12 == 13
                and 8 <= grid <= 14
                and read_literal(rom, start) == BASE + abi.grid + 0xD2
                and word(start + 2) >> 8 == 0xD4
                and read_literal(rom, start + 2) == first.source
                and word(start + 4) == 0x400B + (grid << 8)
                and word(start + 6) == 9
            ):
                continue
            locate_reg = (word(start - 4) >> 8) & 15
            if not (
                8 <= locate_reg <= 14
                and locate_reg != grid
                and word(start - 4) == 0x400B + (locate_reg << 8)
                and word(start - 2) == 0xE400 + x
            ):
                continue
            locate_loads = [
                pos for pos in (start - 8, start - 6) if word(pos) >> 8 == 0xD0 + locate_reg
            ]
            if (
                len(locate_loads) != 1
                or read_literal(rom, locate_loads[0]) != BASE + abi.grid - 0x34
                or word(start - (6 if locate_loads[0] == start - 8 else 8)) != 0xE500 + y
            ):
                continue
            matched = [first]
            for n, (col, row, text, _) in enumerate(rows[1:]):
                pos = start + 8 + n * 12
                x_load = word(pos + 4)
                if not (
                    word(pos) == 0xE500 + row
                    and word(pos + 2) == 0x400B + (locate_reg << 8)
                    and (x_load == 0xE400 + col or (col == row and x_load == 0x6453))
                    and word(pos + 6) >> 8 == 0xD4
                    and word(pos + 8) == 0x400B + (grid << 8)
                    and word(pos + 10) == 9
                ):
                    break
                ptr = read_literal(rom, pos + 6)
                offset = ptr - BASE
                if not (
                    OS_START <= offset <= OS_END - len(text) - 1
                    and rom[offset : offset + len(text) + 1] == text + b"\0"
                ):
                    break
                matched.append(
                    FixedSite(BASE + pos + 12, BASE + pos + 6, ptr, 0, 0, text + b"\0", grid)
                )
            if len(matched) == len(rows):
                matches.append(matched)
        if len(matches) != 1:
            # Unrecognized dialog layouts simply retain the native text.
            continue
        for site, (col, _, text, translation) in zip(matches[0], rows, strict=True):
            if not translation:
                continue
            prefix = len(text) - len(text.lstrip(b" "))
            end = text.index(b":") if b":" in text else len(text)
            start_col = col - 1
            if text_width(translation) > (end - prefix) * 6 or start_col + end > 21:
                raise ValueError("SH3 dialog translation exceeds its original field")
            rules.append(
                ContextRule(
                    site.caller,
                    start_col,
                    0,
                    start_col + prefix,
                    start_col + end,
                    site.pattern,
                    translation,
                    0,
                    0,
                    "",
                )
            )
            bindings[site.caller] = site
    return rules, bindings


# Detect straight-line rows following a verified callee-saved Locate/Grid pair.
# Only the two reviewed native functions are allowed to preserve register
# state across calls; all other instructions/branches terminate the scan.
def discover_shared_fixed_rows(
    rom: bytes, abi: NativeABI, fixed: list[FixedSite]
) -> list[tuple[FixedSite, int]]:
    def op(at: int) -> int:
        return int.from_bytes(rom[at : at + 2], "big")

    tails = {
        BASE + abi.grid + 0xD2: (0, 0),
        BASE + abi.grid + 0xDE: (10, 0),
        BASE + abi.grid + 0x12E: (1, None),
        BASE + abi.grid + 0x13E: (11, None),
    }
    rows: dict[int, tuple[FixedSite, int]] = {}
    for first in fixed:
        start, end = first.start - BASE, first.caller - BASE
        if start < OS_START + 12 or end > OS_END - 256:
            continue
        grid = (op(end - 4) >> 8) & 15
        if not 8 <= grid <= 14 or op(end - 4) != 0x400B | (grid << 8):
            continue
        target = next(
            (
                read_literal(rom, at)
                for at in range(start, end - 4, 2)
                if op(at) >> 8 == 0xD0 | grid
            ),
            None,
        )
        if target not in tails:
            continue
        # The initial Locate call ends exactly at the verified first row.
        locate_reg = (op(start - 4) >> 8) & 15
        if (
            not 8 <= locate_reg <= 14
            or locate_reg == grid
            or op(start - 4) != 0x400B | (locate_reg << 8)
            or op(start - 6) >> 8 != 0xD0 | locate_reg
            or read_literal(rom, start - 6) != BASE + abi.grid - 0x34
        ):
            continue
        mode, fixed_bound = tails[target]
        regs: dict[int, int] = {}
        origin: dict[int, int] = {}
        column: int | None = None

        def step(at: int, regs: dict[int, int] = regs, origin: dict[int, int] = origin) -> bool:
            word = op(at)
            load = immediate(rom, at, word)
            if load is not None and load[0] <= 7:
                regs[load[0]] = load[1]
                origin[load[0]] = at
            elif word == 9 or word & 0xFF00 == 0x1F00:
                # A NOP or a store into the native stack frame.
                pass
            elif word & 0xF00F == 0x6003 and (word >> 8) & 15 <= 7:
                dst, src = (word >> 8) & 15, (word >> 4) & 15
                if src in regs:
                    regs[dst], origin[dst] = regs[src], origin[src]
                else:
                    regs.pop(dst, None)
                    origin.pop(dst, None)
            elif word & 0xF0F0 == 0x50F0 and (word >> 8) & 15 <= 7:
                # Unknown stack data can be used by the original drawing
                # code, but cannot be admitted as an immutable label.
                dst = (word >> 8) & 15
                regs.pop(dst, None)
                origin.pop(dst, None)
            else:
                return False
            return True

        at = end
        while at < end + 256:
            word = op(at)
            if word in (0x400B | (locate_reg << 8), 0x400B | (grid << 8)):
                if not step(at + 2):
                    break
                if word == 0x400B | (locate_reg << 8):
                    x, y = regs.get(4), regs.get(5)
                    column = (
                        x - 1
                        if x is not None and 1 <= x <= 21 and y is not None and 1 <= y <= 8
                        else None
                    )
                else:
                    ptr, bound = (
                        regs.get(4),
                        fixed_bound if fixed_bound is not None else regs.get(5),
                    )
                    if (
                        column is not None
                        and ptr is not None
                        and bound is not None
                        and 0 <= bound <= 21
                        and BASE + OS_START <= ptr < BASE + OS_END
                    ):
                        pos = ptr - BASE
                        stop = rom.find(b"\0", pos, min(pos + 22, OS_END))
                        if stop > pos and all(32 <= byte <= 126 for byte in rom[pos:stop]):
                            caller = BASE + at + 4
                            rows[caller] = (
                                FixedSite(
                                    caller,
                                    BASE + origin[4],
                                    ptr,
                                    mode,
                                    bound,
                                    rom[pos : stop + 1],
                                    grid,
                                ),
                                column,
                            )
                    column = None
                regs.clear()
                origin.clear()
                at += 4
            elif step(at):
                at += 2
            else:
                break
    return list(rows.values())


def bind_fixed_context(
    rom: bytes, abi: NativeABI, locale: Path = LOCALE
) -> tuple[list[ContextRule], dict[int, FixedSite]]:
    """Reuse only unambiguous, ordinary exact translations from reviewed catalogs."""
    catalog: dict[tuple[bytes, int], set[ContextRule]] = defaultdict(set)
    for path in (locale / "context.tsv", locale / "context-legacy.tsv"):
        for rule in load_context(path):
            if (
                rule.pattern[-1] == 0
                and all(32 <= byte <= 126 for byte in rule.pattern[:-1])
                and not (rule.date_layout or rule.duration_layout or rule.numeric_unit_gap)
            ):
                catalog[rule.pattern, rule.bound].add(replace(rule, caller=0))
    selected: list[ContextRule] = []
    bindings: dict[int, FixedSite] = {}
    fixed = discover_fixed_sites(rom, abi)
    for site in fixed:
        matches = catalog[site.pattern, site.bound]
        if len(matches) == 1:
            rows = [replace(next(iter(matches)), caller=site.caller)]
        elif not matches and site.pattern in FIXED_LABELS:
            translation = FIXED_LABELS[site.pattern]
            width = len(site.pattern) - 1
            # Bounded rows can use their original whole-row allocation at x=0.
            # For unbounded text, never extend beyond the original label cells.
            if site.bound == 21:
                rows = [ContextRule(site.caller, 0, 21, 0, 21, site.pattern, translation, 0, 0, "")]
            elif site.bound == 0 and text_width(translation) <= width * 6:
                rows = [
                    ContextRule(
                        site.caller, x, 0, x, x + width, site.pattern, translation, 0, 0, ""
                    )
                    for x in range(22 - width)
                ]
            else:
                continue
        else:
            continue
        selected.extend(rows)
        bindings[site.caller] = site
    dialog_rules, dialog_sites = bind_dialog_rows(rom, abi, fixed)
    # Shared straight-line native rows can reuse the same audited exact
    # vocabulary. Unlike a global string replacement, each generated rule
    # retains the immutable original source pointer and caller identity.
    for site, col in discover_shared_fixed_rows(rom, abi, fixed):
        if site.caller in bindings or site.caller in dialog_sites:
            continue
        matches = {rule for rule in catalog[site.pattern, site.bound] if rule.x == col}
        if len(matches) == 1:
            selected.append(replace(next(iter(matches)), caller=site.caller))
            bindings[site.caller] = site
    if set(bindings) & set(dialog_sites):
        raise ValueError("Overlapping SH3 dialog rules")
    selected.extend(dialog_rules)
    bindings.update(dialog_sites)
    return selected, bindings


# The common SET UP dispatcher copies a native option-table entry into
# separate stack buffers, then calls Grid in normal or reverse mode.
SETUP_TAIL = bytes.fromhex(
    "52f272ff53f133208b05e50cd32e430b64c3a0040009e50cd32c430b64c36583d228420be40d"
    "53f252f173ff32308b059445d227420b34fca0040009943fd225420b34fcd31f6583430be40e"
    "52f272ff53f133208b05e514d31b430b64d3a0040009e514d319430b64d36583"
)
SETUP_FRAME = bytes.fromhex("3afc9c463cfc9d453dfcde2353f390427307")
SETUP_LEFT = 0x208
SETUP_RIGHT = 0x1D4
SETUP_COPY_DIGEST = "d4a2b5ec38ba0ce5131b61adf3d761f9f92b6ca6c549b057affe200131dd3c53"
SETUP_TABLE_START = (
    b"Angle",
    b"Deg",
    b"Rad",
    b"Gra",
    b"Mode",
    b"Comp",
    b"Dec",
    b"Hex",
    b"Bin",
    b"Oct",
)
# Only enumerated settings; do not translate arbitrary background names,
# filename fields, or generated values (Fix/Sci and list/file numbers).
SETUP_OPTIONS = {
    b"Angle": (b"Deg", b"Rad", b"Gra"),
    b"Mode": (b"Comp", b"Dec", b"Hex", b"Bin", b"Oct"),
    b"Func Type": (b"Param",),
    b"Draw Type": (b"Connect", b"Plot"),
    b"Derivative": (b"On", b"Off"),
    b"Coord": (b"On", b"Off"),
    b"Grid": (b"On", b"Off"),
    b"Axes": (b"On", b"Off"),
    b"Label": (b"On", b"Off"),
    b"Stat Wind": (b"Auto", b"Manual"),
    b"Resid List": (b"None",),
    b"Background": (b"None",),
    b"Graph Func": (b"On", b"Off"),
    b"Dual Screen": (b"Off", b"G+G", b"G to T", b"T+G"),
    b"Simul Graph": (b"On", b"Off"),
    b"Dynamic Type": (b"Cont", b"Stop"),
    b"\xe5Q Display": (b"On", b"Off"),
    b"Slope": (b"On", b"Off"),
    b"Payment": (b"BGN", b"End"),
    b"Answer Type": (b"Real", b"Complex"),
    b"Complex Mode": (b"Real",),
    b"Display": (b"Norm1", b"Norm2"),
    b"Variable": (b"List", b"Range"),
    b"H-Copy": (b"Direct", b"Memory"),
    b"Auto Calc": (b"On", b"Off"),
    b"Show Cell": (b"Formula", b"Value"),
    b"Move": (b"Lower", b"Right"),
    b"Sub Name": (b"On", b"Off"),
    b"Input/Output": (b"Math", b"Linear"),
    b"Locus": (b"On", b"Off"),
    b"Y=Draw Speed": (b"Norm", b"High"),
    b"Sketch Line": (b"Norm", b"Thick", b"Broken", b"Dot"),
    b"Ineq Type": (b"And", b"Or"),
    b"Periods/YR.": (b"Annual", b"Semi"),
    b"Q1Q3 Type": (b"Std", b"OnData"),
    b"Simplify": (b"Auto", b"Manual"),
    b"Syntax Help": (b"On", b"Off"),
}


@dataclass(frozen=True)
class SetupSite:
    caller: int
    start: int
    stack_offset: int
    mode: int
    bound: int
    copy: int


def discover_setup_sites(rom: bytes, abi: NativeABI) -> list[SetupSite]:
    """Check the shared dispatcher and its original stack buffer setup."""
    if abi.architecture != "sh3" or discover_abi(rom) != abi:
        raise ValueError("Expected audited SH3 grid ABI")
    start = locate(rom, SETUP_TAIL)
    frame = start - 0xB36
    if frame < OS_START or rom[frame : frame + len(SETUP_FRAME)] != SETUP_FRAME:
        raise ValueError("Unverified SH3 SET UP frame")
    for ins, offset in ((frame + 2, SETUP_LEFT), (frame + 6, SETUP_RIGHT)):
        literal = ins + 4 + 2 * rom[ins + 1]
        if (
            not OS_START <= literal <= OS_END - 2
            or int.from_bytes(rom[literal : literal + 2], "big") != offset
        ):
            raise ValueError("Unverified SH3 SET UP stack offset")
    copy = read_literal(rom, frame + 10)
    if (
        not BASE + OS_START <= copy <= BASE + OS_END - 0x82
        or sha256(rom[copy - BASE : copy - BASE + 0x82]) != SETUP_COPY_DIGEST
    ):
        raise ValueError("Unverified SH3 SET UP copy routine")
    sites = []
    for delta, offset, mode, bound in (
        (0xA, SETUP_LEFT, 11, 12),
        (0x16, SETUP_LEFT, 1, 12),
        (0x56, SETUP_RIGHT, 11, 20),
        (0x62, SETUP_RIGHT, 1, 20),
    ):
        pos = start + delta
        if read_literal(rom, pos + 2) != BASE + abi.grid + (0x13E if mode == 11 else 0x12E):
            raise ValueError("Unverified SH3 SET UP Grid target")
        sites.append(SetupSite(BASE + pos + 8, BASE + pos, offset, mode, bound, copy))
    return sites


def setup_table(rom: bytes) -> dict[bytes, int]:
    """Locate the original pointer table, independently of the OS address."""
    if len(rom) < OS_END:
        raise ValueError("Expected complete OS region")

    def entry(pos: int) -> tuple[bytes, int] | None:
        ptr = int.from_bytes(rom[pos : pos + 4], "big")
        off = ptr - BASE
        if not OS_START <= off < OS_END:
            return None
        end = rom.find(b"\0", off, min(off + 24, OS_END))
        return (rom[off:end], ptr) if end > off else None

    starts = []
    for offset in range(OS_START, OS_END - 440 + 1, 4):
        if rom[offset] != 0x80:
            continue
        first = entry(offset)
        if first is None or first[0] != SETUP_TABLE_START[0]:
            continue
        if all(
            (item := entry(offset + 4 * i)) is not None and item[0] == text
            for i, text in enumerate(SETUP_TABLE_START)
        ):
            starts.append(offset)
    if len(starts) != 1:
        raise ValueError("Missing or ambiguous SH3 SET UP string table")
    rows = [entry(starts[0] + 4 * i) for i in range(110)]
    if any(row is None for row in rows):
        raise ValueError("Invalid SH3 SET UP table")
    result = {text: ptr for row in rows if row is not None for text, ptr in (row,)}
    if rows[-1] is None or rows[-1][0] != b"Syntax Help":
        raise ValueError("Unverified SH3 SET UP table boundary")
    return result


@dataclass(frozen=True)
class ContextGuard:
    caller: int
    source: int  # ROM pointer, stack offset (1 encodes SP itself), or 0 for ROM pointer list
    left: int = 0  # exact native label pointer for enumerated value fields
    value: int = 0  # exact native option pointer
    digit_suffix: bool = False  # exactly one decimal digit after the native option prefix


def bind_setup_context(
    rom: bytes, abi: NativeABI, locale: Path = LOCALE
) -> tuple[list[ContextRule], list[ContextGuard]]:
    sites = discover_setup_sites(rom, abi)
    strings = setup_table(rom)
    source = load_context(locale / "context.tsv")
    labels = {
        r.pattern[:-1]: r.translation
        for r in source
        if r.caller == 0x8016AADA and r.pattern.endswith(b"\0")
    }
    values = {
        r.pattern[:-1]: r.translation
        for r in source
        if r.caller == 0x8016AB2A and r.pattern.endswith(b"\0")
    }
    labels.update(
        {
            b"Slope": "斜率",
            b"Answer Type": "结果类型",
            b"H-Copy": "屏幕复制",
            b"Syntax Help": "语法提示",
        }
    )
    values.update(
        {
            b"Param": "参数",
            b"Complex": "复数",
            b"List": "列表",
            b"Direct": "直接",
            b"Memory": "内存",
            b"G+G": "图+图",
            b"G to T": "图转表",
            b"T+G": "表+图",
        }
    )
    glyphs = load_glyphs(locale / "glyphs.json")

    def eligible(text: str, width: int) -> bool:
        return text_width(text) <= width and all(
            32 <= ord(ch) <= 126
            or (ch in glyphs and glyphs[ch].code is not None and glyphs[ch].scope != "help")
            for ch in text
        )

    rules: list[ContextRule] = []
    guards: list[ContextGuard] = []
    for site in sites:
        if site.stack_offset == SETUP_LEFT:
            for raw, text in sorted(labels.items()):
                if raw in strings and eligible(text, 72):
                    rules.append(
                        ContextRule(site.caller, 0, 12, 0, 12, raw + b"\0", text, 0, 0, "")
                    )
            guards.append(ContextGuard(site.caller, site.stack_offset))
        else:
            admitted: set[bytes] = set()
            for label, options in SETUP_OPTIONS.items():
                if label not in strings:
                    continue
                for raw in options:
                    if raw not in strings or raw not in values or not eligible(values[raw], 42):
                        continue
                    guards.append(
                        ContextGuard(site.caller, site.stack_offset, strings[label], strings[raw])
                    )
                    admitted.add(raw)
            for prefix in (b"Fix", b"Sci"):
                if b"Display" not in strings or prefix not in strings:
                    continue
                original = next(
                    r for r in source if r.caller == 0x8016AB2A and r.pattern == prefix + b"\x01\0"
                )
                rules.append(replace(original, caller=site.caller))
                guards.append(
                    ContextGuard(
                        site.caller,
                        site.stack_offset,
                        strings[b"Display"],
                        strings[prefix],
                        digit_suffix=True,
                    )
                )
            # List File generates File1..File6 from the native fixed label.
            # The immutable suffix of "List File" provides the File prefix;
            # the original option guard also checks the exact List File row.
            # Exact catalogue entries exclude other digits and user filenames.
            if b"List File" in strings:
                guards.append(
                    ContextGuard(
                        site.caller,
                        site.stack_offset,
                        strings[b"List File"],
                        strings[b"List File"] + len(b"List "),
                        digit_suffix=True,
                    )
                )
                for index in range(1, 7):
                    raw = f"File{index}".encode("ascii")
                    rules.append(
                        ContextRule(site.caller, 13, 20, 13, 20, raw + b"\0", values[raw], 0, 0, "")
                    )
            for raw in sorted(admitted):
                rules.append(
                    ContextRule(site.caller, 13, 20, 13, 20, raw + b"\0", values[raw], 0, 0, "")
                )
    if len({r.caller for r in rules}) != len(sites):
        raise ValueError("Incomplete SH3 SET UP binding")
    return rules, guards


# Two original E-CON row helpers, including both highlight branches. The
# source is the saved original R7, not a synthesized copy on the caller stack.
ECON_ROWS = bytes.fromhex(
    "4f227ff0d3401f411f531f622f7255f16552430be40152f253f333208b05e515d33a430b64f2"
    "a0040009e515d338430b64f252f16322730122327f104f26000b00094f22d3307ff01f411f53"
    "1f622f7255f16552430be40352f253f333208b04d32c430b64f2a0030009d32b430b64f2"
    "52f16322730122327f104f26000b0009"
)
ECON_INDENT = {
    b"     1:sec       \0": (7, "秒"),
    b"     2:min       \0": (7, "分钟"),
    b"     3:hour      \0": (7, "小时"),
    b"     4:day       \0": (7, "天"),
    b"1:Start Setup    \0": (2, "开始设置"),
    b"2:Save Setup-MEM \0": (2, "保存设置"),
    b"3:Convert Program\0": (2, "转换程序"),
}


# The original sensor menu's row formatter is used only by the native
# group/subtype selectors. The 48-byte table is immutable, but relocated
# between builds. Validate its 74 names, type tags and sensor IDs rather
# than relying on a whole-OS digest or a list of firmware offsets.
SENSOR_ROW = bytes.fromhex(
    "2fe6e3202fd62fc62fb66c432fa64f227fdc6df32f527d101f6165d31f72e6105bff75012d30d33a430b54f2"
    "966be5006ef37e0c60b388018d0464e388ff8904a00800099060a00224602460905d80e1605380e2da2f65c24a0be40352f163f233208b0cd32c430b64d32bb8"
    "891265c24a0be413d328430b64e3a00b0009d327430b64d32bb8890565c24a0be413d323430b64e362c272012c227f244f266af66bf66cf66df6000b6ef6"
)
SENSOR_RECORD_IDENTITY = "ab72b63a49a839efb835004e28b73cdd4cad64796808d1bbd49678576568aa14"
SENSOR_ROW_PARENTS = (
    (0x1F0, bytes.fromhex("760337ec63734700373c4708470837bc64f3bf0874047f047e01e3053e33")),
    (0x462, bytes.fromhex("078e659363734700373c4708470837bc64f3bdcf74047f047e01e3053e33")),
)


def discover_econ_sensor_table(
    rom: bytes, abi: NativeABI
) -> tuple[int, tuple[tuple[int, bytes], ...]] | None:
    """Check the complete native row formatter and its two original call sites."""
    if abi.architecture != "sh3" or rom.count(SENSOR_ROW, OS_START, OS_END) != 1:
        return None
    start = locate(rom, SENSOR_ROW)
    try:
        for offset, relative in (
            (0x54, -0x34),
            (0x64, 0xDE),
            (0x74, 0xDE),
            (0x7E, 0xD2),
            (0x8E, 0xD2),
        ):
            if read_literal(rom, start + offset) != BASE + abi.grid + relative:
                return None
        formatter = read_literal(rom, start + 0x26) - BASE
        if formatter - abi.grid not in (-0xCD6, -0xCBA) or rom[
            formatter : formatter + 48
        ] != bytes.fromhex(
            "2fe62fd66e632fc6ed002fb66c532fa66a432f962f864f227fd8d8426bf32cd0a03d7b0462a022288b0d480b64c364c3"
        ):
            return None
        if any(
            rom[start + delta - 22 : start + delta + 8] != pattern
            for delta, pattern in SENSOR_ROW_PARENTS
        ):
            return None
        # The following subtype selector loads the one-past-end pointer.
        if rom[start + 0xAA : start + 0xAC] != b"\x63\x43" or rom[start + 0xAC] != 0xD7:
            return None
        end = read_literal(rom, start + 0xAC) - BASE
    except ValueError:
        return None
    base = end - 74 * 48
    if not OS_START <= base < end <= OS_END:
        return None
    records = tuple(base + i * 48 for i in range(74))
    if sha256(b"".join(rom[pos : pos + 30] for pos in records)) != SENSOR_RECORD_IDENTITY:
        return None
    # Reject any new direct or indirect caller of this dedicated formatter.
    if (BASE + start).to_bytes(4, "big") in rom[OS_START:OS_END]:
        return None
    actual = set()
    for pos in range(max(OS_START, start - 4096), min(OS_END, start + 4096), 2):
        op = int.from_bytes(rom[pos : pos + 2], "big")
        if op >> 12 != 0xB:
            continue
        delta = op & 0xFFF
        if delta >= 0x800:
            delta -= 0x1000
        if pos + 4 + 2 * delta == start:
            actual.add(pos + 4 - start)
    if actual != {delta for delta, _ in SENSOR_ROW_PARENTS}:
        return None
    return start, tuple((BASE + pos, rom[pos : pos + 26].split(b"\0", 1)[0]) for pos in records)


def bind_econ_sensor_context(
    rom: bytes, abi: NativeABI, locale: Path = LOCALE
) -> tuple[list[ContextRule], list[ContextGuard]]:
    """Reuse the shared sensor catalogue at the original stack-formatted rows."""
    found = discover_econ_sensor_table(rom, abi)
    if found is None:
        return [], []
    start, records = found
    names = {name for _, name in records}
    shared = [r for r in load_context(locale / "context.tsv") if r.caller == 0x801B36AE]
    # Native row formatter prepends one space and pads to 16 characters.
    rules = [r for r in shared if r.pattern[1:-1].rstrip(b" ") in names]
    for name, translation in (
        (b"Sample Data", "采样数据"),
        (b"Sound wave", "声波"),
        (b"Sound wave & FFT", "声波与 FFT"),
    ):
        if name in names:
            rules.append(
                ContextRule(0, 2, 0, 3, 18, b" " + name.ljust(16) + b"\0", translation, 0, 0, "")
            )
    callers = [BASE + start + delta for delta in (0x6A, 0x84)]
    return [replace(rule, caller=caller) for caller in callers for rule in rules], [
        ContextGuard(caller, 0x10) for caller in callers
    ]


@dataclass(frozen=True)
class EconSite:
    entry: int
    caller: int
    mode: int
    x: int
    bound: int


def discover_econ_sites(rom: bytes, abi: NativeABI) -> list[EconSite]:
    if abi.architecture != "sh3" or discover_abi(rom) != abi:
        raise ValueError("Expected audited SH3 grid ABI")
    start = locate(rom, ECON_ROWS)
    # Both Locate calls and the four Grid tails must resolve to their native
    # functions. Match the instructions and local targets, not the whole ROM.
    for delta, target in (
        (4, -0x34),
        (0x44, -0x34),
        (0x20, 0x13E),
        (0x2C, 0x12E),
        (0x60, 0xDE),
        (0x6A, 0xD2),
    ):
        if read_literal(rom, start + delta) != BASE + abi.grid + target:
            raise ValueError("Unverified SH3 E-CON row target")
    return [
        EconSite(BASE + start, BASE + start + 0x26, 11, 0, 21),
        EconSite(BASE + start, BASE + start + 0x32, 1, 0, 21),
        EconSite(BASE + start + 0x42, BASE + start + 0x66, 10, 2, 0),
        EconSite(BASE + start + 0x42, BASE + start + 0x70, 0, 2, 0),
    ]


def bind_econ_context(
    rom: bytes, abi: NativeABI, locale: Path = LOCALE
) -> tuple[list[ContextRule], list[ContextGuard]]:
    """Reuse exact, ROM-referenced rows of the two native E-CON helpers.

    The paired branches share the same R7 input. Never admit a wildcard,
    generated buffer, or an arbitrary RAM copy of a translated string.
    """
    sites = discover_econ_sites(rom, abi)
    source = load_context(locale / "context.tsv")
    sensor_table = discover_econ_sensor_table(rom, abi)
    sensor_refs = {ptr for ptr, _ in sensor_table[1]} if sensor_table is not None else set()
    sensor_names = {name + b"\0" for _, name in sensor_table[1]} if sensor_table else set()
    candidates: dict[int, dict[bytes, set[ContextRule]]] = {
        0: defaultdict(set),
        2: defaultdict(set),
    }
    for rule in source:
        if rule.caller not in (0x800CEEB0, 0x800CEEBC, 0x800CEEFC):
            continue
        if (
            rule.x not in candidates
            or rule.bound != (21 if rule.x == 0 else 0)
            or not rule.pattern.endswith(b"\0")
            or (
                not all(32 <= b <= 126 for b in rule.pattern[:-1])
                and not (rule.x == 2 and rule.pattern in sensor_names)
            )
            or rule.date_layout
            or rule.duration_layout
            or rule.numeric_unit_gap
        ):
            continue
        candidates[rule.x][rule.pattern].add(replace(rule, caller=0))
    for pattern, (prefix, text) in ECON_INDENT.items():
        candidates[2][pattern].add(
            ContextRule(0, 2, 0, 2 + prefix, 2 + len(pattern) - 1, pattern, text, 0, 0, "")
        )
    # Only addresses referenced by aligned native pointers are eligible.
    # Byte matches alone (including suffixes inside other strings) are not.
    pointers = {
        ptr
        for (ptr,) in struct.iter_unpack(">I", rom[OS_START:OS_END])
        if BASE + OS_START <= ptr < BASE + OS_END
    }
    glyphs = load_glyphs(locale / "glyphs.json")
    rules: list[ContextRule] = []
    guards: list[ContextGuard] = []
    for site in sites:
        for pattern, matches in sorted(candidates[site.x].items()):
            if len(matches) != 1:
                continue
            rule = next(iter(matches))
            limit = site.bound or min(21, site.x + len(pattern) - 1)
            if not site.x <= rule.start < rule.end <= limit or (
                rule.secondary_translation
                and not site.x <= rule.secondary_start < rule.secondary_end <= limit
            ):
                continue
            texts = (rule.translation, rule.secondary_translation)
            if any(
                ch not in glyphs or glyphs[ch].code is None or glyphs[ch].scope == "help"
                for text in texts
                for ch in text
                if ord(ch) >= 128
            ):
                continue
            refs = [
                BASE + m.start()
                for m in re.finditer(re.escape(pattern), rom, re.S)
                if (
                    (all(32 <= b <= 126 for b in pattern[:-1]) and BASE + m.start() in pointers)
                    or (site.x == 2 and BASE + m.start() in sensor_refs)
                )
                and m.end() <= OS_END
            ]
            if not refs:
                continue
            rules.append(replace(rule, caller=site.caller))
            guards.extend(ContextGuard(site.caller, 0, value=ptr) for ptr in refs)
    if len({r.caller for r in rules}) != len(sites):
        raise ValueError("Incomplete SH3 E-CON row binding")
    return rules, guards


# Original E-CON forms build rows in their own stack frame and pass them
# through the shared two-branch row helper. Each signature ends just after
# the native return address (four trailing bytes); offsets describe the
# original buffer at the Grid entry, not an emulator-specific address.
ECON_FORM_SOURCE = 0x7C
ECON_FORM_OFFSETS = (0x84, 0x15C, 0x19C, 0x1C4, 0x1E4, 0x2F4)
ECON_FORM_PARENTS = (
    # channel configuration
    (0x1C4, 22, -10, "d51d3efc4c0b64e365d264f3d31b67e3e664430b740468b3d919"),
    (0x1C4, 22, -10, "8b02d523490b64e365d264f3d22167e36683420b74047801e304"),
    # Photogate subtype description shares the native channel buffer.
    (0x1C4, 22, -8, "0009d52d4c0b64e367e365d264f3d22be60a420b7404a0700009"),
    (0x1C4, 22, -8, "952b35fc490b64e367e365d264f3d213e60a420b7404d312e507"),
    # sample configuration, including computed duration and FFT
    (0x1E4, 22, -8, "0009d51b4b0b64e367e365c264f3d219e602420b7408d5184a0b"),
    (0x1E4, 22, -10, "d32c05fe430b64e365c264f3d22a67e3e603420b740864f37464"),
    (0x1E4, 22, -8, "04fe65034b0b64e367e365c264f3d20ee604420b7408900e04fe"),
    (0x1E4, 22, -10, "8bf665934b0b64e365c264f3d32667e3e605430b7408903800fe"),
    (0x1E4, 22, -8, "64e3d5324b0b64e367e365c264f3d230e606420b7408905403fe"),
    (0x1E4, 22, -8, "0009d51f4b0b000967e365c264f3d319e606430b7408a04e0009"),
    # trigger source, sensor, threshold, unit, edge and countdown
    (0x19C, 16, -6, "4c0b64e367e365d2e602d32d430b64f3905100fe"),
    (0x19C, 22, -8, "a5010f36d5164c0b64e365d267e3d310e600430b64f36093881e"),
    (0x19C, 22, -6, "942a65e3d21c420b34fc67e365d2e603d314430b64f3d5194a0b"),
    (0x19C, 22, -6, "d218e6016593420b64e367e365d2e600d30d430b64f3901200fe"),
    (0x19C, 22, -6, "a0010009d5164c0b000967e365d2e604d215420b64f3a052ec04"),
    (0x19C, 22, -8, "420b34fcd5354c0b64e365d267e3d333e606430b64f3a001ec06"),
    # graph configuration: R8 holds the original helper for all five rows
    (0x15C, 22, -12, "9e1bd5193efc490b64e3d81867e365d2e664480b64f3d516490b"),
    # graph-analysis headings
    (0x2F4, 22, -14, "64d3d51d4b0b64d3d31e67d3e60a65a364f3430b74049001a1a0"),
    (0x2F4, 22, -10, "952e35fc4b0b64d366f265a3d31f67d364f3430b7404d51ed21e"),
)
ECON_GRAPH_ROWS = (
    (0x78, 16, "d52d4a0b64e367e365d2e60c480b64f3d52a490b"),
    (0xA4, 22, "d526a0010009d5224a0b64e367e365d2e60d480b64f3d521490b"),
    (0xD0, 22, "d51ba0010009d5174a0b64e367e365d2e60e480b64f3d517490b"),
    (0xFC, 22, "d510a0010009d50c4a0b64e367e365d2e60f480b64f3d30de507"),
)
ECON_FORM_TITLES = (
    (0x1D0, 0x801C0162, b"Sample Setup\0", "3efc4a0b64e3d32ae501430b6453d229e515420b64e3d5284a0b"),
    (0x188, 0x801C0F98, b"Trigger Setup\0", "3efc4a0b64e3d21ce501420b6453d31be515430b64e3d51a4a0b"),
)


def discover_econ_form_parents(rom: bytes, abi: NativeABI) -> list[tuple[int, int]]:
    """Return original (parent PR, stack offset) pairs for verified form rows."""
    helper = discover_econ_sites(rom, abi)[0].entry
    result = []
    for offset, before, load, signature in ECON_FORM_PARENTS:
        try:
            parent = locate(rom, bytes.fromhex(signature)) + before
            if read_literal(rom, parent + load) != helper:
                continue
        except ValueError:
            continue
        result.append((BASE + parent, offset))
        if offset == 0x15C:
            for delta, before, row in ECON_GRAPH_ROWS:
                pos = parent + delta
                if rom[pos - before : pos + 4] == bytes.fromhex(row):
                    result.append((BASE + pos, offset))
    return result


def bind_econ_form_context(
    rom: bytes, abi: NativeABI, locale: Path = LOCALE
) -> tuple[list[ContextRule], list[ContextGuard]]:
    """Port the shared translated labels to verified native generated rows."""
    parents = discover_econ_form_parents(rom, abi) + discover_econ_probe_parents(rom, abi)
    source = load_context(locale / "context.tsv")
    prefixes = (
        b" CH ",
        b" SONIC :",
        b" Mic   :",
        b"Range:",
        b" Mode      :",
        b" Interval  :",
        b" Number    :",
        b" Warm-up",
        b" FFT Graph :",
        b" Source   :",
        b" Timer    :",
        b" Threshold:",
        b"  Unit    :",
        b" Edge     :",
        b"Graph Func  :",
        b"Coord       :",
        b"Econ Axes   :",
        b"Real Scroll :",
        b" Gph",
        b"      [Voltage]",
        b" Slope    :",
        b" Intercept:",
        b" Unit Name:",
        b" Warm-up  :",
    )
    titles = (
        b"Channel Setup\0",
        b"Graph Setup\0",
        b"Mode:Graph Analysis\0",
        b"100~999Lum Int\0",
        b"Open to Open\0",
    )
    catalog = [
        r
        for r in source
        if r.caller == 0x800CEEBC
        and r.x == 0
        and r.bound == 21
        and (r.pattern in titles or r.pattern.startswith(prefixes) or r.duration_layout)
    ]
    # Exact values and numeric-unit/duration layouts must precede the
    # prefix-only fallback. The numeric fields remain native pixels.
    catalog.sort(key=lambda r: r.pattern.endswith(b"\x02"))
    rules: list[ContextRule] = []
    guards: list[ContextGuard] = []
    for site in discover_econ_sites(rom, abi)[:2]:
        if parents:
            rules.extend(replace(r, caller=site.caller, econ_origin=0x800CEEBC) for r in catalog)
            guards.extend(
                ContextGuard(site.caller, ECON_FORM_SOURCE, left=parent, value=offset)
                for parent, offset in parents
            )
    for offset, original, pattern, signature in ECON_FORM_TITLES:
        try:
            parent = locate(rom, bytes.fromhex(signature)) + 22
            if read_literal(rom, parent - 8) != BASE + abi.grid + 0x12E:
                continue
        except ValueError:
            continue
        rule = next(r for r in source if r.caller == original and r.pattern == pattern)
        rules.append(replace(rule, caller=BASE + parent))
        guards.append(ContextGuard(BASE + parent, offset))
    return rules, guards


def combine_econ_context(
    rom: bytes, abi: NativeABI, locale: Path = LOCALE
) -> tuple[list[ContextRule], list[ContextGuard]]:
    rules, guards = bind_econ_context(rom, abi, locale)
    forms, form_guards = bind_econ_form_context(rom, abi, locale)
    dynamic = {g.caller for g in form_guards if g.source == ECON_FORM_SOURCE}
    guards = [replace(g, source=ECON_FORM_SOURCE) if g.caller in dynamic else g for g in guards]
    # Existing ROM-pointer rows share the same dispatch entry. Preserve
    # their exact behavior; avoid duplicate patterns when forms overlap.
    keys = {(r.caller, r.pattern, r.x, r.bound) for r in forms}
    rules = forms + [r for r in rules if (r.caller, r.pattern, r.x, r.bound) not in keys]
    extra, extra_guards = bind_econ_extra_context(rom, abi, locale)
    return rules + extra, guards + form_guards + extra_guards


# These complete row layouts use the same native argument order in the eight
# reviewed SH3 builds. Only PC-relative literal displacements are relocated.
ECON_LIST_HEADER = bytes.fromhex(
    "d81ce501480b6453dc1b902300fe880189078802890a8803890d880b8910a0350009d4164c0be515a00ee331d4144c0be515a009e332d4134c0be515a004e332d4114c0be515"
)
ECON_LIST_EMPTY = bytes.fromhex(
    "da2c6e53db2cdd2d60ed88048b1ae504480be401904800fe880189078802890888038906880b8907a0120009e515a00564b3e515a00264a3e51564d34c0b0009"
)
ECON_CONVERTER_ENTRY = bytes.fromhex(
    "dd232f864f227fac1f421f531f61e5014d0b6453dc1fd4204c0be515e5024d0be401d81ed41e480b1f44e5024d0be40ad41ce5154c0b2f42e5054d0be4016ef3d51a7e14d918490b64e3db1950a1880489058803893088028931a0330009d515"
)
ECON_CONVERTER_ROWS = bytes.fromhex(
    "d55aa0040009d55aa0010009d5594b0b64e3e5154c0b64e3d557490b64e3e5064d0be40150a28806890388058904a0060009d552a0040009d551a0010009d54d4b0b64e3e5154c0b64e3e5074d0be40150a3880089058808890688098907a00b0009d548a0040009d547a0010009d547490b64e3a0030009d53e4b0b64e3e5154c0b64e3"
)
ECON_PROBE_ENTRY = bytes.fromhex(
    "2fe6e301901f6e432fd62fc62fb62fa62f962f864f223f0cdd1360631f7188062f328f366953"
)
ECON_PROBE_ROWS = bytes.fromhex(
    "67c3e60265e34d0b64f3e600d74765e34d0b64f3d546480b64c365c3d3456493430b742467c3e60465e34d0b64f3d542480b64c3d23f65c36493420b743067c3e60565e34d0b64f3d53c480b64b3659375134a0b64b3e615d33965c3430b64b367c3e60665e34d0b64f3d536480b64b3d235e60a65f37508420b549865f375084a0b64b3d5314a0b64b3e615d32c65c3430b64b367c3e60765e34d0b64f3"
)
ECON_PROBE_EDIT = bytes.fromhex(
    "60e3880289098804890a8805890b8806890c8807890da0110009d71ea00a0009d71ea0070009d71da0040009d71da0010009d71ce60065e34d0b64f3"
)
ECON_CONFIRM_ENTRY = bytes.fromhex(
    "2fa62f962f864f22d30d7ffc2f42430be405d80cd90cda0ddb0ddc0edd0ede0fd30f430b"
)
ECON_CONFIRM_ROWS = bytes.fromhex(
    "e5024d0be404d4414e0b0009e5034d0be405d43fa0100009e5024d0be404d43d4e0b0009e5034d0be405d43ba0040009e5034d0be408d4394e0b0009e5054d0be407d4374e0b0009e5064d0be407d4354e0b0009"
)
ECON_MEMORY_NUMBER = bytes.fromhex(
    "dd47e80ede47eb01ec02d347430be40360f28801890f8804891c8805892a880689388807894c880a896088098b01a0970009a0a60009e5034e0be405d43b4d0b0009e5054e0be407d4394d0b0009"
)
ECON_SAMPLE_ENTRY = bytes.fromhex("2fe6e5012fd62fc62fb64f222f46dd584d0b6453de57d4584e0be515db57")
ECON_SAMPLE_PROMPT = bytes.fromhex("e5074d0be406e515d4134e0b0009")

ECON_CONFIRM_CHOICES = bytes.fromhex(
    "e5024d0be404a01964b3e5024d0be4044e0b64b3e5034d0be406d465a06e0009e5024d0be4044e0b64b3e5034d0be406a064"
    "64a3e5024d0be404d45e4e0b0009e5034d0be409a05964c3e5024d0be404d4594e0b0009e5034d0be409a04e64c3e5024d0b"
    "e404d4554e0b0009e5034d0be406d453a0420009e5024d0be4044e0b6493e5034d0be409a03864c3e5024d0be404d44c4e0b"
    "0009e5034d0be406d44aa02c0009e5024d0be4044e0b6493e5034d0be406a02264a3e5034d0be407d443a01c0009"
)
ECON_NOTICE_ENTRY = bytes.fromhex(
    "2fe62fd62fc62fb64f222f46d309430be405db09dc09dd0ade0a60f270fee12130128b01a170000940006103c706001d0023"
    "0009"
)
ECON_NOTICE_NAMES = bytes.fromhex(
    "4c0be403e5044d0be405d4a2a13500094c0be404e5034d0be404d49f4e0b0009e5044d0be407d49da12700094c0be404e503"
    "4d0be404d4984e0b0009e5044d0be405d497a11900094c0be404e5034d0be404d4944e0b0009e5044d0be409d492a10b0009"
)
ECON_NOTICE_CHANNEL = bytes.fromhex(
    "4c0be404e5034d0be4044e0b64b3e5054d0be404d439a02600094c0be404e5034d0be4044e0b64b3e5054d0be404d433a019"
    "00094c0be404e5034d0be4044e0b64b3e5054d0be403d42ea00c00094c0be404e5034d0be404d42b4e0b0009e5044d0be407"
    "d4294e0b0009"
)
ECON_SAMPLE_STATUS = bytes.fromhex(
    "e5034d0be404d4484e0be515e506a0296453e5034d0be407d4444e0be515e506a0206453e5034d0be404d4414e0be515e504"
    "4d0be405d43f4e0be515e506a0116453e5034d0be406d43b4e0be515e506a0086453e5034d0be406d4384e0be515e506e406"
    "4d0b0009e515a04464c3"
)


def econ_local_site(rom: bytes, shape: bytes) -> int | None:
    pattern = b"".join(
        re.escape(shape[i : i + 1]) + b"." if shape[i] >> 4 == 13 else re.escape(shape[i : i + 2])
        for i in range(0, len(shape), 2)
    )
    sites = [
        m.start()
        for m in re.compile(pattern, re.S).finditer(rom, OS_START, OS_END)
        if not m.start() % 2
    ]
    return sites[0] if len(sites) == 1 else None


def econ_literal_text(rom: bytes, load: int, expected: bytes) -> int:
    ptr = read_literal(rom, load)
    pos = ptr - BASE
    if not OS_START <= pos <= OS_END - len(expected) or rom[pos : pos + len(expected)] != expected:
        raise ValueError("Unverified E-CON row source")
    return ptr


def discover_econ_probe_parents(rom: bytes, abi: NativeABI) -> list[tuple[int, int]]:
    entry = econ_local_site(rom, ECON_PROBE_ENTRY)
    start = econ_local_site(rom, ECON_PROBE_ROWS)
    if entry is None or start is None or start - entry != 0x154:
        return []
    try:
        if read_literal(rom, entry + 0x18) != discover_econ_sites(rom, abi)[0].entry:
            return []
        for delta, label in (
            (0x14, b" Slope    :\0"),
            (0x2E, b" Intercept:\0"),
            (0x48, b" Unit Name:\0"),
            (0x6A, b" Warm-up  :\0"),
            (0x84, b"sec\0"),
        ):
            econ_literal_text(rom, start + delta, label)
    except ValueError:
        return []
    return [(BASE + start + delta, 0x84) for delta in (0x2E, 0x48, 0x6A, 0x9E)]


def bind_econ_extra_context(
    rom: bytes, abi: NativeABI, locale: Path = LOCALE
) -> tuple[list[ContextRule], list[ContextGuard]]:
    """Bind the native setup/probe directory, converter, and fixed prompts."""
    if abi.architecture != "sh3":
        return [], []
    source = load_context(locale / "context.tsv")
    rules: list[ContextRule] = []
    guards: list[ContextGuard] = []

    def shared(caller: int, original: int, pattern: bytes) -> None:
        rule = next(r for r in source if r.caller == original and r.pattern == pattern)
        rules.append(replace(rule, caller=BASE + caller))

    def fixed(
        caller: int, load: int, original: int, pattern: bytes, multiple: bool = False
    ) -> None:
        ptr = econ_literal_text(rom, load, pattern)
        shared(caller, original, pattern)
        guards.append(
            ContextGuard(BASE + caller, 0, value=ptr)
            if multiple
            else ContextGuard(BASE + caller, ptr)
        )

    def notice(
        caller: int,
        load: int,
        pattern: bytes,
        x: int,
        text: str,
        *,
        bound: int = 0,
        end: int = 19,
        multiple: bool = False,
    ) -> None:
        ptr = econ_literal_text(rom, load, pattern)
        rules.append(ContextRule(BASE + caller, x, bound, x, end, pattern, text, 0, 0, ""))
        guards.append(
            ContextGuard(BASE + caller, 0, value=ptr)
            if multiple
            else ContextGuard(BASE + caller, ptr)
        )

    # Editing uses the same native form with a distinct group of immutable
    # title strings; preserve the current user-defined name and parameters.
    entry = econ_local_site(rom, ECON_PROBE_ENTRY)
    edit = econ_local_site(rom, ECON_PROBE_EDIT)
    if (
        entry is not None
        and edit is not None
        and edit - entry == 0x92
        and read_literal(rom, entry + 0x18) == discover_econ_sites(rom, abi)[0].entry
    ):
        caller = discover_econ_sites(rom, abi)[1].caller
        for offset, label, translation in (
            (0x1A, b"Edit Probe Name\0", "编辑探头名称"),
            (0x20, b"Edit Slope\0", "编辑斜率"),
            (0x26, b"Edit Intercept\0", "编辑截距"),
            (0x2C, b"Edit Unit Name\0", "编辑单位名称"),
            (0x32, b"Edit Warm-up\0", "编辑预热时间"),
        ):
            ptr = econ_literal_text(rom, edit + offset, label)
            rules.append(ContextRule(caller, 0, 21, 0, 21, label, translation, 0, 0, ""))
            guards.append(ContextGuard(caller, ECON_FORM_SOURCE, value=ptr))

    head = econ_local_site(rom, ECON_LIST_HEADER)
    empty = econ_local_site(rom, ECON_LIST_EMPTY)
    if (
        head is not None
        and empty is not None
        and empty - head == 0xB4
        and (
            read_literal(rom, head) == BASE + abi.grid - 0x34
            and read_literal(rom, head + 8) == BASE + abi.grid + 0x12E
        )
    ):
        for delta, orig, label in (
            (0x28, 0x801AAD90, b"Setup-MEM List\0"),
            (0x32, 0x801AADA2, b"Custom Probe List\0"),
            (0x3C, 0x801AADA2, b"Assign Custom Probe\0"),
            (0x46, 0x801AADAE, b"Sample Data List\0"),
        ):
            fixed(head + delta, head + delta - 6, orig, label)
        for delta, orig, label in (
            (0, 0x801AAE12, b"   No Custom Probe\0"),
            (4, 0x801AADF6, b"    No Setup-MEM\0"),
            (6, 0x801AAE1E, b"   No Sample Data\0"),
        ):
            fixed(empty + 0x40, empty + delta, orig, label, multiple=True)

    entry = econ_local_site(rom, ECON_CONVERTER_ENTRY)
    rows = econ_local_site(rom, ECON_CONVERTER_ROWS)
    if (
        entry is not None
        and rows is not None
        and rows - entry == 0xB8
        and (
            read_literal(rom, entry) == BASE + abi.grid - 0x34
            and read_literal(rom, entry + 0x14) == BASE + abi.grid + 0x12E
        )
    ):
        for load, label in (
            (entry + 0x40, b"F1:Calculator :\0"),
            (rows + 0x18, b"F2:Model Type :\0"),
            (rows + 0x62, b"F3:Calibration:None\0"),
            (rows + 0x68, b"F3:Calibration:CH 1\0"),
            (rows + 0x6E, b"F3:Zero Adjust:CH 1\0"),
        ):
            econ_literal_text(rom, load, label)
        for delta, original, patterns in (
            (0x18, 0x801B071A, (b"F1:Calculator :\x02",)),
            (0x4A, 0x801B074C, (b"F2:Model Type :\x02",)),
            (0x84, 0x801B0794, (b"F3:Calibration:None\0", b"F3:Calibration:\x02")),
        ):
            for pattern in patterns:
                shared(rows + delta, original, pattern)
            guards.append(ContextGuard(BASE + rows + delta, 0x14))
        rules.append(
            ContextRule(BASE + rows + 0x84, 0, 21, 3, 14, b"F3:Zero Adjust:\x02", "清零", 0, 0, "")
        )

    entry = econ_local_site(rom, ECON_CONFIRM_ENTRY)
    rows = econ_local_site(rom, ECON_CONFIRM_ROWS)
    if (
        entry is not None
        and rows is not None
        and rows - entry == 0x144
        and (
            read_literal(rom, entry + 0x1C) == BASE + abi.grid - 0x34
            and read_literal(rom, entry + 0x1E) == BASE + abi.grid + 0xD2
        )
    ):
        for delta, load, orig, pattern in (
            (0xC, 6, 0x801AE680, b"Initialize\0"),
            (0x3C, 0x12, 0x801AE690, b"Current Setup?\0"),
            (0x48, 0x42, 0x801AE6D8, b"Yes:[F1]\0"),
            (0x54, 0x4E, 0x801AE6E8, b"No :[F6]\0"),
        ):
            fixed(rows + delta, rows + load, orig, pattern, multiple=delta == 0x3C)

    # The second row of this native confirmation dialog has several exact
    # ROM strings and different Grid columns. Keep the selected operation
    # and native F1/F6 behavior unchanged, including on cancellation.
    choices = econ_local_site(rom, ECON_CONFIRM_CHOICES)
    if (
        entry is not None
        and rows is not None
        and choices is not None
        and rows - entry == 0x144
        and rows - choices == len(ECON_CONFIRM_CHOICES)
        and read_literal(rom, entry + 0x1C) == BASE + abi.grid - 0x34
        and read_literal(rom, entry + 0x1E) == BASE + abi.grid + 0xD2
    ):
        for delta, load, label, text in (
            (0x14, entry + 0x18, b"Delete this\0", "     删除此"),
            (0x40, entry + 0x18, b"Delete this\0", "     删除此"),
            (0x56, choices + 0x50, b"Start this\0", "     运行此"),
            (0x82, entry + 0x14, b"Overwrite this\0", "     覆盖此"),
            (0x98, choices + 0x92, b"Overwrite\0", "     覆盖"),
        ):
            notice(choices + delta, load, label, 3, text, multiple=delta == 0x40)
        notice(choices + 0x40, choices + 0x3A, b"Load this\0", 3, "     读取此", multiple=True)
        for load, label, x, text in (
            (entry + 0x1A, b"Setup-MEM?\0", 8, "配置?"),
            (choices + 0x1A, b"Custom Probe?\0", 5, " 自定义探头?"),
            (choices + 0x9E, b"this Probe?\0", 5, "   此探头?"),
        ):
            notice(rows + 0x3C, load, label, x, text, multiple=True)

    notification = econ_local_site(rom, ECON_NOTICE_ENTRY)
    names = econ_local_site(rom, ECON_NOTICE_NAMES)
    channel = econ_local_site(rom, ECON_NOTICE_CHANNEL)
    if (
        notification is not None
        and names is not None
        and channel is not None
        and names - notification == 0x8A
        and channel - notification == 0x29E
        and read_literal(rom, notification + 0x16) == BASE + abi.grid - 0x34
        and read_literal(rom, notification + 0x18) == BASE + abi.grid + 0xD2
    ):
        # Both name prompts share a second-row exit, also used by the
        # channel/sensor diagnostic. Exact pointer and column guards keep
        # unrelated messages and user-defined names native.
        for delta, load in ((0x20, 0x1A), (0x3C, 0x36)):
            notice(names + delta, names + load, b"Input\0", 3, "     请输入")
        for load, label, x, text in (
            (names + 0x26, b"Program Name\0", 6, "  程序名称"),
            (names + 0x42, b"Setup-MEM Name\0", 4, "    配置名称"),
            (channel + 0x14, b"[Channel-Sensor]\0", 3, "   [通道-传感器]"),
        ):
            notice(channel + len(ECON_NOTICE_CHANNEL), load, label, x, text, multiple=True)
        notice(channel + 0xE, notification + 0x12, b"Econ Setup ERROR\0", 3, "   采集设置错误")
        fixed(
            channel + len(ECON_NOTICE_CHANNEL),
            notification + 0x114,
            0x801AE922,
            b"Complete!\0",
            multiple=True,
        )

    # Sample interval limits share one original draw call. Only the four
    # independently checked immutable labels are localized; values are native.
    range_frame = bytes.fromhex("e5054d0be408d43b4e0b0009d53ad33b430b64a32fa6e606")
    if rom.count(range_frame, OS_START, OS_END) == 1:
        caller = locate(rom, range_frame) + 12
        for load, original, label in (
            (-70, 0x801AE1E0, b"0.2-299 sec\0"),
            (-122, 0x801AE190, b"20-500 \xe6Ksec\0"),
            (-110, 0x801AE1A0, b"20-27 \xe6Ksec\0"),
            (-6, 0x801AE1F0, b"5-240 min\0"),
        ):
            fixed(caller, caller + load, original, label, multiple=True)

    number = econ_local_site(rom, ECON_MEMORY_NUMBER)
    if (
        number is not None
        and read_literal(rom, number) == BASE + abi.grid + 0xD2
        and read_literal(rom, number + 4) == BASE + abi.grid - 0x34
    ):
        econ_literal_text(rom, number + 0x48, b"[1~99]:\0")
        fixed(number + 0x42, number + 0x3C, 0x801AD306, b"Memory Number\0")

    entry = econ_local_site(rom, ECON_SAMPLE_ENTRY)
    rows = econ_local_site(rom, ECON_SAMPLE_PROMPT)
    if (
        entry is not None
        and rows is not None
        and rows - entry == 0x150
        and (
            read_literal(rom, entry + 0xE) == BASE + abi.grid - 0x34
            and read_literal(rom, entry + 0x14) == BASE + abi.grid + 0x12E
        )
    ):
        fixed(rows + 0xE, rows + 8, 0x801AEF3E, b"Press:[EXE]\0", multiple=True)
        status = econ_local_site(rom, ECON_SAMPLE_STATUS)
        if status is not None and status - entry == 0x64:
            notice(
                status + 0xC,
                status + 6,
                b"Setting EA-200...\0",
                3,
                "配置 EA-200...",
                bound=21,
                end=21,
            )
            notice(
                rows + 0xE,
                entry + 0x30,
                b"Cancel:[AC]\0",
                5,
                "取消:[AC]",
                bound=21,
                end=21,
                multiple=True,
            )
    return rules, guards


# The original exception dispatcher uses a 50/52-row table of error numbers
# and three native message IDs, followed by the standard EXIT prompt. Only
# the exact English resource rows below may be repainted; the resource table,
# error numbers, expression input and native key loop remain untouched.
ERROR_BUFFER = 0x20
ERROR_PREFIX = bytes.fromhex("2fe62fd62fc62fb62fa62f966943d2344f22d3347fa861f37104430be0022998")
ERROR_LOCALS = bytes.fromhex("dc2ee5024c0be401db2d6ef3dd2d6093881b8f227e20")
ERROR_ROWS = bytes.fromhex(
    "4b0b54a14d0b6403e5034c0be40165e34b0b54a24d0b6403e5044c0be40165e34b0b54a3"
)
ERROR_LAST = bytes.fromhex("64e34d0b0009e5054c0be40165e34b0be4014d0b6403")
ERROR_TEXT = {
    b"Break": "中断",
    b"Syntax ERROR": "语法错误",
    b"Ma ERROR": "数学错误",
    b"Memory ERROR": "内存错误",
    b"Go ERROR": "跳转错误",
    b"Nesting ERROR": "嵌套错误",
    b"Stack ERROR": "堆栈错误",
    b"Argument ERROR": "参数错误",
    b"Dimension ERROR": "维数错误",
    b"Com ERROR": "通信错误",
    b"Transmit ERROR": "发送错误",
    b"Receive ERROR": "接收错误",
    b"Memory Full": "内存已满",
    b"Undefined": "未定义",
    b"Overflow ERROR": "溢出错误",
    b"Domain ERROR": "定义域错误",
    b"Non-Real ERROR": "非实数错误",
    b"No Solution": "无解",
    b"Mismatch": "不匹配",
    b"No Variable": "无变量",
    b"Not Found": "未找到",
    b"Application ERROR": "应用错误",
    b"System ERROR": "系统错误",
    b"Already Exists": "已存在",
    b"Complex Number": "复数",
    b"In List": "位于列表中",
    b"In Matrix": "位于矩阵中",
    b"In Data": "位于数据中",
    b"In Vector": "位于向量中",
    b"In Matrix or": "位于矩阵或",
    b"Vector": "向量中",
    b"Range ERROR": "范围错误",
    b"Time Out": "超时",
    b"Condition ERROR": "条件错误",
    b"Circular ERROR": "循环引用错误",
    b"No Real Roots": "无实根",
    b"Version ERROR": "版本错误",
    b"Card ERROR": "存储卡错误",
    b"Invalid Card": "无效存储卡",
    b"No Card": "无存储卡",
    b"SD Card Full": "SD卡已满",
    b"Storage Memory": "存储区",
    b"Full": "已满",
    b"Data ERROR": "数据错误",
    b"Invalid file name": "无效的文件名",
    b"or folder name.": "或文件夹名",
    b"Data is protected": "数据受保护",
    b"Too Many Data": "数据量过多",
    b"Too Much Data": "数据量过多",
    b"Conversion ERROR": "转换错误",
    b"Can't Simplify": "无法化简",
    b"Invalid Data Size": "数据大小无效",
    b"Invalid": "无效的",
    b"Data Number": "数据数量",
    b"Card is protected": "存储卡受保护",
    b"Can't Solve!": "无法求解!",
    b"Adjust initial": "更改初始值",
    b"value or bounds.": "或上下限.",
    b"Then try again.": "请重试.",
    b"Press:[EXIT]": "按[EXIT]键",
}


@dataclass(frozen=True)
class ErrorRow:
    rule: ContextRule
    message_id: int
    getter: int
    grid: int


def discover_error_rows(rom: bytes, abi: NativeABI) -> list[ErrorRow]:
    """Bind only the original exception dialog's verified native frame and table."""
    if abi.architecture != "sh3" or discover_abi(rom) != abi:
        raise ValueError("Expected audited SH3 grid ABI")
    start = locate(rom, ERROR_PREFIX)
    for delta, code in ((0x3A, ERROR_LOCALS), (0xAA, ERROR_ROWS), (0x15E, ERROR_LAST)):
        if rom[start + delta : start + delta + len(code)] != code:
            raise ValueError("Unverified SH3 error dialog row instructions")
    if (
        read_literal(rom, start + 0x3A) != BASE + abi.grid - 0x34
        or read_literal(rom, start + 0x46) != BASE + abi.grid + 0xD2
    ):
        raise ValueError("Unverified SH3 error dialog display target")
    getter = read_literal(rom, start + 0x42)
    if not BASE + OS_START <= getter <= BASE + OS_END - 72:
        raise ValueError("SH3 error message getter outside OS")
    # Early and late variants use different native copy implementations.
    # Match every non-relocatable instruction in the complete getter.
    getter_words = struct.unpack_from(">36H", rom, getter - BASE)
    shape = tuple(w & 0xFF00 if w >> 12 == 13 else w for w in getter_words)
    shapes = (
        "2fe66e53d3004f227ff81f41430b65f320088914d300430b64f2e23030278b05d500d100410b64e3a004000965f2d300430b64e360e37f084f26000b6ef6e0007f084f26000b6ef6",
        "2fe66e532fd64f22dd007ff8d5001f414d0b64e3d30065f3430b54f12008890ed300430b64f2e23030278f0364e3d500a001000965f24d0b0009a00160e3e0007f084f266df6000b",
    )
    if shape not in tuple(
        tuple(w for (w,) in struct.iter_unpack(">H", bytes.fromhex(s))) for s in shapes
    ):
        raise ValueError("Unverified SH3 error message getter")
    table_code = rom[start + 0x94 : start + 0xAA]
    if table_code not in (
        bytes.fromhex("d21b420be404d41ae632e5006a43634233908b3065e3"),
        bytes.fromhex("d21b420be404d41ae634e5006a43634233908b3065e3"),
    ):
        raise ValueError("Unverified SH3 error message table loop")
    table = read_literal(rom, start + 0x9A) - BASE
    count = table_code[9]  # immediate bound of the original table loop
    if not OS_START <= table <= OS_END - count * 16 or table % 4:
        raise ValueError("SH3 error table outside OS")
    messages = english_table(discover_tables(rom), "message").entries
    rows: list[ErrorRow] = []
    seen: set[tuple[int, bytes]] = set()

    def bind(delta: int, message_id: int) -> None:
        if not 0 < message_id < len(messages) or messages[message_id] is None:
            raise ValueError("Invalid SH3 error message ID")
        pattern = messages[message_id]
        assert pattern is not None
        if not pattern.startswith(b"\xf9\xc9\xf9\xc9") or not pattern.endswith(b"\0"):
            return
        body = pattern[4:-1]
        text = ERROR_TEXT.get(body.strip(b" "))
        if text is None or not all(32 <= ch <= 126 for ch in body):
            return
        caller = BASE + start + delta
        if (caller, pattern) in seen:
            return
        # Keep the two original padding tokens and avoid repainting beyond
        # the native string's field (including short old-version messages).
        end = 2 + len(body)
        if end > 19 or text_width(text) > (end - 2) * 6:
            return
        seen.add((caller, pattern))
        rows.append(
            ErrorRow(
                portable_context_label(ContextRule(caller, 0, 0, 2, end, pattern, text, 0, 0, "")),
                message_id,
                getter,
                BASE + abi.grid,
            )
        )

    codes: set[int] = set()
    for i in range(count):
        error, *ids = struct.unpack_from(">4I", rom, table + i * 16)
        if error in codes or not 0 < error < 256:
            raise ValueError("Invalid or duplicate SH3 error number")
        codes.add(error)
        for delta, message_id in zip((0xB2, 0xC2, 0x164), ids, strict=True):
            bind(delta, message_id)
    # The four-row solver error is a separate branch of the same function.
    solver = bytes.fromhex(
        "943c4b0b65e34d0b6403e5034c0be40194354b0b65e34d0b6403e5044c0be401942e4b0b65e34d0b6403e5054c0be40194274b0b65e34d0b6403"
    )
    if rom[start + 0x56 : start + 0x56 + len(solver)] == solver:
        for i in range(4):
            pos = start + 0x56 + i * 16
            address = pos + 4 + 2 * rom[pos + 1]
            message_id = int.from_bytes(rom[address : address + 2], "big")
            if message_id != 147 + i:
                raise ValueError("SH3 solver message literal differs")
            bind(0x60 + 16 * i, message_id)
    bind(0x174, 1)
    if not rows:
        raise ValueError("No reviewed SH3 error messages")
    return rows


# Native STAT dialogs: graph configuration, graph selection and calculation
# settings. Each group has its own verified R14 = SP + immediate buffer.
# The original caller assembles the complete row in that buffer; only label
# pixels (and explicitly reviewed enumeration values) may be repainted.
STAT_STACK_BASE = 1  # reserved encoding for the aligned SP+0 buffer
STAT_INFERENCE_BUFFER = 0x98
STAT_BUFFERS = (0x44, 0x18, 0x64, 0x3C, 0x3C, STAT_STACK_BASE, STAT_INFERENCE_BUFFER, 4, 0x68, 0x50)
STAT_FRAMES = (
    bytes.fromhex("6b532fa62f962f864f22da377f88d5376ef32f427e441f710dfe1f324a0b64e3e60ad334"),
    bytes.fromhex("d513d314430be400d214420be400d8136ef3dc13eb016ab37e18a0756db3ff60008000a0"),
    bytes.fromhex("6143721071141f296343d8386cf3dd396ef31f1a6243db3625587318721c1f3361431f24"),
    bytes.fromhex("6c732fb62fa62f962f864f227f90d9256ef32f520bfe903a2bb8da230dfe1f318d147e3c"),
    bytes.fromhex("6c732fb62fa62f962f864f227f90d9316ef32f520afe905d2aa8db2f0dfe1f318d147e3c"),
)
# Delta from each frame anchor; native instruction bytes before/after PR;
# PC-relative target load (relative to PR), reverse flag and row family.
STAT_CALLS = (
    (0, 0x4C, "e515d22e420b64e3904903fe23388907", -6, True, "title"),
    (0, 0x64, "e515d229420b64e32dd88d0364e3d527", -6, False, "title"),
    (0, 0x94, "e515d31c430b64e3902502fe22288907", -6, True, "type"),
    (0, 0xAC, "e515d217420b64e3901b04fe60438806", -6, False, "type"),
    (0, 0x196, "d211e515420b64e3901500fe88068b08", -8, True, "x"),
    (0, 0x1E2, "d227e515420b64e3d426d0272f029046", -8, False, "x"),
    (0, 0x328, "e515d211420b64e3901400fe88028909", -6, True, "y"),
    (0, 0x3B4, "e515d31c430b64e3903400fe8802890b", -6, False, "y"),
    (0, 0x48E, "d21fe515420b64e3902d03fe2338890e", -8, True, "frequency"),
    (0, 0x4B4, "e515d216420b64e3901b00fe8802890b", -6, False, "frequency"),
    (0, 0x538, "e515d33b430b64e3906a02fe2228890b", -6, True, "mark"),
    (0, 0x558, "e515d334430b64e3e507d230420be401", -6, False, "mark"),
    (1, 0xDA, "d209e515420b64e3a0140009", -8, True, "select"),
    (1, 0x106, "d238e515420b64e37d01e3033d378bab", -8, False, "select"),
    (2, 0x226, "d30ae515430b64e3d4094b0b65e3a015", -8, True, "calc"),
    (2, 0x25A, "d33be515430b64e362f2e30772013237", -8, False, "calc"),
    (3, 0x72, "d20be515420b64e32bb88903e2041f21", -8, True, "pie_data"),
    (3, 0xC2, "d364e515430b64e32bb889132dd88920", -8, False, "pie_data"),
    (3, 0x122, "d252e515420b64e32bb88903e2051f21", -8, True, "pie_display"),
    (3, 0x140, "e515d344430b64e32bb88911d549490b", -6, False, "pie_display"),
    (3, 0x1A2, "d232e515420b64e32bb88901a001e40e", -8, True, "pie_store"),
    (3, 0x1BC, "e515d225420b64e32bb8d42d89182cc8", -6, False, "pie_store"),
    (3, 0x210, "e515d216420b64e3e3062bb88d081f31", -6, True, "sheet_pie_store"),
    (3, 0x228, "e515d20a420b64e3e507d30d430be401", -6, False, "sheet_pie_store"),
    (4, 0x88, "e515d21b420b64e32aa88903e2041f21", -6, True, "bar1"),
    (4, 0xA6, "d315e515430b64e32aa889292dd88939", -8, False, "bar1"),
    (4, 0x138, "e515d254420b64e32aa88903e2071f21", -6, True, "bar2"),
    (4, 0x156, "d34ee515430b64e32aa889132dd88923", -8, False, "bar2"),
    (4, 0x1BC, "e515d233420b64e32aa88903e2081f21", -6, True, "bar3"),
    (4, 0x1DA, "d32de515430b64e32aa889132dd88920", -8, False, "bar3"),
    (4, 0x23A, "d214e515420b64e32aa88903e2091f21", -8, True, "bar_style"),
    (4, 0x258, "e515d30d430b64e3d513490b64e32aa8", -6, False, "bar_style"),
    (4, 0x2CA, "d244e515420b64e3907a03fe23388909", -8, True, "sheet_bar_style"),
    (4, 0x2E6, "d33ee515430b64e350f17f704f2668f6", -8, False, "sheet_bar_style"),
)
STAT_TYPE_NAMES = bytes.fromhex(
    "536361747465720078794c696e650048697374004d6564426f78004e2d446973740042726f6b656e004c696e656172004d65642d4d65640051756164004375626963005175617274004c6f67004578702861e6aa655e62782900506f77657200"
)
STAT_TYPE_EXTRA = b"NPPlot\0Sinusoidal\0SinReg\0Logistic\0LogisticReg\0Pie\0Bar\0"


@dataclass(frozen=True)
class StatSite:
    caller: int
    start: int
    buffer: int
    mode: int
    family: str
    bound: int = 21


# The TEST/INTR/DIST input screens share the same message-ID title helper
# and the same normal/reverse native form drawing pair. The title is copied
# by the original message getter into SP+0; fields are built at SP+0x98.
INFERENCE_TITLE = bytes.fromhex(
    "2fe6e5292fd6ee004f227fccdd3863e34308430033dc6232324089027e013e528bf5e501d233420b645365f3d33264e3"
    "4408440034dc430b54416403d22f420be5157f344f266df6000b6ef6"
)
INFERENCE_FORM = bytes.fromhex(
    "907765f304fe75649074624301fe4400342c4408d23b420b341c6503946bd33a430b34fc906502fe9066720103fe6132"
    "32108b029061e2010f26905fd33305fe430be401905802fe905903fe622263329054323803fe720173ff32308b06e514"
    "9449d22b420b34fca00500099443e514d228420b34fc9041d32405fe430be415"
)
# Exact local table of the original form vocabulary, not a ROM fingerprint.
INFERENCE_FIELDS = bytes.fromhex(
    "44617461202020203a0000004e756d747269616c3a0000004c6f7765722020203a00000055707065722020203a000000"
    "6e3a6466202020203a000000643a6466202020203a00000064662020202020203a00000041726561202020203a000000"
    "432d4c6576656c203a000000506f6f6c656420203a00000078202020202020203a00000078312020202020203a000000"
    "78322020202020203a00000078782020202020203a0000006e202020202020203a0000006e312020202020203a000000"
    "6e322020202020203a000000e651202020202020203a0000e651312020202020203a0000e651322020202020203a0000"
    "c2202020202020203a000000c2312020202020203a000000c2322020202020203a000000446570656e646e743a000000"
    "486f77204d616e793a000000466163746f7220413a000000466163746f7220423a000000496e7465726163743a000000"
    "4c697374202020203a0000004c697374283129203a0000004c697374283229203a000000584c6973742020203a000000"
    "594c6973742020203a00000046726571202020203a00000046726571283129203a00000046726571283229203a000000"
    "73782020202020203a00000073783120202020203a00000073783220202020203a0000004f627365727665643a000000"
    "45787065637465643a000000e641202620e6502020203a0020000000e64b302020202020203a0000e64b312020202020"
    "203a0000e64b202020202020203a000050726f70202020203a00000070312020202020203a0000007030202020202020"
    "3a00000070202020202020203a00000053617665205265733a00000045786563757465005461696c202020203a000000"
    "4d202020202020203a0000004e202020202020203a0000004c2e4c69737420203a000000552e4c69737420203a000000"
    "434e5452422020203a000000"
)


@dataclass(frozen=True)
class InferenceTitle:
    code: int
    message_id: int
    pattern: bytes
    entry: int
    caller: int


def discover_inference_titles(rom: bytes, abi: NativeABI) -> list[InferenceTitle]:
    entry = locate(rom, INFERENCE_TITLE)
    if (
        read_literal(rom, entry + 0x24) != BASE + abi.grid - 0x34
        or read_literal(rom, entry + 0x3C) != BASE + abi.grid + 0x12E
        or read_literal(rom, entry + 0x2C) != discover_error_rows(rom, abi)[0].getter
    ):
        raise ValueError("Unverified SH3 STAT title targets")
    table = read_literal(rom, entry + 0xC) - BASE
    count = INFERENCE_TITLE[3]  # mov #41,r5, original native table bound
    if not OS_START <= table <= OS_END - 8 * count or table % 4:
        raise ValueError("SH3 STAT title table outside OS")
    messages = english_table(discover_tables(rom), "message").entries
    titles = []
    seen: set[int] = set()
    for code, mid in struct.iter_unpack(">II", rom[table : table + 8 * count]):
        if code in seen or not 0 < code < 256 or not 0 < mid < len(messages):
            raise ValueError("Invalid SH3 STAT title table")
        pattern = messages[mid]
        if pattern is None or not pattern.endswith(b"\0"):
            raise ValueError("Invalid SH3 STAT title message")
        seen.add(code)
        titles.append(InferenceTitle(code, mid, pattern, BASE + entry, BASE + entry + 0x42))
    return titles


def inference_sites(rom: bytes, abi: NativeABI) -> list[StatSite]:
    titles = discover_inference_titles(rom, abi)
    form = locate(rom, INFERENCE_FORM)
    locate(rom, INFERENCE_FIELDS)
    # Each form call loads the same SP-relative buffer offset from a native
    # PC-relative halfword literal. Verify that value as well as the target.
    sites = [StatSite(titles[0].caller, titles[0].entry, 0, 1, "inference_title")]
    for delta, load, reverse in ((0x68, -8, True), (0x76, -10, False)):
        pos = form + delta
        # The ordinary branch's literal load immediately precedes MOV #20,R5.
        literal = pos + load
        if rom[literal] >> 4 != 9 or (rom[literal] & 15) != 4:
            raise ValueError("Unverified SH3 STAT form offset instruction")
        addr = literal + 4 + 2 * rom[literal + 1]
        if int.from_bytes(rom[addr : addr + 2], "big") != STAT_INFERENCE_BUFFER or read_literal(
            rom, pos - 6
        ) != BASE + abi.grid + (0x13E if reverse else 0x12E):
            raise ValueError("Unverified SH3 STAT form target or buffer")
        sites.append(
            StatSite(
                BASE + pos,
                BASE + pos - 10,
                STAT_INFERENCE_BUFFER,
                11 if reverse else 1,
                "inference_fields",
                20,
            )
        )
    return sites


def bind_inference_rules(rom: bytes, abi: NativeABI, locale: Path) -> dict[str, list[ContextRule]]:
    catalog = load_context(locale / "context.tsv")
    title_sources = {t.pattern for t in discover_inference_titles(rom, abi)}
    title_rules = [r for r in catalog if r.caller == 0x8006EECA and r.pattern in title_sources]
    if not title_rules:
        raise ValueError("No reviewed SH3 STAT title")
    # Reuse the exact reviewed SH4A form entries, but narrow its generic
    # List/Freq prefixes to the real eight-cell SH3 label plus colon.
    fields = []
    for rule in catalog:
        if rule.caller != 0x8006F884:
            continue
        if rule.pattern in (b"List\x02", b"Freq\x02"):
            rule = replace(rule, pattern=rule.pattern[:-1] + b"    :\x02", end=8)
        if rule.pattern == b"Execute              \0" or any(
            label and rule.pattern.startswith(label)
            for label in INFERENCE_FIELDS.split(b"\0")
            if label.endswith(b":")
        ):
            fields.append(rule)
    # Portable-only additions are shared with the verified SH4A inference
    # caller. In particular, exact Pooled values precede the label-only
    # fallback so an unknown value is never rewritten as a boolean.
    for rule in load_context(locale / "context-portable.tsv"):
        if rule.caller != 0x8006F884:
            continue
        if not any(
            label.endswith(b":") and rule.pattern.startswith(label)
            for label in INFERENCE_FIELDS.split(b"\0")
        ):
            raise ValueError("Missing SH3 STAT form field")
        fields.append(rule)
    fields.sort(key=lambda r: r.pattern.endswith(b"\x02"))
    return {"inference_title": title_rules, "inference_fields": fields}


# STAT result viewer title, native row frames and first regression headers.
RESULT_TITLE = bytes.fromhex(
    "2fe6e501d30d2fd62fc62fb64f227fc82f42430b6453e604dc096ef360f2e506dd08e4057e0470f7e112301289674000"
    "6103c705001d00230009"
)
RESULT_TITLE_BODY = bytes.fromhex(
    "005800680070007800800088009000a000a800b000420032005000c400c400c400600098d330430b00096b03944c7b0d"
    "a03a65e3d32c430b00096b039445a03365e3eb109442a02f65e36b53943fa02b65e36b53943ca02765e3eb039439a023"
    "65e36b539436a01f65e3eb079433a01b65e3eb089430a01765e36b43942da01365e36b43942aa00f65e36b439427a00b"
    "65e36b439424a00765e36b639421a00365e36b63941e65e34c0b000964034d0be515a0010009eb0060b37f384f266bf6"
    "6cf66df6000b6ef6"
)
RESULT_ONE_FRAME = bytes.fromhex(
    "2fe66253908d72ff2fd62fc62fb62fa62f96ea022f864f223f0c2f42d4426343733c61431f3b71401f2363531f1a6243"
    "73fe72441f3261431f2771481f156343d83a6cf3dd3b6ef3d9396253732c72f31f3161431f296343713073341f1c75fb"
    "1f347c341f567e6874381f48"
)
RESULT_TWO_FRAME = bytes.fromhex(
    "75fb90972fd62fc62fb62fa6eb022f962f864f22e80fd9493f0c2f426cf3d4467c1c634373401f316243724461431f23"
    "63437148734c1f151f341f566ef3dd4074501f427e5055f16552"
)
REGRESSION_FRAME = bytes.fromhex(
    "2fc62fb62fa62f966a43de1d2f864f227fc82f52e5014e0b6453d91d60a3db1d68f3dc1a8809dd1c8d22780488198936"
    "880e893c880f8942881a89488810894e880a8957880b8b01a080000988128b01a09d0009880c8b01a0ca000988118b01"
    "a1070009880d8b01a12f0009a1990009"
)
RESULT_TYPES = (
    (9, 227),
    (10, 228),
    (11, 229),
    (12, 230),
    (13, 231),
    (14, 232),
    (15, 233),
    (16, 234),
    (17, 235),
    (18, 236),
    (19, 226),
    (20, 224),
    (21, 225),
    (25, 804),
    (26, 805),
)
# Offsets from the original regression frame, with the exact native message ID.
REGRESSION_HEADERS = (
    (0x70, 227),
    (0x9E, 804),
    (0xAE, 232),
    (0xBE, 233),
    (0xCE, 805),
    (0xDE, 234),
    (0xF4, 228),
    (0x14C, 229),
    (0x18E, 236),
    (0x1F0, 230),
    (0x272, 235),
    (0x2CA, 231),
)


@dataclass(frozen=True)
class ResultTitle:
    site: StatSite
    message_id: int
    pattern: bytes
    code: int | None


def result_titles(rom: bytes, abi: NativeABI) -> list[ResultTitle]:
    """Verify the native scrolling title helper and each initial regression title."""
    entry = locate(rom, RESULT_TITLE)
    getter = discover_error_rows(rom, abi)[0].getter
    grid = BASE + abi.grid + 0x12E
    if (
        rom[entry + 0x48 : entry + 0x48 + len(RESULT_TITLE_BODY)] != RESULT_TITLE_BODY
        or read_literal(rom, entry + 4) != BASE + abi.grid - 0x34
        or read_literal(rom, entry + 0x18) != getter
        or read_literal(rom, entry + 0x20) != grid
    ):
        raise ValueError("Unverified SH3 STAT result title helper")
    # The BRAF table leads to the original message ID loads. Read and check
    # each halfword rather than assuming absolute offsets or IDs from a ROM name.
    messages = english_table(discover_tables(rom), "message").entries
    titles: list[ResultTitle] = []
    for code, expected in RESULT_TYPES:
        offset = entry + 0x48 + 2 * (code - 9)
        branch = entry + 0x3A + int.from_bytes(rom[offset : offset + 2], "big")
        loads = [pos for pos in range(branch, branch + 16, 2) if rom[pos] == 0x94]
        if not loads:
            raise ValueError("Missing SH3 STAT result message ID")
        pos = loads[0]
        literal = pos + 4 + 2 * rom[pos + 1]
        mid = int.from_bytes(rom[literal : literal + 2], "big")
        pattern = messages[mid] if mid < len(messages) else None
        if mid != expected or pattern is None or not pattern.endswith(b"\0"):
            raise ValueError("Unverified SH3 STAT result message")
        site = StatSite(BASE + entry + 0xFA, BASE + entry, 4, 1, "result_title")
        titles.append(ResultTitle(site, mid, pattern, code))
    # The first result page draws its header before entering the shared scroll
    # helper. The frame fixes R8=SP+4, R9=getter and R12=Grid wrapper.
    frame = locate(rom, REGRESSION_FRAME)
    if (
        read_literal(rom, frame + 0xA) != BASE + abi.grid - 0x34
        or read_literal(rom, frame + 0x1A) != getter
        or read_literal(rom, frame + 0x22) != grid
    ):
        raise ValueError("Unverified SH3 regression title frame")
    for delta, expected in REGRESSION_HEADERS:
        pos = frame + delta
        if rom[pos] != 0x94 or rom[pos + 2 : pos + 12] != bytes.fromhex("490b658364034c0be515"):
            raise ValueError("Unverified SH3 regression title call")
        literal = pos + 4 + 2 * rom[pos + 1]
        mid = int.from_bytes(rom[literal : literal + 2], "big")
        pattern = messages[mid] if mid < len(messages) else None
        if mid != expected or pattern is None or not pattern.endswith(b"\0"):
            raise ValueError("Unverified SH3 regression title message")
        site = StatSite(BASE + pos + 12, BASE + pos, 4, 1, "result_first")
        titles.append(ResultTitle(site, mid, pattern, None))
    return titles


def result_sites(rom: bytes, abi: NativeABI) -> list[StatSite]:
    sites = {title.site.caller: title.site for title in result_titles(rom, abi)}
    for frame, delta, literal, anchor, buffer, family in (
        (RESULT_ONE_FRAME, 0x1B0, 0, "d31ee514430b64e355fc65524d0b64c3", 0x68, "result_one"),
        (RESULT_TWO_FRAME, 0xD4, 2, "e514d221420b64e355f165524d0b64c3", 0x50, "result_two"),
    ):
        start = locate(rom, frame) + delta
        expected = bytes.fromhex(anchor)
        if (
            rom[start : start + len(expected)] != expected
            or read_literal(rom, start + literal) != BASE + abi.grid + 0x12E
        ):
            raise ValueError("Unverified SH3 STAT result row call")
        site = StatSite(BASE + start + 8, BASE + start, buffer, 1, family, 20)
        sites[site.caller] = site
    return list(sites.values())


def bind_result_rules(rom: bytes, abi: NativeABI, locale: Path) -> list[ContextRule]:
    catalog = load_context(locale / "context.tsv")
    reviewed = {rule.pattern: rule for rule in catalog if rule.caller == 0x80087574}
    rules = []
    for title in result_titles(rom, abi):
        rule = reviewed.get(title.pattern)
        if rule is None:
            translation = {
                b"Mode                 \0": "众数",
                b"LogisticReg          \0": "逻辑回归",
            }.get(title.pattern)
            if translation is None:
                raise ValueError("Missing reviewed SH3 result title")
            rule = ContextRule(0, 0, 21, 0, 21, title.pattern, translation, 0, 0, "")
        rules.append(replace(rule, caller=title.site.caller))
    for site in result_sites(rom, abi):
        if site.family == "result_one":
            rules.extend(
                replace(rule, caller=site.caller) for rule in catalog if rule.caller == 0x800866F2
            )
        elif site.family == "result_two":
            for prefix, text in (
                (b" minX=", "X最小"),
                (b" maxX=", "X最大"),
                (b" minY=", "Y最小"),
                (b" maxY=", "Y最大"),
            ):
                rules.append(
                    ContextRule(site.caller, 0, 20, 1, 5, prefix + b"\x02", text, 0, 0, "")
                )
    return rules


def discover_stat_sites(rom: bytes, abi: NativeABI) -> list[StatSite]:
    """Verify original frame setup, row calls and native Grid destinations."""
    if abi.architecture != "sh3" or discover_abi(rom) != abi:
        raise ValueError("Expected audited SH3 grid ABI")
    frames = [locate(rom, frame) for frame in STAT_FRAMES]
    # Calc's buffer adjustment is separated from the SP copy by a branch.
    if rom[frames[2] + 46 : frames[2] + 52] != bytes.fromhex("8f027e64a11a"):
        raise ValueError("Unverified SH3 STAT calculation buffer")
    sites = []
    for frame, delta, anchor, literal, reverse, family in STAT_CALLS:
        pos = frames[frame] + delta
        expected = bytes.fromhex(anchor)
        if rom[pos - 8 : pos - 8 + len(expected)] != expected:
            raise ValueError("Unverified SH3 STAT row call")
        if read_literal(rom, pos + literal) != BASE + abi.grid + (0x13E if reverse else 0x12E):
            raise ValueError("Unverified SH3 STAT Grid target")
        sites.append(
            StatSite(BASE + pos, BASE + pos - 8, STAT_BUFFERS[frame], 11 if reverse else 1, family)
        )
    return [*sites, *inference_sites(rom, abi), *result_sites(rom, abi)]


SHEET_STAT_PREFIXES = (
    b"1Var XCell:",
    b"1Var Freq :",
    b"2Var XCell:",
    b"2Var YCell:",
    b"2Var Freq :",
)
SHEET_STAT_TABLE = (
    b"1Var XCell:\0"
    + b"1Var Freq   :\0\0\0"
    + b"1Var Freq :\0"
    + b"2Var XList  :List\0\0\0"
    + b"2Var XCell:\0"
    + b"2Var YList  :List\0\0\0"
    + b"2Var YCell:\0"
    + b"2Var Freq   :\0\0\0"
    + b"2Var Freq :\0"
)


# SSHT adds a category column before the data fields in the shared Pie/Bar
# forms. The existing normal/reverse calls therefore draw one row earlier;
# only the two additional tail pairs are new sites. Match exact enum values
# before label-only rules, and keep arbitrary cell ranges native.
SHEET_CHART_FIELDS = (
    (b"Categories:", ("pie_data", "bar1"), 0x801884BC, ()),
    (b"Data      :", ("pie_display",), 0x80188548, ()),
    (b"Display   :", ("pie_store",), 0x801885D0, (b"Data",)),
    (b"% Sto Mem :", ("sheet_pie_store",), 0x8018863A, (b"None",)),
    (b"Data1     :", ("bar2",), 0x801887D8, ()),
    (b"Data2     :", ("bar3",), 0x80188868, (b"None",)),
    (b"Data3     :", ("bar_style",), 0x80188932, (b"None",)),
    (b"Stick Styl:", ("sheet_bar_style",), 0x80188996, (b"Length", b"Horiz")),
)


def bind_stat_context(
    rom: bytes, abi: NativeABI, locale: Path = LOCALE
) -> tuple[list[ContextRule], list[ContextGuard]]:
    """Bind reviewed STAT rows, retaining numeric and user-selected values."""
    sites = discover_stat_sites(rom, abi)
    # These contiguous native name tables distinguish actual STAT vocabulary
    # from coincidental occurrences of the same ASCII words elsewhere.
    for table in (STAT_TYPE_NAMES, STAT_TYPE_EXTRA):
        if rom.count(table, OS_START, OS_END) != 1:
            raise ValueError("Missing or ambiguous SH3 STAT name table")
    type_names = set((STAT_TYPE_NAMES + STAT_TYPE_EXTRA).split(b"\0"))
    catalog = load_context(locale / "context.tsv")
    prefixes = {
        "x": (b"XList       :",),
        "y": (b"YList       :", b"Frequency   :", b"Mark Type   :"),
        "frequency": (b"Frequency   :", b"Outliers    :"),
        "mark": (b"Mark Type   :",),
        "calc": (
            b"1Var XList  :",
            b"1Var Freq   :",
            b"2Var XList  :",
            b"2Var YList  :",
            b"2Var Freq   :",
        ),
        "pie_data": (b"Data        :",),
        "pie_display": (b"Display     :",),
        "pie_store": (b"% Sto Mem   :",),
        "bar1": (b"Data1       :",),
        "bar2": (b"Data2       :",),
        "bar3": (b"Data3       :",),
        "bar_style": (b"Stick Style :",),
    }
    groups: dict[str, list[ContextRule]] = defaultdict(list)
    for family, allowed in prefixes.items():
        seen: dict[bytes, ContextRule] = {}
        for rule in catalog:
            if rule.x != 0 or rule.bound != 21 or rule.start != 0 or rule.end != 12:
                continue
            if not any(rule.pattern.startswith(prefix) for prefix in allowed):
                continue
            if rule.pattern.endswith(b"\x02") or any(
                rule.pattern == prefix + value + b"\0"
                for prefix in allowed
                for value in (b"On", b"Off", b"None", b"Length", b"Horiz")
            ):
                if rule.pattern in seen and seen[rule.pattern] != replace(rule, caller=0):
                    raise ValueError("Conflicting STAT field translation")
                seen[rule.pattern] = replace(rule, caller=0)
        groups[family] = sorted(seen.values(), key=lambda rule: rule.pattern.endswith(b"\x02"))
    # SSHT uses the exact same native CALC setup row calls and SP+0x64
    # buffer as STAT lists. Keep one guard per site, and admit the five
    # additional, exact native cell-range prefixes from the shared catalog.
    locate(rom, SHEET_STAT_TABLE)
    for prefix in SHEET_STAT_PREFIXES:
        known = [
            rule
            for rule in catalog
            if rule.caller == 0x80189CB2 and rule.pattern == prefix + b"\x02"
        ]
        if len(known) != 1:
            raise ValueError("Missing reviewed spreadsheet statistics label")
        groups["calc"].append(known[0])
    for family, source_caller in (
        ("title", 0x80187F12),
        ("type", 0x80187FA4),
        ("select", 0x80187C0A),
    ):
        for rule in catalog:
            if rule.caller != source_caller or rule.x != 0 or rule.bound != 21:
                continue
            if family == "type":
                prefix = b"Graph Type  :"
                if not rule.pattern.startswith(prefix):
                    continue
                tail = rule.pattern[len(prefix) :]
                if tail != b"\x02" and (not tail.endswith(b"\0") or tail[:-1] not in type_names):
                    continue
            groups[family].append(rule)
    # SSHT graph setup shares the exact STAT graph row sites and SP+0x44
    # source. Verify its shorter native labels. Reuse exact shared enum
    # translations before the prefix-only rule; preserve arbitrary cell data.
    for prefix, families, source_caller, values in (
        (
            b"Graph Type:",
            ("type",),
            0x80187FA4,
            (
                b"Scatter",
                b"xyLine",
                b"NPPlot",
                b"Pie",
                b"Hist",
                b"MedBox",
                b"Bar",
                b"N-Dist",
                b"Broken",
            ),
        ),
        (b"XCellRange:", ("x",), 0x8018809A, ()),
        (b"YCellRange:", ("y",), 0x8018820A, ()),
        (b"Frequency :", ("y", "frequency"), 0x8018833E, ()),
        (b"Mark Type :", ("y", "mark"), 0x801883C6, ()),
        (b"Outliers  :", ("frequency",), 0x8018833E, (b"Off", b"On")),
    ):
        locate(rom, prefix + b"\0")
        for suffix in (*[v + b"\0" for v in values], b"\x02"):
            known = [
                rule
                for rule in catalog
                if rule.caller == source_caller and rule.pattern == prefix + suffix
            ]
            if len(known) != 1 or known[0].end != 10 or known[0].start != 0:
                raise ValueError("Missing shared spreadsheet graph label")
            for family in families:
                groups[family].append(known[0])
    for prefix, families, source_caller, chart_values in SHEET_CHART_FIELDS:
        locate(rom, prefix + b"\0")
        for suffix in (*[v + b"\0" for v in chart_values], b"\x02"):
            known = [
                rule
                for rule in catalog
                if rule.caller == source_caller and rule.pattern == prefix + suffix
            ]
            if len(known) != 1 or known[0].end != 10 or known[0].start != 0:
                raise ValueError("Missing shared spreadsheet chart label")
            for family in families:
                groups[family].append(known[0])
    # An exact enum translation must take priority over the label-only fallback.
    for family in {
        "type",
        *(family for _, families, _, _ in SHEET_CHART_FIELDS for family in families),
    }:
        groups[family].sort(key=lambda rule: rule.pattern.endswith(b"\x02"))
    groups.update(bind_inference_rules(rom, abi, locale))
    rules: list[ContextRule] = []
    for site in sites:
        if site.family.startswith("result_"):
            continue
        if not groups[site.family]:
            raise ValueError("Missing reviewed SH3 STAT translations")
        rules.extend(replace(rule, caller=site.caller) for rule in groups[site.family])
    rules.extend(bind_result_rules(rom, abi, locale))
    return rules, [ContextGuard(site.caller, site.buffer or STAT_STACK_BASE) for site in sites]


MEMORY_HEADER_SOURCE = 2  # the shared native header function has two audited stack layouts
MEMORY_HEADER_OFFSETS = (0x48, 0x64)
GRAPH_HEADING_SOURCE = 0x7D  # shared GRAPH/TABLE/DYNA native stack origins
GRAPH_HEADING_OFFSETS = ((0x1EC, 0x264), (0x78, 0x1F0))
MATRIX_ROW_PARENT = 0x7E  # audited row helper saved caller at SP+4
SHEET_ROW_SOURCE = 0x7F  # shared SSHT normal row: two audited buffer origins
SHEET_ROW_OFFSETS = (0x1B0, 0x1E4)
APP_BUFFERS = (8, 0xC, 0x20, 0x24, 0x74, 0x8C, 0xB8, 0xDC)
MATH_BUFFERS = (
    0x14,
    0x18,
    0x30,
    0x40,
    0x4C,
    0x50,
    0x68,
    0x6C,
    0x70,
    0x78,
    0x94,
    0xB4,
    0xBC,
    0xB0,
    0xC8,
    0x140,
    0xA8,  # observed solver expression label buffer
    0xFC,  # solver result equation and comparison rows
    0x1A8,  # observed solver equation and bound label buffer
    0x1EC,
    0x218,
    0x24C,
    *SHEET_ROW_OFFSETS,
)

FINANCE_BUFFERS = (
    0x8C,
    0x24,
    0x54,
    0x19C,
    0x174,
    0x180,
    0x34,
    0x17C,
    0x16C,
    0x170,
    0x168,
    0x178,
    0x14,
    0x210,
)


def compile_context_guards(guards: list[ContextGuard]) -> bytes:
    """Index guards by native caller so unrelated Grid calls skip option lists."""
    groups: dict[int, list[ContextGuard]] = defaultdict(list)
    for guard in guards:
        groups[guard.caller].append(guard)
    table = bytearray()
    for caller, rows in sorted(groups.items()):
        if not BASE + OS_START <= caller < BASE + OS_END:
            raise ValueError("Invalid context guard caller")
        sources = {row.source for row in rows}
        if len(sources) != 1:
            raise ValueError("Ambiguous context guard source")
        source = sources.pop()
        if (
            source
            not in (
                0,
                SETUP_LEFT,
                SETUP_RIGHT,
                ERROR_BUFFER,
                0x10,
                MEMORY_HEADER_SOURCE,
                SHEET_ROW_SOURCE,
                GRAPH_HEADING_SOURCE,
                ECON_FORM_SOURCE,
                0x1D0,
                0x188,
                MATRIX_ROW_PARENT,
                *STAT_BUFFERS,
                *FINANCE_BUFFERS,
                *APP_BUFFERS,
                *MATH_BUFFERS,
                1,  # verified original SP buffer
                0x2C,  # native MEMORY notification frame
                0x41,  # native power-setting row
                0x88,  # native file-name dialog
                0x5C,  # native eActivity file-name buffer
                0x184,  # native search title
                0x2F8,  # native list-sort dialog
            )
            and not BASE + OS_START <= source < BASE + OS_END
        ):
            raise ValueError("Invalid context guard source")
        if source != SETUP_RIGHT and any(row.digit_suffix for row in rows):
            raise ValueError("Numeric suffix requires SET UP option pair")
        if source in (0, MATRIX_ROW_PARENT):
            refs = {row.value for row in rows}
            if (
                len(refs) != len(rows)
                or any(row.left for row in rows)
                or any(not BASE + OS_START <= ptr < BASE + OS_END for ptr in refs)
            ):
                raise ValueError("Invalid or duplicate shared ROM source/parent")
            payload = b"".join(struct.pack(">I", ptr) for ptr in sorted(refs))
        elif source == ECON_FORM_SOURCE:
            pairs = {(row.value, row.left) for row in rows}
            if len(pairs) != len(rows) or any(
                not (
                    (parent == 0 and BASE + OS_START <= value < BASE + OS_END)
                    or (value in ECON_FORM_OFFSETS and BASE + OS_START <= parent < BASE + OS_END)
                )
                for value, parent in pairs
            ):
                raise ValueError("Invalid or duplicate E-CON form source")
            payload = b"".join(struct.pack(">II", value, parent) for value, parent in sorted(pairs))
        elif source == GRAPH_HEADING_SOURCE:
            refs = {row.value for row in rows}
            if (
                len(rows) != 2
                or any(row.left for row in rows)
                or tuple(sorted(refs)) not in GRAPH_HEADING_OFFSETS
            ):
                raise ValueError("Invalid graph heading stack origins")
            payload = b"".join(struct.pack(">I", ptr) for ptr in sorted(refs))
        elif source == SETUP_RIGHT:
            pairs = {(row.left, row.value) for row in rows}
            if len(pairs) != len(rows) or any(
                not BASE + OS_START <= ptr < BASE + OS_END for pair in pairs for ptr in pair
            ):
                raise ValueError("Invalid or duplicate SET UP option pair")
            # Bit 30 is clear on all admitted original OS pointers. Mark
            # the two generated display options without changing table size.
            payload = b"".join(
                struct.pack(">II", row.left, row.value | (0x40000000 if row.digit_suffix else 0))
                for row in sorted(rows, key=lambda row: (row.left, row.value))
            )
        else:
            if len(rows) != 1 or rows[0].left or rows[0].value:
                raise ValueError("Invalid unconditional context guard")
            payload = b""
        table.extend(struct.pack(">III", caller, source, len(payload)))
        table.extend(payload)
    table.extend(bytes(12))
    return bytes(table)


def pointer_guard(base: int, table: int, context: int, fallback: int) -> bytes:
    """Match native PR/source, ROM pointer lists, or SET UP label/option pairs."""
    a = Assembler(BASE + base)
    a.op(0x012A)  # sts pr,r1
    a.lit(2, BASE + table)
    a.label("group")
    a.op(0x6026)  # mov.l @r2+,r0: caller
    a.op(0x2008)
    a.branch("bf", "group_found")
    a.branch("bra", "fallback")
    a.op(9)
    a.label("group_found")
    a.op(0x3010)  # cmp/eq r1,r0
    a.op(0x6026)  # source specification
    a.op(0x6326)  # length of the optional pair list
    a.branch("bf", "skip_group")  # MOV does not modify T
    a.op(0x2008)  # zero denotes an exact ROM pointer list
    a.branch("bt", "rom_sources")
    a.op(0x8800 | MEMORY_HEADER_SOURCE)
    a.branch("bt", "memory_header")
    a.op(0x8800 | GRAPH_HEADING_SOURCE)
    a.branch("bt", "graph_sources")
    a.op(0x8800 | ECON_FORM_SOURCE)
    a.branch("bt", "econ_form")
    a.op(0x8800 | MATRIX_ROW_PARENT)
    a.branch("bt", "matrix_parent")
    a.op(0x8800 | SHEET_ROW_SOURCE)
    a.branch("bt", "sheet_row")
    # The aligned SP+0 buffer needs a nonzero representation: zero otherwise
    # denotes a list of exact ROM pointers. Offset 1 is reserved for SP itself.
    a.op(0x8801)
    a.branch("bf", "stack_offset")
    a.op(0xE000)
    a.label("stack_offset")
    a.op(0x4011)  # cmp/pz r0: nonnegative means original stack offset
    a.branch("bf", "source")
    a.op(0x30FC)  # add r15,r0
    a.label("source")
    a.op(0x3050)
    a.branch("bf", "fallback")
    a.op(0x2338)
    a.branch("bt", "match")  # ordinary fixed or left label: no option list
    # Only a matching right-hand call incurs the pair scan and register saves.
    for r in range(4, 8):
        a.op(0x2F06 | r << 4)
    a.op(0x6123)  # mov r2,r1
    a.op(0x313C)  # exclusive end of pair list
    a.label("pair")
    a.op(0x3212)  # cmp/hs r1,r2
    a.branch("bt", "pair_miss")
    a.op(0x6026)  # expected left label pointer
    a.op(0x6326)  # expected option pointer
    a.op(0x64F3)
    a.lit(6, SETUP_LEFT + 16)
    a.op(0x346C)
    a.label("left")
    a.op(0x6604)  # mov.b @r0+,r6
    a.op(0x6744)  # mov.b @r4+,r7
    a.op(0x3670)
    a.branch("bf", "pair")
    a.op(0x2668)
    a.branch("bf", "left")
    a.op(0x6453)
    a.op(0x6033)  # mov r3,r0; encoded bit 30 distinguishes generated options
    a.op(0x4000)  # shll r0
    a.op(0x4011)  # cmp/pz r0
    a.branch("bt", "value")
    a.lit(6, 0xBFFFFFFF)
    a.op(0x2369)  # and r6,r3: recover the original prefix pointer
    a.label("value")
    a.op(0x6634)  # mov.b @r3+,r6
    a.op(0x6744)
    a.op(0x2668)
    a.branch("bf", "compare_value")
    a.op(0x4011)
    a.branch("bt", "compare_value")
    # Exact generated form: original prefix + one digit + NUL. Never
    # translate an arbitrary filename or a non-decimal/multi-digit suffix.
    a.op(0x77D0)  # add #-48,r7
    a.op(0xE609)  # mov #9,r6
    a.op(0x3766)  # cmp/hi r6,r7
    a.branch("bt", "pair")
    a.op(0x6740)  # mov.b @r4,r7
    a.op(0x2778)
    a.branch("bf", "pair")
    a.branch("bra", "pair_match")
    a.op(9)
    a.label("compare_value")
    a.op(0x3670)
    a.branch("bf", "pair")
    a.op(0x2668)
    a.branch("bf", "value")
    a.label("pair_match")
    a.lit(0, BASE + context)
    a.branch("bra", "restore")
    a.op(9)
    a.label("pair_miss")
    a.lit(0, BASE + fallback)
    a.label("restore")
    for r in reversed(range(4, 8)):
        a.op(0x60F6 | r << 8)
    a.op(0x402B)
    a.op(9)
    a.label("econ_form")
    # First word is either a native ROM pointer or the frame-relative
    # buffer; the second is zero for ROM or the saved native parent PR.
    a.op(0x332C)
    a.label("econ_entry")
    a.op(0x3232)
    a.branch("bt", "fallback")
    a.op(0x6026)
    a.op(0x6126)
    a.op(0x4011)
    a.branch("bf", "econ_source")
    a.op(0x30FC)
    a.label("econ_source")
    a.op(0x3050)
    a.branch("bf", "econ_entry")
    a.op(0x2118)
    a.branch("bt", "match")
    a.op(0x50F4)
    a.op(0x3010)
    a.branch("bt", "match")
    a.branch("bra", "econ_entry")
    a.op(9)
    a.label("matrix_parent")
    # Exact original row-helper frame stores its parent's PR at SP+4.
    # The helper loads the row pointer from its native row pointer array.
    a.op(0x51F1)  # mov.l @(4,r15),r1
    a.branch("bra", "pointer_list")
    a.op(9)
    a.label("graph_sources")
    a.op(0x6153)  # mov r5,r1
    a.op(0x31F8)  # sub r15,r1: original source's frame-relative offset
    a.branch("bra", "pointer_list")
    a.op(9)
    a.label("rom_sources")
    a.op(0x6153)  # mov r5,r1
    a.label("pointer_list")
    a.op(0x332C)  # r3 = exclusive pointer list end
    a.label("rom_source")
    a.op(0x3232)  # cmp/hs r3,r2
    a.branch("bt", "fallback")
    a.op(0x6026)
    a.op(0x3010)  # exact native source pointer or parent return address
    a.branch("bt", "match")
    a.branch("bra", "rom_source")
    a.op(9)
    a.label("memory_header")
    # Original MEMORY title-only call uses SP+0x48 for main memory and
    # SP+0x64 for storage. No arbitrary stack/RAM source is admitted.
    a.op(0x60F3)
    a.op(0x7000 | MEMORY_HEADER_OFFSETS[0])
    a.op(0x3050)
    a.branch("bt", "match")
    a.op(0x7000 | (MEMORY_HEADER_OFFSETS[1] - MEMORY_HEADER_OFFSETS[0]))
    a.op(0x3050)
    a.branch("bt", "match")
    a.branch("bra", "fallback")
    a.op(9)
    a.label("sheet_row")
    # Only the audited shared spreadsheet normal-row call admits either
    # frame-relative buffer. The caller and exact row pattern still match.
    a.lit(0, SHEET_ROW_OFFSETS[0])
    a.op(0x30FC)
    a.op(0x3050)
    a.branch("bt", "match")
    a.op(0x7000 | (SHEET_ROW_OFFSETS[1] - SHEET_ROW_OFFSETS[0]))
    a.op(0x3050)
    a.branch("bt", "match")
    a.branch("bra", "fallback")
    a.op(9)
    a.label("skip_group")
    a.op(0x323C)
    a.branch("bra", "group")
    a.op(9)
    a.label("match")
    a.lit(0, BASE + context)
    a.op(0x402B)
    a.op(9)
    a.label("fallback")
    a.lit(0, BASE + fallback)
    a.op(0x402B)
    a.op(9)
    return a.finish()
