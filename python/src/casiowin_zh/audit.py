# SPDX-License-Identifier: GPL-3.0-only
"""Read-only stock ROM resource index and optional native draw trace triage.

Static references are hypotheses, not proven executable call sites. A matching
source at a different caller is not proof that the current caller is localized.
All reports stay local: they may contain text from an owned firmware image.
"""

import argparse
import json
import re
import struct
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from casiowin_zh.build import OS_END, OS_START, require_rom
from casiowin_zh.catalog import (
    LOCALE,
    PROGRAM_COMMAND_MENU_IDS,
    TARGET,
    ContextRule,
    load_context,
    load_int_list,
    load_menus,
    load_object,
    load_pixel_labels,
    object_dict,
    read_tsv,
    text_value,
)
from casiowin_zh.grid_mini import (
    BOUND_LABELS,
    BOUND_PREFIXES,
    GRID_MINI,
    LOWER_BOUND_CALLER,
    UPPER_BOUND_CALLER,
)
from casiowin_zh.mini import (
    HELP_CALLERS,
    HELP_PADDING_CALLER,
    MINI_PRINT,
    PREVIEW_INTERVAL_CALLER,
    PREVIEW_SENSOR_CALLER,
    native_help_lines,
    preview_interval_translation,
)
from casiowin_zh.native import COUNTS, NATIVE_HEADER, OFFSETS, read_native, sha256
from casiowin_zh.renderer import BASE, PRINT, PRINT_GRID

# The entry addresses and argument registers were established by the existing
# native rendering integrations. Grid calls consume r5; pixel/mini calls r6.
RENDERERS = {
    BASE + PRINT_GRID: ("grid", 5),
    PRINT: ("pixel", 6),
    BASE + GRID_MINI: ("grid-mini", 6),
    BASE + MINI_PRINT: ("mini", 6),
}
WORD = re.compile(rb"[A-Za-z]{3,}")
# Deliberately narrow: these are presentation hints, not rules that remove data.
UI_WORD = re.compile(
    rb"\b(?:error|invalid|failed|select|delete|clear|press|input|enter|cancel|"
    rb"memory|save|load|file|folder|data|warning|battery|mode|setting|reset|"
    rb"complete|connect|receive|transmit|lower|upper|adjust|cannot|please|"
    rb"solution|overwrite|initialize|restore|calibrat\w*|not|too)\b",
    re.IGNORECASE,
)


def source_bytes(rom: bytes, offset: int, limit: int = 1024) -> bytes | None:
    if not OS_START <= offset < min(OS_END, len(rom)):
        return None
    end = rom.find(b"\0", offset, min(OS_END, offset + limit))
    if end < 0:
        return None
    return rom[offset : end + 1]


def ascii_projection(source: bytes, *, display_micro: bool = False) -> bytes:
    """Do not interpret a native two-byte glyph's second byte as an ASCII word."""
    result = bytearray()
    i = 0
    while i < len(source):
        byte = source[i]
        if byte >= 0xE5 and i + 1 < len(source) and source[i + 1] != 0:
            if display_micro and source[i : i + 2] == b"\xe6K":
                result.append(0xB5)  # Latin-1 micro sign, only in the displayed report
            else:
                result.extend(b"  ")
            i += 2
            continue
        result.append(byte if 32 <= byte <= 126 else 32)
        i += 1
    return bytes(result)


def text_preview(source: bytes) -> str:
    # Display the audited native micro sign without changing exact-byte matching
    # or the ASCII-only search/priority heuristic.
    return ascii_projection(source, display_micro=True).decode("latin-1").strip()


def text_candidate(source: bytes) -> bool:
    return bool(WORD.search(ascii_projection(source)))


def plausible_text(source: bytes) -> bool:
    # Most original UI resources use printable ASCII plus leading native
    # padding. Keep all observed text, but don't promote arbitrary code bytes
    # to static text simply because three accidental letters are contiguous.
    value = source[:-1].replace(b"\xf9\xc9", b" ")
    return bool(value) and all(32 <= c <= 126 for c in value)


