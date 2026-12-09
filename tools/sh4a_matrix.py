"""Inspect and compose CASIOWIN 4 MiB images for offline emulation ONLY.

Erased bytes are candidates for further analysis, not proven free space.
No device I/O, patch relocation, or updater execution is implemented here.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path

START = 0x10000
END = 0x250000
FULL = 0x400000


def os_region(data: bytes) -> bytes:
    if len(data) == END - START:
        region = data
    elif len(data) in (END + 0x20000, FULL):
        region = data[START:END]
    else:
        raise ValueError("unsupported image size")
    if not region.startswith(b"CASIOWIN"):
        raise ValueError("missing CASIOWIN signature")
    expected = int.from_bytes(region[-8:-4], "big")
    if sum(region[:-8]) & 0xFFFFFFFF != expected:
        raise ValueError("OS checksum mismatch")
    return region


def inspect(data: bytes) -> dict:
    region = os_region(data)
    runs = sorted(
        (m for m in re.finditer(rb"\xff+", region[:-8]) if len(m.group()) >= 256),
        key=lambda m: (-len(m.group()), m.start()),
    )
    return {
        "os_sha256": hashlib.sha256(region).hexdigest(),
        "os_checksum": region[-8:-4].hex(),
        "header_version": region[0x20:0x29].decode("ascii", errors="replace"),
        "erased_runs_ge_256": [
            {"offset": hex(START + m.start()), "size": len(m.group())} for m in runs
        ],
        "installable": False,
    }


def compose(base: bytes, donor: bytes) -> bytes:
    if len(base) != FULL:
        raise ValueError("base must be a complete 4 MiB image")
    os_region(base)
    return base[:START] + os_region(donor) + base[END:]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    audit = commands.add_parser("inspect")
    audit.add_argument("image", type=Path)
    build = commands.add_parser("compose")
    build.add_argument("base", type=Path)
    build.add_argument("donor", type=Path)
    build.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "inspect":
            print(json.dumps(inspect(args.image.read_bytes()), indent=2))
        else:
            image = compose(args.base.read_bytes(), args.donor.read_bytes())
            with args.output.open("xb") as out:
                out.write(image)
            print("Created emulator-only image; not approved for hardware flashing.")
    except (OSError, ValueError) as exc:
        parser.exit(1, f"error: {exc}\n")


if __name__ == "__main__":
    main()
