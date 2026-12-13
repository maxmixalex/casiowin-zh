# SPDX-License-Identifier: GPL-3.0-only
"""Experimental split recovery storage. No device writer or distributable ROM data.

The stock half is created from local stock bytes. The forward half contains
only replacement bytes, with no unchanged stock-page payload. The existing
private CSWOFF01 descriptor authenticates the reconstructed CSWPAGE1 archive.
"""

import argparse
import hashlib
import json
import struct
from collections.abc import Sequence
from pathlib import Path

PAGE = 4096
MASK = PAGE // 8
MAX_BLOCK = PAGE + MASK
MAX_PAGES = 36 * 16
HEADER = struct.Struct(">8sHHI")
STOCK_MAGIC = b"CSWSTK02"
FORWARD_MAGIC = b"CSWDIF02"
RECORD = struct.Struct(">HHH")
OS_START = 0x10000
OS_END = 0x250000
ROM_SIZE = 0x400000
SECTOR = 0x10000


def encode_block(data: bytes) -> bytes | None:
    """Reference for the bounded 1024-slot SH encoder; None selects raw bytes."""
    if not 0 < len(data) <= MAX_BLOCK:
        raise ValueError("Invalid compression block size")
    table = [-1] * 1024
    out = bytearray()

    def key(pos: int) -> int:
        word = int.from_bytes(data[pos : pos + 4], "big")
        return ((word * 2654435761) & 0xFFFFFFFF) >> 22

    def extension(n: int) -> None:
        if n >= 15:
            n -= 15
            while n >= 255:
                out.append(255)
                n -= 255
            out.append(n)

    def sequence(start: int, end: int, distance: int, length: int) -> None:
        count = end - start
        out.append((min(count, 15) << 4) | min(length, 15))
        extension(count)
        out.extend(data[start:end])
        if distance:
            out.extend(struct.pack("<H", distance))
            extension(length)

    pos = anchor = 0
    while len(data) - pos >= 12:
        h = key(pos)
        previous = table[h]
        table[h] = pos
        if previous < 0 or data[previous : previous + 4] != data[pos : pos + 4]:
            pos += 1
            continue
        limit = len(data) - 5 - pos
        length = 4
        while length < limit and data[previous + length] == data[pos + length]:
            length += 1
        sequence(anchor, pos, pos - previous, length - 4)
        if len(out) >= len(data):
            return None
        end = pos + length
        for index in range(end - 2, end):
            if len(data) - index >= 4:
                table[key(index)] = index
        pos = anchor = end
    sequence(anchor, len(data), 0, 0)
    return bytes(out) if len(out) < len(data) else None


def decode_block(data: bytes, size: int) -> bytes:
    """Strict independent LZ4 block decoder, matching page_codec.cpp."""
    if not 0 < size <= MAX_BLOCK or not 0 < len(data) <= MAX_BLOCK:
        raise ValueError("Invalid block bounds")
    out = bytearray()
    pos = 0

    def extension(length: int) -> int:
        nonlocal pos
        if length == 15:
            while pos < len(data):
                value = data[pos]
                pos += 1
                length += value
                if length > MAX_BLOCK:
                    raise ValueError("Overlong extension")
                if value != 255:
                    break
            else:
                raise ValueError("Truncated extension")
        return length

    while pos < len(data):
        token = data[pos]
        pos += 1
        literals = extension(token >> 4)
        if literals > len(data) - pos or literals > size - len(out):
            raise ValueError("Literal bounds")
        out.extend(data[pos : pos + literals])
        pos += literals
        if pos == len(data):
            if token & 15 or not literals or len(out) != size:
                raise ValueError("Invalid terminal sequence")
            return bytes(out)
        if len(data) - pos < 2 or len(out) == size:
            raise ValueError("Truncated or trailing match")
        distance = int.from_bytes(data[pos : pos + 2], "little")
        pos += 2
        match = extension(token & 15) + 4
        if not 0 < distance <= len(out) or match > size - len(out):
            raise ValueError("Match bounds")
        for _ in range(match):
            out.append(out[-distance])
    raise ValueError("Missing terminal literals")


def _page_count(count: int) -> None:
    if not 0 < count <= MAX_PAGES or count % 16:
        raise ValueError("Invalid sector/page count")


