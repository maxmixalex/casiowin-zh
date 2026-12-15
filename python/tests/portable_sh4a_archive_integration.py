# SPDX-License-Identifier: GPL-3.0-only
"""Initialize a disposable SH4A archive and stage language resources via native USB.

Only locally obtained archival prefixes, never a user's full flash dump.
The native initialization clears virtual storage. All outputs stay in the
private work directory; this is not physical device admission.
"""

import argparse
import json
from pathlib import Path

from casiowin_zh.build import CHECKSUM, OS_END, OS_START, ROM_SIZE
from casiowin_zh.native import sha256
from casiowin_zh.portable_mini import build_mini_experiment
from casiowin_zh.portable_renderer import RenderExperiment
from casiowin_zh.porting import build_menu_only
from emu98_integration import keys, replay, require

MODEL = ["--model", "gii-sh4a-experimental"]
RESOURCES = ("ZH_CN.G1L", "ZH_MENU.G1N")


def stage(emu: Path, archive: Path, work: Path) -> dict[str, object]:
    return stage_with_render(emu, archive, work)[0]


def stage_with_render(
    emu: Path, archive: Path, work: Path
) -> tuple[dict[str, object], RenderExperiment]:
    """Share the exact verified render with a subsequent LCD survey."""
    raw = archive.read_bytes()
    require(len(raw) in (OS_END, 0x270000), "Expected a disposable archive prefix")
    require(
        int.from_bytes(raw[CHECKSUM : CHECKSUM + 4], "big")
        == sum(raw[OS_START:CHECKSUM]) & 0xFFFFFFFF,
        "Original OS checksum mismatch",
    )
    stock = raw.ljust(ROM_SIZE, b"\xff")
    result = build_mini_experiment(stock).render
    require(result.abi.architecture == "sh4a", "Expected SH4A archive")
    menu = build_menu_only(stock)[0]
    require(result.image[:OS_START] == stock[:OS_START], "Bootcode changed")
    require(result.image[OS_END:] == stock[OS_END:], "Storage changed")
    inverse = bytearray(result.image)
    for offset, before, after in result.ranges:
        require(inverse[offset : offset + len(after)] == after, "Inverse source differs")
        inverse[offset : offset + len(before)] = before
    require(bytes(inverse) == stock, "Exact inverse failed")
    (work / "stock.bin").write_bytes(stock)
    for name, payload in zip(RESOURCES, (result.language, menu), strict=True):
        (work / name).write_bytes(payload)
    init = replay(
        emu,
        work / "stock.bin",
        work,
        [
            "usb-enable",
            "wait 25000000",
            *keys("EXIT", "F6", "EXE", "MENU"),
            "frame initialized.raw",
            *keys("MENU", "G"),
            "frame system.raw",
            "status",
            "flash-save initialized.bin",
        ],
        MODEL,
    )
    require(
        (work / "initialized.bin").read_bytes()[:OS_END] == stock[:OS_END],
        "Initialization changed Bootcode/OS",
    )
    # EXIT leaves the original factory screen on the modern archives. USB
    # selection and both transfers use the original guest protocol, including
    # a second enumeration after an actual cold restart.
    connect = [
        "wait 25000000",
        "tap EXIT",
        "wait 25000000",
        "usb-connect on",
        "wait 20000000",
        "tap F1",
        "wait 12000000",
        "usb-enumerate",
    ]
    disconnect = ["usb-end", "usb-connect off", "wait 20000000"]
    transfer = replay(
        emu,
        work / "initialized.bin",
        work,
        [
            "usb-enable",
            *connect,
            *(f"usb-put {name} {name}" for name in RESOURCES),
            *disconnect,
            "cold-restart",
            *connect,
            *(f"usb-get {name} readback-{name}" for name in RESOURCES),
            *disconnect,
            "status",
            "flash-save staged.bin",
        ],
        MODEL,
    )
    require(all(s["exceptions"] == 0 for s in (*init, *transfer)), "Native CPU exception")
    staged = (work / "staged.bin").read_bytes()
    require(staged[:OS_END] == stock[:OS_END], "Native USB changed Bootcode/OS")
    for name, payload in zip(RESOURCES, (result.language, menu), strict=True):
        require((work / f"readback-{name}").read_bytes() == payload, f"Readback differs: {name}")
        require(staged[OS_END:].count(payload) == 1, f"Missing or ambiguous resource: {name}")
    require(archive.read_bytes() == raw, "Original archive changed")
    return {
        "os_sha256": sha256(stock[OS_START:OS_END]),
        "legacy": result.abi.legacy,
        "resource_bytes": len(result.language) + len(menu),
        "native_usb_cold_readback": True,
        "exact_inverse": True,
        "boot_os_unchanged": True,
    }, result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir()
    print(
        json.dumps(
            stage(args.emu98.resolve(), args.archive.resolve(), args.out.resolve()), indent=2
        )
    )


if __name__ == "__main__":
    main()
