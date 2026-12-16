# SPDX-License-Identifier: GPL-3.0-only
"""Bind the ten solver pixel-label rules to verified native Print call sites."""

from dataclasses import replace

from casiowin_zh.build import OS_END, OS_START
from casiowin_zh.catalog import DATA, PixelLabel
from casiowin_zh.native import sha256
from casiowin_zh.portable_renderer import NativeABI, read_literal
from casiowin_zh.renderer import BASE, LEGACY_PRINT_PREFIX, SH3_PRINT_PREFIX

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


# The first SH3 call uses an earlier literal in a preserved register.
# Check the entire span from that load through the call, as well as
# the actual Print target. Each tuple contains both native entry paths.
OLDER_CALLS = (
    (
        (
            bytes.fromhex(
                "66c34d0b54e4e208e042e7000f2466e355e576284d0b647353f22338890a53e923388b07965e"
            ),
            300,
            0xDD,
            (
                "658a755aa0c68af6068fa9299818a0a7695763e0cc6c9f6bd8e42cdb82a1afaa",
                "ed44d66d59d60e733bc7a3a0e8ad489ec0cc4310cfde21437566e48681bd5f5e",
            ),
        ),
        (
            bytes.fromhex(
                "430b64e320088b002ed0dc10e700960936fc55fc4c0b6473dc0ea01c0009014c08500852087c"
            ),
            14,
            0xDC,
            ("4aaf664c77056b6afe7e890844e090baa1635ad7a0e84a34f71fbb12430e4b3d",),
        ),
    ),
    (
        (
            bytes.fromhex(
                "66d34c0b54e4e208e05e0f24e70055e566e376284c0b647353f22338890a53e923388b07e05e"
            ),
            406,
            0xDC,
            (
                "82af55f0ee42ea94aeeb92403dab21520b4d93671440013534f16c1039cee6a5",
                "c28865700a76256c9a82f6385eca33b669772d3f93690381e352a77058e6da4f",
            ),
        ),
        (
            bytes.fromhex(
                "430b64e320088b002ed0dc10e700960936fc55fe4c0b6473dc0ea01c000901540858085a0884"
            ),
            14,
            0xDC,
            ("a75ed319b4d05e0e5d6a3890aa718dbcd979980505b2acc91ba6b3661dff33a1",),
        ),
    ),
    (
        (
            bytes.fromhex(
                "e04001fe5e15e040e700d24e65e306fe64737628420b0009e04401fe2118890ee04001fe5219"
            ),
            14,
            0xD2,
            ("30fd5cf82c301ba086d486444629862df779ef08714a616c010cd7ae916995d1",),
        ),
        (
            bytes.fromhex(
                "ee000fe49a5466f336ace700da3965d3db39de394a0b64734b0b000964f34e0b7408d136410b"
            ),
            12,
            0xDA,
            ("dc7279feb9cdfed45506321de580a26cbb652e00fd390a7eca2e9d201e2e5123",),
        ),
    ),
)


def legacy_pixel_labels(rom: bytes, abi: NativeABI, rules: list[PixelLabel]) -> list[PixelLabel]:
    """Match both classic natural-display solver calls or leave Print untouched."""
    pos = abi.print_entry - BASE
    sh3 = abi.architecture == "sh3"
    prefix = SH3_PRINT_PREFIX if sh3 else LEGACY_PRINT_PREFIX
    if not abi.legacy or len(rom) < OS_END or rom[pos : pos + 12] != prefix:
        return []
    matches = {}
    for number, pair in enumerate(OLDER_CALLS):
        if (number < 2) != sh3:
            continue
        for source, (frame, distance, op, digests) in zip((FIRST, SECOND), pair, strict=True):
            start = rom.find(frame, OS_START, OS_END)
            if start < 0:
                continue
            caller = start + 24
            load = caller - distance
            if (
                source in matches
                or load < OS_START
                or caller % 2
                or rom[load] != op
                or rom.find(frame, start + 1, OS_END) >= 0
                or sha256(rom[load : caller + 14]) not in digests
                or read_literal(rom, load) != abi.print_entry
            ):
                return []
            matches[source] = (number, BASE + caller)
    if set(matches) != {FIRST, SECOND} or matches[FIRST][0] != matches[SECOND][0]:
        return []
    return [replace(rule, caller=matches[rule.caller][1]) for rule in rules]