def priority(source: bytes) -> str:
    return "ui-like" if UI_WORD.search(ascii_projection(source)) else "review"


def context_matches(pattern: bytes, source: bytes) -> bool:
    """Match the uncompressed V6 source grammar, including exact terminators."""
    for i, value in enumerate(pattern):
        if value == 2:  # prefix terminator consumes no source byte
            return i <= len(source)
        if i >= len(source):
            return False
        byte = source[i]
        if value == 1:
            if byte != 32 and not 48 <= byte <= 57:
                return False
        elif value == 3:
            if not 65 <= byte <= 90:
                return False
        elif byte != value:
            return False
        if value == 0:
            return i == len(source) - 1
    return False


def rom_offset(pointer: int | None) -> int | None:
    if pointer is None:
        return None
    # SH cached/uncached flash aliases; never follow RAM or MMIO pointers.
    if pointer >> 24 not in (0x80, 0xA0):
        return None
    offset = pointer & 0xFFFFFF
    return offset if OS_START <= offset < OS_END else None


def signed(value: int, bits: int) -> int:
    return value - (1 << bits) if value & (1 << (bits - 1)) else value


def literal_long(rom: bytes, pc: int, op: int) -> int | None:
    address = ((pc + 4) & ~3) + 4 * (op & 255)
    if address + 4 > min(OS_END, len(rom)):
        return None
    return int(struct.unpack_from(">I", rom, address)[0])


def is_branch(op: int) -> bool:
    return (
        op >> 12 in (0xA, 0xB)
        or op >> 8 in (0x89, 0x8B, 0x8D, 0x8F, 0xC3)
        or op & 0xF0FF in (0x400B, 0x402B, 0x0003, 0x0023)
        or op in (0x000B, 0x002B)
    )


def track(rom: bytes, pc: int, op: int, regs: list[int | None]) -> None:
    """Conservative local constant tracking, not a full SH4 disassembler.

    An unsupported instruction invalidates all tracked values. Stores and
    comparisons below cannot modify a tracked GPR. Branches are handled by
    the caller; we never propagate values across a known control transfer.
    """
    n, m = (op >> 8) & 15, (op >> 4) & 15
    if op >> 12 == 0xD:
        regs[n] = literal_long(rom, pc, op)
    elif op >> 12 == 0x9:
        address = pc + 4 + 2 * (op & 255)
        regs[n] = (
            signed(struct.unpack_from(">H", rom, address)[0], 16) & 0xFFFFFFFF
            if address + 2 <= min(OS_END, len(rom))
            else None
        )
    elif op >> 12 == 0xE:
        regs[n] = signed(op & 255, 8) & 0xFFFFFFFF
    elif op & 0xF00F == 0x6003:
        regs[n] = regs[m]
    elif op >> 12 == 7:
        old = regs[n]
        regs[n] = None if old is None else (old + signed(op & 255, 8)) & 0xFFFFFFFF
    elif op & 0xF00F == 0x300C:
        left, right = regs[n], regs[m]
        regs[n] = None if left is None or right is None else (left + right) & 0xFFFFFFFF
    elif op >> 8 == 0xC7:
        regs[0] = BASE + ((pc + 4) & ~3) + 4 * (op & 255)
    elif op & 0xF00F in (0x6000, 0x6001, 0x6002, 0x6004, 0x6005, 0x6006):
        # Native memory loads: recover a ROM pointer table entry when possible,
        # otherwise only the actual destination (and postincrement) is lost.
        size = 1 << ((op & 15) % 4)
        offset = rom_offset(regs[m])
        value = None
        if offset is not None and offset + size <= min(OS_END, len(rom)):
            value = signed(int.from_bytes(rom[offset : offset + size], "big"), size * 8)
        regs[n] = None if value is None else value & 0xFFFFFFFF
        if op & 4 and m != n:
            previous = regs[m]
            regs[m] = None if previous is None else (previous + size) & 0xFFFFFFFF
    elif op >> 12 == 5:
        # mov.l @(disp,Rm),Rn
        offset = rom_offset(regs[m])
        slot_address = None if offset is None else offset + 4 * (op & 15)
        regs[n] = (
            struct.unpack_from(">I", rom, slot_address)[0]
            if slot_address is not None and slot_address + 4 <= min(OS_END, len(rom))
            else None
        )
    elif op & 0xF00F in (0x2004, 0x2005, 0x2006):
        # mov.[bwl] Rm,@-Rn modifies the destination address register.
        regs[n] = None
    elif (
        op >> 12 == 6
        or op & 0xF00F in (0x3008, 0x300A, 0x300E, 0x2009, 0x200A, 0x200B)
        or op & 0xF0FF in (0x4000, 0x4001, 0x4008, 0x4009, 0x4018, 0x4019, 0x4028, 0x4029)
    ):
        regs[n] = None
    elif op >> 8 in (0x84, 0x85, 0xC4, 0xC5, 0xC6):
        regs[0] = None
    elif (
        op == 0x0009
        or op & 0xF00F in (0x2000, 0x2001, 0x2002, 0x2008, 0x3000, 0x3002, 0x3003, 0x3006, 0x3007)
        or op >> 12 == 1
        or op >> 8 in (0x80, 0x81, 0x88, 0xC0, 0xC1, 0xC2)
    ):
        pass
    else:
        regs[:] = [None] * 16


