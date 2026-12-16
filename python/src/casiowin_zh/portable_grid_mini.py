# SPDX-License-Identifier: GPL-3.0-only
"""Portable graph/status miniature labels; virtual-image experiment only."""

import struct
from contextlib import suppress
from dataclasses import dataclass, replace
from itertools import pairwise
from pathlib import Path

from casiowin_zh.assembler import Assembler
from casiowin_zh.build import CHECKSUM, OS_END, OS_START
from casiowin_zh.catalog import CONTEXT_POOL_LIMIT, DATA, LOCALE, encode_text, load_glyphs
from casiowin_zh.context_sites import bind_context, load_anchors
from casiowin_zh.grid_mini import (
    BOUND_LABELS,
    BOUND_PREFIXES,
    GRAPH_CALLER,
    GRID_RECORD,
    GRID_SITES,
    LOWER_BOUND_CALLER,
    SH3_BOUND_LIMIT,
    STAT_CALLER,
    UPPER_BOUND_CALLER,
    GridMiniLayout,
    compile_grid_mini,
    grid_bound_code,
    grid_mini_code,
    grid_mini_support,
    sh3_grid_bound_code,
)
from casiowin_zh.native import HEADER_SIZE, sha256
from casiowin_zh.portable_context import ContextExperiment, aligned, build_context_experiment
from casiowin_zh.portable_renderer import NativeABI, locate, native_layout, read_literal
from casiowin_zh.renderer import BASE, pixel_painter

SITES = DATA / "targets" / "grid-mini-sites.tsv"
MODERN = bytes.fromhex("4f222f7645084500440875fa74fcb017e7ff")
LEGACY = bytes.fromhex("4f222f7645084500e7ff440875fab01774fc")
TAIL = bytes.fromhex("620320088d087f0442118d016623760346214621760162634f26000b6023")
SH3_MINI_DIGEST = "8554b0478d972e6e56acfff23dec32efdf922e435b39048dd457cf4c4518089d"
SH3_GRAPH = bytes.fromhex("d218e71066f3e507420b64e37f444f26000b6ef6")
SH3_GRAPH_DIGEST = "ca4be156b4a8bf27290a80e24aa98f52075b7f5dfa6784da6d66c123d4cbfa7a"
SH3_STAT = bytes.fromhex("d334e720430b6453608388018b1ae720d631e502d32f430be401")


def discover_sh3_grid_mini(rom: bytes, abi: NativeABI) -> tuple[int, dict[int, int]]:
    """Prove the native halfword-aligned wrapper and both original call routes."""
    entry = abi.grid + 0x69A
    if (
        abi.architecture != "sh3"
        or entry % 4 != 2
        or sha256(rom[entry : entry + 66]) != SH3_MINI_DIGEST
    ):
        raise ValueError("Unverified SH3 grid-mini wrapper")
    graph = locate(rom, SH3_GRAPH)
    if (
        graph - 0xAC < OS_START
        or sha256(rom[graph - 0x78 : graph + len(SH3_GRAPH)]) != SH3_GRAPH_DIGEST
        or rom[graph - 0xAC : graph - 0xA6] != bytes.fromhex("d40ba04f0009")
        or read_literal(rom, graph) != BASE + entry
    ):
        raise ValueError("Unverified SH3 graph status route")
    labels = set()
    for delta in (-0xAC, *range(-0x78, -0xB, 6)):
        pos = read_literal(rom, graph + delta) - BASE
        if not OS_START <= pos < OS_END:
            raise ValueError("SH3 graph status label outside OS")
        end = rom.find(b"\0", pos, min(pos + 24, OS_END))
        if end < 0:
            raise ValueError("Unterminated SH3 graph status label")
        labels.add(rom[pos : end + 1])
    if not {source for caller, _, _, _, source in GRID_SITES if caller == GRAPH_CALLER} <= labels:
        raise ValueError("SH3 graph status source differs")
    stat = locate(rom, SH3_STAT)
    source = read_literal(rom, stat + 16) - BASE
    if (
        read_literal(rom, stat) != BASE + entry
        or read_literal(rom, stat + 20) != BASE + entry
        or not OS_START <= source <= OS_END - 4
        or rom[source : source + 4] != b"SUB\0"
    ):
        raise ValueError("Unverified SH3 statistics SUB route")
    return entry, {GRAPH_CALLER: BASE + graph + 12, STAT_CALLER: BASE + stat + 26}


