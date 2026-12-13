# SPDX-License-Identifier: GPL-3.0-only
"""Research-only context call-site binding by local normalized SH instructions.

Source caller addresses identify translation groups, never target ROM identities.
Only unique, aligned JSR/BSR windows with corroborating PC-relative literals
are considered. This is candidate evidence, not proof of call-site semantics.
"""

import hashlib
import re
import struct
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from casiowin_zh.build import OS_END, OS_START
from casiowin_zh.catalog import DATA, ContextRule
from casiowin_zh.renderer import BASE

# The longer window distinguishes the two native E-CON diagnostic copies.
# Existing anchor IDs and the unique-match policy are unchanged.
WINDOWS = (
    (32, 16),
    (24, 12),
    (16, 16),
    (16, 8),
    (12, 12),
    (8, 16),
    (12, 8),
    (8, 8),
    (64, 32),
)
CALL = re.compile(rb"(?=([\x40-\x4f]\x0b|[\xb0-\xbf].))", re.S)
ANCHORS = DATA / "targets" / "context-sites.tsv"


@dataclass(frozen=True)
class ContextAnchor:
    caller: int
    window: int
    digest: bytes


def masked(word: int) -> int:
    if word >> 12 in (9, 13) or word >> 8 == 0xC7:
        return word & 0xFF00
    if word >> 12 in (10, 11):
        return word & 0xF000
    return word


MASK = tuple(masked(w).to_bytes(2, "big") for w in range(65536))


def literal_shape(rom: bytes, offset: int, word: int) -> bytes:
    if word >> 12 == 13:
        pos = ((offset + 4) & ~3) + 4 * (word & 255)
        if pos + 4 > OS_END:
            return b"!"
        value = int.from_bytes(rom[pos : pos + 4], "big")
        if BASE + OS_START <= value < BASE + OS_END:
            data = rom[value - BASE : value - BASE + 16].split(b"\0", 1)[0]
            # Retain short printable source literals. Other OS pointers can
            # relocate; their class, load register and instruction remain.
            return (
                b"O" + data if 4 <= len(data) <= 15 and all(32 <= x <= 126 for x in data) else b"O"
            )
        if 0x88000000 <= value < 0x88080000:
            return b"R"
        if 0xA0010000 <= value < 0xA0400000:
            return b"F"
        return b"C" + value.to_bytes(4, "big")
    if word >> 12 == 9:
        pos = offset + 4 + 2 * (word & 255)
        if pos + 2 > OS_END:
            return b"!"
        return b"W" + rom[pos : pos + 2]
    return b""


def index_windows(rom: bytes, windows: set[int]) -> dict[int, dict[bytes, list[int]]]:
    if len(rom) < OS_END or rom[OS_START : OS_START + 8] != b"CASIOWIN":
        raise ValueError("Expected complete CASIOWIN OS")
    code = rom[OS_START:OS_END]
    normalized = b"".join(MASK[w] for (w,) in struct.iter_unpack(">H", code))
    calls = [m.start() + 4 for m in CALL.finditer(code) if m.start() % 2 == 0]
    result: dict[int, dict[bytes, list[int]]] = {}
    for kind in sorted(windows):
        before, after = WINDOWS[kind]
        index: dict[bytes, list[int]] = defaultdict(list)
        for pos in calls:
            if pos < before or pos + after > len(code):
                continue
            signature = bytearray(normalized[pos - before : pos + after])
            stable = 0
            start = OS_START + pos - before
            for i, (word,) in enumerate(struct.iter_unpack(">H", code[pos - before : pos + after])):
                value = literal_shape(rom, start + 2 * i, word)
                if value:
                    signature.extend(bytes((i, len(value))) + value)
                elif word >> 12 not in (10, 11) and word >> 8 != 0xC7:
                    stable += 1
            if stable >= 6:
                digest = hashlib.blake2s(signature, digest_size=16).digest()
                index[digest].append(BASE + OS_START + pos)
        result[kind] = index
    return result


