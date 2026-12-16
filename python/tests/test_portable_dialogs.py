# SPDX-License-Identifier: GPL-3.0-only
"""Local dialog evidence, layout pairing, and bounded Mini text relocation."""

import os
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from casiowin_zh.build import OS_END, OS_START
from casiowin_zh.catalog import load_pixel_labels
from casiowin_zh.grid_mini import GRID_RECORD
from casiowin_zh.native import Entries
from casiowin_zh.portable_dialogs import (
    DYNA_FRAMES,
    LINEAR_CALLS,
    LINEAR_TARGETS,
    PREFIX,
    SOLVER_FRAMES,
    SOLVER_LINES,
    WAIT,
    bind_dialogs,
    bind_linear_calls,
)
from casiowin_zh.portable_grid_mini import separate_mini_sources
from casiowin_zh.portable_pixel import OLDER_CALLS, legacy_pixel_labels
from casiowin_zh.portable_renderer import NativeABI, discover_abi, literal_address
from casiowin_zh.porting import NativeTable
from casiowin_zh.renderer import BASE
from casiowin_zh.sh3_audit_rows import SOLVER_LIMITS, bind_linear_solver

S = OS_START + 0x1000
D = OS_START + 0x2000
ABI = NativeABI(0x40000, 0, 0, 0, 0, 0, 0, False)


def sample(solver: int, dyna: int) -> tuple[bytearray, NativeTable]:
    rom = bytearray(OS_END)
    for pos, pattern in ((S, SOLVER_FRAMES[solver]), (D, DYNA_FRAMES[dyna])):
        rom[pos : pos + len(pattern)] = pattern
    if dyna:
        rom[D - 4 : D - 2] = b"\x94\x69"
    mid = D + (4 if dyna == 0 else -4)
    address = mid + 4 + rom[mid + 1] * 2
    rom[address : address + 2] = (507).to_bytes(2, "big")
    grid = BASE + ABI.grid
    getter = BASE + OS_START + 0x6000
    for offset, value in (
        (S + (8 if solver == 0 else 14), getter),
        (D + (2 if dyna == 0 else 16), getter),
        (S + (10 if solver == 0 else 26), grid + (0xA8 if solver == 0 else 0xA0)),
        (D + (30 if dyna == 0 else 28), grid + (0xA8 if dyna == 0 else 0xA0)),
        (D + (38 if dyna == 0 else 34), grid - 0x22),
    ):
        pointer = literal_address(bytes(rom), offset)
        rom[pointer : pointer + 4] = value.to_bytes(4, "big")
    entries: Entries = [None] * 509
    entries[147:151] = [PREFIX + text.ljust(17) + b"\0" for text in SOLVER_LINES]
    entries[508] = WAIT
    return rom, NativeTable(0, 0, "message", (b"English", 2, 0), entries, "")