@dataclass(frozen=True)
class Reference:
    offset: int
    pc: int
    kind: str
    caller: int | None = None
    via: int | None = None


def static_references(rom: bytes) -> list[Reference]:
    """Index literal pointers and locally resolvable calls to native text entries."""
    refs: set[Reference] = set()
    strings: dict[int, bool] = {}
    literal_sites: dict[int, set[int]] = defaultdict(set)
    regs: list[int | None] = [None] * 16

    def string_offset(pointer: int | None) -> int | None:
        offset = rom_offset(pointer)
        if offset is None:
            return None
        if offset not in strings:
            raw = source_bytes(rom, offset)
            # Literal pools can be mistaken for instructions by a linear
            # scan, so retain the evidence category and do not claim coverage.
            strings[offset] = bool(
                raw and text_candidate(raw) and plausible_text(raw) and len(raw) <= 256
            )
        return offset if strings[offset] else None

    def add(pointer: int | None, pc: int, kind: str, caller: int | None = None) -> None:
        offset = string_offset(pointer)
        if offset is not None:
            refs.add(Reference(offset, BASE + pc, kind, caller))

    def record_literal(pc: int, op: int) -> None:
        pointer = literal_long(rom, pc, op)
        add(pointer, pc, "literal")
        offset = rom_offset(pointer)
        if offset is not None and offset % 4 == 0:
            literal_sites[offset].add(pc)

    stop = min(OS_END, len(rom))
    pc = OS_START
    while pc + 2 <= stop:
        op = struct.unpack_from(">H", rom, pc)[0]
        if op >> 12 == 0xD:
            record_literal(pc, op)
        if is_branch(op):
            dest: int | None = None
            if op >> 12 == 0xB:
                dest = BASE + pc + 4 + 2 * signed(op & 0xFFF, 12)
            elif op & 0xF0FF == 0x400B:
                dest = regs[(op >> 8) & 15]
            if dest is not None and dest in RENDERERS and pc + 4 <= stop:
                kind, arg = RENDERERS[dest]
                # The branch target is captured before the delay slot, whereas
                # the callee sees argument registers after that instruction.
                delayed = regs.copy()
                slot = struct.unpack_from(">H", rom, pc + 2)[0]
                if not is_branch(slot):
                    track(rom, pc + 2, slot, delayed)
                    add(delayed[arg], pc, kind, BASE + pc + 4)
            regs[:] = [None] * 16
            # A delay slot is not a safe source of constants for the next block.
            delayed_branch = (
                op >> 12 in (0xA, 0xB)
                or op >> 8 in (0x8D, 0x8F)
                or op & 0xF0FF in (0x400B, 0x402B, 0x0003, 0x0023)
                or op in (0x000B, 0x002B)
            )
            if delayed_branch:
                if pc + 4 <= stop:
                    slot = struct.unpack_from(">H", rom, pc + 2)[0]
                    if slot >> 12 == 0xD:
                        record_literal(pc + 2, slot)
                pc += 2
        else:
            track(rom, pc, op, regs)
        pc += 2
    # Recognize referenced tables of at least two adjacent string pointers.
    # This is deliberately a bounded heuristic, not a proof of table extent.
    for table, sites in literal_sites.items():
        entries: list[tuple[int, int]] = []
        for slot in range(table, min(table + 256, stop - 3), 4):
            pointer = struct.unpack_from(">I", rom, slot)[0]
            offset = string_offset(pointer)
            if offset is None:
                break
            entries.append((slot, offset))
        if len(entries) >= 2:
            for slot, offset in entries:
                refs.update(
                    Reference(offset, BASE + site, "pointer-table", via=slot) for site in sites
                )
    return sorted(refs, key=lambda r: (r.offset, r.pc, r.kind, r.caller or 0, r.via or 0))


