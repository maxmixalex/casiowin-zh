# SPDX-License-Identifier: GPL-3.0-only
"""Stage a local recovery archive via original SH4A USB; exercise TimedNor.

Input: a disposable initialized stock ROM with both matching language files.
This is a host-model test, not guest-resident programming or device admission.
"""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from casiowin_zh.build import OS_END, ROM_SIZE
from casiowin_zh.catalog import object_dict
from casiowin_zh.native import sha256
from casiowin_zh.portable_package import build_package
from emu98_integration import execute, replay, require


def verify(emu: Path, nor: Path, stock: Path, work: Path) -> dict[str, object]:
    original = stock.read_bytes()
    require(len(original) == ROM_SIZE, "Full initialized virtual ROM required")
    files = build_package(original)
    for name in ("ZH_CN.G1L", "ZH_MENU.G1N"):
        require(original[OS_END:].count(files[name]) == 1, f"Missing or ambiguous {name}")
    for name in ("host-plan.bin", "ZH_PAGE.BIN", "ZH_CN.G1L", "ZH_MENU.G1N", "simulation.bin"):
        (work / name).write_bytes(files[name])
    archive = files["ZH_PAGE.BIN"]
    require(original[OS_END:].count(archive) == 0, "Archive already staged")
    statuses = replay(
        emu,
        stock,
        work,
        [
            "usb-enable",
            "wait 25000000",
            "tap EXIT",
            "wait 25000000",
            "usb-connect on",
            "wait 20000000",
            "tap F1",
            "wait 12000000",
            "usb-enumerate",
            "usb-put ZH_PAGE.BIN ZH_PAGE.BIN",
            "usb-end",
            "usb-connect off",
            "wait 20000000",
            "cold-restart",
            "wait 25000000",
            "status",
            "flash-save archive-staged.bin",
        ],
        ["--model", "gii-sh4a-experimental"],
    )
    require(all(s["exceptions"] == 0 for s in statuses), "Native USB CPU exception")
    staged = work / "archive-staged.bin"
    flash = staged.read_bytes()
    require(flash[:OS_END] == original[:OS_END], "Guest storage import changed Bootcode/OS")
    require(flash[OS_END:].count(archive) == 1, "Archive not uniquely contiguous")
    offset = flash.index(archive, OS_END)
    require(offset % 2 == 0, "Odd physical archive offset")
    for name in ("ZH_CN.G1L", "ZH_MENU.G1N"):
        require(flash[OS_END:].count(files[name]) == 1, f"Guest import damaged {name}")
    result = object_dict(
        json.loads(execute([str(nor), str(staged), str(work), "--staged", "--deep"], work))
    )
    require(
        result["guest_staged"] is True
        and result["install"] is True
        and result["uninstall"] is True,
        "TimedNor failure",
    )
    require(stock.read_bytes() == original, "Original ROM changed")
    return {
        "stock_sha256": sha256(original),
        "archive_offset": offset,
        "archive_size": len(archive),
        **result,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", required=True, type=Path)
    parser.add_argument("--nor", required=True, type=Path)
    parser.add_argument("--staged", required=True, type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="csw-native-nor-") as folder:
        result = verify(
            args.emu98.resolve(), args.nor.resolve(), args.staged.resolve(), Path(folder)
        )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
