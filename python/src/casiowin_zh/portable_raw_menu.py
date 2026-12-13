# SPDX-License-Identifier: GPL-3.0-only
"""Portable special soft-key bitmaps on disposable virtual SuperH images.

Audit each original bitmap and the local native copy-loop ABI independently.
Neither whole-OS identity nor a separate reference ROM is required.
"""

import struct
from dataclasses import dataclass, replace
from itertools import pairwise
from pathlib import Path

from casiowin_zh.architecture import startup_family
from casiowin_zh.assembler import Assembler
from casiowin_zh.bitmap import menu_icon
from casiowin_zh.build import CHECKSUM, OS_END, OS_START
from casiowin_zh.catalog import DATA, LOCALE, load_glyphs, load_raw_menus
from casiowin_zh.native import HEADER_SIZE, sha256
from casiowin_zh.portable_context import ContextExperiment, build_context_experiment
from casiowin_zh.portable_menu import build_menu_experiment, menu_candidate_base
from casiowin_zh.portable_renderer import RenderExperiment, locate, native_layout, read_literal
from casiowin_zh.relocation import allocate_erased
from casiowin_zh.renderer import BASE, NativeLayout, guard

SOURCES = DATA / "targets" / "raw-menu-sources.tsv"
MODERN_PREFIX = bytes.fromhex("6153e2183427890d66434600364c4608")
MODERN_SUFFIX = bytes.fromhex("4600362c76e8e5186214451026208ffb7601000b0009")
LEGACY_PREFIX = bytes.fromhex("7ffc44158f132f52e2183427890f6643")
LEGACY_SUFFIX = bytes.fromhex("4600e518364c46084600362c76e864f245106244262076018ff92f42000b7f04")
SH3_PREFIX = bytes.fromhex("44158b13e21834278910e700")
SH3_SUFFIX = bytes.fromhex("e018664376ff63634600363c46084600362c63547701263037038ffa7601000b0009")
TABLE_OFFSET = 0x100
SPAN = 0x500


@dataclass(frozen=True)
class RawMenuABI:
    hook: int
    ram: int
    legacy: bool
    sh3: bool = False

    @property
    def size(self) -> int:
        return 12 if self.legacy else 10


def discover_raw_menu(rom: bytes) -> RawMenuABI:
    if startup_family(rom) == "observed-sh3":
        hook = locate(rom, SH3_PREFIX) + len(SH3_PREFIX) - 2
        ram = read_literal(rom, hook + 2)
        if (
            hook % 4 != 2
            or rom[hook + 4 : hook + 4 + len(SH3_SUFFIX)] != SH3_SUFFIX
            or not 0x88000000 <= ram <= 0x8803FDC0
        ):
            raise ValueError("SH3 raw menu copy-loop ABI differs")
        return RawMenuABI(hook, ram, False, True)
    legacy = LEGACY_PREFIX in rom[OS_START:OS_END]
    if legacy and MODERN_PREFIX in rom[OS_START:OS_END]:
        raise ValueError("Ambiguous raw menu ABI")
    if legacy:
        pos = locate(rom, LEGACY_PREFIX)
        hook = pos + len(LEGACY_PREFIX) - 2
        literal = hook + 2
        suffix = LEGACY_SUFFIX
    else:
        pos = locate(rom, MODERN_PREFIX)
        hook = pos + 8
        literal = hook + 8
        suffix = MODERN_SUFFIX
    ram = read_literal(rom, literal)
    if (
        hook % 2 != 0
        or (not legacy and hook % 4 != 2)
        or rom[literal + 2 : literal + 2 + len(suffix)] != suffix
        or not 0x88000000 <= ram <= 0x8807FF70
    ):
        raise ValueError("Raw menu copy-loop ABI differs")
    return RawMenuABI(hook, ram, legacy)


def raw_menu_jump(abi: RawMenuABI, target: int) -> bytes:
    """Jump using an aligned literal without exceeding the displaced instructions."""
    if abi.hook % 2 or target % 2 or not OS_START <= abi.hook <= OS_END - abi.size:
        raise ValueError("Invalid raw menu jump")
    a = Assembler(BASE + abi.hook)
    a.lit(2, BASE + target)
    a.op(0x422B)
    a.op(0x0009)
    data = a.finish()
    if len(data) > abi.size:
        raise ValueError("Raw menu jump exceeds displaced instructions")
    return data


def load_sources(path: Path = SOURCES) -> dict[int, str]:
    result: dict[int, str] = {}
    for line in path.read_text(encoding="ascii").splitlines():
        if not line or line.startswith("#"):
            continue
        key, digest = line.split("\t")
        offset = int(key, 16)
        if offset in result or len(bytes.fromhex(digest)) != 32:
            raise ValueError("Invalid raw menu source inventory")
        result[offset] = digest
    if len(set(result.values())) != len(result):
        raise ValueError("Ambiguous raw menu source inventory")
    return result


def resolve_sources(rom: bytes, sources: dict[int, str]) -> dict[int, int]:
    """A unique complete raster, not just a label or its prefix, must match."""
    by_digest = {digest: key for key, digest in sources.items()}
    result: dict[int, int] = {}
    pos = OS_START - 1
    while (pos := rom.find(b"\xff\xff\xe0", pos + 1, OS_END)) >= 0:
        if pos + 24 > OS_END:
            break
        key = by_digest.get(sha256(rom[pos : pos + 24]))
        if key is not None:
            if key in result:
                raise ValueError(f"Ambiguous original raw menu raster {key:#x}")
            result[key] = pos
    if result.keys() != sources.keys():
        raise ValueError("Missing audited raw menu raster")
    return result


