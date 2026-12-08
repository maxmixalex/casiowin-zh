# SPDX-License-Identifier: GPL-3.0-only
"""Exercise the full extension bank on disposable emulator images only."""

import struct
from pathlib import Path

from casiowin_zh.build import CHECKSUM, OS_START
from casiowin_zh.catalog import (
    GLYPH_EXTENSION_CAPACITY,
    GLYPH_EXTENSION_LIMIT,
    GLYPH_RECORD_SIZE,
    GLYPH_TABLE_LIMIT,
    compile_glyphs,
    load_glyphs,
)
from casiowin_zh.renderer import GLYPH, GLYPH_EXTENSION
from emu98_integration import keys, replay, require


def verify_glyph_banks(
    emu: Path,
    localized: Path,
    work: Path,
    selection: list[str],
    navigation: dict[str, tuple[str, ...]],
) -> None:
    primary, extension = compile_glyphs(load_glyphs())
    size = GLYPH_RECORD_SIZE
    records = primary[:-size] + extension[:-size]
    split = GLYPH_EXTENSION_CAPACITY * size
    require(len(records) > split, "Insufficient glyphs for bank fixture")
    # Relocate real catalog entries without changing codes, rows or scope.
    # This fixture is never an installable packet or a hardware image.
    image = bytearray(localized.read_bytes())
    for offset, limit, bank in (
        (GLYPH, GLYPH_TABLE_LIMIT, records[split:]),
        (GLYPH_EXTENSION, GLYPH_EXTENSION_LIMIT, records[:split]),
    ):
        bank += bytes(size)
        require(len(bank) <= limit, "Bank fixture exceeds allocation")
        image[offset : offset + limit] = bank.ljust(limit, b"\xff")
    struct.pack_into(">I", image, CHECKSUM, sum(image[OS_START:CHECKSUM]) & 0xFFFFFFFF)
    fixture = work / "glyph-bank-fixture"
    fixture.mkdir()
    rom = fixture / "flash.bin"
    rom.write_bytes(image)
    replay(emu, rom, fixture, [*selection, "snapshot-save menu.snap", "status"])
    for name, route in navigation.items():
        replay(
            emu,
            rom,
            fixture,
            ["snapshot-load menu.snap", *keys(*route), f"shot {name}.pbm", "status"],
        )
        require(
            (fixture / f"{name}.pbm").read_bytes() == (work / f"{name}.pbm").read_bytes(),
            f"Cross-bank LCD mismatch: {name}",
        )
    print(f"PASS: {len(navigation)} cross-bank LCD frames, 152 relocated glyph records")
