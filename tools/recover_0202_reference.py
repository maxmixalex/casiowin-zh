# SPDX-License-Identifier: GPL-3.0-only
"""Reconstruct the historical 02.02 research fixture, never a device image.

Inputs are a private initialized 2011.0801.1932 dump and a 2011.0801.1921
archive. Output is a Boot/OS prefix for local Emu98 tests, without storage.
The historical program and model descriptor are retained from the owner.
"""

import argparse
from hashlib import sha256
from pathlib import Path

START = 0x10000
END = 0x250000
CHECKSUM = END - 8
OWNER = "36455f06a633bcc5eb87ffcc6c25971e811e05b0ae7a92f1b5bac8b53efaacee"
DONOR = "a2bdaf281c1b888b83e68852e1a252c12691b4cc55270ae0a21b267e389090d0"
REFERENCE = "8f42899d8752ff82f5db1db32ce240ef4ce08b6f203f06228e041f5a39145bb8"


def recover(owner: bytes, donor: bytes) -> bytes:
    if len(owner) != 0x400000 or len(donor) not in (END, 0x270000, 0x400000):
        raise ValueError("Expected a full owner dump and a complete donor prefix")
    for blob, expected in ((owner, OWNER), (donor, DONOR)):
        if sha256(blob[START:END]).hexdigest() != expected:
            raise ValueError("Unexpected input OS")
    result = bytearray(owner[:END])
    for begin, end in ((0x1D3756, 0x1D3A62), (0x231AA8, 0x24F498)):
        result[begin:end] = donor[begin:end]
    result[CHECKSUM : CHECKSUM + 4] = sum(result[START:CHECKSUM]).to_bytes(4, "big")
    if sha256(result[START:]).hexdigest() != REFERENCE:
        raise ValueError("Incorrect reconstructed OS")
    return bytes(result)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("owner", type=Path)
    parser.add_argument("donor", type=Path)
    parser.add_argument("prefix", type=Path)
    args = parser.parse_args()
    result = recover(args.owner.read_bytes(), args.donor.read_bytes())
    with args.prefix.open("xb") as stream:
        stream.write(result)
    print(REFERENCE)


if __name__ == "__main__":
    main()
