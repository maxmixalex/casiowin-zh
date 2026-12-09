# SPDX-License-Identifier: GPL-3.0-only
"""Opt-in regression for localized applications, setup and dialogs, without any Add-in."""

import argparse
import tempfile
from pathlib import Path

from casiowin_zh.build import build_localization
from casiowin_zh.catalog import load_object, text_value
from casiowin_zh.native import sha256
from casiowin_zh.packet import PROFILE, integer, make_packet
from coverage_navigation import coverage_navigation
from deep_navigation import deep_navigation
from econ_navigation import econ_navigation, sensor_scenarios
from emu98_integration import execute, keys, replay, require
from extended_navigation import extended_navigation
from feedback_navigation import feedback_navigation
from glyph_bank_integration import verify_glyph_banks
from grid_mini_integration import verify_grid_mini
from mini_viewport_integration import (
    verify_interval_units,
    verify_sensor_preview_glyphs,
    verify_viewports,
)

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


def settings_navigation() -> dict[str, tuple[str, ...]]:
    dynamic = ("UP", "UP", "LEFT", "LEFT", "EXE", "SHIFT", "MENU")
    recurrence = ("UP", "UP", "EXE", "SHIFT", "MENU")
    table = ("UP", "UP", "LEFT", "EXE", "SHIFT", "MENU")
    sheet = ("UP", "UP", "UP", "EXE", "SHIFT", "MENU")
    stat = ("UP", "UP", "UP", "LEFT", "LEFT", "EXE", "SHIFT", "MENU")
    backup = ("LEFT", "EXE", "F4")
    result: dict[str, tuple[str, ...]] = {
        "dynamic-setup": dynamic,
        "dynamic-cont": (*dynamic, "DOWN", "F1"),
        "dynamic-cont-unselected": (*dynamic, "DOWN", "F1", "DOWN"),
        "dynamic-stop": (*dynamic, "DOWN", "F2"),
        "dynamic-locus": (*dynamic, "DOWN", "DOWN", "F1"),
        "dynamic-high": (*dynamic, "DOWN", "DOWN", "DOWN", "F2"),
        "dynamic-high-unselected": (*dynamic, "DOWN", "DOWN", "DOWN", "F2", "DOWN"),
        "recur-sum": (*recurrence, "DOWN", "F1"),
        "recur-dual": (*recurrence, *("DOWN",) * 4),
        "table-var": (*table, "DOWN"),
        "table-list-prompt": (*table, "DOWN", "F2"),
        "table-list-2": (*table, "DOWN", "F2", "2", "EXE"),
        "table-list-26": (*table, "DOWN", "F2", "2", "6", "EXE"),
        "sheet-setup": sheet,
        "sheet-auto-off": (*sheet, "F2"),
        "sheet-value": (*sheet, "DOWN", "F2"),
        "sheet-value-unselected": (*sheet, "DOWN", "F2", "DOWN"),
        "sheet-move-down": (*sheet, "DOWN", "DOWN", "F1"),
        "sheet-move-right": (*sheet, "DOWN", "DOWN", "F2"),
        "sheet-move-right-unselected": (*sheet, "DOWN", "DOWN", "F2", "DOWN"),
        "sheet-window-manual": (*sheet, "DOWN", "DOWN", "DOWN", "F2"),
        "stat-setup": stat,
        "stat-file-prompt": (*stat, "DOWN", "DOWN", "F1"),
        "stat-q1q3-std": (*stat, *("DOWN",) * 16, "F1"),
        "stat-q1q3-data": (*stat, *("DOWN",) * 16, "F2"),
        "memory-backup": backup,
        "memory-save-to": (*backup, "F1"),
        "memory-load-from": (*backup, "F2"),
        "memory-optimize": ("LEFT", "EXE", "F5"),
        "graph-sketch": (
            "UP",
            "UP",
            "LEFT",
            "LEFT",
            "LEFT",
            "EXE",
            "XTT",
            "EXE",
            "F6",
            "F4",
        ),
    }
    for digit in range(1, 7):
        navigation = (*stat, "DOWN", "DOWN", "F1", str(digit), "EXE")
        result[f"stat-file-{digit}"] = navigation
        result[f"stat-file-{digit}-unselected"] = (*navigation, "DOWN")
    return result


def result_navigation() -> dict[str, tuple[str, ...]]:
    run_app = ("UP", "UP", "UP", "LEFT", "LEFT", "LEFT", "EXE")
    matrix = (*run_app, "F3")
    vector = (*matrix, "F6")
    opt_matrix = (*run_app, "EXIT", "OPTN", "F2")
    equation = ("UP", "LEFT", "LEFT", "EXE")
    solver = (*equation, "F3", "XTT", "-", "2", "EXE")
    simultaneous = (*equation, "F1", "F1")
    polynomial = (*equation, "F2", "F1")
    return {
        "matrix-switch": matrix,
        "vector-switch": vector,
        "opt-matrix-page1": opt_matrix,
        "opt-matrix-page2": (*opt_matrix, "F6"),
        "opt-matrix-page3": (*opt_matrix, "F6", "F6"),
        "opt-matrix-page4": (*opt_matrix, "F6", "F6", "F6"),
        "opt-matrix-identity-token": (*opt_matrix, "F6", "F1"),
        "opt-matrix-dimension-token": (*opt_matrix, "F6", "F2"),
        "solver-input": (*equation, "F3"),
        "solver-bounds": solver,
        "solver-selected": (*solver, "DOWN"),
        "solver-solution": (*solver, "F6"),
        "simultaneous-result": (
            *simultaneous,
            "1",
            "EXE",
            "1",
            "EXE",
            "3",
            "EXE",
            "1",
            "EXE",
            "2",
            "EXE",
            "5",
            "EXE",
            "F1",
        ),
        "polynomial-result": (*polynomial, "1", "EXE", "0", "EXE", "-", "1", "EXE", "F1"),
        "polynomial-no-real": (*polynomial, "1", "EXE", "0", "EXE", "1", "EXE", "F1"),
        "matrix-dim": (*matrix, "F3", "2", "EXE", "2", "EXE"),
        "matrix-delete": (*matrix, "F1"),
        "matrix-delete-cancel": (*matrix, "F1", "F6"),
        "matrix-delete-all": (*matrix, "F2"),
        "matrix-data": (
            *matrix,
            "F3",
            "2",
            "EXE",
            "2",
            "EXE",
            "EXE",
            "1",
            "EXE",
            "2",
            "EXE",
            "3",
            "EXE",
            "4",
            "EXE",
        ),
        "vector-dim": (*vector, "F3"),
        "vector-delete": (*vector, "F1"),
        "vector-delete-all": (*vector, "F2"),
        "memory-folder": ("LEFT", "EXE", "F2", "F4"),
        "memory-native-names": ("LEFT", "EXE", "F1"),
        "system-contrast": ("EXE", "F1"),
        "math-error": (*run_app, "1", "/", "0", "EXE"),
        "syntax-error": (*run_app, "1", "+", "EXE"),
    }