class DialogTests(unittest.TestCase):
    def test_layouts_and_locations(self) -> None:
        for s in range(3):
            for d in range(3):
                rom, table = sample(s, d)
                with (
                    self.subTest(s=s, d=d),
                    patch("casiowin_zh.portable_dialogs.discover_tables", return_value=[table]),
                ):
                    rows = bind_dialogs(bytes(rom), ABI)
                    if (s, d) not in {(0, 0), (1, 1), (2, 1), (2, 2)}:
                        self.assertEqual(rows, [])
                        continue
                    self.assertEqual(
                        [r.translation for r in rows],
                        ["无法求解!", "更改初始值", "或上下限.", "请重试.", "请稍候"],
                    )
                    self.assertEqual(len({r.caller for r in rows}), 5)
                    self.assertEqual(rows[4].caller, BASE + D + (34 if d else 38))
                    self.assertEqual(rows[4].pattern, WAIT)
                    self.assertEqual(bind_dialogs(bytes(rom), replace(ABI, architecture="sh3")), [])

    def test_changed_or_ambiguous_sites(self) -> None:
        rom, table = sample(2, 1)
        with patch("casiowin_zh.portable_dialogs.discover_tables", return_value=[table]):
            self.assertEqual(len(bind_dialogs(bytes(rom), ABI)), 5)
            for offset in (
                S,
                D,
                D - 4,
                D + 2 * rom[D - 3],
                literal_address(bytes(rom), D + 16),
                literal_address(bytes(rom), S + 26),
                literal_address(bytes(rom), D + 34),
            ):
                with self.subTest(offset=offset):
                    other = rom.copy()
                    other[offset] ^= 1
                    self.assertEqual(bind_dialogs(bytes(other), ABI), [])
            for frame in (SOLVER_FRAMES[2], SOLVER_FRAMES[1], DYNA_FRAMES[1]):
                other = rom.copy()
                other[S + 512 : S + 512 + len(frame)] = frame
                self.assertEqual(bind_dialogs(bytes(other), ABI), [])
            for index in (147, 148, 149, 150, 508):
                value = table.entries[index]
                table.entries[index] = b"changed\0"
                self.assertEqual(bind_dialogs(bytes(rom), ABI), [])
                table.entries[index] = value

    def test_owned_dialogs(self) -> None:
        for var in ("CASIOWIN_TEST_ROM", "CASIOWIN_TEST_PORT_ROM", "CASIOWIN_TEST_ALT_ROM"):
            path = os.environ.get(var)
            if not path:
                self.skipTest(f"{var} not supplied")
            rom = Path(path).read_bytes()
            abi = discover_abi(rom)
            with self.subTest(var=var):
                self.assertEqual(len(bind_dialogs(rom, abi)), 5)
                for patterns in (SOLVER_FRAMES, DYNA_FRAMES):
                    offset = next(
                        rom.index(p, OS_START, OS_END)
                        for p in patterns
                        if p in rom[OS_START:OS_END]
                    )
                    other = bytearray(rom)
                    other[offset] ^= 1
                    self.assertEqual(bind_dialogs(bytes(other), abi), [])

    def test_linear_layout_guard(self) -> None:
        for frames in LINEAR_CALLS:
            rom = bytearray(OS_END)
            locations = []
            for i, (frame, target) in enumerate(zip(frames, LINEAR_TARGETS, strict=True)):
                start = OS_START + 0x800 * (i + 1)
                rom[start : start + len(frame)] = frame
                addr = literal_address(bytes(rom), start + 12 - (6 if i < 4 else 8))
                rom[addr : addr + 4] = (BASE + ABI.grid + target).to_bytes(4, "big")
                locations.extend([start, addr])
            labels = bind_linear_calls(bytes(rom), ABI)
            self.assertEqual(len(labels), 8)
            self.assertEqual(
                {r.translation for r in labels}, {"式:", "左式=", "右式=", "下限=", "上限="}
            )
            for pos in locations:
                rom[pos] ^= 1
                self.assertEqual(bind_linear_calls(bytes(rom), ABI), [])
                rom[pos] ^= 1
            rom[S + 0x300 : S + 0x300 + len(frames[1])] = frames[1]
            self.assertEqual(bind_linear_calls(bytes(rom), ABI), [])

    def test_owned_old_natural_and_linear_calls(self) -> None:
        for var in ("CASIOWIN_TEST_PORT_ROM", "CASIOWIN_TEST_SH3_ROM"):
            path = os.environ.get(var)
            if not path:
                self.skipTest(f"{var} not supplied")
            rom = Path(path).read_bytes()
            abi = discover_abi(rom)
            rules = load_pixel_labels()
            if abi.architecture == "sh3":
                bound, guards = bind_linear_solver(rom, abi)
                self.assertEqual((len(bound), len(guards)), (8, 7))
                other = bytearray(rom)
                offset = next(rom.index(f) for f in SOLVER_LIMITS if f in rom)
                other[offset] ^= 1
                self.assertEqual(bind_linear_solver(bytes(other), abi), ([], []))
            pair = next((pair for pair in OLDER_CALLS if pair[0][0] in rom), None)
            if pair is None:
                self.assertEqual(legacy_pixel_labels(rom, abi, rules), [])
                continue
            self.assertEqual(len(legacy_pixel_labels(rom, abi, rules)), 10)
            for frame, distance, _, _ in pair:
                pos = rom.index(frame)
                target = literal_address(rom, pos + 24 - distance)
                for at in (pos, target, pos + 23, abi.print_entry - BASE):
                    other = bytearray(rom)
                    other[at] ^= 1
                    self.assertEqual(legacy_pixel_labels(bytes(other), abi, rules), [])


class MiniStorageTests(unittest.TestCase):
    def test_source_and_display_relocation(self) -> None:
        old = b"\x00abcd\x00"
        base = BASE + OS_START
        address = base + len(old)
        pool = old + b" ROOT\x00XY\x00END\x00"
        row = GRID_RECORD.pack(0x80100000, 27, 7, 10, 112, address, address + 6)
        table = 2 * row + bytes(GRID_RECORD.size)
        result, display, labels = separate_mini_sources(
            table, pool, base, len(old), [address + 9, base + 1]
        )
        self.assertEqual(display, old + b"XY\x00END\x00")
        self.assertEqual(labels, [address + 3, base + 1])
        start = base + ((len(display) + 3) & ~3) + len(table)
        self.assertEqual(
            result,
            2 * GRID_RECORD.pack(0x80100000, 27, 7, 10, 112, start, address)
            + bytes(GRID_RECORD.size)
            + b" ROOT\x00",
        )

    def test_refuse_damaged_tables_or_pointers(self) -> None:
        pool = b"input\x00text\x00"
        base = 0x80100000
        row = GRID_RECORD.pack(base, 27, 7, 10, 112, base, base + 6)
        table = row + bytes(GRID_RECORD.size)
        for data in (b"", table[:-1], row + row):
            with self.assertRaises(ValueError):
                separate_mini_sources(data, pool, base, 0, [])
        for ptr in (base - 1, base + 5, base + len(pool)):
            with self.assertRaises(ValueError):
                separate_mini_sources(table, pool, base, 0, [ptr])
        with self.assertRaises(ValueError):
            separate_mini_sources(table, pool[:-1], base, 0, [])