@dataclass(frozen=True)
class Observation:
    entry: int
    caller: int
    r4: int
    r5: int
    r6: int
    r7: int
    x: int
    y: int
    source: bytes
    selector: int | None = None
    line_index: int | None = None
    visible_row: int | None = None

    @property
    def kind(self) -> str:
        return RENDERERS[self.entry][0]

    @property
    def pointer(self) -> int:
        return self.r5 if self.kind == "grid" else self.r6

    @property
    def coords(self) -> tuple[int, int]:
        return (self.x, self.y) if self.kind == "grid" else (self.r4, self.r5)


def parse_trace(line: str) -> Observation | None:
    parts = line.split()
    if not parts or (parts[0], len(parts)) not in (("T", 10), ("T2", 13)):
        return None
    try:
        entry, caller, r4, r5, r6, r7, x, y = (int(v, 16) for v in parts[1:9])
        source = bytes.fromhex(parts[9])
        extra = [None if v == "-" else int(v, 16) for v in parts[10:]]
    except ValueError:
        return None
    if entry not in RENDERERS or not source.endswith(b"\0") or b"\0" in source[:-1]:
        return None
    if not all(0 <= v <= 0xFFFFFFFF for v in (caller, r4, r5, r6, r7, x, y)):
        return None
    if any(v is not None and not 0 <= v <= 0xFFFFFFFF for v in extra):
        return None
    selector, line_index, visible_row = extra if extra else (None, None, None)
    return Observation(
        entry, caller, r4, r5, r6, r7, x, y, source, selector, line_index, visible_row
    )


def normalized_source(raw: bytes) -> bytes:
    """Strip only outer native padding and ASCII blanks for translation lookup.

    This key is NEVER used to match a renderer call. Native non-ASCII bytes,
    interior whitespace and exact source terminators remain in the report.
    """
    value = raw.removesuffix(b"\0")
    while value.startswith(b"\xf9\xc9"):
        value = value[2:]
    return value.strip(b" ")


def uncovered_context_source(rule: ContextRule, source: bytes) -> bytes:
    """Conservatively mask translated cells, retaining native text for review.

    This is a source-level heuristic, not evidence that a field is visible.
    In particular, unmatched suffixes may be user data or deliberate tokens.
    """
    if rule.date_layout or rule.duration_layout:
        return b""
    fields = [(rule.start, rule.end)]
    if rule.secondary_translation:
        fields.append((rule.secondary_start, rule.secondary_end))
    result = bytearray()
    i, cell = 0, rule.x
    limit = min(21, rule.bound or 21)
    while i < len(source) and source[i] and cell < limit:
        width = 2 if source[i] >= 0xE5 and i + 1 < len(source) and source[i + 1] else 1
        covered = any(start <= cell < end for start, end in fields)
        result.extend(b" " if covered else source[i : i + width])
        i += width
        cell += 1
    return bytes(result).strip(b" ")