# Three independently audited original integral-field callers. The instruction
# digests omit relocated literal pools; the actual source pointers and native
# drawing targets are checked below. Offsets refer to the original caller SP.
SH3_BOUND_ROUTES = (
    (
        "2fe62fd62fc66d4390432fb62fa62f962f864f223f0c",
        (
            (0, 0x8E, "e13b48ee94a992101d53b4d91012087324c00785728117d0a4d12f0a4de2b6de"),
            (0xB4, 0x1CC, "863351506bdcec11480b4dde053667458dfd7e6101b1bca177fbd45e7416af9f"),
        ),
        0x12C,
        76,
        (0x154, 0x19C),
        (0x180, 0x1C8),
    ),
    (
        "2fe66e43d31c2fd62fc62fb62fa6eb00902d2f962f864f223f0c",
        (
            (0, 0x76, "610eb7bae35012cf5a34a0b60161859c967d38724edd213c47b44885c0798452"),
            (0x1C2, 0x290, "2ec33ccbaaa4898e8c5159796ac55914b01c4cc7441b61f2692cf849d26cff3b"),
            (0x2C4, 0x33A, "e7682a076e7523a5a9490d477d3acdc99abcd080aa396b8bf60d446c4696cd6a"),
        ),
        0x1C2,
        268,
        (0x2C4, 0x30C),
        (0x2F2, 0x33A),
    ),
    (
        "2fe62fd62fc62fb62fa62f964f227fd0d22c6ef3d32c61f31f527e0c",
        ((0, 0x80, "1e174181cd5913cd06eb6ee116b1b44aff20d56b4d55547013a5c1f6fa5e3b03"),),
        0x4C,
        12,
        (0x28, 0x58),
        (0x58, 0x80),
    ),
)


def discover_sh3_bounds(rom: bytes, entry: int) -> tuple[tuple[int, int, int], ...]:
    """Return native (caller, x, stack-buffer offset) for the six proven sites."""
    sites: list[tuple[int, int, int]] = []
    for prefix, ranges, target, stack_offset, sources, callers in SH3_BOUND_ROUTES:
        start = locate(rom, bytes.fromhex(prefix))
        if any(sha256(rom[start + lo : start + hi]) != digest for lo, hi, digest in ranges):
            raise ValueError("Unverified SH3 integral caller instructions")
        if read_literal(rom, start + target) != BASE + entry:
            raise ValueError("Unverified SH3 integral drawing target")
        # These literal halfwords are outside the hashed instruction spans.
        # Verify the two variable frame allocations as well as the R9 buffer
        # offset. The third frame allocation and R14 offset are immediate.
        checks = {76: ((8, -312),), 268: ((0x10, -1424), (0x1C8, 268)), 12: ()}
        for relative, expected in checks[stack_offset]:
            pc = start + relative
            op = int.from_bytes(rom[pc : pc + 2], "big")
            address = pc + 4 + 2 * (op & 255)
            if (
                op >> 12 != 9
                or not OS_START <= address <= OS_END - 2
                or int.from_bytes(rom[address : address + 2], "big", signed=True) != expected
            ):
                raise ValueError("Unverified SH3 integral stack offset or frame")
        for source, caller, text, x in zip(sources, callers, BOUND_PREFIXES, (1, 17), strict=True):
            address = read_literal(rom, start + source) - BASE
            if (
                not OS_START <= address <= OS_END - len(text)
                or rom[address : address + len(text)] != text
            ):
                raise ValueError("Unverified SH3 integral source label")
            sites.append((BASE + start + caller, x, stack_offset))
    if len({caller for caller, _, _ in sites}) != 6:
        raise ValueError("Ambiguous SH3 integral caller")
    return tuple(sites)


def sh3_return_column(source: bytes, x: int) -> int:
    """Exact return of the 19 audited native Mini labels (variable font advance)."""
    return x + len(source) - 1 + int(source in (b" MIN\0", b"SYMMETRY\0"))


@dataclass(frozen=True)
class GridMiniExperiment:
    context: ContextExperiment
    labels: int
    bounds: bool
    missing: tuple[int, ...]
    bound_sites: int = 0


def discover_grid_mini(rom: bytes, legacy: bool) -> int:
    """Both ABIs share the post-PrintMini return conversion, not their prologues."""
    entry = locate(rom, (LEGACY if legacy else MODERN) + TAIL)
    if entry % 4:
        raise ValueError("Unaligned native grid-mini entry")
    return entry