def variable_scenarios() -> list[list[str]]:
    matrix = ("UP", "UP", "UP", "LEFT", "LEFT", "LEFT", "EXE", "F3")
    result: list[list[str]] = []
    for name, navigation in (("mat", matrix), ("vct", (*matrix, "F6"))):
        commands = ["snapshot-load main-menu.snap", *keys(*navigation)]
        for index in range(27):
            variable = chr(ord("a") + index) if index < 26 else "ans"
            commands.append(f"shot {name}-{variable}.pbm")
            if index < 26:
                commands.extend(keys("DOWN"))
        result.append(commands)
    return result


def application_navigation() -> dict[str, tuple[str, ...]]:
    return {
        **settings_navigation(),
        **result_navigation(),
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
    for name, navigation in coverage_navigation().items():
        replay(
            emu,
            localized,
            work,
            [
                "snapshot-load main-menu.snap",
                *keys(*navigation),
                f"shot coverage-{name}.pbm",
                "status",
            ],
        )
    for name, navigation in deep_navigation().items():
        replay(
            emu,
            localized,
            work,
            [
                "snapshot-load main-menu.snap",
                *keys(*navigation),
                f"shot deep-{name}.pbm",
                "status",
            ],
        )
    for name, navigation in extended_navigation().items():
        replay(
            emu,
            localized,
            work,
            [
                "snapshot-load main-menu.snap",
                *keys(*navigation),
                f"shot extended-{name}.pbm",
                "status",
            ],
        )
    for name, navigation in feedback_navigation().items():
        replay(
            emu,
            localized,
            work,
            [
                "snapshot-load main-menu.snap",
                *keys(*navigation),
                f"shot feedback-{name}.pbm",
                "status",
            ],
        )
    for name, navigation in econ_navigation().items():
        replay(
            emu,
            localized,
            work,
            [
                "snapshot-load main-menu.snap",
                *keys(*navigation),
                f"shot econ-{name}.pbm",
                "status",
            ],
        )
    for commands in sensor_scenarios():
        replay(emu, localized, work, [*commands, "status"])
    for commands in variable_scenarios():
        replay(emu, localized, work, [*commands, "status"])
    goldens = load_object(GOLDENS)
    frames = {path.name for path in work.glob("*.pbm")}
    require(frames == set(goldens), "Setup frame inventory mismatch")
    for name, expected in goldens.items():
        require(sha256((work / name).read_bytes()) == text_value(expected), f"LCD mismatch: {name}")
    bank_routes = {
        f"apps-{name}": application_navigation()[name]
        for name in (
            "math-error",
            "syntax-error",
            "system-contrast",
            "solver-bounds",
            "matrix-delete-all",
            "memory-save-to",
            "dynamic-setup",
            "sheet-setup",
            "stat-setup",
            "recur-settings",
        )
    }
    bank_routes.update(
        {
            f"extended-{name}": extended_navigation()[name]
            for name in (
                "fin-date-enter",
                "date-day",
                "date-year",
                "dyn-param3",
                "dyn-param6",
                "mem-delete-confirm",
                "mem-copy-folder",
                "mem-search-empty",
                "prog-search-more",
                "table-active-f2",
            )
        }
    )
    bank_routes.update(
        {
            f"econ-{name}": econ_navigation()[name]
            for name in (
                "channel-vernier",
                "channel-cma",
                "sample-sound",
                "sample-clock",
                "trigger-channel",
                "graph-scroll-off",
                "probe-new",
                "wizard-duration",
                "bond-d1-10-selected",
                "preview",
                "preview-sensor-0354",
                "help-main",
                "help-trigger-threshold",
                "help-probe-editor-last",
            )
        }
    )
    bank_routes.update(
        {
            f"coverage-{name}": coverage_navigation()[name]
            for name in (
                "picture-store-number",
                "picture-bg-number",
                "graph-solve-root-label",
                "stat-list-subname",
                "conic-focus",
                "conic-vertex",
                "conic-circle-radius",
                "conic-eccentricity",
            )
        }
    )
    verify_grid_mini(emu, staged, localized, work)
    verify_sensor_preview_glyphs(work)
    verify_interval_units(emu, staged, localized, work)
    verify_viewports(emu, localized, work, original)
    verify_glyph_banks(emu, localized, work, language_selection(), bank_routes)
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
