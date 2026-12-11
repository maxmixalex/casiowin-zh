# SPDX-License-Identifier: GPL-3.0-only
"""Checked reader/writer for native CASIOWIN language resources."""

import hashlib
import struct
from typing import Literal

Kind = Literal["message", "menu"]
Entries = list[bytes | None]
NATIVE_HEADER = struct.Struct(">8sBBHH")
SUBTYPE = b"USBPower\x12\x00\x10\x00\x10\x00"
HEADER_SIZE = 32
COUNTS: dict[Kind, int] = {"message": 1050, "menu": 1119}
OFFSETS: dict[Kind, int] = {"message": 0x2A82C, "menu": 0x5F650}
# The Slim 2.00 stock message table contains BASIC token strings as well as
# normal UI text. Its 6025 offsets are still 16-bit, not a new pointer format.
SLIM_MESSAGE_IDENTITY = (b"GY363\0\0\0", 2, 0)
SLIM_MESSAGE_COUNT = 6025


def token_message_table(kind: Kind, identity: tuple[bytes, int, int], count: int) -> bool:
    return kind == "message" and identity == SLIM_MESSAGE_IDENTITY and count == SLIM_MESSAGE_COUNT


def string_end(data: bytes, start: int, limit: int, *, tokens: bool = False) -> int:
    """Find a real NUL terminator, consuming audited two-byte stock tokens."""
    if not tokens:
        end = data.find(b"\0", start, limit)
        return end + 1 if end >= 0 else -1
    cursor = start
    while cursor < limit:
        byte = data[cursor]
        if byte == 0:
            return cursor + 1
        # Stock tokens and the project's encoded Chinese glyphs occupy two bytes.
        cursor += 2 if byte in (0x7F, 0xF7, 0xE5, 0xE6, 0xE7) else 1
    return -1


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_native(
    data: bytes,
    start: int,
    kind: Kind,
    count: int,
    *,
    identity: tuple[bytes, int, int] = (b"PowerUSB", 2, 5),
    shared_offsets: bool = False,
) -> tuple[Entries, int]:
    """Read a canonical table, or explicitly admitted Slim backward aliases."""
    if start < 0 or start + NATIVE_HEADER.size > len(data):
        raise ValueError("Truncated native resource header")
    name, major, minor, low, high = NATIVE_HEADER.unpack_from(data, start)
    if (name, major, minor, low, high) != (*identity, 0, count - 1):
        raise ValueError("Unsupported resource table")
    tokens = token_message_table(kind, identity, count)
    if shared_offsets and not tokens:
        raise ValueError("Shared offsets require the Slim message layout")
    if not 1 <= count <= 4096 and not tokens:
        raise ValueError("Invalid entry count")
    index_start = start + NATIVE_HEADER.size
    base = index_start + count * 2
    if base > len(data):
        raise ValueError("Truncated offset table")
    entries: Entries = []
    cursor = base
    seen: dict[int, bytes] = {}
    for index in range(count):
        offset = struct.unpack_from(">H", data, index_start + 2 * index)[0]
        if offset == 0xFFFF:
            if index == 0:
                raise ValueError("Missing language name")
            entries.append(None)
            continue
        if shared_offsets and offset in seen:
            entries.append(seen[offset])
            continue
        if base + offset != cursor or cursor >= len(data):
            raise ValueError(f"Noncanonical or invalid offset at entry {index}")
        if index == 0 or kind == "message":
            end = string_end(
                data, cursor, min(len(data), base + 0xFFFF), tokens=tokens and index != 0
            )
            if end == -1:
                raise ValueError(f"Missing terminator at entry {index}")
        else:
            end = cursor + 24
        if end > len(data) or end > base + 0xFFFF:
            raise ValueError(f"Truncated resource at entry {index}")
        entry = data[cursor:end]
        entries.append(entry)
        if shared_offsets and index != 0:
            seen[offset] = entry
        cursor = end
    return entries, cursor


def pack_native(
    entries: Entries,
    kind: Kind,
    *,
    identity: tuple[bytes, int, int] = (b"PowerUSB", 2, 5),
    share_except: frozenset[int] | None = None,
) -> bytes:
    tokens = token_message_table(kind, identity, len(entries))
    if (not 1 <= len(entries) <= 4096 and not tokens) or not entries or not entries[0]:
        raise ValueError("Invalid resource table")
    if share_except is not None and not tokens:
        raise ValueError("Shared offsets require the Slim message layout")
    offsets = bytearray()
    pool = bytearray()
    seen: dict[bytes, int] = {}
    for index, entry in enumerate(entries):
        if entry is None:
            offsets.extend(b"\xff\xff")
            continue
        if index == 0 or kind == "message":
            if string_end(entry, 0, len(entry), tokens=tokens and index != 0) != len(entry):
                raise ValueError(f"Invalid string at entry {index}")
        elif len(entry) != 24:
            raise ValueError(f"Invalid bitmap at entry {index}")
        # Keep the language name and renderer-matched translations at unique
        # offsets. Share only byte-identical, complete untranslated strings.
        if share_except is not None and index != 0 and index not in share_except:
            if entry in seen:
                offsets.extend(struct.pack(">H", seen[entry]))
                continue
            seen[entry] = len(pool)
        if len(pool) >= 0xFFFF or len(pool) + len(entry) > 0xFFFF:
            raise ValueError("Resource pool overflow")
        offsets.extend(struct.pack(">H", len(pool)))
        pool.extend(entry)
    header = NATIVE_HEADER.pack(*identity, 0, len(entries) - 1)
    return header + offsets + pool


def wrap_resource(payload: bytes) -> bytes:
    size = HEADER_SIZE + len(payload)
    header = bytearray(HEADER_SIZE)
    header[:14] = SUBTYPE
    header[14] = (size + 0x41) & 255
    struct.pack_into(">I", header, 16, size)
    header[20] = (size + 0xB8) & 255
    struct.pack_into(">H", header, 30, 1)
    return bytes(value ^ 255 for value in header) + payload


def unpack_resource(
    data: bytes,
    kind: Kind,
    *,
    expected_trailer: bytes = b"",
    count: int | None = None,
    identity: tuple[bytes, int, int] = (b"PowerUSB", 2, 5),
    shared_offsets: bool = False,
) -> Entries:
    if len(data) < HEADER_SIZE:
        raise ValueError("Truncated resource container")
    header = bytes(value ^ 255 for value in data[:HEADER_SIZE])
    size = len(data)
    if (
        header[:14] != SUBTYPE
        or struct.unpack_from(">I", header, 16)[0] != size
        or header[14] != (size + 0x41) & 255
        or header[20] != (size + 0xB8) & 255
        or struct.unpack_from(">H", header, 30)[0] != 1
    ):
        raise ValueError("Invalid resource container")
    entries, end = read_native(
        data,
        HEADER_SIZE,
        kind,
        COUNTS[kind] if count is None else count,
        identity=identity,
        shared_offsets=shared_offsets,
    )
    if (expected_trailer and kind != "message") or data[end:] != expected_trailer:
        raise ValueError("Unexpected trailing resource data")
    return entries
