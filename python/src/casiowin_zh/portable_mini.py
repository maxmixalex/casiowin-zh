# SPDX-License-Identifier: GPL-3.0-only
"""Version-independent native Mini help port for disposable virtual ROMs.

The stock viewer ABI, calls and source documents are independently checked.
Unmatched resources retain the native renderer; no device writer is admitted.
"""

import struct
from dataclasses import dataclass, replace
from itertools import pairwise
from pathlib import Path

from casiowin_zh.architecture import startup_family
from casiowin_zh.assembler import Assembler
from casiowin_zh.build import CHECKSUM, OS_END, OS_START
from casiowin_zh.catalog import DATA, LOCALE, load_glyphs, load_object, object_dict, text_value
from casiowin_zh.context_sites import bind_context, load_anchors
from casiowin_zh.mini import (
    HELP_CALLERS,
    HELP_PADDING_CALLER,
    MINI_LABEL_SITES,
    PREVIEW_INTERVAL_CALLER,
    PREVIEW_SENSOR_CALLER,
    MiniLayout,
    MiniSelection,
    compile_mini,
)
from casiowin_zh.native import HEADER_SIZE, NATIVE_HEADER, sha256, unpack_resource, wrap_resource
from casiowin_zh.portable_context import aligned, build_context_experiment
from casiowin_zh.portable_grid_mini import build_grid_mini_experiment
from casiowin_zh.portable_raw_menu import SPAN, build_raw_menu_experiment
from casiowin_zh.portable_renderer import (
    RenderExperiment,
    discover_abi,
    locate,
    native_layout,
    read_literal,
)
from casiowin_zh.relocation import allocate_erased
from casiowin_zh.renderer import BASE, pixel_painter

SITES = DATA / "targets" / "mini-sites.tsv"
SOURCES = DATA / "targets" / "mini-source-signatures.json"
WRAPPER = bytes.fromhex("4f222f76b004e7ff7f044f26000b00092f862f962fa62fb6")
VIEWER_TAIL = bytes.fromhex("7e077d013da38bf4e801")
CALLERS = (
    {c for c, _ in MINI_LABEL_SITES}
    | set(HELP_CALLERS)
    | {
        HELP_PADDING_CALLER,
        PREVIEW_INTERVAL_CALLER,
        PREVIEW_SENSOR_CALLER,
    }
)


LEGACY_VIEWER_PREFIX = bytes.fromhex("2f862f962fa62fb62fc62fd62fe64f227face04cd84be501d94b")
LEGACY_VIEWER_RANGES = (
    (0, 0x126, "a877ed4826543d50623ea1e79080a2897a94eafd5cd3c2c3cefbcc7bc024c0b9"),
    (0x166, 0x1CE, "fd63cd25af325a9ed7de2c8512488f1d58da111caa80eb4490695560e4d7c311"),
)
LEGACY_VIEWER_CALLS = (0xD0, 0x112, 0x196, 0x1C6)
LEGACY_VIEWER_LOADS = (0xBC, 0xFE, 0x182, 0x1B6)
LEGACY_PREVIEW_PREFIX = bytes.fromhex(
    "2fb62fc62fd62fe64f227fb8e044d1180f56e0400f46410be405d616460b"
)
LEGACY_PREVIEW_RANGES = (
    (0, 0x34, "c89fd53519d6fa7d039eb3c962e615cb29d92f07aa1cb169ea06430703900f62"),
    (0x80, 0x1BC, "5bac591a4d49d49866239efbf2fe599bba4024b121464aad4f45e96367bb5296"),
)
LEGACY_PREVIEW_CALLS = (0x8E, 0x9C, 0xC6, 0x114, 0x11E, 0x184, 0x18E)
LEGACY_PREVIEW_IDS = (
    0x800CE80E,
    0x800CE81A,
    0x800CE842,
    PREVIEW_SENSOR_CALLER,
    0x800CE8A2,
    PREVIEW_INTERVAL_CALLER,
    0x800CE90A,
)


def discover_legacy_preview(rom: bytes, entry: int) -> dict[int, int]:
    """Audit the old preview's stack frame and all selected native Mini calls."""
    start = locate(rom, LEGACY_PREVIEW_PREFIX)
    for lo, hi, digest in LEGACY_PREVIEW_RANGES:
        if sha256(rom[start + lo : start + hi]) != digest:
            raise ValueError("Unverified legacy preview instructions")
    if any(read_literal(rom, start + pos) != BASE + entry for pos in (0x2C, 0x84)):
        raise ValueError("Legacy preview does not reach native Mini wrapper")
    if any(rom[start + pos - 4 : start + pos - 2] != b"\x4e\x0b" for pos in LEGACY_PREVIEW_CALLS):
        raise ValueError("Legacy preview call layout differs")
    return dict(
        zip(LEGACY_PREVIEW_IDS, (BASE + start + pos for pos in LEGACY_PREVIEW_CALLS), strict=True)
    )


