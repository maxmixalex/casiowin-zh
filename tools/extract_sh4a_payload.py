# SPDX-License-Identifier: GPL-3.0-only
"""Decode a locally extracted CASIOWIN updater RCDATA resource.

Input is the compressed PE resource, not the installer executable. Only the
known 4 MiB and 0x270000-byte image layouts are accepted. Some official
updaters omit one compressed byte at compressed offset 0x3000; verify the
decoded boot window as well as the stream length and stock OS checksum.
A valid checksum does not establish CPU architecture; this decoder can also
accept SH3 payloads. Audit the decoded image with firmware_matrix.
"""

import argparse
import hashlib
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


# Some updaters omit one byte at offset 0x3000. Depending on the LZSS
# packing it belongs to a literal, a match or a flag byte. The OS checksum
# begins at 0x10000, so an incorrect boot literal can pass that check.
# Match eight bytes on each side and independently verify the decompressed
# 256-byte page against the archive dumps. Never guess on an unknown stream.
GAP = 0x3000
SH3_PAGE = (0x4300, "9d304c59c282beaa1a6d795ca51980836cc7439eba86f23fd543b182ea784b83")
SH4A_PAGE = (0x3A00, "efc2c2d5e67406fb892b4c328bb4a7cd4ac6136885f32e08529a32eaa24ae5dd")
GAP_FORMATS = {
    bytes.fromhex("8c00da9c10585e3334d8d006cf02cef1"): (0xD3, SH3_PAGE),
    bytes.fromhex("148c00da9c10585ed3b134d006cf02ce"): (0x33, SH3_PAGE),
    bytes.fromhex("00da9c10585e33d3d006eccf02cef189"): (0x34, SH3_PAGE),
    bytes.fromhex("da9c10585e33d334d006cf02cef18904"): (0xD8, SH3_PAGE),
    bytes.fromhex("ff1e2120e5042c52ff67d66867c2a073"): (0xDC, SH4A_PAGE),
}


def decode(data: bytes) -> bytes:
    repair = GAP_FORMATS.get(data[GAP - 8 : GAP + 8])
    try:
        if repair is None:
            return decompress(data)
        byte, (start, expected) = repair
        image = decompress(data[:GAP] + bytes([byte]) + data[GAP:])
    except (ValueError, IndexError, struct.error) as exc:
        raise ValueError("No verified CASIOWIN decoding") from exc
    if hashlib.sha256(image[start : start + 256]).hexdigest() != expected:
        raise ValueError("Unverified reconstructed boot window")
    return image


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
