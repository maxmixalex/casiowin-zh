# SPDX-License-Identifier: GPL-3.0-only
"""Opt-in old-GII context and solver regression on a disposable owned ROM."""

import argparse
import tempfile
from pathlib import Path

from casiowin_zh.build import OS_END, OS_START
from casiowin_zh.catalog import load_glyphs, object_dict, text_width
from casiowin_zh.portable_mini import build_mini_experiment
from coverage_navigation import coverage_navigation
from deep_navigation import deep_navigation
from emu98_integration import keys, replay, require
from grid_mini_integration import lcd_pixels, pixel_at
from setup_integration import application_navigation


def routes() -> dict[str, tuple[str, ...]]:
    all_routes = {**application_navigation(), **deep_navigation(), **coverage_navigation()}
    names = (
        "solver-input",
        "solver-bounds",
        "solver-selected",
        "solver-solution",
        "equation-poly",
        "equation-siml",
        "math-error",
        "syntax-error",
        "graph-solve-no-maximum",
        "fin-root",
        "fin-root2",
        "fin-comp-pv",
        "memory-backup",
        "memory-save-to",
        "sheet-graph-bar",
        "sheet-graph-box",
        "sheet-goto",
        "sheet-seq-calc",
        "sheet-list-delete",
        "stat-file-1",
    )
    result = {name: all_routes[name] for name in names}
    result["equation-type"] = ("UP", "LEFT", "LEFT", "EXE")
    result["solver-upper"] = (*result["solver-selected"], "DOWN")
    return result


# x start, y, exclusive field right, localized label, inverse drawing.
Field = tuple[int, int, int, str, bool]
FIELDS: dict[str, tuple[Field, ...]] = {
    "solver-input": ((0, 0, 18, "式:", True),),
    "solver-bounds": (
        (0, 0, 18, "式:", False),
        (6, 16, 42, "下限=", False),
        (6, 24, 42, "上限=", False),
    ),
    "solver-selected": (
        (0, 0, 18, "式:", False),
        (6, 16, 42, "下限=", True),
        (6, 24, 42, "上限=", False),
    ),
    "solver-upper": (
        (0, 0, 18, "式:", False),
        (6, 16, 42, "下限=", False),
        (6, 24, 42, "上限=", True),
    ),
    "solver-solution": (
        (0, 0, 18, "式:", False),
        (0, 16, 24, "左式=", False),
        (0, 24, 24, "右式=", False),
    ),
}
UNCHANGED = {"equation-poly", "equation-siml", "sheet-seq-calc"}


def check_solver(work: Path) -> int:
    glyphs = load_glyphs()
    checked = 0
    for name, fields in FIELDS.items():
        stock, localized = (
            lcd_pixels((work / f"{lang}-{name}.pbm").read_bytes()) for lang in ("stock", "zh")
        )
        mask: set[tuple[int, int]] = set()
        for left, y, right, label, inverse in fields:
            x = left
            mask.update((px, py) for px in range(left, right) for py in range(y, y + 8))
            for char in label:
                if char in glyphs:
                    for row in range(7):
                        for col in range(8):
                            expected = bool(glyphs[char].rows[row] & (128 >> col)) != inverse
                            require(
                                pixel_at(localized, x + col, y + row) == expected,
                                f"Legacy solver glyph differs: {name} {char}",
                            )
                            checked += 1
                x += text_width(char)
        for y in range(64):
            for x in range(128):
                if (x, y) not in mask:
                    require(
                        pixel_at(localized, x, y) == pixel_at(stock, x, y),
                        f"Legacy solver changed nonlabel pixels: {name} ({x}, {y})",
                    )
    return checked


def verify(emu: Path, rom: Path, work: Path) -> None:
    original = rom.read_bytes()
    built = build_mini_experiment(original)
    result = built.render
    require(result.abi.legacy and built.legacy_context_rules == 106, "Expected reviewed old ABI")
    require(built.pixel_labels == 0, "Legacy solver must not install a modern Print hook")
    resource = work / "ZH_CN.G1L"
    resource.write_bytes(result.language)
    replay(
        emu,
        rom,
        work,
        ["wait 25000000", "status", "flash-save staged.bin"],
        ["--import", str(resource), "--import-bfile"],
    )
    staged = work / "staged.bin"
    data = staged.read_bytes()
    require(data[:OS_END] == original[:OS_END], "Native resource import changed firmware")
    require(data[OS_END:].count(result.language) == 1, "Missing native language resource")
    localized = work / "localized.bin"
    localized.write_bytes(result.image[:OS_END] + data[OS_END:])
    cases = routes()
    system = keys(*(["DOWN"] * 3), *(["RIGHT"] * 3), "EXE")
    en = system + keys("MENU")
    zh = system + keys("F3", *(["DOWN"] * 5), "F1", "EXIT", "EXIT", "MENU")
    for lang, image, setup in (("stock", staged, en), ("en", localized, en), ("zh", localized, zh)):
        snapshot, final = f"{lang}.snap", f"{lang}-final.bin"
        commands = ["wait 25000000", *setup, "status", f"snapshot-save {snapshot}"]
        for name, route in cases.items():
            commands.extend(
                [
                    f"snapshot-load {snapshot}",
                    *keys(*route),
                    f"shot {lang}-{name}.pbm",
                    "status",
                ]
            )
        commands.extend([f"snapshot-load {snapshot}", f"flash-save {final}", "status"])
        statuses = replay(emu, image, work, commands)
        require(len(statuses) >= len(cases) + 2, "Missing legacy replay statuses")
        initial = object_dict(statuses[0]["nor"])
        for state in statuses:
            require(state["exceptions"] == state["illegal"] == 0, "Legacy context CPU fault")
            nor = object_dict(state["nor"])
            require(
                all(nor[key] == initial[key] for key in ("program_words", "sector_erases")),
                "Unexpected NOR writes during legacy context replay",
            )
        require((work / final).read_bytes() == image.read_bytes(), "Legacy replay changed flash")
    changed = 0
    for name in cases:
        stock, inactive, translated = (
            (work / f"{lang}-{name}.pbm").read_bytes() for lang in ("stock", "en", "zh")
        )
        require(stock == inactive, f"Legacy English fallback differs: {name}")
        if name not in UNCHANGED:
            require(translated != stock, f"Missing legacy translation: {name}")
        changed += translated != stock
    checked = check_solver(work)
    require(checked == 1176, "Legacy solver glyph inventory differs")
    require(result.image[:OS_START] == original[:OS_START], "Build changed Bootcode")
    require(result.image[OS_END:] == original[OS_END:], "Build changed storage")
    restored = bytearray(result.image)
    for offset, before, after in result.ranges:
        require(restored[offset : offset + len(after)] == after, "Reverse source differs")
        restored[offset : offset + len(before)] = before
    require(bytes(restored) == original and rom.read_bytes() == original, "Reverse differs")
    print(f"PASS: {len(cases)} routes, {changed} changed frames, {checked} solver glyph pixels")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.out is not None:
        args.out.mkdir()
        verify(args.emu98.resolve(), args.rom.resolve(), args.out.resolve())
    else:
        with tempfile.TemporaryDirectory(prefix="csw-legacy-context-") as directory:
            verify(args.emu98.resolve(), args.rom.resolve(), Path(directory))


if __name__ == "__main__":
    main()