def discover_legacy_viewer(rom: bytes, entry: int) -> tuple[MiniLayout, dict[int, int]]:
    """Check only the audited legacy E-CON viewer code and its Mini targets."""
    start = locate(rom, LEGACY_VIEWER_PREFIX)
    for lo, hi, digest in LEGACY_VIEWER_RANGES:
        if sha256(rom[start + lo : start + hi]) != digest:
            raise ValueError("Unverified legacy help viewer instructions")
    for relative, load in zip(LEGACY_VIEWER_CALLS, LEGACY_VIEWER_LOADS, strict=True):
        if (
            rom[start + relative - 4 : start + relative - 2] != b"\x42\x0b"
            or read_literal(rom, start + load) != BASE + entry
        ):
            raise ValueError("Legacy help caller does not reach native Mini wrapper")
    a, b, c, padding = (BASE + start + pos for pos in LEGACY_VIEWER_CALLS)
    callers = dict(zip((*HELP_CALLERS, HELP_PADDING_CALLER), (a, b, c, padding), strict=True))
    try:
        preview = discover_legacy_preview(rom, entry)
    except ValueError:
        # Unknown preview code remains native; the independent help ABI is valid.
        preview = {}
    callers.update(preview)
    return (
        MiniLayout(
            entry=entry,
            help_callers=(a, b, c),
            padding_caller=padding,
            end_continuation=padding + 8,
            sensor_caller=preview.get(PREVIEW_SENSOR_CALLER, 0),
            interval_caller=preview.get(PREVIEW_INTERVAL_CALLER, 0),
            legacy_viewer=True,
            sensor_buffer_offset=0,
            code_limit=0x400,
        ),
        callers,
    )


SH3_VIEWER_PREFIX = bytes.fromhex("2fe62fd62fc62fb62fa62f96ea01d31a2f864f227f941f47430b2fa2")
SH3_VIEWER_RANGES = (
    (0, 0x6A, "6b608b30ff3c337f5eddb3eb1eda59f222ac102d35f4afe8732c8723f86b9111"),
    (0x96, 0x192, "d9a19a444efa3b13704ec82631f2d0ec9401a1f20bb7f3c3cd5e4662a0e4efef"),
    (0x1A2, 0x254, "3602efe5b660f2882af093a534b6658901a573b086505e7573ac9dadd4e822ba"),
    (0x264, 0x2A0, "8b3d2a3f9ecc25207fcf11b3b74530cc63229e71187545660b56b13ef2127064"),
)
SH3_WRAPPER = bytes.fromhex("4f2263737ffc2f722f76b004e7ff7f084f26000b0009")
SH3_HELP_CALLS = (0x1CA, 0x1F2, 0x14E, 0x17E)


def discover_sh3_viewer(rom: bytes) -> tuple[MiniLayout, dict[int, int]]:
    """Verify the original SH3 help viewer and its native Mini call ABI."""
    abi = discover_abi(rom)
    entry = abi.grid + 0x6DC
    if abi.architecture != "sh3" or rom[entry : entry + len(SH3_WRAPPER)] != SH3_WRAPPER:
        raise ValueError("Unverified SH3 Mini wrapper")
    start = locate(rom, SH3_VIEWER_PREFIX)
    for lo, hi, digest in SH3_VIEWER_RANGES:
        if sha256(rom[start + lo : start + hi]) != digest:
            raise ValueError("Unverified SH3 help viewer instructions")
    if read_literal(rom, start + 0xD2) != BASE + entry or any(
        rom[start + pos - 4 : start + pos - 2] != b"\x48\x0b" for pos in SH3_HELP_CALLS
    ):
        raise ValueError("SH3 viewer does not reach native Mini wrapper")
    a, b, c, padding = (BASE + start + pos for pos in SH3_HELP_CALLS)
    return (
        MiniLayout(
            entry=entry,
            help_callers=(a, b, c),
            padding_caller=padding,
            end_continuation=BASE + start + 0x188,
            sensor_caller=0,
            interval_caller=0,
            code_limit=0x400,
            sh3=True,
        ),
        dict(zip((*HELP_CALLERS, HELP_PADDING_CALLER), (a, b, c, padding), strict=True)),
    )