class CatalogIndex:
    def __init__(self, rom: bytes, locale: Path = LOCALE, target: Path = TARGET) -> None:
        self.context = load_context(locale / "context.tsv")
        self.by_caller: dict[int, list[ContextRule]] = defaultdict(list)
        for rule in self.context:
            self.by_caller[rule.caller].append(rule)
        self.pixel = load_pixel_labels(locale / "pixel-labels.tsv")
        self.grid_mini = read_tsv(
            locale / "grid-mini-labels.tsv",
            ["caller", "x", "y", "mode", "source_hex", "translation"],
        )
        self.mini: dict[tuple[int, int, int, int], str] = {}
        self.mini_sources: dict[bytes, set[str]] = defaultdict(set)
        self.sensor_labels: dict[tuple[int, int, int], str] = {}
        self.help: dict[int, dict[int, str | None]] = {}
        auxiliary = load_object(locale / "help-text.json")
        labels = auxiliary["labels"]
        if not isinstance(labels, list):
            raise ValueError("Invalid mini catalog")
        for item in labels:
            row = object_dict(item)
            offset = int(text_value(row["offset"]), 16)
            caller = int(text_value(row["caller"]), 16)
            x, y = row["x"], row["y"]
            if type(x) is not int or type(y) is not int:
                raise ValueError("Invalid mini coordinates")
            translation = text_value(row["translation"])
            self.mini[(caller, offset, x, y)] = translation
            if caller == PREVIEW_SENSOR_CALLER:
                sensor_id = row["sensor_id"]
                if type(sensor_id) is not int:
                    raise ValueError("Invalid sensor ID")
                self.sensor_labels[(sensor_id, x, y)] = translation
            raw = source_bytes(rom, offset)
            if raw is not None:
                self.mini_sources[raw].add(translation)
        documents = auxiliary["documents"]
        if not isinstance(documents, list):
            raise ValueError("Invalid help documents")
        for item in documents:
            doc = object_dict(item)
            offset = int(text_value(doc["offset"]), 16)
            raw = source_bytes(rom, offset, limit=0x10000)
            if raw is None or sha256(raw) != text_value(doc["sha256"]):
                raise ValueError("Help source fingerprint mismatch")
            lines = doc["lines"]
            if not isinstance(lines, list):
                raise ValueError("Invalid help lines")
            indices: dict[int, str | None] = {}
            last = -1
            for logical, end, native in native_help_lines(raw[:-1]):
                translated = lines[logical]
                index = 0xFFFF if end == len(raw) - 1 else end
                if translated is None:
                    indices[index] = None
                    continue
                translation = text_value(translated) if logical != last else ""
                last = logical
                if native or translation:
                    indices[index] = translation
            self.help[BASE + offset] = indices
        self.active = set(load_int_list(load_object(target)["active_ids"]))
        self.drafts = load_object(locale / "messages.json")
        messages, _ = read_native(rom, OFFSETS["message"], "message", COUNTS["message"])
        self.messages = messages
        self.message_ids: dict[bytes, list[int]] = defaultdict(list)
        self.message_offsets: dict[int, int] = {}
        table = OFFSETS["message"] + NATIVE_HEADER.size
        base = table + 2 * len(messages)
        for i, raw in enumerate(messages):
            if raw is not None:
                self.message_ids[raw].append(i)
                self.message_offsets[i] = base + struct.unpack_from(">H", rom, table + 2 * i)[0]
        self.source_cache: dict[bytes, list[str]] = {}
        self.normalized: dict[bytes, set[str]] = defaultdict(set)
        for rule in self.context:
            if rule.pattern.endswith(b"\0") and not any(c in rule.pattern for c in (1, 2, 3)):
                self.normalized[normalized_source(rule.pattern)].add(rule.translation)
        for pixel in self.pixel:
            self.normalized[normalized_source(pixel.source)].add(pixel.translation)
        for grid_row in self.grid_mini:
            self.normalized[normalized_source(bytes.fromhex(grid_row["source_hex"]))].add(
                grid_row["translation"]
            )
        for raw_source, translations in self.mini_sources.items():
            self.normalized[normalized_source(raw_source)].update(translations)
        self.menu = {entry.index: entry.translation for entry in load_menus(locale / "menus.tsv")}
        self.menu_entries, _ = read_native(rom, OFFSETS["menu"], "menu", COUNTS["menu"])

    def known_source(self, raw: bytes) -> list[str]:
        """Text-level association only. Never claims coverage at a new caller."""
        if raw not in self.source_cache:
            translations = {r.translation for r in self.context if context_matches(r.pattern, raw)}
            translations.update(r.translation for r in self.pixel if r.source == raw)
            translations.update(
                r["translation"] for r in self.grid_mini if bytes.fromhex(r["source_hex"]) == raw
            )
            translations.update(self.mini_sources.get(raw, ()))
            translations.update(
                text_value(self.drafts[str(i)])
                for i in self.message_ids.get(raw, ())
                if str(i) in self.drafts
            )
            translations.update(self.normalized.get(normalized_source(raw), ()))
            self.source_cache[raw] = sorted(translations)
        return self.source_cache[raw]

    def matching_context(self, event: Observation) -> ContextRule | None:
        if event.kind != "grid" or event.r4 not in (0, 1, 10, 11):
            return None
        return next(
            (
                rule
                for rule in self.by_caller.get(event.caller, ())
                if (rule.x, rule.bound) == (event.x, event.r6)
                and context_matches(rule.pattern, event.source)
                and (
                    not rule.duration_layout
                    or (event.y == 4 and event.r4 == 1 and b" " not in event.source.lstrip(b" "))
                )
            ),
            None,
        )

    def classify(self, event: Observation) -> tuple[str, str]:
        """Candidate classification; does not assert that English was visible."""
        raw = event.source
        rule = self.matching_context(event)
        if rule is not None:
            if text_candidate(uncovered_context_source(rule, raw)):
                return "context-partial-review", rule.translation
            return "context-rule", rule.translation
        if event.kind == "pixel" and event.r7 == 0:
            for pixel in self.pixel:
                if (pixel.caller, pixel.x, pixel.y, pixel.source) == (
                    event.caller,
                    event.r4,
                    event.r5,
                    raw,
                ):
                    return "pixel-rule", pixel.translation
        elif event.kind == "grid-mini":
            for caller, x, prefix, label in zip(
                (LOWER_BOUND_CALLER, UPPER_BOUND_CALLER),
                (1, 17),
                BOUND_PREFIXES,
                BOUND_LABELS,
                strict=True,
            ):
                if (event.caller, event.r4, event.r5, event.r7) == (
                    caller,
                    x,
                    7,
                    0x20,
                ) and raw.startswith(prefix[:-1]):
                    return "grid-bound-rule", label.rstrip()
            for row in self.grid_mini:
                if (
                    int(row["caller"], 16),
                    int(row["x"]),
                    int(row["y"]),
                    int(row["mode"], 16),
                    bytes.fromhex(row["source_hex"]),
                ) == (event.caller, event.r4, event.r5, event.r7, raw):
                    return "grid-mini-rule", row["translation"]
        elif event.kind == "mini" and event.r7 == 0x10:
            offset = rom_offset(event.pointer)
            if offset is not None and event.caller != PREVIEW_SENSOR_CALLER:
                translation = self.mini.get((event.caller, offset, event.r4, event.r5))
                if translation is not None:
                    return "mini-pointer-rule", translation
            if (
                event.caller == PREVIEW_INTERVAL_CALLER
                and event.selector == 0
                and (event.r4, event.r5) == (55, 34)
            ):
                unit = preview_interval_translation(raw)
                if unit is not None:
                    return "mini-interval-unit", unit
            if event.caller == PREVIEW_SENSOR_CALLER:
                if event.selector is None:
                    return "sensor-id-required", ""
                translation = self.sensor_labels.get((event.selector, event.r4, event.r5))
                if translation is not None:
                    return "sensor-rule", translation
                if 2001 <= event.selector <= 2099:
                    return "custom-sensor-native", ""
                return "sensor-unmapped-id", ""
            if event.caller in (*HELP_CALLERS, HELP_PADDING_CALLER):
                if event.selector is None:
                    return "help-document-id-required", ""
                indices = self.help.get(event.selector)
                if indices is not None and event.visible_row is not None:
                    if event.caller == HELP_PADDING_CALLER or event.visible_row == 9:
                        return "help-layout-only", ""
                    if event.visible_row in range(1, 9) and event.line_index in indices:
                        assert event.line_index is not None
                        value = indices[event.line_index]
                        if value is None:
                            return "help-native-retained", ""
                        return "help-rule", value
                return "help-context-mismatch", ""
        # An enabled message ID isn't enough to infer the runtime guard or the
        # exact native buffer. Nor is a matching source from another caller.
        if any(i in self.active for i in self.message_ids.get(raw, ())):
            return "active-message-source", ""
        if self.known_source(raw):
            return "known-source-new-site", ""
        return "unmatched", ""