def _header(data: bytes, magic: bytes) -> tuple[int, int]:
    if len(data) < HEADER.size:
        raise ValueError("Truncated archive header")
    tag, count, extra, size = HEADER.unpack_from(data)
    if tag != magic or size != len(data):
        raise ValueError("Invalid archive identity or size")
    _page_count(count)
    return count, extra


def pack_stock(pages: Sequence[bytes]) -> bytes:
    """Create private stock archive, deduplicating complete original pages."""
    _page_count(len(pages))
    unique: dict[bytes, int] = {}
    indices = bytearray()
    for page in pages:
        if len(page) != PAGE:
            raise ValueError("Incomplete stock page")
        indices.extend(struct.pack(">H", unique.setdefault(page, len(unique))))
    blobs = [encode_block(page) or page for page in unique]
    directory = b"".join(struct.pack(">H", len(blob)) for blob in blobs)
    payload = bytes(indices) + directory + b"".join(blobs)
    return HEADER.pack(STOCK_MAGIC, len(pages), len(unique), HEADER.size + len(payload)) + payload


def unpack_stock(data: bytes) -> list[bytes]:
    count, unique = _header(data, STOCK_MAGIC)
    if not 0 < unique <= count or HEADER.size + 2 * (count + unique) > len(data):
        raise ValueError("Invalid stock directory")
    indices = struct.unpack_from(f">{count}H", data, HEADER.size)
    lengths = struct.unpack_from(f">{unique}H", data, HEADER.size + 2 * count)
    next_index = 0
    for index in indices:
        if index >= unique or index > next_index:
            raise ValueError("Invalid stock index order")
        if index == next_index:
            next_index += 1
    if next_index != unique:
        raise ValueError("Unused stock index")
    pos = HEADER.size + 2 * (count + unique)
    pages = []
    for length in lengths:
        if not 0 < length <= PAGE or length > len(data) - pos:
            raise ValueError("Invalid stock record bounds")
        blob = data[pos : pos + length]
        pages.append(blob if length == PAGE else decode_block(blob, PAGE))
        pos += length
    if pos != len(data) or len(set(pages)) != unique:
        raise ValueError("Trailing or duplicate stock record")
    return [pages[index] for index in indices]