def separate_mini_sources(
    table: bytes, pool: bytes, base: int, context_size: int, bound_labels: list[int]
) -> tuple[bytes, bytes, list[int]]:
    """Keep only display strings in the pixel painter's bounded pool.

    SH4A compares the English byte strings directly. Put them after the
    terminated lookup table. All display pointers still address the original
    contiguous painter range. The sector and overlap checks cover both parts.
    """
    if (
        not 0 <= context_size <= len(pool)
        or len(table) % GRID_RECORD.size
        or not table.endswith(bytes(GRID_RECORD.size))
    ):
        raise ValueError("Malformed Mini table or pool")
    display = bytearray(pool[:context_size])
    sources = bytearray()
    rows = []

    def intern(ptr: int, output: bytearray) -> int:
        start = ptr - base
        if not 0 <= start < len(pool):
            raise ValueError("Mini string outside input pool")
        end = pool.find(b"\0", start)
        if end <= start:
            raise ValueError("Empty or unterminated Mini string")
        value = pool[start : end + 1]
        offset = output.find(value)
        if offset < 0:
            offset = len(output)
            output.extend(value)
        return offset

    for *fields, source, text in GRID_RECORD.iter_unpack(table[: -GRID_RECORD.size]):
        rows.append((fields, intern(source, sources), intern(text, display)))
    labels = [base + intern(ptr, display) for ptr in bound_labels]
    source_base = aligned(base + len(display)) + len(table)
    packed = b"".join(
        GRID_RECORD.pack(*fields, source_base + source, base + text)
        for fields, source, text in rows
    )
    return packed + bytes(GRID_RECORD.size) + sources, bytes(display), labels


