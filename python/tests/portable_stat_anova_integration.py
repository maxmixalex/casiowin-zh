# SPDX-License-Identifier: GPL-3.0-only
"""Exercise the real list-number dialog and balanced two-factor ANOVA.

Use USB-staged, disposable stock firmware: GII SH3 02.04 or Graph 75 SH4A
02.05. The model is experimental and this does not admit physical writes.
"""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from casiowin_zh.build import OS_END, OS_START
from casiowin_zh.catalog import LOCALE, load_glyphs, object_dict
from casiowin_zh.native import sha256
from casiowin_zh.portable_mini import build_mini_experiment
from casiowin_zh.porting import build_menu_only
from emu98_integration import pixels, replay, require
from sh3_emu98_language_integration import press

# Balanced 2x2 design, two observations per cell. SS(A)=98, SS(B)=32,
# SS(AB)=2, SS(error)=8. df=(1,1,1,4), MS=(98,32,2,2), F=(49,16,1).
DATA = ((1, 1, 1, 1, 2, 2, 2, 2), (1, 1, 2, 2, 1, 1, 2, 2), (2, 4, 5, 7, 8, 10, 13, 15))
RESULT_BODY = "5ef8b527ca18bee45495b182d82531b8adef285a487baf69d70f205dc4cb73f0"
PAGES = (
    "data",
    "form",
    "popup",
    "invalid",
    "retry",
    "cancel",
    "reopen",
    "chosen",
    "result",
    "down1",
    "down2",
    "down3",
    "right",
)


def commands(tag: str) -> list[str]:
    result = press("MENU", "2")
    for index, col in enumerate(DATA):
        if index:
            result += press(*("UP",) * len(DATA[0]), "RIGHT")
        for value in col:
            result += press(*str(value), "EXE")

    def capture(name: str) -> list[str]:
        return [f"frame {tag}-{name}.raw", "status"]

    result += capture("data")
    for page, route in (
        ("form", ("F3", "F5", "F2", "DOWN", "DOWN", "DOWN")),
        ("popup", ("F1",)),
        ("invalid", ("2", "7", "EXE")),
        ("retry", ("EXIT",)),
        ("cancel", ("EXIT",)),
        ("reopen", ("F1",)),
        ("chosen", ("3", "EXE")),
    ):
        result += [*press(*route), *capture(page)]
    result += [*press("EXE"), "wait 60000000", *capture("result")]
    for page, key in (("down1", "DOWN"), ("down2", "DOWN"), ("down3", "DOWN"), ("right", "RIGHT")):
        result += [*press(key), *capture(page)]
    return [*result, f"flash-save {tag}-final.bin", "status"]


def verify(emu: Path, staged: Path, work: Path) -> dict[str, object]:
    original = staged.read_bytes()
    result = build_mini_experiment(original).render
    sh3 = result.abi.architecture == "sh3"
    require(original[OS_END:].count(result.language) == 1, "Missing staged G1L")
    require(original[OS_END:].count(build_menu_only(original)[0]) == 1, "Missing staged G1N")
    require(original[:OS_START] == result.image[:OS_START], "Bootcode changed")
    require(original[OS_END:] == result.image[OS_END:], "Storage changed")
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
    stock_unknown: set[str] = set()
    storage = []
    for tag, image, setup in (
        ("stock", staged, []),
        ("en", localized, []),
        ("zh", localized, choose),
        ("back", localized, choose + restore),
    ):
        statuses = replay(emu, image, work, [*boot, *setup, *commands(tag)], extra)
        for status in statuses:
            require(status["exceptions"] == 0, "Native ANOVA fault")
            mmio = set(object_dict(status["unknown_mmio"]))
            if tag == "stock":
                stock_unknown.update(mmio)
            else:
                require(mmio <= stock_unknown, "New unknown MMIO")
        final = (work / f"{tag}-final.bin").read_bytes()
        require(final[:OS_END] == image.read_bytes()[:OS_END], "ANOVA wrote boot/OS")
        storage.append(final[OS_END:])
    require(all(x == storage[0] for x in storage), "ANOVA storage differs")
    require(staged.read_bytes() == original, "Original staged image modified")

    return verify_frames(work, result.abi.architecture, sh3)


def verify_frames(work: Path, architecture: str, sh3: bool) -> dict[str, object]:
    glyphs = load_glyphs(supplement=LOCALE / "glyphs-sh3.json")
    checked = preserved = 0
    frames: dict[str, str] = {}
    for name in PAGES:
        stock, en, zh, back = (
            (work / f"{tag}-{name}.raw").read_bytes() for tag in ("stock", "en", "zh", "back")
        )
        require(all(len(f) == 1024 for f in (stock, en, zh, back)), "Invalid LCD frame")
        require(stock == en == back, f"English fallback differs: {name}")
        frames[name] = sha256(stock)
        fields: list[tuple[int, int, str]] = []
        if name in ("popup", "retry", "reopen"):
            fields = [(12, 16, "选择列表编号"), (24, 32, "列表")]
            # The input and dialog border must be identical; the surrounding
            # translated form is excluded from this popup-specific comparison.
            for x, y, width, height in ((90, 32, 22, 8), (9, 12, 110, 2), (9, 43, 110, 2)):
                require(
                    pixels(stock, x, y, width, height) == pixels(zh, x, y, width, height),
                    "Popup input or border changed",
                )
                preserved += width * height
        elif name in ("result", "down1", "down2", "down3", "right"):
            fields = [(0, 0, "方差分析")]
            require(stock[128:] == zh[128:], "ANOVA result numbers/grid changed")
            preserved += len(stock[128:]) * 8
        elif name == "invalid":
            fields = [(12 if sh3 else 18, 16, "参数错误")]
        for x, y, text in fields:
            for ch in text:
                expected = tuple(
                    int(bool(row & (128 >> bit))) for row in glyphs[ch].rows[:7] for bit in range(8)
                )
                require(pixels(zh, x, y, 8, 7) == expected, f"Wrong glyph: {name}/{ch}")
                checked += 56
                x += 8
    require(
        sha256((work / "stock-result.raw").read_bytes()[128:]) == RESULT_BODY,
        "Unexpected numerical ANOVA result",
    )
    require(frames["form"] == frames["cancel"], "Cancel did not restore original form")
    require(frames["popup"] != frames["invalid"], "Invalid list number was not rejected")
    require(frames["form"] != frames["chosen"], "List selection did not change")
    require(
        len({frames[n] for n in ("result", "down1", "down2", "down3")}) == 4,
        "Result selection did not move",
    )
    return {
        "architecture": architecture,
        "frames": 4 * len(PAGES),
        "glyph_pixels": checked,
        "preserved_pixels": preserved,
        "storage_byte_identical": True,
        "strict_mmio": sh3,
        "stock_frames": frames,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--staged", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="csw-anova-") as directory:
        work = (args.out or Path(directory)).resolve()
        work.mkdir(exist_ok=True)
        print(json.dumps(verify(args.emu98.resolve(), args.staged.resolve(), work), indent=2))


if __name__ == "__main__":
    main()