def replacement_records(stock: bytes, target: bytes) -> list[tuple[int, bytes]]:
    """Only changed target bytes, in ascending disjoint runs or bitmap order."""
    if len(stock) != PAGE or len(target) != PAGE:
        raise ValueError("Incomplete endpoint page")
    if stock == target:
        return [(0, b"")]
    mask = bytearray(MASK)
    values = bytearray()
    runs = bytearray()
    pos = 0
    while pos < PAGE:
        if stock[pos] == target[pos]:
            pos += 1
            continue
        start = pos
        while pos < PAGE and stock[pos] != target[pos]:
            mask[pos // 8] |= 1 << (pos % 8)
            values.append(target[pos])
            pos += 1
        runs.extend(struct.pack(">HH", start, pos - start))
        runs.extend(target[start:pos])
    result = [(2, bytes(mask + values))]
    if len(runs) <= MAX_BLOCK:
        result.append((1, bytes(runs)))
    return result


def apply_delta(stock: bytes, kind: int, data: bytes) -> bytes:
    if len(stock) != PAGE or len(data) > MAX_BLOCK:
        raise ValueError("Invalid delta bounds")
    if kind == 0 and not data:
        return stock
    result = bytearray(stock)
    if kind == 2:
        if len(data) <= MASK or sum(x.bit_count() for x in data[:MASK]) != len(data) - MASK:
            raise ValueError("Invalid bitmap delta")
        pos = MASK
        for i in range(PAGE):
            if data[i // 8] & (1 << (i % 8)):
                result[i] = data[pos]
                pos += 1
    elif kind == 1 and data:
        pos = end = 0
        while pos < len(data):
            if len(data) - pos < 4:
                raise ValueError("Truncated run")
            start, length = struct.unpack_from(">HH", data, pos)
            pos += 4
            if start < end or not 0 < length <= PAGE - start or length > len(data) - pos:
                raise ValueError("Invalid run bounds")
            end = start + length
            result[start:end] = data[pos : pos + length]
            pos += length
    else:
        raise ValueError("Invalid delta type")
    return bytes(result)


def pack_forward(stock: Sequence[bytes], target: Sequence[bytes]) -> bytes:
    _page_count(len(stock))
    if len(target) != len(stock):
        raise ValueError("Endpoint page count mismatch")
    directory = bytearray()
    payload = bytearray()
    for old, new in zip(stock, target, strict=True):
        candidates = []
        for kind, raw in replacement_records(old, new):
            blob = (encode_block(raw) or raw) if raw else raw
            candidates.append((len(blob), len(raw), kind, blob))
        encoded_size, raw_size, kind, blob = min(candidates)
        directory.extend(RECORD.pack(kind, raw_size, encoded_size))
        payload.extend(blob)
    return (
        HEADER.pack(FORWARD_MAGIC, len(stock), 0, HEADER.size + len(directory) + len(payload))
        + directory
        + payload
    )


def unpack_forward(stock: Sequence[bytes], data: bytes) -> list[bytes]:
    count, reserved = _header(data, FORWARD_MAGIC)
    if reserved != 0 or count != len(stock) or HEADER.size + RECORD.size * count > len(data):
        raise ValueError("Invalid forward directory")
    pos = HEADER.size + RECORD.size * count
    result = []
    for i, page in enumerate(stock):
        kind, raw_size, encoded = RECORD.unpack_from(data, HEADER.size + RECORD.size * i)
        if not encoded <= raw_size <= MAX_BLOCK or encoded > len(data) - pos:
            raise ValueError("Invalid forward record bounds")
        if kind == 0:
            if raw_size != 0 or encoded != 0:
                raise ValueError("Unchanged record has payload")
        elif kind not in (1, 2) or not encoded:
            raise ValueError("Invalid changed record")
        blob = data[pos : pos + encoded]
        raw = blob if encoded == raw_size else decode_block(blob, raw_size)
        result.append(apply_delta(page, kind, raw))
        pos += encoded
    if pos != len(data):
        raise ValueError("Trailing forward data")
    return result


def split_legacy(packed: bytes) -> tuple[list[bytes], list[bytes]]:
    if len(packed) < PAGE or packed[:8] != b"CSWPAGE1":
        raise ValueError("Invalid original page archive")
    count, unique = struct.unpack_from(">II", packed, 8)
    if count % 32 or not 0 < count <= 2 * MAX_PAGES or not 0 < unique <= count:
        raise ValueError("Invalid original page count")
    if len(packed) != PAGE * (1 + unique):
        raise ValueError("Invalid original archive size")
    indices = struct.unpack_from(f">{count}H", packed, 16)
    if set(indices) != set(range(unique)) or any(packed[16 + 2 * count : PAGE]):
        raise ValueError("Invalid original page map")
    pages = [packed[PAGE * (1 + i) : PAGE * (2 + i)] for i in range(unique)]
    if len(set(pages)) != unique:
        raise ValueError("Duplicate original page")
    stock: list[bytes] = []
    target: list[bytes] = []
    for base in range(0, count, 32):
        stock.extend(pages[i] for i in indices[base : base + 16])
        target.extend(pages[i] for i in indices[base + 16 : base + 32])
    return stock, target


def combine_legacy(stock: Sequence[bytes], target: Sequence[bytes]) -> bytes:
    _page_count(len(stock))
    if len(stock) != len(target):
        raise ValueError("Endpoint count mismatch")
    pages: dict[bytes, int] = {}
    indices = bytearray()
    for base in range(0, len(stock), 16):
        for page in [*stock[base : base + 16], *target[base : base + 16]]:
            if len(page) != PAGE:
                raise ValueError("Incomplete endpoint")
            indices.extend(struct.pack(">H", pages.setdefault(page, len(pages))))
    return (b"CSWPAGE1" + struct.pack(">II", len(indices) // 2, len(pages)) + indices).ljust(
        PAGE, b"\0"
    ) + b"".join(pages)


def _plan(plan: bytes) -> tuple[int, ...]:
    if len(plan) < 188 or plan[:8] != b"CSWOFF01":
        raise ValueError("Invalid private plan")
    count = struct.unpack_from(">I", plan, 8)[0]
    if not 0 < count <= 36 or len(plan) != 188 + 8 * count:
        raise ValueError("Invalid private sector count")
    sectors = struct.unpack_from(f">{count}I", plan, 188)
    reverse = struct.unpack_from(f">{count}I", plan, 188 + 4 * count)
    if (
        len(set(sectors)) != count
        or set(sectors) != set(reverse)
        or sectors[-1] != OS_END - SECTOR
        or reverse[-1] != OS_END - SECTOR
        or any(x % SECTOR or not OS_START <= x < OS_END for x in sectors)
    ):
        raise ValueError("Invalid or protected sectors")
    return sectors


def expand(stock_archive: bytes, forward: bytes, plan: bytes) -> bytes:
    """Authenticate exact legacy archive with existing descriptor; never write OS."""
    sectors = _plan(plan)
    stock = unpack_stock(stock_archive)
    if len(stock) != len(sectors) * 16:
        raise ValueError("Stock archive does not match plan")
    rebuilt = combine_legacy(stock, unpack_forward(stock, forward))
    if (
        len(rebuilt) != struct.unpack_from(">I", plan, 16)[0]
        or hashlib.sha256(rebuilt).digest() != plan[92:124]
    ):
        raise ValueError("Reconstructed archive digest mismatch")
    return rebuilt


def backup_live(rom: bytes, forward: bytes, plan: bytes) -> bytes:
    """Generate only from an intact local stock OS; no prebuilt stock archive needed."""
    sectors = _plan(plan)
    if len(rom) != ROM_SIZE or hashlib.sha256(rom[OS_START:OS_END]).digest() != plan[28:60]:
        raise ValueError("Local stock OS does not match plan")
    pages = [rom[p : p + PAGE] for s in sectors for p in range(s, s + SECTOR, PAGE)]
    archive = pack_stock(pages)
    expand(archive, forward, plan)
    return archive


def split_descriptor(plan: bytes, forward: bytes) -> bytes:
    """Bind the compressed forward file and both exact OS endpoints."""
    sectors = _plan(plan)
    count, reserved = _header(forward, FORWARD_MAGIC)
    if reserved or count != len(sectors) * 16 or len(forward) > ROM_SIZE - OS_END:
        raise ValueError("Forward descriptor mismatch")
    result = bytearray(plan)
    result[:8] = b"CSWSPL02"
    struct.pack_into(">I", result, 16, len(forward))
    result[92:124] = hashlib.sha256(forward).digest()
    return bytes(result)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path, help="Existing private offline package directory")
    parser.add_argument("--rom", type=Path, required=True, help="Local stock ROM")
    parser.add_argument("--out", type=Path, required=True, help="New private output directory")
    parser.add_argument(
        "--device-only",
        action="store_true",
        help="Output only the forward descriptor and language resources; omit original backup",
    )
    args = parser.parse_args()
    try:
        original = (args.package / "ZH_PAGE.BIN").read_bytes()
        plan = (args.package / "host-plan.bin").read_bytes()
        stock, target = split_legacy(original)
        forward = pack_forward(stock, target)
        backup = backup_live(args.rom.read_bytes(), forward, plan)
        if expand(backup, forward, plan) != original:
            raise ValueError("Noncanonical reconstructed archive")
        descriptor = split_descriptor(plan, forward)
        files = {"ZH_PATCH.BIN": descriptor + forward}
        if args.device_only:
            # Do not create a stock backup in the device input bundle. The
            # Add-in generates it locally before the first OS write.
            for name, size_offset, digest_offset in (
                ("ZH_CN.G1L", 20, 124),
                ("ZH_MENU.G1N", 24, 156),
            ):
                data = (args.package / name).read_bytes()
                if (
                    len(data) != struct.unpack_from(">I", plan, size_offset)[0]
                    or hashlib.sha256(data).digest() != plan[digest_offset : digest_offset + 32]
                ):
                    raise ValueError(f"Invalid language resource: {name}")
                files[name] = data
        else:
            files["ZHBACKUP.BIN"] = backup
        args.out.mkdir(parents=True, exist_ok=False)
        for name, data in files.items():
            (args.out / name).write_bytes(data)
        print(
            json.dumps({"original": len(original), "stock": len(backup), "forward": len(forward)})
        )
    except (OSError, ValueError) as exc:
        parser.exit(1, f"casiowin-compressed-recovery: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
