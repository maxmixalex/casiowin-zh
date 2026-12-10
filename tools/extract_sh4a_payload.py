# SPDX-License-Identifier: GPL-3.0-only
"""Decode a locally extracted CASIOWIN updater RCDATA resource.

Input is the compressed PE resource, not the installer executable. Only the
known 4 MiB and 0x270000-byte image layouts are accepted. Some official
updaters omit one bootcode literal at compressed offset 0x3000; verify the
entire decompression and the stock OS checksum before creating any output.
A valid checksum does not establish CPU architecture; this decoder can also
accept SH3 payloads. Audit the decoded image with firmware_matrix.
"""

import argparse
import struct
from pathlib import Path


def decompress(data: bytes) -> bytes:
    if len(data) < 5:
        raise ValueError("Truncated resource")
    size = struct.unpack_from("<I", data)[0]
    if size not in (0x270000, 0x400000):
        raise ValueError("Unexpected image length")
    window = bytearray(4096)
    cursor, pos = 4080, 4
    output = bytearray()
    while len(output) < size:
        flags = data[pos]
        pos += 1
        for bit in range(8):
            if flags & (1 << bit):
                value = data[pos]
                pos += 1
                window[cursor] = value
                output.append(value)
                cursor = (cursor + 1) & 4095
            else:
                a, b = data[pos : pos + 2]
                pos += 2
                offset = a | ((b & 0xF0) << 4)
                for i in range((b & 15) + 3):
                    value = window[(offset + i) & 4095]
                    window[cursor] = value
                    output.append(value)
                    cursor = (cursor + 1) & 4095
            if len(output) >= size:
                break
    if len(output) != size or pos != len(data):
        raise ValueError("Compressed stream length mismatch")
    if output[0x10000:0x10008] != b"CASIOWIN":
        raise ValueError("Not a CASIOWIN OS image")
    if (
        struct.unpack_from(">I", output, 0x24FFF8)[0]
        != sum(output[0x10000:0x24FFF8]) & 0xFFFFFFFF
    ):
        raise ValueError("Original OS checksum mismatch")
    return bytes(output)


def decode(data: bytes) -> bytes:
    candidates = [data]
    if len(data) > 0x3000:
        candidates.append(data[:0x3000] + b"\xdc" + data[0x3000:])
    for candidate in candidates:
        try:
            return decompress(candidate)
        except (ValueError, IndexError, struct.error):
            continue
    raise ValueError("No verified CASIOWIN decoding")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("resource", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        decoded = decode(args.resource.read_bytes())
        with args.output.open("xb") as stream:
            stream.write(decoded)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"extract-sh4a: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
