# SPDX-License-Identifier: GPL-3.0-only
"""Bind the ten solver pixel-label rules to verified native Print call sites."""

from dataclasses import replace

from casiowin_zh.build import OS_END, OS_START
from casiowin_zh.catalog import DATA, PixelLabel
from casiowin_zh.portable_renderer import NativeABI, read_literal
from casiowin_zh.renderer import BASE

SITES = DATA / "targets" / "pixel-label-sites.tsv"
PRINT_PREFIX = bytes.fromhex("2f862f962fa62fb62fc62fd6")
FIRST = 0x800EF1F0
SECOND = 0x800EFEB4


def verified_call(rom: bytes, source: int, target: int, print_entry: int) -> bool:
    """Check the exact register/argument sequence and resolve its Print literal."""
    pos = target - BASE
    if len(rom) < OS_END or not OS_START + 10 <= pos < OS_END or pos % 2:
        return False
    if source == FIRST:
        load = pos - 8
        if rom[load] != 0xD2 or rom[load + 2 : pos] != bytes.fromhex("65d3420b0009"):
            return False
    elif source == SECOND:
        load = pos - 10
        if (
            rom[load] != 0xDA
            or rom[load + 2 : load + 4] != b"\x64\x73"
            or rom[load + 4] != 0xDB
            or rom[load + 6 : pos] != bytes.fromhex("4a0b65d3")
        ):
            return False
    else:
        return False
    try:
        return read_literal(rom, load) == print_entry
    except ValueError:
        return False


def select_pixel_labels(
    rom: bytes, abi: NativeABI, rules: list[PixelLabel], callers: dict[int, int]
) -> list[PixelLabel]:
    """Unknown legacy Print variants or ambiguous calls stay entirely native."""
    pos = abi.print_entry - BASE
    if abi.legacy or rom[pos : pos + len(PRINT_PREFIX)] != PRINT_PREFIX:
        return []
    valid = {
        source: target
        for source, target in callers.items()
        if verified_call(rom, source, target, abi.print_entry)
    }
    return [replace(rule, caller=valid[rule.caller]) for rule in rules if rule.caller in valid]
