# SPDX-License-Identifier: GPL-3.0-only
"""Compose a private host-only transaction from a local full GII image.

This module does not generate an Add-in. Virtual cave selection does not
prove physical Flash safety. Never distribute the generated stock data.
"""

import argparse
import json
from pathlib import Path

from casiowin_zh.build import OS_END, OS_START
from casiowin_zh.native import sha256
from casiowin_zh.portable_mini import build_mini_experiment
from casiowin_zh.porting import build_menu_only
from casiowin_zh.relocation import local_package, verify_image


def build_package(rom: bytes) -> dict[str, bytes]:
    verify_image(rom)
    built = build_mini_experiment(rom)
    result = built.render
    menu, _, _ = build_menu_only(rom)
    if result.image[:OS_START] != rom[:OS_START] or result.image[OS_END:] != rom[OS_END:]:
        raise ValueError("Portable composition modified data outside OS")
    report: dict[str, object] = {
        "schema": "casiowin-offline-relocation/1",
        "simulation_only": True,
        "installable": False,
        "source_sha256": sha256(rom),
        "result_sha256": sha256(result.image),
        "legacy_context_rules": built.legacy_context_rules,
        "compat_context_rules": built.compat_context_rules,
        "pixel_labels": built.pixel_labels,
        "ranges": [
            {"offset": offset, "before": before.hex(), "after": after.hex()}
            for offset, before, after in result.ranges
        ],
    }
    files = local_package(
        rom, result.image, result.language, menu, report, protected_start=0x240000
    )
    return {
        **files,
        "simulation.bin": result.image,
        "ZH_CN.G1L": result.language,
        "ZH_MENU.G1N": menu,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        files = build_package(args.rom.read_bytes())
        args.out.mkdir(parents=True, exist_ok=False)
        for name, data in files.items():
            with (args.out / name).open("xb") as stream:
                stream.write(data)
        profile = json.loads(files["host-profile.json"])
        print(json.dumps({"simulation_only": True, "sectors": profile["install_order"]}))
    except (OSError, ValueError) as exc:
        parser.exit(1, f"casiowin-portable-package: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
