# SPDX-License-Identifier: GPL-3.0-only
"""Opt-in solver pixel-label replay on a verified, disposable modern GII ROM."""

import argparse
import tempfile
from pathlib import Path

from casiowin_zh.build import OS_END, OS_START
from casiowin_zh.catalog import load_glyphs, load_pixel_labels, object_dict, text_width
from casiowin_zh.portable_mini import build_mini_experiment
from emu98_integration import keys, replay, require
from grid_mini_integration import lcd_pixels, pixel_at
from setup_integration import result_navigation

CASES = {
    "solver-input": (b"Eq:\0",),
    "solver-bounds": (b"Eq:\0", b" Lower=\0", b" Upper=\0"),
    "solver-selected": (b"Eq:\0", b" Lower=\0", b" Upper=\0"),
    "solver-solution": (b"Eq:\0", b"Lft=\0", b"Rgt=\0"),
}


def check_frames(work: Path) -> int:
    glyphs = load_glyphs()
    rules = {r.source: r for r in load_pixel_labels() if r.y in (0, 16, 24)}
    count = 0
    for name, labels in CASES.items():
        stock, inactive, localized = (
            (work / f"{mode}-{name}.pbm").read_bytes() for mode in ("stock", "en", "zh")
        )
        require(stock == inactive, f"Inactive locale changed solver frame: {name}")
        original, pixels = lcd_pixels(stock), lcd_pixels(localized)
        mask: set[tuple[int, int]] = set()
        for source in labels:
            rule = rules[source]
            x, y = rule.draw_x, rule.y
            inverse = (name == "solver-input" and y == 0) or (
                name == "solver-selected" and y == 16
            )
            for dx in range(rule.x, rule.x + 6 * (len(source) - 1)):
                for dy in range(y, y + 8):
                    mask.add((dx, dy))
            for char in rule.translation:
                if char in glyphs:
                    for row in range(7):
                        for col in range(8):
                            expected = bool(glyphs[char].rows[row] & (128 >> col)) != inverse
                            require(
                                pixel_at(pixels, x + col, y + row) == expected,
                                f"Wrong solver glyph: {name} {char}",
                            )
                            count += 1
                x += text_width(char)
        for y in range(64):
            for x in range(128):
                if (x, y) not in mask:
                    require(
                        pixel_at(original, x, y) == pixel_at(pixels, x, y),
                        f"Solver formula/value or other nonlabel pixel changed: {name} ({x}, {y})",
                    )
    return count


def verify(emu: Path, rom: Path, work: Path, staged: Path | None = None) -> None:
    original = rom.read_bytes()
    built = build_mini_experiment(original)
    require(built.pixel_labels == 10, "All ten modern solver label rules are required")
    result = built.render
    if staged is None:
        resource = work / "ZH_CN.G1L"
        resource.write_bytes(result.language)
        staged = work / "staged.bin"
        replay(
            emu,
            rom,
            work,
            ["wait 25000000", "status", "flash-save staged.bin"],
            ["--import", str(resource), "--import-bfile"],
        )
    data = staged.read_bytes()
    require(data[:OS_END] == original[:OS_END], "Native resource import changed firmware")
    require(data[OS_END:].count(result.language) == 1, "Missing native Mini resource")
    localized = work / "localized.bin"
    localized.write_bytes(result.image[:OS_END] + data[OS_END:])
    system = keys(*(["DOWN"] * 3), *(["RIGHT"] * 3), "EXE")
    en = system + keys("MENU")
    zh = system + keys("F3", *(["DOWN"] * 5), "F1", "EXIT", "EXIT", "MENU")
    navigation = result_navigation()
    for mode, image, setup in (("stock", staged, en), ("en", localized, en), ("zh", localized, zh)):
        snapshot, final = f"{mode}.snap", f"{mode}-final.bin"
        commands = ["wait 25000000", *setup, "status", f"snapshot-save {snapshot}"]
        for name in CASES:
            commands.extend(
                [
                    f"snapshot-load {snapshot}",
                    *keys(*navigation[name]),
                    f"shot {mode}-{name}.pbm",
                    "status",
                ]
            )
        commands.extend([f"snapshot-load {snapshot}", f"flash-save {final}", "status"])
        statuses = replay(emu, image, work, commands)
        initial = object_dict(statuses[0]["nor"])
        for state in statuses:
            require(state["exceptions"] == state["illegal"] == 0, "CPU fault in solver")
            nor = object_dict(state["nor"])
            require(
                all(nor[key] == initial[key] for key in ("program_words", "sector_erases")),
                "Unexpected solver NOR writes",
            )
        require((work / final).read_bytes() == image.read_bytes(), "Solver changed Flash")
    pixels = check_frames(work)
    require(result.image[:OS_START] == original[:OS_START], "Build changed Bootcode")
    require(result.image[OS_END:] == original[OS_END:], "Build changed storage")
    restored = bytearray(result.image)
    for offset, before, after in result.ranges:
        require(restored[offset : offset + len(after)] == after, "Reverse source differs")
        restored[offset : offset + len(before)] = before
    require(bytes(restored) == original and rom.read_bytes() == original, "Inverse differs")
    print(f"PASS: {len(CASES)} solver routes, {pixels} glyph pixels and all nonlabel pixels")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--staged", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    emu, rom = args.emu98.resolve(), args.rom.resolve()
    staged = args.staged.resolve() if args.staged is not None else None
    if args.out is not None:
        args.out.mkdir()
        verify(emu, rom, args.out.resolve(), staged)
    else:
        with tempfile.TemporaryDirectory(prefix="csw-pixel-labels-") as directory:
            verify(emu, rom, Path(directory), staged)


if __name__ == "__main__":
    main()
