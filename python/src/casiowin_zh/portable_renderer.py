# SPDX-License-Identifier: GPL-3.0-only
"""Minimal native-message renderer experiment; never a hardware installer.

The native ABIs are located by local instruction anchors, not an OS digest.
Only the two audited render paths are changed. All other localization hooks
remain absent. Allocation is confined to an erased candidate in a virtual copy.
"""

import re
import struct
from dataclasses import dataclass
from pathlib import Path

from casiowin_zh.build import CHECKSUM, OS_END, OS_START, ROM_SIZE
from casiowin_zh.catalog import LOCALE, compile_glyphs, load_glyphs
from casiowin_zh.native import sha256
from casiowin_zh.portable_messages import compile_messages
from casiowin_zh.renderer import BASE, NativeLayout, grid_wrapper, pixel_painter

GRID_ANCHOR = bytes.fromhex(
    "2f862f962fa62fb62fc62fd64f227fec24486c538d036d4360d3880a8b00e61576ff69f3"
    "6a637901d87564f3480b740451f16b1c3ba7892a2cc8891062c02228"
)
GRID_CODE_DIGEST = "8b34699ae6f2a86ad63285c9e5ab7d54431ab76d9cc7f89023dc4a100beba2dc"
ACTIVE_ANCHOR = bytes.fromhex("d694a00826a2d291d593420b64f32008")
VRAM_ANCHORS = (
    bytes.fromhex("d8976e934111e7fd4e08467c6c834e08"),
    bytes.fromhex("d727699c1f741f9566e252e236278d02"),
)
CURSOR_ANCHORS = (
    bytes.fromhex("d140e001d6402140000b265024488916"),
    bytes.fromhex("d127d22874ff75ff2140a0022250be79"),
)
LEGACY_GRID_ANCHOR = bytes.fromhex(
    "2fb62fc62fd64f227fe024481f568d031f4550f5880a8b00e6156cf376ff1f67"
    "7c01db8364f34b0b740451f156f76d1c3d67893355f625588913625022288d10"
)
LEGACY_GRID_DIGEST = "8e528f4c859262e855412b22a5155e99977759d9a46a19dedc94b4c1cb845f26"
LEGACY_CURSOR_ANCHOR = bytes.fromhex("d113654c450845006710677c64734400")
DRAW_PREFIX = bytes.fromhex("4f22e201be5c2f267f044f26000b0009")


@dataclass(frozen=True)
class NativeABI:
    grid: int
    print_entry: int
    draw_literal: int
    draw: int
    active: int
    vram: int
    cursor: int
    legacy: bool


def locate(rom: bytes, anchor: bytes) -> int:
    start = rom.find(anchor, OS_START, OS_END)
    if start < 0 or start % 2 or rom.find(anchor, start + 1, OS_END) >= 0:
        raise ValueError("Missing or ambiguous native instruction anchor")
    return start


def literal_address(rom: bytes, offset: int) -> int:
    if not OS_START <= offset <= OS_END - 2 or offset % 2:
        raise ValueError("Native instruction is outside OS")
    op = int.from_bytes(rom[offset : offset + 2], "big")
    if op >> 12 != 0xD:
        raise ValueError("Expected SH MOV.L PC-relative instruction")
    address = ((offset + 4) & ~3) + (op & 255) * 4
    if not OS_START <= address <= OS_END - 4:
        raise ValueError("Native literal is outside OS")
    return address


def read_literal(rom: bytes, offset: int) -> int:
    address = literal_address(rom, offset)
    return int.from_bytes(rom[address : address + 4], "big")


def discover_abi(rom: bytes) -> NativeABI:
    if len(rom) < OS_END:
        raise ValueError("Expected complete OS region")
    legacy = LEGACY_GRID_ANCHOR in rom[OS_START:OS_END]
    if legacy and GRID_ANCHOR in rom[OS_START:OS_END]:
        raise ValueError("Ambiguous native renderer ABI")
    if legacy:
        grid = locate(rom, LEGACY_GRID_ANCHOR)
        length, digest, print_delta, draw_delta = 0x18A, LEGACY_GRID_DIGEST, 0x116, 0x166
    else:
        grid = locate(rom, GRID_ANCHOR)
        length, digest, print_delta, draw_delta = 0x160, GRID_CODE_DIGEST, 0xEE, 0x138
    if grid % 4 != 2 or sha256(rom[grid : grid + length]) != digest:
        raise ValueError("Native renderer instruction sequence differs")
    draw_literal = literal_address(rom, grid + draw_delta)
    draw = read_literal(rom, grid + draw_delta)
    if not BASE + OS_START <= draw <= BASE + OS_END - len(DRAW_PREFIX):
        raise ValueError("Native draw target outside OS")
    if rom[draw - BASE : draw - BASE + len(DRAW_PREFIX)] != DRAW_PREFIX:
        raise ValueError("Native draw prologue differs")
    active = read_literal(rom, locate(rom, ACTIVE_ANCHOR))
    vram = [read_literal(rom, locate(rom, a)) for a in VRAM_ANCHORS]
    anchors = (CURSOR_ANCHORS[0], LEGACY_CURSOR_ANCHOR) if legacy else CURSOR_ANCHORS
    cursor = [read_literal(rom, locate(rom, a)) for a in anchors]
    if (
        active != 0x88006BF8
        or vram[0] != vram[1]
        or cursor[0] != cursor[1]
        or vram[0] != cursor[0] + 17
        or not 0x88000000 <= cursor[0] <= 0x8807FB00
    ):
        raise ValueError("Native renderer RAM layout differs")
    return NativeABI(
        grid, BASE + grid + print_delta, draw_literal, draw, active, vram[0], cursor[0], legacy
    )


