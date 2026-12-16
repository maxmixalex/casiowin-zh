# SPDX-License-Identifier: GPL-3.0-only
"""Pack staged localizations, never stock images or whole sector backups.

Each subdirectory contains a private stock.bin. With python/src on PYTHONPATH,
the localization pipeline builds the three outputs in memory. Alternatively,
supply the cached localized.bin, ZH_CN.G1L and ZH_MENU.G1N alongside it. The catalog contains only forward
edits, language resources, endpoint fingerprints and sector schedules.
"""

import argparse
import collections
import hashlib
import re
import struct
from collections.abc import Iterable, Iterator
from pathlib import Path

SECTOR = 65536
END = 0x250000
CHUNK = 1536
FILE_CHUNK = 1024
STRIDE = 12
DEPTH = 5


Token = tuple[int, int, int]  # compressed position, initial skip, expansion depth
Match = tuple[bytes, int, list[Token]]


def compress(data: list[bytes], base: int = 0) -> tuple[bytearray, dict[bytes, int]]:
    """Bounded-depth dictionary. Each reference starts at an earlier token
    and encodes its initial skip in seven bits, allowing random slice reads."""
    idx: dict[bytes, list[Match]] = collections.defaultdict(list)
    out = bytearray()

    def encode(v: bytes) -> int:
        start = len(out)
        i = 0
        plain = 0
        table: list[Token] = []

        def literal(x: int, y: int) -> None:
            for pos in range(x, y, 127):
                n = min(y - pos, 127)
                table.extend((len(out), skip, 0) for skip in range(n))
                out.append(n)
                out.extend(v[pos : pos + n])

        while i < len(v):
            best = 0
            for x, j, t in idx.get(v[i : i + 6], [])[-20:]:
                if x[j : j + best + 1] != v[i : i + best + 1]:
                    continue
                k = 6
                limit = min(128, len(x) - j, len(v) - i)
                while k < limit and x[j + k] == v[i + k]:
                    k += 1
                while k > best and any(t[a][2] >= DEPTH for a in range(j, j + k)):
                    k -= 1
                if k > best:
                    best = k
                    src = t[j][:2]
                    tr = t
                    match_start = j
            if best < 6:
                i += 1
                continue
            literal(plain, i)
            table.extend((len(out), skip, 1 + tr[match_start + skip][2]) for skip in range(best))
            out.append(best + 127)
            out.extend((((src[0] + base) << 7) + src[1]).to_bytes(4, "big"))
            i += best
            plain = i
        literal(plain, i)
        for j in range(len(v) - 5):
            key = v[j : j + 6]
            q = idx[key]
            if len(q) < 24:
                q.append((v, j, table))
        return start

    counts = collections.Counter(data)
    addresses = {}
    for b in sorted(counts, key=lambda x: (-len(x) * counts[x], x)):
        addresses[b] = encode(b)
    return out, addresses


def edits(before: bytes, after: bytes) -> Iterator[tuple[int, bytes, bool]]:
    if len(before) != 0x400000 or len(after) != len(before) or before[:SECTOR] != after[:SECTOR]:
        raise ValueError("Expected a 4 MiB pair with identical bootcode")
    for sector in range(SECTOR, END, SECTOR):
        a, b = (x[sector : sector + SECTOR] for x in (before, after))
        diff = (int.from_bytes(a, "big") ^ int.from_bytes(b, "big")).to_bytes(SECTOR, "big")
        for m in re.finditer(rb"[^\0]+(?:\0{1,8}[^\0]+)*", diff):
            if sector == END - SECTOR and not (0xFFF8 <= m.start() < m.end() <= 0xFFFC):
                raise ValueError("Protected area changed")
            for pos in range(m.start(), m.end(), CHUNK):
                part = b[pos : min(pos + CHUNK, m.end())]
                # Place like fields together to share layout tables across releases.
                stripes = len(part) >= 700
                if stripes:
                    part = b"".join(part[i::STRIDE] for i in range(STRIDE))
                yield sector + pos, part, stripes


