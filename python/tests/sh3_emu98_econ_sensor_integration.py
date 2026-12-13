# SPDX-License-Identifier: GPL-3.0-only
"""Exercise original E-CON sensor menus using a privately USB-staged SH3 archive."""

import argparse
import json
from pathlib import Path

from casiowin_zh.build import OS_END, OS_START
from casiowin_zh.catalog import load_glyphs
from casiowin_zh.portable_mini import build_mini_experiment
from casiowin_zh.porting import build_menu_only
from emu98_integration import pixels, replay, require
from sh3_emu98_language_integration import MODELS, press

BASE_ROUTE = ("D", "F1", "F2", "EXE")
CASIO = (*BASE_ROUTE, "F1")
VERNIER = (*BASE_ROUTE, "F2")
ROUTES = {
    "casio": CASIO,
    "casio-down": (*CASIO, "DOWN"),
    "temperature": (*CASIO, "DOWN", "EXE"),
    "temperature-select": (*CASIO, "DOWN", "EXE", "DOWN", "EXE"),
    "vernier": VERNIER,
    "accelerometer": (*VERNIER, "EXE"),
    "accelerometer-down": (*VERNIER, "EXE", "DOWN"),
    "accelerometer-select": (*VERNIER, "EXE", "DOWN", "EXE"),
    "cancel": (*VERNIER, "EXE", "EXIT"),
    "wizard": ("D", "F1", "F1", "F1"),
    **{f"scroll{i}": (*VERNIER, *("DOWN",) * (i * 4)) for i in range(1, 6)},
}


def capture(
    emu: Path, staged: Path, model: str, work: Path, routes: dict[str, tuple[str, ...]]
) -> None:
    original = staged.read_bytes()
    result = build_mini_experiment(original).render
    require(result.abi.architecture == "sh3", "Expected SH3")
    require(original[OS_END:].count(result.language) == 1, "Missing native G1L")
    require(original[OS_END:].count(build_menu_only(original)[0]) == 1, "Missing native G1N")
    require(result.image[:OS_START] == original[:OS_START], "Bootcode changed")
    require(result.image[OS_END:] == original[OS_END:], "Storage changed")
    localized = work / "localized.bin"
    localized.write_bytes(result.image)
    choose = press(
        "MENU", "G", "F3", *("DOWN",) * 5, "F1", "EXIT", "F6", "DOWN", "F1", "EXIT", "EXIT"
    )
    restore = press(
        "MENU", "G", "F3", "F6", "UP", "F1", "EXIT", "F6", *("UP",) * 5, "F1", "EXIT", "EXIT"
    )
    for tag, image, setup in (
        ("stock", staged, []),
        ("en", localized, []),
        ("zh", localized, choose),
        ("back", localized, choose + restore),
    ):
        folder = work / tag
        folder.mkdir()
        commands = ["wait 25000000", *setup, *press("MENU"), "snapshot-save start.snap"]
        for name, route in routes.items():
            commands += ["snapshot-load start.snap", *press(*route), f"frame {name}.raw", "status"]
        commands += ["flash-save final.bin", "status"]
        statuses = replay(emu, image, folder, commands, ["--strict-mmio", "--model", model])
        require(
            all(s["exceptions"] == 0 and s["unknown_mmio"] == {} for s in statuses),
            "Native E-CON fault",
        )
        require((folder / "final.bin").read_bytes() == image.read_bytes(), "Menu changed flash")
    require(staged.read_bytes() == original, "Staged input modified")


def verify(emu: Path, staged: Path, model: str, work: Path) -> dict[str, object]:
    capture(emu, staged, model, work, ROUTES)
    glyphs = load_glyphs()
    # The original dialog's first and second rows are at y=16 and y=24;
    # the title is at y=8. Compare exact localized glyphs, not just inequality.
    labels = {
        "casio": ((18, 16, "电压", True), (18, 24, "温度", False)),
        "casio-down": ((18, 16, "电压", False), (18, 24, "温度", True)),
        "temperature": ((12, 8, "温度", False),),
        "vernier": ((18, 16, "加速度计", True), (18, 24, "气压计", False)),
        "accelerometer": ((12, 8, "加速度计", False),),
        "accelerometer-down": ((12, 8, "加速度计", False),),
        "wizard": ((18, 16, "电压", True), (18, 24, "温度", False)),
    }
    checked = 0
    for name in ROUTES:
        stock, en, zh, back = (
            (work / tag / f"{name}.raw").read_bytes() for tag in ("stock", "en", "zh", "back")
        )
        require(stock == en == back and len(zh) == 1024, f"English fallback differs: {name}")
        for x, y, text, inverse in labels.get(name, ()):
            for ch in text:
                expected = tuple(
                    int(bool(row & (128 >> bit)) ^ inverse)
                    for row in glyphs[ch].rows[:7]
                    for bit in range(8)
                )
                require(pixels(zh, x, y, 8, 7) == expected, f"Incorrect glyph: {name}/{ch}")
                x += 8
                checked += 56
        if name.endswith("-select"):
            # Channel-form labels now localize as well; preserve the native
            # range digits and units, and verify the actual selected name.
            require(
                pixels(stock, 36, 48, 90, 8) == pixels(zh, 36, 48, 90, 8), "Sensor range changed"
            )
            text = "温度" if name == "temperature-select" else "加速度计"
            for i, ch in enumerate(text):
                expected = tuple(
                    int(not bool(row & (128 >> bit)))
                    for row in glyphs[ch].rows[:7]
                    for bit in range(8)
                )
                require(
                    pixels(zh, 48 + 8 * i, 8, 8, 7) == expected, "Selected sensor label differs"
                )
                checked += 56
        if name == "cancel":
            for tag in ("stock", "en", "zh", "back"):
                require(
                    (work / tag / "cancel.raw").read_bytes()
                    == (work / tag / "vernier.raw").read_bytes(),
                    "Cancel did not restore sensor group list",
                )
        if name == "temperature":
            require(pixels(stock, 18, 16, 90, 16) == pixels(zh, 18, 16, 90, 16), "Units changed")
        if name.startswith("scroll"):
            require(
                pixels(stock, 108, 16, 8, 40) == pixels(zh, 108, 16, 8, 40), "Scroll arrows changed"
            )
            require(stock != zh, f"Missing localization: {name}")
    require(
        (work / "stock" / "temperature-select.raw").read_bytes()[:896]
        != (work / "stock" / "accelerometer-select.raw").read_bytes()[:896],
        "Native sensor selection did not change the channel/range",
    )
    return {
        "model": model,
        "pages": len(ROUTES),
        "frames": 4 * len(ROUTES),
        "glyph_pixels": checked,
        "english_fallback": True,
        "flash_unchanged": True,
        "strict_mmio": True,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--staged", type=Path, required=True)
    parser.add_argument("--model", choices=MODELS, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir()
    print(
        json.dumps(
            verify(args.emu98.resolve(), args.staged.resolve(), args.model, args.out.resolve())
        )
    )


if __name__ == "__main__":
    main()
