# SPDX-License-Identifier: GPL-3.0-only
"""Opt-in, disposable main-menu and application navigation regression."""

import argparse
import tempfile
from pathlib import Path

from casiowin_zh.build import OS_END
from casiowin_zh.native import sha256
from casiowin_zh.portable_menu import build_menu_experiment
from emu98_integration import execute, keys, replay, require
from portable_renderer_integration import MODEL

# Captured separately for E-CON2 and E-CON3 families. The remaining stock icons
# and selection/navigation behavior are identical across the sampled builds.
ZH_BOTTOM = {
    "84a2c8d8a852d4170c281fff050db4ba25ed9339c7e6a2fc3c2fc3175a6931ac",
    "ed5158e24d72985bedf78d7376c112a4410582da2d7e20496f80d1a6de6a6e5a",
}


def verify(
    emu: Path, stage: Path, rom: Path, work: Path, factory: bool, staged: Path | None = None
) -> None:
    original = rom.read_bytes()
    experiment = build_menu_experiment(original)
    if staged is None:
        resource = work / "ZH_CN.G1L"
        resource.write_bytes(experiment.language)
        staged = work / "staged.bin"
        execute([str(stage), str(rom), str(resource), str(staged), str(int(factory))], work)
    data = staged.read_bytes()
    require(data[:OS_END] == original[:OS_END], "Import changed firmware")
    require(data[OS_END:].count(experiment.language) == 1, "Missing native resource")
    ported = work / "virtual-port.bin"
    ported.write_bytes(experiment.image[:OS_END] + data[OS_END:])
    boot = ["wait 30000000", *(keys("EXIT") if factory else [])]
    bottom = keys(*(["DOWN"] * 3), *(["RIGHT"] * 3))
    top = keys(*(["UP"] * 3), *(["LEFT"] * 3))
    for name, image in (("stock", staged), ("ported", ported)):
        commands = [*boot, f"shot {name}-en-top.pbm", *bottom, f"shot {name}-en-bottom.pbm"]
        if name == "ported":
            commands += [
                *keys("EXE", "F3", *(["DOWN"] * 5), "F1", "EXIT", "EXIT", "MENU"),
                "shot ported-zh-bottom.pbm",
                *top,
                "shot ported-zh-top.pbm",
                *keys("EXE", "2", "+", "3", "EXE"),
                "shot ported-zh-math.pbm",
                *keys("MENU"),
                *bottom,
                *keys("EXE", "F3", "DOWN", "F1", "EXIT", "EXIT", "MENU"),
                "shot ported-back-bottom.pbm",
                *top,
                "shot ported-back-top.pbm",
            ]
        else:
            commands += [*top, *keys("EXE", "2", "+", "3", "EXE"), "shot stock-en-math.pbm"]
        final = f"{name}-final.bin"
        statuses = replay(emu, image, work, [*commands, "status", f"flash-save {final}"], MODEL)
        require(all(s["exceptions"] == 0 for s in statuses), "Unexpected CPU exception")
        require((work / final).read_bytes() == image.read_bytes(), "Menu navigation changed flash")
    for page in ("top", "bottom"):
        stock, en, zh, back = [
            (work / f"{name}-{page}.pbm").read_bytes()
            for name in ("stock-en", "ported-en", "ported-zh", "ported-back")
        ]
        require(stock == en == back, f"English menu fallback differs: {page}")
        require(en != zh, f"Chinese menu not rendered: {page}")
        if page == "bottom":
            require(sha256(zh) in ZH_BOTTOM, "Unexpected Chinese bottom menu")
    require(
        (work / "ported-zh-math.pbm").read_bytes() == (work / "stock-en-math.pbm").read_bytes(),
        "Localized menu changed RUN-MAT launch/result",
    )
    restored = bytearray(experiment.image)
    for offset, before, after in experiment.ranges:
        require(restored[offset : offset + len(after)] == after, "Reverse source differs")
        restored[offset : offset + len(before)] = before
    require(bytes(restored) == original and rom.read_bytes() == original, "Reverse differs")
    print("PASS: two main-menu pages, RUN-MAT result, English restore, exact inverse")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--factory-exit", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    emu, stage, rom = (p.resolve() for p in (args.emu98, args.stage, args.rom))
    if args.out is not None:
        args.out.mkdir()
        verify(emu, stage, rom, args.out.resolve(), args.factory_exit)
    else:
        with tempfile.TemporaryDirectory(prefix="csw-portable-menu-") as directory:
            verify(emu, stage, rom, Path(directory), args.factory_exit)


if __name__ == "__main__":
    main()
