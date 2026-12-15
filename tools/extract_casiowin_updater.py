# SPDX-License-Identifier: GPL-3.0-only
"""Recover local CASIOWIN resources from the known InstallShield/MSI updaters.

This is an offline reader of the observed archive format, not a general MSI
extractor. Never run the installer or any extracted PE. Output contains only
payloads passing the existing full decompression and original OS checksum.

InstallShield format reference: https://github.com/pawstas80/Unpacker
"""

import argparse
import hashlib
import json
import struct
import zlib
from collections.abc import Iterator
from pathlib import Path

from extract_sh4a_payload import decode

MAX_FILE = 64 * 1024 * 1024
CFB = bytes.fromhex("d0cf11e0a1b11ae1")
END_CHAIN = 0xFFFFFFFE


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def span(data: bytes, offset: int, size: int) -> bytes:
    require(0 <= offset <= offset + size <= len(data), "Truncated archive field")
    return data[offset : offset + size]


def u16(data: bytes, offset: int) -> int:
    return int.from_bytes(span(data, offset, 2), "little")


def u32(data: bytes, offset: int) -> int:
    return int.from_bytes(span(data, offset, 4), "little")


def pe_sections(data: bytes) -> tuple[int, int, list[tuple[int, int, int]]]:
    require(data[:2] == b"MZ", "Expected PE")
    pe = u32(data, 0x3C)
    require(span(data, pe, 4) == b"PE\0\0", "Invalid PE header")
    count, opt = u16(data, pe + 6), pe + 24
    opt_size = u16(data, pe + 20)
    require(0 < count <= 96 and u16(data, opt) == 0x10B, "Expected PE32")
    sections = []
    for i in range(count):
        pos = opt + opt_size + 40 * i
        rva, size, ptr = (u32(data, pos + j) for j in (12, 16, 20))
        span(data, ptr, size)
        sections.append((rva, size, ptr))
    return opt, max(ptr + size for _, size, ptr in sections), sections


def embedded_msi(data: bytes) -> bytes:
    _, overlay, _ = pe_sections(data)
    signature = b"InstallShield\0"
    pos = data.find(signature, overlay, min(len(data), overlay + 65536))
    require(pos >= 0, "No supported InstallShield overlay")
    count = u16(data, pos + len(signature))
    require(0 < count <= 256 and u32(data, pos + 16) == 0, "Unknown overlay format")
    pos += 46
    found = []
    for _ in range(count):
        name = span(data, pos, 260).split(b"\0", 1)[0]
        flags, size, compressed = u32(data, pos + 260), u32(data, pos + 268), u16(data, pos + 280)
        pos += 312
        raw = span(data, pos, size)
        pos += size
        if not name.lower().endswith(b".msi"):
            continue
        require(flags == 6 and compressed == 1, "Unsupported MSI envelope")
        key = bytes(x ^ b"\x13\x35\x86\x07"[i % 4] for i, x in enumerate(name))
        require(bool(key), "Empty entry name")
        tables = [bytes((~(v ^ ((x << 4 | x >> 4) & 255))) & 255 for x in range(256)) for v in key]
        decoded = bytearray(len(raw))
        for start in range(0, len(raw), 1024):
            chunk = raw[start : start + 1024]
            block = bytearray(len(chunk))
            for i, table in enumerate(tables):
                block[i :: len(key)] = chunk[i :: len(key)].translate(table)
            decoded[start : start + len(chunk)] = block
        inflater = zlib.decompressobj()
        msi = inflater.decompress(decoded, MAX_FILE + 1)
        require(
            inflater.eof and len(msi) <= MAX_FILE and msi.startswith(CFB), "Invalid embedded MSI"
        )
        found.append(msi)
    require(len(found) == 1, "Expected one MSI")
    return found[0]