def discover_layout(rom: bytes) -> tuple[MiniLayout, dict[int, int]]:
    if startup_family(rom) == "observed-sh3":
        return discover_sh3_viewer(rom)
    entry = locate(rom, WRAPPER)
    callers = bind_context(rom, load_anchors(SITES))
    if set(callers) != CALLERS:
        return discover_legacy_viewer(rom, entry)
    a, b, c = (callers[x] for x in HELP_CALLERS)
    padding = callers[HELP_PADDING_CALLER]
    if (b - a, c - a, padding - a) != (0x4A, 0xD8, 0x10A):
        raise ValueError("Native help viewer relative call layout differs")
    for caller in (a, b, c, padding):
        pos = caller - BASE
        if rom[pos - 4 : pos - 2] != b"\x42\x0b" or read_literal(rom, pos - 14) != BASE + entry:
            raise ValueError("Help caller does not reach native Mini wrapper")
    at = padding - BASE
    if rom[at : at + len(VIEWER_TAIL)] != VIEWER_TAIL:
        raise ValueError("Help viewport continuation differs")
    return MiniLayout(
        entry=entry,
        help_callers=(a, b, c),
        padding_caller=padding,
        end_continuation=padding + len(VIEWER_TAIL),
        sensor_caller=callers[PREVIEW_SENSOR_CALLER],
        interval_caller=callers[PREVIEW_INTERVAL_CALLER],
    ), callers


def source_offsets(rom: bytes, digest: str, signature: dict[str, object]) -> list[int]:
    size = signature["size"]
    if type(size) is not int or not 2 <= size <= 4096:
        raise ValueError("Invalid Mini source length")
    prefix = bytes.fromhex(text_value(signature["prefix"]))
    if len(prefix) != 2 or len(bytes.fromhex(digest)) != 32:
        raise ValueError("Invalid Mini source signature")
    result = []
    pos = OS_START - 1
    while (pos := rom.find(prefix, pos + 1, OS_END)) >= 0:
        end = pos + size
        if end <= OS_END and rom[end - 1] == 0 and sha256(rom[pos:end]) == digest:
            result.append(pos)
    return result


def select_sources(
    rom: bytes, callers: dict[int, int], locale: Path = LOCALE, *, legacy: bool = False
) -> MiniSelection:
    signatures = load_object(SOURCES)
    catalog = load_object(locale / "help-text.json")
    variants = load_object(locale / "help-legacy-variants.json")["documents"]
    labels, documents = catalog["labels"], catalog["documents"]
    if (
        not isinstance(labels, list)
        or not isinstance(documents, list)
        or not isinstance(variants, list)
    ):
        raise ValueError("Invalid portable Mini catalog")
    cache: dict[str, list[int]] = {}

    def matches(row: dict[str, object]) -> list[int]:
        digest = text_value(row["sha256"])
        if digest not in cache:
            cache[digest] = source_offsets(rom, digest, object_dict(signatures[digest]))
        return cache[digest]

    bound: dict[tuple[int, int], tuple[int, int]] = {}
    for item in labels:
        row = object_dict(item)
        caller = int(text_value(row["caller"]), 16)
        offset = int(text_value(row["offset"]), 16)
        candidates = matches(row)
        if caller not in callers:
            continue
        target = callers[caller]
        sensor = row.get("sensor_id")
        if type(sensor) is int:
            if sensor == 0:
                # The verified preview branch copies the native None label.
                candidates = [
                    p
                    for p in candidates
                    if BASE + p == read_literal(rom, target - BASE - (20 if legacy else 30))
                ]
            else:
                candidates = [
                    p
                    for p in candidates
                    if p + 30 <= OS_END and struct.unpack_from(">H", rom, p + 28)[0] == sensor
                ]
                if len(candidates) > 1:
                    # Resolve duplicate names and IDs only by the reviewed record.
                    records = object_dict(
                        object_dict(signatures[text_value(row["sha256"])]).get("records", {})
                    )
                    record = records.get(text_value(row["offset"]))
                    candidates = [p for p in candidates if sha256(rom[p : p + 30]) == record]
        elif caller == 0x800CE81A:
            # NAME occurs in several applications; the preview's exact literal selects it.
            candidates = [
                p
                for p in candidates
                if BASE + p == read_literal(rom, target - BASE - (14 if legacy else 12))
            ]
        if len(candidates) == 1:
            bound[(caller, offset)] = (target, candidates[0])

    docs: dict[int, tuple[int, dict[str, object]]] = {}
    by_offset: dict[int, list[dict[str, object]]] = {}
    for item in [*documents, *variants]:
        row = object_dict(item)
        by_offset.setdefault(int(text_value(row["offset"]), 16), []).append(row)
    for offset, rows in by_offset.items():
        candidates_with_rows = [(p, row) for row in rows for p in matches(row)]
        if len(candidates_with_rows) == 1:
            docs[offset] = candidates_with_rows[0]
    if len({p for p, _ in docs.values()}) != len(docs):
        raise ValueError("Ambiguous native help documents")
    return MiniSelection(bound, docs)


