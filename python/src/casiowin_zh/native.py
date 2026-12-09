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


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_native(
    data: bytes,
    start: int,
    kind: Kind,
    count: int,
    *,
    identity: tuple[bytes, int, int] = (b"PowerUSB", 2, 5),
) -> tuple[Entries, int]:
    """Read a canonical offset table, preserving absent entries."""
    if start < 0 or start + NATIVE_HEADER.size > len(data):
        raise ValueError("Truncated native resource header")
    name, major, minor, low, high = NATIVE_HEADER.unpack_from(data, start)
    if (name, major, minor, low, high) != (*identity, 0, count - 1):
        raise ValueError("Unsupported resource table")
    if not 1 <= count <= 4096:
        raise ValueError("Invalid entry count")
    index_start = start + NATIVE_HEADER.size
    base = index_start + count * 2
    if base > len(data):
        raise ValueError("Truncated offset table")
    entries: Entries = []
    cursor = base
    for index in range(count):
        offset = struct.unpack_from(">H", data, index_start + 2 * index)[0]
        if offset == 0xFFFF:
            if index == 0:
                raise ValueError("Missing language name")
            entries.append(None)
            continue
        if base + offset != cursor or cursor >= len(data):
            raise ValueError(f"Noncanonical or invalid offset at entry {index}")
        if index == 0 or kind == "message":
            end = data.find(b"\0", cursor, min(len(data), base + 0xFFFF))
            if end == -1:
                raise ValueError(f"Missing terminator at entry {index}")
            end += 1
        else:
            end = cursor + 24
        if end > len(data) or end > base + 0xFFFF:
            raise ValueError(f"Truncated resource at entry {index}")
        entries.append(data[cursor:end])
        cursor = end
    return entries, cursor


def pack_native(
    entries: Entries, kind: Kind, *, identity: tuple[bytes, int, int] = (b"PowerUSB", 2, 5)
) -> bytes:
    if not 1 <= len(entries) <= 4096 or not entries[0]:
        raise ValueError("Invalid resource table")
    offsets = bytearray()
    pool = bytearray()
    for index, entry in enumerate(entries):
        if entry is None:
            offsets.extend(b"\xff\xff")
            continue
        if index == 0 or kind == "message":
            if not entry.endswith(b"\0") or b"\0" in entry[:-1]:
                raise ValueError(f"Invalid string at entry {index}")
        elif len(entry) != 24:
            raise ValueError(f"Invalid bitmap at entry {index}")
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
        data, HEADER_SIZE, kind, COUNTS[kind] if count is None else count, identity=identity
    )
    if (expected_trailer and kind != "message") or data[end:] != expected_trailer:
        raise ValueError("Unexpected trailing resource data")
    return entries