def raw_menu_payload(
    table_len: int, layout: NativeLayout, abi: RawMenuABI, base: int, table: bytes
) -> bytes:
    a = Assembler(BASE + base)
    emit, literal, branch, label = a.op, a.lit, a.branch, a.label
    emit(0x2F06)
    emit(0x2F36)
    if abi.legacy:
        emit(0x2F16)  # preserve r1; saved native source is now SP+12
    literal(2, BASE + base + TABLE_OFFSET)
    label("lookup")
    emit(0x6022)
    emit(0x2008)
    branch("bt", "native")
    emit(0x3050)
    branch("bt", "candidate")
    emit(0x721C)
    branch("bra", "lookup")
    emit(0x0009)
    label("candidate")
    guard(a, table_len, "native", layout)
    emit(0x7204)
    if abi.legacy:
        emit(0x1F23)  # mov.l r2,@(12,r15): replace native stack source
    elif abi.sh3:
        emit(0x6523)  # replace the native R5 source
    else:
        emit(0x6123)
    branch("bra", "resume")
    emit(0x0009)
    label("native")
    if not abi.legacy and not abi.sh3:
        emit(0x6153)
    label("resume")
    if abi.legacy:
        emit(0x61F6)
    emit(0x63F6)
    emit(0x60F6)
    displaced = (
        (0x6643, 0x4600, 0xE518, 0x364C, 0x4608) if abi.legacy else (0x6643, 0x4600, 0x364C, 0x4608)
    )
    if abi.sh3:
        displaced = (0xE700, 0xE018, 0x6643, 0x76FF)
    for word in displaced:
        emit(word)
    literal(2, BASE + abi.hook + abi.size)
    emit(0x422B)
    literal(2, abi.ram)
    code = a.finish()
    if len(code) > TABLE_OFFSET or len(table) > SPAN - TABLE_OFFSET:
        raise ValueError("Raw menu payload exceeds virtual reservation")
    return code.ljust(TABLE_OFFSET, b"\xff") + table


@dataclass(frozen=True)
class RawMenuExperiment:
    render: RenderExperiment
    abi: RawMenuABI
    base: int
    translated: int


def build_raw_menu_experiment(
    rom: bytes, locale: Path = LOCALE, *, context: ContextExperiment | None = None
) -> RawMenuExperiment:
    context = build_context_experiment(rom, locale) if context is None else context
    return add_raw_menu(rom, context.render, context.context_base + context.context_bytes, locale)


def add_raw_menu(
    rom: bytes, result: RenderExperiment, start: int, locale: Path = LOCALE
) -> RawMenuExperiment:
    """Compose special soft keys after existing virtual renderer ranges."""
    abi = discover_raw_menu(rom)
    entries = load_raw_menus(locale / "raw-menus.tsv")
    sources = load_sources()
    if {entry.index for entry in entries} != sources.keys():
        raise ValueError("Incomplete portable raw menu catalog")
    positions = resolve_sources(rom, sources)
    glyphs = load_glyphs(locale / "glyphs.json")
    table = bytearray()
    for entry in entries:
        pos = positions[entry.index]
        table.extend(struct.pack(">I", BASE + pos))
        table.extend(menu_icon(rom[pos : pos + 24], entry.translation, glyphs))
    table.extend(bytes(4))
    base = allocate_erased(result.image, SPAN, start, 0x240000)
    if base + SPAN > (base & ~0xFFFF) + 0x10000:
        base = allocate_erased(result.image, SPAN, (base + 0xFFFF) & ~0xFFFF, 0x240000)
    if base + SPAN > (base & ~0xFFFF) + 0x10000:
        raise ValueError("No virtual raw menu sector candidate")
    count = struct.unpack_from(">H", result.language, HEADER_SIZE + 12)[0] + 1
    layout = native_layout(rom, result.abi, 14 + 2 * count, result.base, result.language)
    patches = {
        abi.hook: raw_menu_jump(abi, base),
        base: raw_menu_payload(len(result.language) - HEADER_SIZE, layout, abi, base, bytes(table)),
    }
    image = bytearray(result.image)
    ranges = [row for row in result.ranges if row[0] != CHECKSUM]
    for offset, after in patches.items():
        before = rom[offset : offset + len(after)]
        if image[offset : offset + len(after)] != before or (
            offset == base and any(b != 255 for b in before)
        ):
            raise ValueError("Raw menu overlaps another component or occupied data")
        image[offset : offset + len(after)] = after
        ranges.append((offset, before, after))
    checksum = struct.pack(">I", sum(image[OS_START:CHECKSUM]) & 0xFFFFFFFF)
    image[CHECKSUM : CHECKSUM + 4] = checksum
    ranges.append((CHECKSUM, rom[CHECKSUM : CHECKSUM + 4], checksum))
    ranges.sort()
    if any(a + len(x) > b for (a, _, x), (b, _, _) in pairwise(ranges)):
        raise ValueError("Overlapping raw menu patch ranges")
    return RawMenuExperiment(
        replace(result, image=bytes(image), ranges=tuple(ranges)), abi, base, len(entries)
    )


def build_native_experiment(rom: bytes, locale: Path = LOCALE) -> RawMenuExperiment:
    """Compose body, full GII menu and special soft keys, without context/Mini."""
    result = build_menu_experiment(rom, locale)
    return add_raw_menu(rom, result, menu_candidate_base(rom, result.base) + 0x1000, locale)