def derive_anchors(reference: bytes, rules: list[ContextRule]) -> list[ContextAnchor]:
    """One-time source-catalog analysis on an independently audited reference."""
    callers = {r.caller for r in rules}
    result = []
    for kind, index in index_windows(reference, set(range(len(WINDOWS)))).items():
        for digest, positions in index.items():
            if len(positions) == 1 and positions[0] in callers:
                result.append(ContextAnchor(positions[0], kind, digest))
    return sorted(result, key=lambda a: (a.caller, a.window))


def load_anchors(path: Path = ANCHORS) -> list[ContextAnchor]:
    result = []
    seen = set()
    for line in path.read_text(encoding="ascii").splitlines():
        if not line or line.startswith("#"):
            continue
        caller, kind, raw = line.split("\t")
        value = ContextAnchor(int(caller, 16), int(kind), bytes.fromhex(raw))
        key = (value.caller, value.window)
        if (
            not BASE + OS_START <= value.caller < BASE + OS_END
            or value.caller % 2
            or not 0 <= value.window < len(WINDOWS)
            or len(value.digest) != 16
            or key in seen
        ):
            raise ValueError("Invalid or duplicate context anchor")
        seen.add(key)
        result.append(value)
    return result


def bind_index(
    index: dict[int, dict[bytes, list[int]]], anchors: list[ContextAnchor]
) -> dict[int, int]:
    candidates: dict[int, set[int]] = defaultdict(set)
    for anchor in anchors:
        found = index[anchor.window].get(anchor.digest, [])
        if len(found) == 1:
            candidates[anchor.caller].add(found[0])
    matched = {caller: next(iter(sites)) for caller, sites in candidates.items() if len(sites) == 1}
    counts = Counter(matched.values())
    return {caller: target for caller, target in matched.items() if counts[target] == 1}


def bind_context(rom: bytes, anchors: list[ContextAnchor]) -> dict[int, int]:
    return bind_index(index_windows(rom, {a.window for a in anchors}), anchors)


@dataclass(frozen=True)
class SharedAlias:
    anchor: ContextAnchor
    source: int
    prefix: bytes
    allow_date: bool = False
    ordinary_only: bool = False
    allow_econ: bool = False


def load_shared_aliases(
    path: Path = DATA / "targets" / "context-compat-aliases.tsv",
) -> list[SharedAlias]:
    """Additional native call-site evidence referring to the shared vocabulary."""
    result = []
    seen = set()
    for line in path.read_text(encoding="ascii").splitlines():
        if not line or line.startswith("#"):
            continue
        fields = line.split("\t")
        if len(fields) not in (5, 6) or (
            len(fields) == 6 and fields[5] not in ("date", "ordinary", "econ")
        ):
            raise ValueError("Invalid shared context alias layout")
        caller, source, kind, digest, prefix = fields[:5]
        allow_date = len(fields) == 6 and fields[5] == "date"
        ordinary_only = len(fields) == 6 and fields[5] == "ordinary"
        allow_econ = len(fields) == 6 and fields[5] == "econ"
        anchor = ContextAnchor(int(caller, 16), int(kind), bytes.fromhex(digest))
        source_id = int(source, 16)
        if (
            not BASE + OS_START <= anchor.caller < BASE + OS_END
            or anchor.caller % 2
            or not BASE + OS_START <= source_id < BASE + OS_END
            or source_id % 2
            or not 0 <= anchor.window < len(WINDOWS)
            or len(anchor.digest) != 16
            or anchor.caller in seen
        ):
            raise ValueError("Invalid or duplicate shared context alias")
        seen.add(anchor.caller)
        result.append(
            SharedAlias(
                anchor,
                source_id,
                b"" if prefix == "-" else bytes.fromhex(prefix),
                allow_date,
                ordinary_only,
                allow_econ,
            )
        )
    return result
