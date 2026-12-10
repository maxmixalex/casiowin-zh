# SPDX-License-Identifier: GPL-3.0-only
"""Audited fixed-label calls on SH3; never match arbitrary user strings.

Only immediate PC-relative native call setups are recognized.  The emitted
runtime additionally requires the original ROM pointer, caller, exact text,
column and bound.  More complex dynamically generated labels are not admitted.
"""

import struct
from collections import defaultdict
from dataclasses import dataclass, replace
from pathlib import Path

from casiowin_zh.assembler import Assembler
from casiowin_zh.build import OS_END, OS_START
from casiowin_zh.catalog import LOCALE, ContextRule, load_context, text_width
from casiowin_zh.portable_renderer import NativeABI, discover_abi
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
    for site in discover_fixed_sites(rom, abi):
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
    return selected, bindings


def pointer_guard(base: int, table: int, context: int, fallback: int) -> bytes:
    """Tail-dispatch only if both native PR and original source pointer match."""
    a = Assembler(BASE + base)
    a.op(0x012A)  # sts pr,r1
    a.lit(2, BASE + table)
    a.label("row")
    a.op(0x6026)  # mov.l @r2+,r0
    a.op(0x2008)
    a.branch("bt", "fallback")
    a.op(0x3010)  # cmp/eq r1,r0
    a.branch("bf", "next")
    a.op(0x6022)
    a.op(0x3050)  # cmp/eq r5,r0
    a.branch("bf", "fallback")
    a.lit(0, BASE + context)
    a.op(0x402B)
    a.op(9)
    a.label("next")
    a.op(0x7204)
    a.branch("bra", "row")
    a.op(9)
    a.label("fallback")
    a.lit(0, BASE + fallback)
    a.op(0x402B)
    a.op(9)
    return a.finish()
