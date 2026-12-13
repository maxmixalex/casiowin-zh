# SPDX-License-Identifier: GPL-3.0-only
"""Verify centered native Break/EXIT dialogs on privately USB-staged ROMs."""

import argparse
import json
from pathlib import Path

from casiowin_zh.build import OS_END, OS_START
from casiowin_zh.catalog import LOCALE, load_portable_glyphs, object_dict
from casiowin_zh.portable_mini import build_mini_experiment
from casiowin_zh.porting import build_menu_only
from emu98_integration import pixels, replay, require
from sh3_emu98_language_integration import MODELS, press

DIALOGS = {
    "break": ("D", "F4", "EXE", "AC/ON"),
    "math": ("1", "1", "/", "0", "EXE"),
    "syntax": ("1", "1", "+", "EXE"),
    "condition": ("6", "F4"),
}
TAGS = ("stock", "en", "zh", "back")
ROUTES = {
    **DIALOGS,
    **{f"{name}-dismiss": (*route, "EXIT") for name, route in DIALOGS.items()},
}


def verify(
    emu: Path, staged: Path, model: str, work: Path, *, factory: bool = False
) -> dict[str, object]:
    original = staged.read_bytes()
    result = build_mini_experiment(original).render
    sh3 = result.abi.architecture == "sh3"
    require(sh3 == (model in MODELS), "Incorrect CPU model for fixture")
    require(original[OS_END:].count(result.language) == 1, "Missing native G1L")
    require(original[OS_END:].count(build_menu_only(original)[0]) == 1, "Missing native G1N")
    require(result.image[:OS_START] == original[:OS_START], "Bootcode changed")
    require(result.image[OS_END:] == original[OS_END:], "Storage changed")
    localized = work / "localized.bin"
    localized.write_bytes(result.image)
    restore = press(
        "MENU", "G", "F3", "F6", "UP", "F1", "EXIT", "F6", *("UP",) * 5, "F1", "EXIT", "EXIT"
    )
    select = ("MENU", "G", "F3", *("DOWN",) * 5, "F1", "EXIT")
    if sh3:
        initial = ["wait 25000000"]
        choose = press(*select, "F6", "DOWN", "F1", "EXIT", "EXIT")
        menu = press("MENU")
    else:
        initial = [
            "usb-enable",
            "wait 25000000",
            *press(*(("EXIT",) if factory else ()), "MENU", "G", "MENU"),
        ]
        choose = press(
            *select, "EXIT", "MENU", "G", "F3", "F6", "DOWN", "F1", "EXIT", "EXIT", "MENU"
        )
        restore += press("MENU")
        menu = []
    unknown: set[str] = set()
    extra = [*(["--strict-mmio"] if sh3 else []), "--model", model]
    for tag, rom, setup in (
        ("stock", staged, []),
        ("en", localized, []),
        ("zh", localized, choose),
        ("back", localized, choose + restore),
    ):
        folder = work / tag
        folder.mkdir()
        commands = [*initial, *setup, *menu, "snapshot-save start.snap"]
        for name, route in ROUTES.items():
            commands += ["snapshot-load start.snap", *press(*route), f"frame {name}.raw", "status"]
        commands += ["flash-save final.bin", "status"]
        statuses = replay(emu, rom, folder, commands, extra)
        require(all(s["exceptions"] == 0 for s in statuses), "Native CPU exception")
        mmio = {addr for s in statuses for addr in object_dict(s["unknown_mmio"])}
        if tag == "stock":
            unknown = mmio
        else:
            require(mmio <= unknown, "New unknown MMIO")
        require((folder / "final.bin").read_bytes() == rom.read_bytes(), "Dialog changed flash")
    require(staged.read_bytes() == original, "Original fixture modified")
    return verify_frames(work, result.abi.architecture, model)


def verify_exit_prompt(stock: bytes, zh: bytes) -> int:
    """Exact prompt pixels, including blank margins and original key glyphs."""
    glyphs = load_portable_glyphs(LOCALE, "sh4a")
    for x, char in ((38, "按"), (82, "键")):
        expected = tuple(
            int(bool(row & (128 >> bit))) for row in glyphs[char].rows for bit in range(8)
        )
        require(pixels(zh, x, 32, 8, 8) == expected, f"Wrong EXIT glyph: {char}")
    require(pixels(stock, 66, 32, 36, 8) == pixels(zh, 46, 32, 36, 8), "EXIT key glyphs changed")
    for x, width in ((12, 26), (90, 24)):
        require(not any(pixels(zh, x, 32, width, 8)), "EXIT prompt has stale pixels")
    return 102 * 8


def previous_exit_layout(stock: bytes, zh: bytes) -> bytes:
    """Validate the new row, then reconstruct its old position for historical goldens.

    The rest of the frame remains subject to the original exact LCD digest.
    This lets the archived full-ROM fixtures retain their original oracle.
    """
    verify_exit_prompt(stock, zh)
    old = bytearray(zh)
    for y in range(32, 40):
        for x in range(12, 114):
            pos = y * 16 + x // 8
            mask = 128 >> (x % 8)
            old[pos] &= ~mask
            if 30 <= x < 82 and pixels(zh, x + 8, y, 1, 1)[0]:
                old[pos] |= mask
    return bytes(old)


def verify_frames(work: Path, architecture: str, model: str) -> dict[str, object]:
    glyphs = load_portable_glyphs(LOCALE, architecture)
    checked = 0
    for name in ROUTES:
        stock, en, zh, back = ((work / tag / f"{name}.raw").read_bytes() for tag in TAGS)
        require(stock == en == back and len(zh) == 1024, f"English fallback differs: {name}")
        if name.endswith("-dismiss"):
            for tag in TAGS:
                require(
                    (work / tag / f"{name}.raw").read_bytes()
                    != (work / tag / f"{name.removesuffix('-dismiss')}.raw").read_bytes(),
                    f"EXIT did not dismiss: {tag}/{name}",
                )
            continue
        checked += verify_exit_prompt(stock, zh)
        fields: list[tuple[int, int, str]] = []
        if name == "break":
            fields.append((56, 16, "中断"))
            for x, width in ((12, 44), (72, 42)):
                require(not any(pixels(zh, x, 16, width, 8)), "Break title has stale pixels")
                checked += width * 8
        for x, y, text in fields:
            for ch in text:
                expected = tuple(
                    int(bool(row & (128 >> bit))) for row in glyphs[ch].rows[:7] for bit in range(8)
                )
                require(pixels(zh, x, y, 8, 7) == expected, f"Wrong glyph {name}/{ch}")
                checked += 56
                x += 8
        for x, width in ((9, 3), (114, 5)):
            require(
                pixels(stock, x, 8, width, 32) == pixels(zh, x, 8, width, 32),
                "Dialog border changed",
            )
            checked += width * 32
    return {
        "architecture": architecture,
        "model": model,
        "frames": len(ROUTES) * 4,
        "pixels": checked,
        "exit_dismiss": True,
        "flash_unchanged": True,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--staged", type=Path, required=True)
    parser.add_argument("--model", choices=(*MODELS, "gii-sh4a-experimental"), required=True)
    parser.add_argument("--factory", action="store_true")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir()
    print(
        json.dumps(
            verify(
                args.emu98.resolve(),
                args.staged.resolve(),
                args.model,
                args.out.resolve(),
                factory=args.factory,
            )
        )
    )


if __name__ == "__main__":
    main()