def make_report(rom: bytes, traces: list[Path]) -> dict[str, object]:
    require_rom(rom)
    catalog = CatalogIndex(rom)
    refs = static_references(rom)
    by_offset: dict[int, list[dict[str, object]]] = defaultdict(list)
    for ref in refs:
        by_offset[ref.offset].append(
            {
                "pc": f"{ref.pc:08X}",
                "kind": ref.kind,
                "caller": f"{ref.caller:08X}" if ref.caller is not None else None,
                "table_slot": f"{ref.via:06X}" if ref.via is not None else None,
            }
        )
    native_messages = []
    for i, source in enumerate(catalog.messages):
        if source is None or not text_candidate(source):
            continue
        known = catalog.known_source(source)
        native_messages.append(
            {
                "id": i,
                "offset": f"{catalog.message_offsets[i]:06X}",
                "source": text_preview(source),
                "source_hex": source.hex(),
                "state": (
                    "active-message"
                    if i in catalog.active
                    else "known-source"
                    if known
                    else "unreviewed"
                ),
                "priority": priority(source),
                "known_translations": known,
            }
        )
    native_menus = [
        {
            "id": i,
            "state": (
                "localized"
                if i in catalog.menu
                else "protected-command"
                if i in PROGRAM_COMMAND_MENU_IDS
                else "review"
            ),
            "translation": catalog.menu.get(i, ""),
            "sha256": sha256(entry),
        }
        for i, entry in enumerate(catalog.menu_entries)
        if i and entry is not None
    ]
    static = []
    for offset, sites in sorted(by_offset.items()):
        source = source_bytes(rom, offset)
        if source is None:
            raise ValueError("Lost indexed source")
        static.append(
            {
                "offset": f"{offset:06X}",
                "source": text_preview(source),
                "source_hex": source.hex(),
                "priority": priority(source),
                "message_ids": catalog.message_ids.get(source, []),
                "known_translations": catalog.known_source(source),
                "references": sites,
            }
        )
    # Deduplicate observed sites across any supplied trace files, and keep route
    # names so a reviewer can jump directly to the shortest known replay.
    observed: dict[tuple[object, ...], tuple[Observation, set[str]]] = {}
    trace_lines = 0
    valid_events = 0
    for path in traces:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith(("T ", "T2 ")):
                trace_lines += 1
            event = parse_trace(line)
            if event is not None:
                valid_events += 1
            # Ignore calls from our own hook code; retain native callers.
            if (
                event is not None
                and (text_candidate(event.source) or catalog.matching_context(event) is not None)
                and BASE + OS_START <= event.caller < BASE + 0x223000
            ):
                # Preserve the parameters used by the actual dispatchers,
                # not unrelated register/stack values that vary per replay.
                signature = (
                    event.entry,
                    event.caller,
                    event.coords,
                    event.r4 if event.kind == "grid" else event.r7,
                    event.r6 if event.kind == "grid" else 0,
                    (
                        event.pointer
                        if event.kind == "mini" and rom_offset(event.pointer) is not None
                        else 0
                    ),
                    event.source,
                    event.selector,
                    event.line_index,
                    event.visible_row,
                )
                if signature not in observed:
                    observed[signature] = (event, set())
                observed[signature][1].add(str(path))
    observations: list[dict[str, object]] = []
    review: list[tuple[int, int, int, dict[str, object]]] = []
    states: Counter[str] = Counter()
    for event, routes in sorted(
        observed.values(),
        key=lambda item: (
            item[0].entry,
            item[0].caller,
            item[0].coords,
            item[0].source,
            item[0].r4,
            item[0].r5,
            item[0].r6,
            item[0].r7,
            item[0].x,
            item[0].y,
            item[0].selector if item[0].selector is not None else -1,
            item[0].line_index if item[0].line_index is not None else -1,
            item[0].visible_row if item[0].visible_row is not None else -1,
        ),
    ):
        status, translation = catalog.classify(event)
        states[status] += 1
        known = catalog.known_source(event.source)
        residual = b""
        if status == "context-partial-review":
            rule = catalog.matching_context(event)
            assert rule is not None
            residual = uncovered_context_source(rule, event.source)
            known = catalog.known_source(residual.strip(b" :") + b"\0")
        prio = priority(residual or event.source)
        row: dict[str, object] = {
            "entry": event.kind,
            "caller": f"{event.caller:08X}",
            "coords": list(event.coords),
            "r4": event.r4,
            "r5": event.r5,
            "r6": event.r6,
            "r7": event.r7,
            "pointer": f"{event.pointer:08X}",
            "selector": event.selector,
            "line_index": event.line_index,
            "visible_row": event.visible_row,
            "source": text_preview(event.source),
            "source_hex": event.source.hex(),
            "status": status,
            "translation": translation,
            "known_translations": known,
            "priority": prio,
            "routes": sorted(routes),
        }
        if residual:
            row["uncovered_source"] = text_preview(residual)
            row["uncovered_source_hex"] = residual.hex()
        observations.append(row)
        if status in (
            "unmatched",
            "known-source-new-site",
            "context-partial-review",
            "sensor-unmapped-id",
            "help-context-mismatch",
        ):
            # Rank literal UI wording, then reusable translations and repeated
            # observations. This never authorizes patching a user data field.
            review.append((int(prio == "ui-like"), int(bool(known)), len(routes), row))
    review.sort(key=lambda row: row[:3], reverse=True)
    return {
        "schema": 2,
        "rom_sha256": sha256(rom),
        "summary": {
            "native_message_slots": len(catalog.messages),
            "native_messages_present": sum(m is not None for m in catalog.messages),
            "native_text_candidates": len(native_messages),
            "native_menu_bitmaps": len(native_menus),
            "static_string_offsets": len(static),
            "static_references": len(refs),
            "static_render_call_candidates": sum(r.caller is not None for r in refs),
            "static_pointer_table_references": sum(r.kind == "pointer-table" for r in refs),
            "trace_files": len(traces),
            "trace_lines": trace_lines,
            "valid_events": valid_events,
            "observed_candidates": len(observations),
            "observed_states": dict(sorted(states.items())),
            "review_candidates": len(review),
        },
        "native_messages": native_messages,
        "native_menus": native_menus,
        "static_strings": static,
        "observations": observations,
        "review_queue": [row[3] for row in review],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path, help="Verified, locally owned stock 4 MiB ROM")
    parser.add_argument("--out", type=Path, required=True, help="New local JSON report")
    parser.add_argument("--trace", type=Path, nargs="*", default=[], help="Native T-format traces")
    args = parser.parse_args()
    try:
        report = make_report(args.rom.read_bytes(), args.trace)
        with args.out.open("x", encoding="utf-8") as stream:
            json.dump(report, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
        print(json.dumps(report["summary"], indent=2))
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"audit: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