def candidate_base(rom: bytes) -> int:
    span = 0x2000
    # Deliberately virtual-only: an FF run is not a safe physical allocation.
    # A single sector keeps this prototype's patch interval simple.
    for run in re.finditer(rb"\xff{8192,}", rom[0x210000:0x240000]):
        start, end = 0x210000 + run.start(), 0x210000 + run.end()
        base = (start + 3) & ~3
        if base + span > ((base >> 16) + 1) << 16:
            base = (base + 0xFFFF) & ~0xFFFF
        if base + span <= end:
            return base
    raise ValueError("No contiguous virtual renderer candidate")


@dataclass(frozen=True)
class RenderExperiment:
    image: bytes
    language: bytes
    abi: NativeABI
    base: int
    ranges: tuple[tuple[int, bytes, bytes], ...]


def native_layout(rom: bytes, abi: NativeABI, body_offset: int, base: int) -> NativeLayout:
    """Shared placement and ABI for the portable renderer components."""
    return NativeLayout(
        print_entry=abi.print_entry,
        draw=abi.draw,
        vram=abi.vram,
        active=abi.active,
        cursor=abi.cursor,
        code=base,
        glyph=base + 0x400,
        extension=base + 0x1400,
        wrapper=base + 0x1A00,
        matches=base + 0x1D04,
        space=base + 0x1D00,
        grid=abi.grid,
        body=body_offset,
        return_pc=abi.print_entry + (0x5C if abi.legacy else 0x56),
        source_register=11 if abi.legacy else 12,
        grid_prefix=tuple(struct.unpack(">5H", rom[abi.grid : abi.grid + 10])),
    )


def build_experiment(rom: bytes, locale: Path = LOCALE) -> RenderExperiment:
    if len(rom) != ROM_SIZE or rom[OS_START : OS_START + 8] != b"CASIOWIN":
        raise ValueError("Expected local SH4A full image")
    if sum(rom[OS_START:CHECKSUM]) & 0xFFFFFFFF != int.from_bytes(
        rom[CHECKSUM : CHECKSUM + 4], "big"
    ):
        raise ValueError("Original OS checksum mismatch")
    abi = discover_abi(rom)
    msg = compile_messages(rom, locale)
    primary, extension = compile_glyphs(load_glyphs(locale / "glyphs.json"))
    base = candidate_base(rom)
    layout = native_layout(rom, abi, msg.body_offset, base)
    patches = {
        abi.grid: bytes.fromhex("d001402b0009") + struct.pack(">I", BASE + layout.wrapper),
        abi.draw_literal: struct.pack(">I", BASE + layout.code),
        layout.code: pixel_painter(msg.table_length, layout=layout),
        layout.glyph: primary,
        layout.extension: extension,
        layout.wrapper: grid_wrapper(msg.table_length, msg.translated_count, layout=layout),
        layout.matches: msg.matches,
        layout.space: b" \0",
    }
    image = bytearray(rom)
    ranges: list[tuple[int, bytes, bytes]] = []
    end = OS_START
    for offset, after in sorted(patches.items()):
        if offset < end or offset + len(after) > CHECKSUM:
            raise ValueError("Overlapping or out-of-range experimental patch")
        before = rom[offset : offset + len(after)]
        if offset >= base and (
            offset + len(after) > base + 0x2000 or any(b != 255 for b in before)
        ):
            raise ValueError("Experimental allocation exceeds erased span")
        image[offset : offset + len(after)] = after
        ranges.append((offset, before, after))
        end = offset + len(after)
    checksum = struct.pack(">I", sum(image[OS_START:CHECKSUM]) & 0xFFFFFFFF)
    ranges.append((CHECKSUM, rom[CHECKSUM : CHECKSUM + 4], checksum))
    image[CHECKSUM : CHECKSUM + 4] = checksum
    return RenderExperiment(bytes(image), msg.language, abi, base, tuple(ranges))
