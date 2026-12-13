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

from casiowin_zh.architecture import startup_family
from casiowin_zh.assembler import Assembler
from casiowin_zh.build import CHECKSUM, OS_END, OS_START, ROM_SIZE
from casiowin_zh.catalog import LOCALE, compile_glyphs, load_portable_glyphs
from casiowin_zh.native import HEADER_SIZE, NATIVE_HEADER, sha256
from casiowin_zh.portable_messages import PORTABLE_LANGUAGE_NAME, compile_messages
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
    architecture: str = "sh4a"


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


# SH3 GII native Print uses R13 for the advanced string pointer. The
# verified local code ranges exclude its relocated literal pools.
SH3_GRID = bytes.fromhex("2fe66e432fd62ee82fc62fb62fa62f962f864f227fe08d036a5360e3880a8b00e615")
SH3_GRID_DIGEST = "d1a3a7f737637911a90d9d5caaaad18c553a1e924893dee7d75620f2121bd56c"
SH3_PRINT_DIGEST = "623e826e8330ea42b2b20b97b835280b7c5bffd1bb93c9942183777be060b423"
SH3_DRAW = bytes.fromhex("4f22e301be562f367f044f26000b0009")
SH3_CURSOR = bytes.fromhex(
    "d11dd01d6210d51e622c24226300633c1431d31a6231622d14226250622c14236050000b600c"
)
SH3_LOCATE = bytes.fromhex(
    "44118b0de2153423890a45118b08e30835338905d2382240d3382350000be001e000000b"
)


def syscall_entry(rom: bytes, number: int) -> int:
    """Decode the unchanged GII native dispatcher and a bounded table entry."""
    if not 0 <= number < 0x400 or rom[0x10070:0x1007A] != bytes.fromhex("d2024008002e402b0009"):
        raise ValueError("Unverified native syscall dispatcher")
    table = read_literal(rom, 0x10070) - BASE
    offset = table + 4 * number
    if table % 4 or not OS_START <= table <= offset <= OS_END - 4:
        raise ValueError("Native syscall table outside OS")
    target = int.from_bytes(rom[offset : offset + 4], "big") - BASE
    if target % 2 or not OS_START <= target < OS_END:
        raise ValueError("Native syscall target outside OS")
    return target


def discover_sh3_abi(rom: bytes) -> NativeABI:
    grid = locate(rom, SH3_GRID)
    entry = grid + 0x14E
    if (
        grid % 4 != 0
        or entry + 0x8E > OS_END
        or sha256(rom[grid:entry]) != SH3_GRID_DIGEST
        or sha256(rom[entry : entry + 0x30] + rom[entry + 0x42 : entry + 0x8E]) != SH3_PRINT_DIGEST
    ):
        raise ValueError("SH3 native grid/Print instruction sequence differs")
    draw_literal = literal_address(rom, entry + 0x66)
    draw = read_literal(rom, entry + 0x66)
    if draw != BASE + syscall_entry(rom, 0x13E) or rom[draw - BASE : draw - BASE + 16] != SH3_DRAW:
        raise ValueError("SH3 native pixel draw target differs")
    get_vram = syscall_entry(rom, 0x135)
    get_cursor = syscall_entry(rom, 0x13B)
    set_cursor = syscall_entry(rom, 0x138)
    set_language = syscall_entry(rom, 0x261)
    if (
        rom[get_vram : get_vram + 6] != bytes.fromhex("d03f000b0009")
        or rom[get_cursor : get_cursor + len(SH3_CURSOR)] != SH3_CURSOR
        or rom[set_cursor : set_cursor + len(SH3_LOCATE)] != SH3_LOCATE
        or rom[set_language : set_language + 4] != bytes.fromhex("4f227ffc")
        or rom[set_language + 4] >> 4 != 0xB
        or rom[set_language + 6 : set_language + 0x10] != bytes.fromhex("2f4220088d0d640363f2")
        or rom[set_language + 0x10] != 0xD2
        or rom[set_language + 0x12 : set_language + 0x14] != b"\x22\x32"
        or rom[set_language + 0x14] != 0xD1
        or rom[set_language + 0x16 : set_language + 0x18] != b"\x21\x42"
    ):
        raise ValueError("SH3 native display or language syscall differs")
    vram = read_literal(rom, get_vram)
    cursor = read_literal(rom, get_cursor)
    active = read_literal(rom, set_language + 0x14)
    if (
        read_literal(rom, get_cursor + 2) != cursor + 1
        or read_literal(rom, set_cursor + 0x14) != cursor
        or read_literal(rom, set_cursor + 0x18) != cursor + 1
        or vram != cursor + 17
        or not 0x88000000 <= cursor <= 0x8803FB00
        or active != 0x88003EF8
        or read_literal(rom, set_language + 0x10) != active + 4
    ):
        raise ValueError("SH3 native display or language RAM layout differs")
    return NativeABI(grid, BASE + entry, draw_literal, draw, active, vram, cursor, True, "sh3")


