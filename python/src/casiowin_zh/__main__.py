# SPDX-License-Identifier: GPL-3.0-only
"""Compile audited localization resources and a local reversible patch."""

import argparse
import json
import sys
from pathlib import Path

from casiowin_zh.build import build_localization
from casiowin_zh.catalog import LOCALE
from casiowin_zh.native import sha256
from casiowin_zh.packet import make_packet


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path, help="Locally owned 4 MiB ROM")
    parser.add_argument("--out", type=Path, required=True, help="New output directory")
    parser.add_argument("--catalog", type=Path, default=LOCALE, help="Locale source directory")
    parser.add_argument(
        "--preview", action="store_true", help="Compile edits for offline simulation only"
    )
    args = parser.parse_args()
    rom_path = Path(args.rom).resolve()
    output = Path(args.out).resolve()
    try:
        if output.exists():
            raise ValueError("Output directory must not exist")
        rom = rom_path.read_bytes()
        result = build_localization(rom, args.catalog, preview=args.preview)
        files = {
            "ZH_CN.G1L": result.language,
            "ZH_MENU.G1N": result.menu,
            ("preview-overlay.json" if args.preview else "simulation-overlay.json"): (
                json.dumps(result.manifest, indent=2) + "\n"
            ).encode(),
        }
        if not args.preview:
            files["ZH_PATCH.BIN"] = make_packet(rom, result)
        if rom_path.read_bytes() != rom:
            raise ValueError("Input changed during the build")
        output.mkdir(parents=True, exist_ok=False)
        for name, payload in files.items():
            with (output / name).open("xb") as stream:
                stream.write(payload)
        print(json.dumps({name: sha256(payload) for name, payload in files.items()}, indent=2))
    except (OSError, ValueError, KeyError) as exc:
        print(f"casiowin-zh: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