@dataclass(frozen=True)
class MiniExperiment:
    render: RenderExperiment
    labels: int
    documents: int
    lines: int
    glyphs: int
    legacy_documents: int
    pixel_labels: int = 0
    legacy_context_rules: int = 0


def build_mini_experiment(rom: bytes, locale: Path = LOCALE) -> MiniExperiment:
    mini, callers = discover_layout(rom)
    selection = select_sources(rom, callers, locale, legacy=mini.legacy_viewer)
    if not selection.documents:
        raise ValueError("No reviewed Mini documents matched")
    context = build_context_experiment(rom, locale)
    pools = [
        offset
        for offset, _, after in context.render.ranges
        if context.context_base <= offset < context.context_base + context.context_bytes
        and aligned(offset + len(after)) == context.context_base + context.context_bytes
    ]
    if len(pools) != 1:
        raise ValueError("Cannot identify context text allocation")
    text_start = pools[0]
    grid = build_grid_mini_experiment(rom, locale, context=context)
    raw = build_raw_menu_experiment(rom, locale, context=grid.context)
    result = raw.render
    pool = next(after for offset, _, after in result.ranges if offset == text_start)
    length = len(result.language) - HEADER_SIZE
    magic, major, minor, _, high = NATIVE_HEADER.unpack_from(result.language, HEADER_SIZE)
    count = high + 1
    identity = (magic, major, minor)
    native = replace(
        native_layout(rom, result.abi, NATIVE_HEADER.size + 2 * count, result.base),
        context_text=text_start,
    )
    base = allocate_erased(result.image, mini.code_limit, raw.base + SPAN, 0x240000)
    if base + mini.code_limit > (base & ~0xFFFF) + 0x10000:
        base = allocate_erased(result.image, mini.code_limit, (base + 0xFFFF) & ~0xFFFF, 0x240000)
    if base + mini.code_limit > (base & ~0xFFFF) + 0x10000:
        raise ValueError("Mini virtual allocation crosses sector")
    mini = replace(mini, code=base)
    code, trailer, mini_text, mini_glyph, glyphs, docs, lines = compile_mini(
        rom,
        locale / "help-text.json",
        load_glyphs(locale / "glyphs.json"),
        length,
        selection=selection,
        layout=mini,
        native_layout=native,
    )
    language = wrap_resource(result.language[HEADER_SIZE:] + trailer)
    if unpack_resource(
        language, "message", count=count, identity=identity, expected_trailer=trailer
    ) != unpack_resource(result.language, "message", count=count, identity=identity):
        raise ValueError("Extended portable language changed native entries")
    painter = pixel_painter(
        length + len(trailer), len(pool), mini_text, aligned(length), mini_glyph, layout=native
    )
    if len(painter) > 0x400:
        raise ValueError("Extended pixel painter exceeds reservation")
    jump = Assembler(BASE + mini.entry)
    jump.lit(0, BASE + base)
    jump.op(0x402B)
    jump.op(0x0009)
    hook = jump.finish()
    if len(hook) > 16:
        raise ValueError("Mini wrapper hook exceeds displaced instructions")
    patches = {native.code: painter, mini.entry: hook, base: code}
    image = bytearray(result.image)
    ranges = []
    for offset, before, after in result.ranges:
        if offset in (native.code, CHECKSUM):
            if image[offset : offset + len(after)] != after:
                raise ValueError("Original virtual component changed")
            image[offset : offset + len(before)] = before
        else:
            ranges.append((offset, before, after))
    for offset, after in sorted(patches.items()):
        before = rom[offset : offset + len(after)]
        if image[offset : offset + len(after)] != before or (
            offset in (base, native.code) and any(x != 255 for x in before)
        ):
            raise ValueError("Mini overlaps existing code or occupied data")
        image[offset : offset + len(after)] = after
        ranges.append((offset, before, after))
    checksum = struct.pack(">I", sum(image[OS_START:CHECKSUM]) & 0xFFFFFFFF)
    image[CHECKSUM : CHECKSUM + 4] = checksum
    ranges.append((CHECKSUM, rom[CHECKSUM : CHECKSUM + 4], checksum))
    ranges.sort()
    if any(a + len(x) > b for (a, _, x), (b, _, _) in pairwise(ranges)):
        raise ValueError("Overlapping final Mini patch ranges")
    original = load_object(locale / "help-text.json")["documents"]
    if not isinstance(original, list):
        raise ValueError("Invalid original document catalog")
    known = {text_value(object_dict(row)["sha256"]) for row in original}
    legacy = sum(text_value(row["sha256"]) not in known for _, row in selection.documents.values())
    return MiniExperiment(
        replace(result, image=bytes(image), language=language, ranges=tuple(ranges)),
        len(selection.labels),
        docs,
        lines,
        glyphs,
        legacy,
        context.pixel_labels,
        context.legacy_rules,
    )
