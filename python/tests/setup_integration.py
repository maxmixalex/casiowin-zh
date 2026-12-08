# SPDX-License-Identifier: GPL-3.0-only
"""Opt-in regression for localized setup and statistics screens, without any Add-in."""

import argparse
import tempfile
from pathlib import Path

from casiowin_zh.build import build_localization
from casiowin_zh.catalog import load_object, text_value
from casiowin_zh.native import sha256
from casiowin_zh.packet import PROFILE, integer, make_packet
from emu98_integration import execute, keys, replay, require

GOLDENS = Path(__file__).with_name("setup_goldens.json")


def language_selection() -> list[str]:
    return [
        "wait 25000000",
        *keys("EXE", "2", "+", "3", "EXE"),
        *keys("MENU", "DOWN", "DOWN", "DOWN", "RIGHT", "EXE", "MENU", "RIGHT", "RIGHT", "EXE"),
        *keys("F3", *(["DOWN"] * 5), "F1", "EXIT", "EXIT"),
        *keys("F3", "F6", "DOWN", "F1", "EXIT", "EXIT"),
        *keys("MENU"),
    ]


def statistics_scenarios() -> list[list[str]]:
    screens = (
        ("z-test", ("F3", "F1", "F1"), ()),
        ("t-test", ("F3", "F2", "F2"), ()),
        ("f-test", ("F3", "F4"), ("DOWN",) * 6),
        ("anova", ("F3", "F5"), ("F2", *("DOWN",) * 5)),
        ("z-interval", ("F4", "F1", "F1"), ("DOWN",)),
        ("normal-pd", ("F5", "F1", "F1"), ("F2", "F1", "DOWN", "DOWN", "DOWN", "DOWN")),
        ("chi-gof", ("F3", "F3", "F1"), ("DOWN",) * 5),
        ("chi-two-way", ("F3", "F3", "F2"), ("DOWN",) * 3),
    )
    result: list[list[str]] = []
    for name, navigation, steps in screens:
        commands = [
            *language_selection(),
            *keys("UP", "UP", "UP", "LEFT", "LEFT", "EXE", *navigation),
            f"shot stats-{name}-00.pbm",
        ]
        for index, key in enumerate(steps, 1):
            commands.extend([*keys(key), f"shot stats-{name}-{index:02}.pbm"])
        result.append(commands)
    return result


def scenarios() -> list[list[str]]:
    finance = [
        *language_selection(),
        *keys("UP", "EXE", "F2", "SHIFT", "MENU"),
        "shot fin-setup.pbm",
    ]
    for index, key in enumerate(
        ("F1", "F2", "DOWN", "F1", "F2", "DOWN", "F1", "F2", "DOWN", "F1", "F2", "F3"), 1
    ):
        finance.extend([*keys(key), f"shot finance-options-{index:02}.pbm"])
    graph = [
        *language_selection(),
        *keys("UP", "UP", "LEFT", "LEFT", "LEFT", "EXE", "SHIFT", "MENU"),
        "shot graph-setup.pbm",
    ]
    for index, key in enumerate(
        [
            "DOWN",
            "DOWN",
            "F2",
            "F1",
            "DOWN",
            "DOWN",
            "F2",
            "F3",
            "F1",
            "DOWN",
            "DOWN",
            "DOWN",
            "DOWN",
            "F2",
            "F3",
            "F4",
            "F1",
        ],
        1,
    ):
        graph.extend([*keys(key), f"shot graph-options-{index:02}.pbm"])
    numeric = [*language_selection(), *keys("1", "SHIFT", "MENU", *(["DOWN"] * 12))]
    for kind, key in (("fix", "F1"), ("sci", "F2")):
        for digit in range(10):
            numeric.extend(
                [
                    *keys(key, str(digit), "EXE"),
                    f"shot {kind}-{digit}-selected.pbm",
                    *keys("UP"),
                    f"shot {kind}-{digit}-unselected.pbm",
                    *keys("DOWN"),
                ]
            )
    return [finance, graph, numeric, *statistics_scenarios()]


def catalog_navigation() -> dict[str, tuple[str, ...]]:
    groups = (
        ("z", ("F3", "F1"), 4),
        ("t", ("F3", "F2"), 3),
        ("chi", ("F3", "F3"), 2),
        ("zi", ("F4", "F1"), 4),
        ("ti", ("F4", "F2"), 2),
        ("normal", ("F5", "F1"), 3),
        ("student", ("F5", "F2"), 3),
        ("chi-dist", ("F5", "F3"), 3),
        ("f-dist", ("F5", "F4"), 3),
        ("binom", ("F5", "F5"), 3),
        ("poisson", ("F5", "F6", "F1"), 3),
        ("geom", ("F5", "F6", "F2"), 3),
        ("hyper", ("F5", "F6", "F3"), 3),
    )
    result = {
        f"{name}-{index}": (*prefix, f"F{index}")
        for name, prefix, count in groups
        for index in range(1, count + 1)
    }
    result.update(
        {
            "f-test": ("F3", "F4"),
            "anova": ("F3", "F5"),
            "anova2": ("F3", "F5", "F2"),
            "var": ("F5", "F1", "F1", "F2"),
            "dist-page2": ("F5", "F6"),
            "dist-page1": ("F5",),
            "test-sub": ("F3",),
            "z-sub": ("F3", "F1"),
            "t-sub": ("F3", "F2"),
            "chi-sub": ("F3", "F3"),
            "zi-sub": ("F4", "F1"),
            "ti-sub": ("F4", "F2"),
            "norm-sub": ("F5", "F1"),
            "student-sub": ("F5", "F2"),
            "chi-dist-sub": ("F5", "F3"),
            "f-dist-sub": ("F5", "F4"),
            "binom-sub": ("F5", "F5"),
            "poisson-sub": ("F5", "F6", "F1"),
            "geom-sub": ("F5", "F6", "F2"),
            "hyper-sub": ("F5", "F6", "F3"),
            "tail-right": ("F5", "F1", "F3", "DOWN", "F2"),
            "tail-left": ("F5", "F1", "F3", "DOWN", "F1"),
            "tail-central": ("F5", "F1", "F3", "DOWN", "F3"),
            "tail-central-unselected": ("F5", "F1", "F3", "DOWN", "F3", "DOWN"),
            "normal-result": ("F5", "F1", "F1", "F2", "DOWN", "DOWN", "DOWN", "DOWN", "EXE"),
        }
    )
    return result