def build_grid_mini_experiment(
    rom: bytes, locale: Path = LOCALE, *, context: ContextExperiment | None = None
) -> GridMiniExperiment:
    context = build_context_experiment(rom, locale) if context is None else context
    result = context.render
    sh3 = result.abi.architecture == "sh3"
    bound_sites: tuple[tuple[int, int, int], ...] = ()
    if sh3:
        entry, callers = discover_sh3_grid_mini(rom, result.abi)
        # Independent graph/status labels remain usable on unfamiliar callers.
        with suppress(ValueError):
            bound_sites = discover_sh3_bounds(rom, entry)
    else:
        entry = discover_grid_mini(rom, result.abi.legacy)
        callers = bind_context(rom, load_anchors(SITES))
    if GRAPH_CALLER not in callers:
        raise ValueError("Graph miniature-label caller not located")
    bounds = (
        bool(bound_sites)
        if sh3
        else LOWER_BOUND_CALLER in callers and UPPER_BOUND_CALLER in callers
    )
    if not bounds:
        callers.pop(LOWER_BOUND_CALLER, None)
        callers.pop(UPPER_BOUND_CALLER, None)
    end = context.context_base + context.context_bytes
    # The final context region is its original text pool. Grow it in place so
    # the pixel painter can continue checking one exact contiguous text range.
    pools = [
        (offset, before, after)
        for offset, before, after in result.ranges
        if context.context_base <= offset < end and aligned(offset + len(after)) == end
    ]
    if len(pools) != 1:
        raise ValueError("Cannot identify the virtual context text allocation")
    text_start, _, old_pool = pools[0]
    glyphs = load_glyphs(locale / "glyphs.json")
    table, extra, _ = compile_grid_mini(
        glyphs,
        BASE + text_start + len(old_pool),
        locale / "grid-mini-labels.tsv",
        mixed_spacing=True,
    )
    pool = old_pool + extra
    rows = []
    for caller, x, y, mode, draw_x, source, translated in GRID_RECORD.iter_unpack(table):
        if caller not in callers:
            continue
        row = GRID_RECORD.pack(callers[caller], x, y, mode, draw_x, source, translated)
        if sh3:
            offset = source - BASE - text_start - len(old_pool)
            source_end = extra.find(b"\0", offset)
            if not 0 <= offset < source_end:
                raise ValueError("Invalid SH3 Mini source")
            row += struct.pack(">I", sh3_return_column(extra[offset : source_end + 1], x))
        rows.append(row)
    table = b"".join(rows) + bytes(GRID_RECORD.size + (4 if sh3 else 0))
    labels: list[int] = []
    if bounds:
        bound_data = (
            *BOUND_PREFIXES,
            *(encode_text(t.rstrip() if sh3 else t, glyphs, context=True) for t in BOUND_LABELS),
        )
        for data in bound_data:
            pos = pool.find(data, 1)
            if pos < 0:
                pos = len(pool)
                pool += data
            labels.append(BASE + text_start + pos)
    if not sh3 and len(pool) > CONTEXT_POOL_LIMIT:
        table, pool, labels = separate_mini_sources(
            table, pool, BASE + text_start, len(old_pool), labels
        )
    if len(pool) > CONTEXT_POOL_LIMIT:
        raise ValueError("Expanded context text exceeds its limit")
    table_at = aligned(text_start + len(pool))
    code_at = aligned(table_at + len(table))
    support_at = code_at + 0x100
    bound_at = support_at + 0xD0
    new_end = bound_at + ((SH3_BOUND_LIMIT if sh3 else 0xE0) if bounds else 0)
    if new_end > (context.context_base & ~0xFFFF) + 0x10000:
        raise ValueError("Grid-mini expansion would cross its virtual sector")
    if any(value != 255 for value in rom[end:new_end]):
        raise ValueError("Grid-mini expansion overlaps occupied space")
    count = struct.unpack_from(">H", result.language, HEADER_SIZE + 12)[0] + 1
    length = len(result.language) - HEADER_SIZE
    native = replace(
        native_layout(rom, result.abi, 14 + 2 * count, result.base, result.language),
        context_text=text_start,
    )
    layout = GridMiniLayout(
        entry=entry,
        code=code_at,
        support=support_at,
        draw=support_at + 0x90,
        stock=support_at + 0xB0,
        bound=bound_at,
        print_entry=native.print_entry,
        pool_start=BASE + text_start,
        pool_end=BASE + new_end,
        graph_caller=callers[GRAPH_CALLER],
        stat_caller=callers.get(STAT_CALLER),
        lower_caller=callers.get(LOWER_BOUND_CALLER),
        upper_caller=callers.get(UPPER_BOUND_CALLER),
        prefix=tuple(
            struct.unpack(">5H" if sh3 else ">6H", rom[entry : entry + (10 if sh3 else 12)])
        ),
        sh3=sh3,
    )
    painter = pixel_painter(length, len(pool), layout=native, mixed_spacing=True)
    if len(painter) > 0x400:
        raise ValueError("Expanded pixel painter exceeds its slot")
    jump = Assembler(BASE + entry)
    jump.lit(0, BASE + (bound_at if bound_sites else code_at))
    jump.op(0x402B)
    jump.op(0x0009)
    hook = jump.finish()
    if len(hook) != 2 * len(layout.prefix):
        raise ValueError("Grid-mini hook exceeds displaced prefix")
    patches = {
        native.code: painter,
        entry: hook,
        text_start: pool,
        table_at: table,
        code_at: grid_mini_code(BASE + table_at, layout=layout),
        support_at: grid_mini_support(length, native=native, layout=layout, support_limit=0xD0),
    }
    if bound_sites:
        patches[bound_at] = sh3_grid_bound_code(
            bound_sites, (labels[2], labels[3]), native=native, layout=layout
        )
    elif bounds:
        patches[bound_at] = grid_bound_code(
            (labels[0], labels[1]), (labels[2], labels[3]), layout=layout
        )
    image = bytearray(result.image)
    ranges = []
    for offset, before, after in result.ranges:
        if offset in (native.code, text_start, CHECKSUM):
            if image[offset : offset + len(after)] != after:
                raise ValueError("Original portable component changed")
            image[offset : offset + len(before)] = before
        else:
            ranges.append((offset, before, after))
    for offset, after in sorted(patches.items()):
        before = rom[offset : offset + len(after)]
        if image[offset : offset + len(after)] != before or (
            offset >= text_start
            and (offset + len(after) > new_end or any(b != 255 for b in before))
        ):
            raise ValueError("Grid-mini overlaps another component or occupied data")
        image[offset : offset + len(after)] = after
        ranges.append((offset, before, after))
    checksum = struct.pack(">I", sum(image[OS_START:CHECKSUM]) & 0xFFFFFFFF)
    image[CHECKSUM : CHECKSUM + 4] = checksum
    ranges.append((CHECKSUM, rom[CHECKSUM : CHECKSUM + 4], checksum))
    ranges.sort()
    if any(a + len(x) > b for (a, _, x), (b, _, _) in pairwise(ranges)):
        raise ValueError("Overlapping grid-mini patch ranges")
    updated = replace(
        context,
        render=replace(result, image=bytes(image), ranges=tuple(ranges)),
        context_bytes=new_end - context.context_base,
    )
    expected = {GRAPH_CALLER, STAT_CALLER, LOWER_BOUND_CALLER, UPPER_BOUND_CALLER}
    missing = tuple(
        sorted(
            expected
            - callers.keys()
            - ({LOWER_BOUND_CALLER, UPPER_BOUND_CALLER} if bound_sites else set())
        )
    )
    return GridMiniExperiment(
        updated, len(rows), bounds, missing, len(bound_sites) if sh3 else 2 if bounds else 0
    )
