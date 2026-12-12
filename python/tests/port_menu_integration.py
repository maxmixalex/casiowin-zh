# SPDX-License-Identifier: GPL-3.0-only
"""Opt-in native 2.02 menu language QA on a disposable Emu98 image."""

import argparse
import tempfile
from pathlib import Path

from casiowin_zh.build import OS_END, ROM_SIZE
from casiowin_zh.porting import build_menu_only
from emu98_integration import execute, keys, replay, require


def test_menus(
    emu: Path, rom: Path, work: Path, stage: Path | None = None, factory: bool = False
) -> None:
    original = rom.read_bytes()
    require(len(original) == ROM_SIZE, "QA requires a full local ROM")
    payload, profile, count = build_menu_only(original)
    resource = work / "ZH_MENU.G1N"
    resource.write_bytes(payload)
    model = ["--model", "gii-sh4a-q0-research"] if stage is not None else []
    if stage is None:
        require((profile, count) == ("casio-menu-0202", 625), "Expected audited 2.02 menu table")
        require(not factory, "Factory exit requires explicit research stage adapter")
        replay(
            emu,
            rom,
            work,
            ["wait 25000000", "status", "flash-save staged.bin"],
            ["--import", "ZH_MENU.G1N"],
        )
    else:
        execute(
            [str(stage), str(rom), str(resource), str(work / "staged.bin"), str(int(factory))],
            work,
        )
    staged = work / "staged.bin"
    image = staged.read_bytes()
    require(image[:OS_END] == original[:OS_END], "Import modified firmware")
    require(image[OS_END:].count(payload) == 1, "Native menu resource not staged")
    system = keys(*(["DOWN"] * 3), *(["RIGHT"] * 3), "EXE")
    chinese = keys("F3", "F6", "DOWN", "F1", "EXIT", "EXIT", "MENU")
    english = keys("EXE", "F3", "F6", "UP", "F1", "EXIT", "EXIT", "MENU")
    scenarios = {
        "stat": ("2",),
        "stat-test": ("2", "F3"),
        "stat-dist": ("2", "F5"),
        "graph": ("5",),
        "graph-type": ("5", "F3"),
        "table": ("7",),
        "recur": ("8",),
        "recur-type": ("8", "F3"),
    }
    if stage is not None:
        scenarios = {name: scenarios[name] for name in ("stat", "graph", "table")}
    for name, route in scenarios.items():
        setups: tuple[tuple[str, list[str]], ...] = (
            ("en", []),
            ("zh", system + chinese),
            ("back", system + chinese + english),
        )
        for lang, setup in setups:
            prefix = f"{name}-{lang}"
            statuses = replay(
                emu,
                staged,
                work,
                [
                    "wait 30000000" if stage is not None else "wait 25000000",
                    *(keys("EXIT") if factory else []),
                    *setup,
                    *keys(*route),
                    f"shot {prefix}.pbm",
                    "status",
                    f"flash-save {prefix}.bin",
                ],
                model,
            )
            require(all(s["exceptions"] == 0 for s in statuses), "Unexpected CPU exception")
            require(
                (work / f"{prefix}.bin").read_bytes() == image, "Language selection wrote Flash"
            )
        en, zh, back = [(work / f"{name}-{lang}.pbm").read_bytes() for lang in ("en", "zh", "back")]
        require(en == back, f"English fallback differs: {name}")
        if name == "recur-type":
            require(en == zh, "Native recurrence formula menu changed")
        else:
            require(en != zh, f"Chinese menu not rendered: {name}")
        require(en[:-128] == zh[:-128], f"Unexpected change above Fn menu: {name}")
        print(f"PASS {name}: menu semantics, English restored, Flash unchanged")
    require(rom.read_bytes() == original, "Original ROM changed")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--stage", type=Path)
    parser.add_argument("--factory-exit", action="store_true")
    parser.add_argument("--out", type=Path, help="Optional new directory for local QA frames")
    args = parser.parse_args()
    stage = args.stage.resolve() if args.stage is not None else None
    if args.out is not None:
        args.out.mkdir()
        test_menus(
            args.emu98.resolve(), args.rom.resolve(), args.out.resolve(), stage, args.factory_exit
        )
    else:
        with tempfile.TemporaryDirectory(prefix="csw-port-menu-") as directory:
            test_menus(
                args.emu98.resolve(), args.rom.resolve(), Path(directory), stage, args.factory_exit
            )


if __name__ == "__main__":
    main()