def application_navigation() -> dict[str, tuple[str, ...]]:
    return {
        "run-history": ("UP", "UP", "UP", "LEFT", "LEFT", "LEFT", "EXE", "F1"),
        "graph-zoom": (
            "UP",
            "UP",
            "LEFT",
            "LEFT",
            "LEFT",
            "EXE",
            "XTT",
            "SQUARE",
            "EXE",
            "F6",
            "F2",
        ),
        "spreadsheet-file": ("UP", "UP", "UP", "EXE", "F1"),
        "spreadsheet-edit": ("UP", "UP", "UP", "EXE", "F2"),
        "equation-siml": ("UP", "LEFT", "LEFT", "EXE", "F1", "F1"),
        "equation-poly": ("UP", "LEFT", "LEFT", "EXE", "F2", "F1"),
        "conic-main": ("UP", "LEFT", "LEFT", "LEFT", "EXE"),
        "conic-solve": ("UP", "LEFT", "LEFT", "LEFT", "EXE", "EXE", "1", "EXE", "F6", "F5"),
        "recur-settings": ("UP", "UP", "EXE", "F5"),
        "matrix": ("UP", "UP", "UP", "LEFT", "LEFT", "LEFT", "EXE", "EXIT", "OPTN", "F2"),
    }


def run(emu: Path, installer: Path, rom: Path, work: Path) -> None:
    original = rom.read_bytes()
    boundary = integer(load_object(PROFILE)["firmware_size"])
    built = build_localization(original)
    (work / "ZH_CN.G1L").write_bytes(built.language)
    (work / "ZH_MENU.G1N").write_bytes(built.menu)
    (work / "ZH_PATCH.BIN").write_bytes(make_packet(original, built))
    replay(
        emu,
        rom,
        work,
        ["flash-save staged.bin", "status"],
        ["--import", "ZH_CN.G1L", "--import", "ZH_MENU.G1N"],
    )
    staged = work / "staged.bin"
    staged_bytes = staged.read_bytes()
    require(staged_bytes[:boundary] == original[:boundary], "Staging modified firmware")
    execute([str(installer), "apply", str(staged), str(work), "localized"], work)
    localized = work / "localized" / "flash.bin"
    require(localized.read_bytes()[boundary:] == staged_bytes[boundary:], "Storage modified")
    for commands in scenarios():
        replay(emu, localized, work, [*commands, "status"])
    replay(
        emu,
        localized,
        work,
        [
            *language_selection(),
            "snapshot-save main-menu.snap",
            *keys("UP", "UP", "UP", "LEFT", "LEFT", "EXE"),
            "snapshot-save stats-menu.snap",
            "status",
        ],
    )
    for name, navigation in catalog_navigation().items():
        replay(
            emu,
            localized,
            work,
            [
                "snapshot-load stats-menu.snap",
                *keys(*navigation),
                f"shot catalog-{name}.pbm",
                "status",
            ],
        )
    for name, navigation in application_navigation().items():
        replay(
            emu,
            localized,
            work,
            [
                "snapshot-load main-menu.snap",
                *keys(*navigation),
                f"shot apps-{name}.pbm",
                "status",
            ],
        )
    goldens = load_object(GOLDENS)
    frames = {path.name for path in work.glob("*.pbm")}
    require(frames == set(goldens), "Setup frame inventory mismatch")
    for name, expected in goldens.items():
        require(sha256((work / name).read_bytes()) == text_value(expected), f"LCD mismatch: {name}")
    execute([str(installer), "undo", str(localized), str(work), "restored"], work)
    require((work / "restored" / "flash.bin").read_bytes() == staged_bytes, "Undo mismatch")
    require(rom.read_bytes() == original, "Input ROM modified")
    print(f"PASS: {len(goldens)} setup LCD frames and complete image restoration")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--installer", type=Path, required=True)
    parser.add_argument("--rom", type=Path, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="csw-setup-") as tmp:
        run(args.emu98.resolve(), args.installer.resolve(), args.rom.resolve(), Path(tmp))


if __name__ == "__main__":
    main()