def large_cfb_streams(data: bytes) -> Iterator[bytes]:
    require(data.startswith(CFB) and u16(data, 28) == 0xFFFE, "Invalid compound file")
    shift = u16(data, 30)
    require(shift in (9, 12), "Unsupported compound sector size")
    size = 1 << shift
    sectors = len(data) // size - 1
    require(len(data) % size == 0 and sectors > 0, "Truncated compound file")

    def sector(i: int) -> bytes:
        require(0 <= i < sectors, "Invalid sector index")
        return span(data, (i + 1) * size, size)

    def words(blob: bytes) -> list[int]:
        return [i for (i,) in struct.iter_unpack("<I", blob)]

    fat_count = u32(data, 44)
    require(0 < fat_count <= sectors, "Invalid FAT count")
    fat_sectors = [i for i in words(span(data, 76, 436)) if i < 0xFFFFFFFA]
    cur = u32(data, 68)
    difat_count = u32(data, 72)
    require(difat_count <= sectors, "Invalid DIFAT count")
    for _ in range(difat_count):
        row = words(sector(cur))
        fat_sectors.extend(i for i in row[:-1] if i < 0xFFFFFFFA)
        cur = row[-1]
    require(len(fat_sectors) == fat_count and len(set(fat_sectors)) == fat_count, "Invalid DIFAT")
    fat = [entry for i in fat_sectors for entry in words(sector(i))]

    def chain(i: int) -> bytes:
        visited = set()
        chunks = []
        while i != END_CHAIN:
            require(i < len(fat) and i not in visited, "Invalid compound chain")
            visited.add(i)
            chunks.append(sector(i))
            i = fat[i]
        return b"".join(chunks)

    directory = chain(u32(data, 48))
    for pos in range(0, len(directory), 128):
        entry = span(directory, pos, 128)
        length = int.from_bytes(entry[120:128], "little")
        # The firmware-bearing PE lives in a normal FAT stream, never MiniFAT.
        # The 02.01 updater splits its payloads across smaller PE streams.
        # Keep the normal FAT lower bound well above the MiniFAT range.
        if entry[66] != 2 or length < 1_000_000:
            continue
        require(length <= len(data), "Invalid stream length")
        blob = chain(u32(entry, 116))
        require(length <= len(blob), "Truncated stream")
        yield blob[:length]


def pe_rcdata(data: bytes) -> Iterator[tuple[int, int, bytes]]:
    opt, _, sections = pe_sections(data)
    rsrc = u32(data, opt + 96 + 16)
    if not rsrc:
        return

    def file_offset(rva: int, size: int) -> int:
        for start, length, ptr in sections:
            if start <= rva <= rva + size <= start + length:
                return ptr + rva - start
        raise ValueError("Resource RVA outside file sections")

    root = file_offset(rsrc, 16)

    def entries(relative: int) -> list[tuple[int, int]]:
        pos = root + relative
        count = u16(data, pos + 12) + u16(data, pos + 14)
        return list(struct.iter_unpack("<II", span(data, pos + 16, count * 8)))

    types = dict(entries(0))
    if 10 not in types or not types[10] & 0x80000000:
        return
    for rid, directory in entries(types[10] & 0x7FFFFFFF):
        if rid & 0x80000000 or not directory & 0x80000000:
            continue
        for lang, leaf in entries(directory & 0x7FFFFFFF):
            if leaf & 0x80000000:
                continue
            rva, length = u32(data, root + leaf), u32(data, root + leaf + 4)
            if length < 200_000:
                continue
            yield rid, lang, span(data, file_offset(rva, length), length)


def extract(data: bytes) -> Iterator[tuple[int, int, bytes]]:
    require(len(data) <= MAX_FILE, "Unsupported input size")
    count = 0
    for stream in large_cfb_streams(embedded_msi(data)):
        if not stream.startswith(b"MZ"):
            continue
        pe = u32(stream, 0x3C)
        if span(stream, pe, 4) != b"PE\0\0" or u16(stream, pe + 24) != 0x10B:
            continue  # Unrelated native 64-bit drivers are not firmware containers.
        for rid, lang, payload in pe_rcdata(stream):
            # Reject unrelated resource types before invoking the existing decoder.
            if u32(payload, 0) not in (0x270000, 0x400000):
                continue
            try:
                image = decode(payload)
            except ValueError:
                continue  # Other RCDATA blobs can have the same length prefix.
            count += 1
            yield rid, lang, image
    require(count > 0, "No verified firmware payloads found")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("updater", type=Path, help="Locally extracted InstallShield EXE")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        # Fully validate the input before creating outputs, and never overwrite a ROM.
        require(args.updater.stat().st_size <= MAX_FILE, "Unsupported input size")
        images = list(extract(args.updater.read_bytes()))
        args.output.mkdir(parents=True, exist_ok=True)
        report = []
        for rid, lang, image in images:
            digest = hashlib.sha256(image[0x10000:0x250000]).hexdigest()
            path = args.output / f"{args.updater.stem}-rc{rid}-{lang}-{digest[:12]}.bin"
            with path.open("xb") as stream:
                stream.write(image)
            report.append({"file": path.name, "os_sha256": digest, "bytes": len(image)})
        print(json.dumps(report, indent=2))
    except (OSError, ValueError, struct.error, zlib.error) as exc:
        parser.exit(1, f"extract-updater: {exc}\n")


if __name__ == "__main__":
    main()