def grid_jump(abi: NativeABI, target: int) -> bytes:
    """Use the correct halfword-aligned literal and displaced prefix length."""
    a = Assembler(BASE + abi.grid)
    a.lit(0, BASE + target)
    a.op(0x402B)
    a.op(0x0009)
    code = a.finish()
    if len(code) != (12 if abi.architecture == "sh3" else 10):
        raise ValueError("Native grid hook alignment differs")
    return code


def discover_abi(rom: bytes) -> NativeABI:
    if len(rom) < OS_END:
        raise ValueError("Expected complete OS region")
    if startup_family(rom) == "observed-sh3":
        return discover_sh3_abi(rom)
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


def native_layout(
    rom: bytes, abi: NativeABI, body_offset: int, base: int, language: bytes
) -> NativeLayout:
    """Shared placement, ABI and independent resource identity."""
    payload = language[HEADER_SIZE:]
    if payload[body_offset : body_offset + len(PORTABLE_LANGUAGE_NAME)] != PORTABLE_LANGUAGE_NAME:
        raise ValueError("Unexpected portable language name")
    # The reviewed System Manager translation is present in every portable
    # resource. Bind its first two glyphs at the actual compiled offset.
    entry_offset = struct.unpack_from(">H", payload, NATIVE_HEADER.size + 2 * 310)[0]
    probe_offset = (body_offset + entry_offset + 3) & ~3
    probe = payload[probe_offset : probe_offset + 4]
    if entry_offset == 0xFFFF or len(probe) != 4 or any(c == 0 for c in probe):
        raise ValueError("Missing portable language identity")
    sh3 = abi.architecture == "sh3"
    prefix_words = 6 if sh3 else 5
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
        language_name=PORTABLE_LANGUAGE_NAME,
        language_probe_offset=probe_offset,
        language_probe=probe,
        return_pc=abi.print_entry + (0x70 if sh3 else 0x5C if abi.legacy else 0x56),
        source_register=13 if sh3 else 11 if abi.legacy else 12,
        grid_prefix=tuple(
            struct.unpack(f">{prefix_words}H", rom[abi.grid : abi.grid + 2 * prefix_words])
        ),
    )


def build_experiment(rom: bytes, locale: Path = LOCALE) -> RenderExperiment:
    if len(rom) != ROM_SIZE or rom[OS_START : OS_START + 8] != b"CASIOWIN":
        raise ValueError("Expected local GII full image")
    if sum(rom[OS_START:CHECKSUM]) & 0xFFFFFFFF != int.from_bytes(
        rom[CHECKSUM : CHECKSUM + 4], "big"
    ):
        raise ValueError("Original OS checksum mismatch")
    abi = discover_abi(rom)
    msg = compile_messages(rom, locale)
    # The historically SH3-only extension is shared by portable renderers.
    glyphs = load_portable_glyphs(locale, abi.architecture)
    primary, extension = compile_glyphs(glyphs)
    base = candidate_base(rom)
    layout = native_layout(rom, abi, msg.body_offset, base, msg.language)
    patches = {
        abi.grid: grid_jump(abi, layout.wrapper),
        abi.draw_literal: struct.pack(">I", BASE + layout.code),
        layout.code: pixel_painter(msg.table_length, layout=layout, mixed_spacing=True),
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
