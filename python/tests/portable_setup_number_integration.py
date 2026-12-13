# SPDX-License-Identifier: GPL-3.0-only
"""Replay native Fix/Sci selection with the stock and localized ROMs."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from casiowin_zh.build import OS_END
from casiowin_zh.catalog import LOCALE, load_glyphs, object_dict
from casiowin_zh.portable_mini import build_mini_experiment
from casiowin_zh.porting import build_menu_only
from emu98_integration import pixels, replay, require
from sh3_emu98_language_integration import press

STATES = ("popup", "cancel", "selected", "result")
ROUTES = (("fix", "F1", "小数位", "定点"), ("sci", "F2", "科学", "科学"))


def verify(emu: Path, staged: Path, work: Path) -> dict[str, object]:
    original = staged.read_bytes()
    result = build_mini_experiment(original).render
    sh3 = result.abi.architecture == "sh3"
    require(original[OS_END:].count(result.language) == 1, "Missing staged G1L")
    require(original[OS_END:].count(build_menu_only(original)[0]) == 1, "Missing staged G1N")
    require(result.image[OS_END:] == original[OS_END:], "Changed storage")
    localized = work / "localized.bin"
    localized.write_bytes(result.image)
    boot = ["wait 25000000"] if sh3 else ["usb-enable", "wait 25000000", *press("EXIT", "MENU")]
    select: tuple[str, ...] = ("MENU", "G", "F3", *("DOWN",) * 5, "F1", "EXIT")
    if not sh3:
        select += ("EXIT", "MENU", "G", "F3")
    choose = press(*select, "F6", "DOWN", "F1", "EXIT", "EXIT")
    restore = press(
        "MENU", "G", "F3", "F6", "UP", "F1", "EXIT", "F6", *("UP",) * 5, "F1", "EXIT", "EXIT"
    )
    extra = (
        ["--strict-mmio", "--model", "fx-sh3-gii-experimental"]
        if sh3
        else ["--model", "gii-sh4a-experimental"]
    )
    unknown: set[str] = set()
    for tag, image, setup in (
        ("stock", staged, []),
        ("en", localized, []),
        ("zh", localized, choose),
        ("back", localized, choose + restore),
    ):
        snap = f"{tag}.snap"
        commands = [
            *boot,
            *setup,
            *press("MENU", "1", "SHIFT", "MENU", *("DOWN",) * 12),
            f"frame {tag}-display.raw",
            "status",
            f"snapshot-save {snap}",
        ]
        for mode, key, _, _ in ROUTES:
            commands += [f"snapshot-load {snap}"]
            for state, keys in (
                ("popup", (key,)),
                ("cancel", ("EXIT",)),
                ("selected", (key, "3", "EXE")),
                ("result", ("EXIT", "1", "/", "3", "EXE")),
            ):
                commands += [*press(*keys), f"frame {tag}-{mode}-{state}.raw", "status"]
            commands.append(f"flash-save {tag}-{mode}.bin")
        for status in replay(emu, image, work, commands, extra):
            require(status["exceptions"] == 0, "Native display setup fault")
            mmio = set(object_dict(status["unknown_mmio"]))
            if tag == "stock":
                unknown.update(mmio)
            else:
                require(mmio <= unknown, "New unknown MMIO")
        if sh3:
            require(not unknown, "Unexpected SH3 MMIO")
        for mode, _, _, _ in ROUTES:
            require(
                (work / f"{tag}-{mode}.bin").read_bytes() == image.read_bytes(), "Changed flash"
            )
    glyphs = load_glyphs(supplement=LOCALE / "glyphs-sh3.json")
    checked = 0
    for mode, _, prompt, label in ROUTES:
        for state in STATES:
            stock, en, zh, back = (
                (work / f"{tag}-{mode}-{state}.raw").read_bytes()
                for tag in ("stock", "en", "zh", "back")
            )
            require(stock == en == back and len(zh) == 1024, "English fallback differs")
            fields: tuple[tuple[int, int, str, bool], ...]
            if state == "popup":
                fields = ((12, 16, "选择位数", False), (36, 32, prompt, False))
            elif state == "selected":
                fields = ((78, 48, label, True),)
                require(
                    pixels(stock, 96, 48, 6, 8) == pixels(zh, 96, 48, 6, 8),
                    "Precision digit changed",
                )
            elif state == "cancel":
                fields = ()
                for tag in ("stock", "en", "zh", "back"):
                    require(
                        (work / f"{tag}-{mode}-cancel.raw").read_bytes()
                        == (work / f"{tag}-display.raw").read_bytes(),
                        "Cancel changed setting",
                    )
            else:
                fields = ()
                require(
                    pixels(stock, 0, 0, 128, 56) == pixels(zh, 0, 0, 128, 56), "Calculation changed"
                )
            for x, y, text, inverse in fields:
                for ch in text:
                    expected = tuple(
                        int(bool(row & (128 >> bit)) ^ inverse)
                        for row in glyphs[ch].rows[:7]
                        for bit in range(8)
                    )
                    require(pixels(zh, x, y, 8, 7) == expected, f"Wrong glyph {mode}/{state}/{ch}")
                    x += 8
                    checked += 56
    require(
        (work / "stock-fix-result.raw").read_bytes()
        != (work / "stock-sci-result.raw").read_bytes(),
        "Display modes did not change result formatting",
    )
    return {
        "architecture": result.abi.architecture,
        "frames": 4 * (1 + len(ROUTES) * len(STATES)),
        "glyph_pixels": checked,
        "flash_unchanged": True,
        "strict_mmio": sh3,
        "unknown_mmio": sorted(unknown),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--staged", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="csw-number-") as directory:
        work = (args.out or Path(directory)).resolve()
        work.mkdir(exist_ok=True)
        print(json.dumps(verify(args.emu98.resolve(), args.staged.resolve(), work), indent=2))


if __name__ == "__main__":
    main()