def digest(data: bytes) -> bytes:
    return hashlib.sha256(data).digest()


def build(folders: Iterable[Path]) -> bytearray:
    files: list[bytes] = []
    patches: list[bytes] = []
    rows = []
    for d in folders:
        a = (d / "stock.bin").read_bytes()
        if (d / "localized.bin").exists():
            b = (d / "localized.bin").read_bytes()
            res = [(d / name).read_bytes() for name in ("ZH_CN.G1L", "ZH_MENU.G1N")]
        else:
            from casiowin_zh.portable_package import build_package

            package = build_package(a)
            b = package["simulation.bin"]
            res = [package["ZH_CN.G1L"], package["ZH_MENU.G1N"]]
        changes = list(edits(a, b))
        touched = {pos // SECTOR for pos, _, _ in changes}
        hooks = {
            pos // SECTOR
            for pos, part, _ in changes
            if a[pos : pos + len(part)] != b"\xff" * len(part)
        }
        if not 1 <= len(touched) <= 6 or 36 not in touched:
            raise ValueError("Invalid sectors")
        payload = sorted(touched - hooks - {36})
        hook = sorted(hooks - {36})
        schedule = bytes([len(touched), *payload, *hook, 36]).ljust(7, b"\0") + bytes(
            [*hook, *payload, 36]
        ).ljust(6, b"\0")
        hashes = b"".join(map(digest, [a[SECTOR:END], b[SECTOR:END], *res]))
        files.extend(res)
        patches.extend(v for _, v, _ in changes)
        # Erased 1 KiB blocks at either end of a sector need no storage.
        spans = bytearray()
        for sector in schedule[1:7]:
            block = a[sector * SECTOR : (sector + 1) * SECTOR] if sector else b""
            first = (SECTOR - len(block.lstrip(b"\xff"))) // FILE_CHUNK
            last = (len(block.rstrip(b"\xff")) + FILE_CHUNK - 1) // FILE_CHUNK
            spans.extend((min(first, last), last))
        rows.append((hashes, schedule, res, changes, spans))
    if not rows or len({r[0][:32] for r in rows}) != len(rows):
        raise ValueError("Missing or duplicate OS")
    rows.sort(key=lambda row: row[0])
    # Each fixed-width record refers to its two file block lists, then the
    # sector extents and a sorted sequence of 8-byte edit descriptors.
    out = bytearray(b"CZ37" + struct.pack(">I", len(rows)) + bytes(153 * len(rows)))

    def pack(parts: list[bytes]) -> dict[bytes, bytes]:
        stream, addr = compress(parts, len(out))
        start = len(out)
        out.extend(stream)
        return {k: (v + start).to_bytes(3, "big") for k, v in addr.items()}

    idx = pack([x[i : i + FILE_CHUNK] for x in files for i in range(0, len(x), FILE_CHUNK)])
    patch = pack(patches)
    resources = {}
    for x in sorted(set(files)):
        resources[x] = len(out).to_bytes(3, "big")
        out.extend(len(x).to_bytes(2, "big"))
        for i in range(0, len(x), FILE_CHUNK):
            out.extend(idx[x[i : i + FILE_CHUNK]])
    for i, (hashes, schedule, res, changes, spans) in enumerate(rows):
        out.extend(spans)
        row = (
            hashes
            + schedule
            + b"".join(resources[x] for x in res)
            + len(out).to_bytes(3, "big")
            + len(changes).to_bytes(2, "big")
            + b"\0"
        )
        assert len(row) == 153
        out[8 + i * 153 : 8 + (i + 1) * 153] = row
        for pos, v, stripes in changes:
            out.extend(
                pos.to_bytes(3, "big")
                + (len(v) | (0x8000 if stripes else 0)).to_bytes(2, "big")
                + patch[v]
            )
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_bytes(build(sorted(x for x in args.root.iterdir() if x.is_dir())))
