# SPDX-License-Identifier: GPL-3.0-only
"""Opt-in raw-menu and grid-mini regression on a disposable local ROM."""

import argparse
import tempfile
from pathlib import Path

from casiowin_zh.build import OS_END
from casiowin_zh.catalog import Glyph, load_glyphs, object_dict
from casiowin_zh.portable_grid_mini import build_grid_mini_experiment
from casiowin_zh.portable_raw_menu import build_raw_menu_experiment
from coverage_navigation import coverage_navigation
from econ_navigation import econ_navigation
from emu98_integration import keys, replay, require
from grid_mini_integration import BOUND_RESULTS, LABELS, lcd_pixels, pixel_at

RAW_CASES = ("main", "advanced", "sample-normal", "sample-page2", "sample-sound", "trigger-channel")
GRID_CASES = (
    "graph-solve-root-label",
    "graph-solve-max-label",
    "graph-solve-intercept-label",
    "conic-focus",
    "conic-circle-radius",
)


def glyph_matches(pixels: bytes, glyphs: dict[str, Glyph], x: int, y: int, text: str) -> bool:
    return all(
        pixel_at(pixels, x + i * 8 + col, y + row) == bool(glyphs[char].rows[row] & (128 >> col))
        for i, char in enumerate(text)
        for row in range(7)
        for col in range(8)
    )


def verify(emu: Path, rom: Path, work: Path, extra: list[str], factory: bool) -> None:
    original = rom.read_bytes()
    grid = build_grid_mini_experiment(original)
    result = build_raw_menu_experiment(original, context=grid.context).render
    resource = work / "ZH_CN.G1L"
    resource.write_bytes(result.language)
    staged = work / "staged.bin"
    boot = ["wait 25000000", *(keys("EXIT") if factory else [])]
    replay(
        emu,
        rom,
        work,
        [*boot, "status", "flash-save staged.bin"],
        [*extra, "--import", str(resource), "--import-bfile"],
    )
    data = staged.read_bytes()
    require(data[:OS_END] == original[:OS_END], "Native import changed firmware")
    require(data[OS_END:].count(result.language) == 1, "Missing native resource")
    localized = work / "localized.bin"
    localized.write_bytes(result.image[:OS_END] + data[OS_END:])
    routes = {"econ-" + key: econ_navigation()[key] for key in RAW_CASES}
    navigation = coverage_navigation()
    cases = list(GRID_CASES)
    if grid.bounds:
        cases.extend(BOUND_RESULTS)
    if grid.labels == 19:
        cases.append("stat-list-subname")
    routes.update({key: navigation[key] for key in cases})
    system = keys(*(["DOWN"] * 3), *(["RIGHT"] * 3), "EXE")
    en = system + keys("MENU")
    zh = system + keys("F3", *(["DOWN"] * 5), "F1", "EXIT", "EXIT", "MENU")
    for lang, image, setup in (("stock", staged, en), ("en", localized, en), ("zh", localized, zh)):
        snapshot, final = f"{lang}.snap", f"{lang}-final.bin"
        commands = [*boot, *setup, "status", f"snapshot-save {snapshot}"]
        for name, route in routes.items():
            commands += [
                f"snapshot-load {snapshot}",
                *keys(*route),
                f"shot {lang}-{name}.pbm",
                "status",
            ]
        commands += [f"snapshot-load {snapshot}", f"flash-save {final}", "status"]
        statuses = replay(emu, image, work, commands, extra)
        initial = object_dict(statuses[0]["nor"])
        for status in statuses:
            require(status["exceptions"] == status["illegal"] == 0, "CPU fault")
            nor = object_dict(status["nor"])
            require(
                all(nor[k] == initial[k] for k in ("program_words", "sector_erases")),
                "NOR activity",
            )
        require((work / final).read_bytes() == image.read_bytes(), "Replay changed Flash")
    glyphs = load_glyphs()
    for name in routes:
        stock, en_frame, zh_frame = [
            (work / f"{lang}-{name}.pbm").read_bytes() for lang in ("stock", "en", "zh")
        ]
        require(stock == en_frame, f"English fallback differs: {name}")
        pixels = lcd_pixels(zh_frame)
        if name.startswith("econ-"):
            require(en_frame[-128:] != zh_frame[-128:], f"Raw soft-key bitmap unchanged: {name}")
        elif name in BOUND_RESULTS:
            require(glyph_matches(pixels, glyphs, 0, 49, "下限"), f"Lower label: {name}")
            require(glyph_matches(pixels, glyphs, 64, 49, "上限"), f"Upper label: {name}")
            source = lcd_pixels(stock)
            for y in range(64):
                for x in range(128):
                    if 49 <= y < 56 and (x < 22 or 64 <= x < 84):
                        continue
                    require(
                        pixel_at(source, x, y) == pixel_at(pixels, x, y),
                        f"Integral value changed: {name}",
                    )
        else:
            text = LABELS[name]
            x, y = (4, 9) if text == "名" else (128 - len(text) * 8, 50)
            require(glyph_matches(pixels, glyphs, x, y, text), f"Mini glyph differs: {name}")
        print(f"PASS {name}", flush=True)
    restored = bytearray(result.image)
    for offset, before, after in result.ranges:
        require(restored[offset : offset + len(after)] == after, "Reverse source differs")
        restored[offset : offset + len(before)] = before
    require(bytes(restored) == original and rom.read_bytes() == original, "Reverse differs")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--model")
    parser.add_argument("--factory-exit", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    extra = ["--model", args.model] if args.model else []
    emu, rom = args.emu98.resolve(), args.rom.resolve()
    if args.out is not None:
        args.out.mkdir()
        verify(emu, rom, args.out.resolve(), extra, args.factory_exit)
    else:
        with tempfile.TemporaryDirectory(prefix="csw-portable-special-") as directory:
            verify(emu, rom, Path(directory), extra, args.factory_exit)


if __name__ == "__main__":
    main()
