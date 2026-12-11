# SPDX-License-Identifier: GPL-3.0-only
"""Native SH3 graph window, recurrence range and spreadsheet UI regression."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from casiowin_zh.build import OS_END
from casiowin_zh.native import sha256
from emu98_integration import replay, require
from sh3_emu98_language_integration import MODELS, press
from sh3_emu98_language_integration import verify as verify_language
from sh3_emu98_math_integration import pixel

# Every scenario starts from freshly staged native resources. Test both
# selected/unselected rows, scroll through the parameter fields, and exercise
# original spreadsheet creation/edit/reopen, not a synthetic file list.
SCENARIOS = {
    "window": (
        ("xmin", ("MENU", "5", "SHIFT", "F3")),
        ("xmax", ("DOWN",)),
        ("xscale", ("DOWN",)),
        ("dot", ("DOWN",)),
        ("ymin", ("DOWN",)),
        ("ymax", ("DOWN",)),
        ("yscale", ("DOWN",)),
        ("tmin", ("DOWN",)),
        ("tmax", ("DOWN",)),
        ("pitch", ("DOWN",)),
    ),
    "recurrence": (
        ("start", ("MENU", "8", "F3", "F2", "F5")),
        ("end", ("DOWN",)),
        ("a0", ("DOWN",)),
        ("b0", ("DOWN",)),
        ("c0", ("DOWN",)),
    ),
    "sheet": (
        ("name", ("MENU", "4", "F1", "F1")),
        ("created", ("1", "EXE")),
        ("edit", ("2", "EXE")),
        ("list", ("F1", "F2")),
        ("reopen", ("DOWN", "EXE")),
    ),
}

# Bound regions in native six-pixel grid cells. The separator and value
# columns remain outside the translated fields, including T-theta parameters.
# On the early native View Window the scroll begins at Yscale.
FIELDS = {
    **{
        f"window-{name}": ((0, 21, 0), *((0, 6, y) for y in range(1, 7)))
        for name in ("xmin", "xmax", "xscale", "dot", "ymin", "ymax", "yscale")
    },
    "window-tmin": ((0, 21, 0), *((0, 6, y) for y in range(1, 6))),
    "window-tmax": ((0, 21, 0), *((0, 6, y) for y in range(1, 5))),
    "window-pitch": ((0, 21, 0), *((0, 6, y) for y in range(1, 4))),
    **{
        f"recurrence-{name}": ((0, 16, 0), (1, 6, 1), (1, 6, 2))
        for name in ("start", "end", "a0", "b0", "c0")
    },
    "sheet-name": ((0, 21, 0),),
    "sheet-list": ((0, 21, 0),),
}


# Reviewed original spreadsheet bodies after writing 2 to A1 and reopening U.
# The soft-key row is localized independently; the cell data must be exact.
SHEET_RESULT_GOLDENS = {
    "sheet-edit": "6f33e262346c55b71b6c23d29a5742a6acfecb4cdab0812dc3a300600e949152",
    "sheet-reopen": "64b2a7ab56489adae5b47ab7ca0c6b75a8b79bed3b7e724ddf804b6d753ff5f8",
}


def verify_settings(emu: Path, model: str, work: Path) -> dict[str, object]:
    choose = press(
        "MENU", "G", "F3", *(["DOWN"] * 5), "F1", "EXIT", "F6", "DOWN", "F1", "EXIT", "EXIT"
    )
    restore = press(
        "MENU", "G", "F3", "F6", "UP", "F1", "EXIT", "F6", *(["UP"] * 5), "F1", "EXIT", "EXIT"
    )
    digests: dict[str, str] = {}
    outside = 0
    for scenario, routes in SCENARIOS.items():
        final_storage = []
        for tag, image, setup in (
            ("stock", "staged.bin", []),
            ("en", "localized.bin", []),
            ("zh", "localized.bin", choose),
            ("back", "localized.bin", choose + restore),
        ):
            commands = ["wait 25000000", *setup]
            for name, keys in routes:
                commands.extend(
                    [*press(*keys), f"frame settings-{scenario}-{tag}-{name}.raw", "status"]
                )
            commands.append(f"flash-save settings-{scenario}-{tag}-final.bin")
            statuses = replay(
                emu, work / image, work, commands, ["--strict-mmio", "--model", model]
            )
            for status in statuses:
                require(status["exceptions"] == 0 and status["unknown_mmio"] == {}, "Native fault")
            original = (work / image).read_bytes()
            final = (work / f"settings-{scenario}-{tag}-final.bin").read_bytes()
            require(final[:OS_END] == original[:OS_END], "Native settings changed boot/OS")
            if scenario != "sheet":
                require(final == original, "Native settings changed flash")
            final_storage.append(final[OS_END:])
        require(
            all(s == final_storage[0] for s in final_storage), "Native storage contents changed"
        )
        for name, _ in routes:
            key = f"{scenario}-{name}"
            stock, en, zh, back = (
                (work / f"settings-{scenario}-{tag}-{name}.raw").read_bytes()
                for tag in ("stock", "en", "zh", "back")
            )
            require(all(len(f) == 1024 for f in (stock, en, zh, back)), "Invalid LCD")
            require(stock == en == back, f"English fallback differs: {key}")
            if key in SHEET_RESULT_GOLDENS:
                require(
                    sha256(zh[:896]) == SHEET_RESULT_GOLDENS[key], f"Unexpected sheet data: {key}"
                )
            fields = FIELDS.get(key, ())
            for lo, hi, row in fields:
                require(
                    any(
                        pixel(stock, x, y) != pixel(zh, x, y)
                        for x in range(lo * 6, hi * 6)
                        for y in range(row * 8, row * 8 + 7)
                    ),
                    f"Expected Chinese label: {key}/{row}",
                )
            for y in range(56):
                for x in range(128):
                    if any(
                        lo * 6 <= x < hi * 6 and row * 8 <= y < row * 8 + 8
                        for lo, hi, row in fields
                    ):
                        continue
                    require(
                        pixel(stock, x, y) == pixel(zh, x, y),
                        f"Native settings data changed: {key} x={x} y={y}",
                    )
                    outside += 1
            digests[key] = sha256(zh)
    return {
        "pages": len(digests),
        "chinese_frame_sha256": digests,
        "outside_field_pixels": outside,
        "english_fallback": True,
        "boot_os_unchanged": True,
        "storage_byte_identical": True,
        "hardware_tested": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--model", choices=MODELS, required=True)
    parser.add_argument("--work", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="csw-sh3-settings-") as folder:
        work = args.work.resolve() if args.work else Path(folder)
        if args.work:
            work.mkdir(parents=True, exist_ok=False)
        result = verify_language(args.emu98.resolve(), args.rom.resolve(), args.model, work)
        result.update(verify_settings(args.emu98.resolve(), args.model, work))
        print(json.dumps(result))


if __name__ == "__main__":
    main()
