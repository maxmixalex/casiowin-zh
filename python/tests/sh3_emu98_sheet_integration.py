# SPDX-License-Identifier: GPL-3.0-only
"""Exercise original SH3 spreadsheet Sequence and statistics SET and calculate."""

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

# Populate A1:A5 using the original sequence evaluator, then calculate
# actual one-variable statistics on those cells (mean=3, sum=15, n=5).
ROUTES = (
    ("sequence", ("MENU", "4", "F2", "F5")),
    ("expr", ("XTT", "EXE")),
    ("var", ("XTT", "EXE")),
    ("start", ("1", "EXE")),
    ("end", ("5", "EXE")),
    ("increment", ("1", "EXE")),
    ("filled", ("F6",)),
    ("root", ("EXIT",)),
    ("statset", ("F6", "F2", "F6")),
    ("freq", ("DOWN",)),
    ("x2", ("DOWN",)),
    ("y2", ("DOWN",)),
    ("freq2", ("DOWN",)),
    ("return", ("EXIT",)),
    ("onevar", ("F1",)),
)
FIELDS = {
    **{
        name: ((0, 21, 0), *((1, 8, y) for y in range(1, 6)), (0, 8, 6))
        for name in ("sequence", "expr", "var", "start", "end", "increment")
    },
    **{
        name: tuple((0, 10, y) for y in range(5))
        for name in ("statset", "freq", "x2", "y2", "freq2")
    },
    # Already localized native STAT result title; preserve numeric rows.
    "onevar": ((0, 21, 0),),
}
RESULTS = {
    "filled": "8dbb3b7afaefffe0a783fa1880c74ebe9cf9a8a24045daed95cab23ca712f280",
    "onevar": "0544e641e83b9d59e8563b86d776d9f131611336e8efdc5509e302767c0c115d",
}


def verify_sheet(emu: Path, model: str, work: Path) -> dict[str, object]:
    choose = press(
        "MENU", "G", "F3", *(["DOWN"] * 5), "F1", "EXIT", "F6", "DOWN", "F1", "EXIT", "EXIT"
    )
    restore = press(
        "MENU", "G", "F3", "F6", "UP", "F1", "EXIT", "F6", *(["UP"] * 5), "F1", "EXIT", "EXIT"
    )
    storage = []
    for tag, image, setup in (
        ("stock", "staged.bin", []),
        ("en", "localized.bin", []),
        ("zh", "localized.bin", choose),
        ("back", "localized.bin", choose + restore),
    ):
        commands = ["wait 25000000", *setup]
        for name, keys in ROUTES:
            commands.extend([*press(*keys), f"frame sheet-{tag}-{name}.raw", "status"])
        commands.append(f"flash-save sheet-{tag}-final.bin")
        statuses = replay(emu, work / image, work, commands, ["--strict-mmio", "--model", model])
        for status in statuses:
            require(status["exceptions"] == 0 and status["unknown_mmio"] == {}, "Native fault")
        original = (work / image).read_bytes()
        final = (work / f"sheet-{tag}-final.bin").read_bytes()
        require(final[:OS_END] == original[:OS_END], "Native sheet changed boot/OS")
        storage.append(final[OS_END:])
    require(all(s == storage[0] for s in storage), "Different storage contents")
    digests: dict[str, str] = {}
    outside = 0
    for name, _ in ROUTES:
        stock, en, zh, back = (
            (work / f"sheet-{tag}-{name}.raw").read_bytes() for tag in ("stock", "en", "zh", "back")
        )
        require(all(len(f) == 1024 for f in (stock, en, zh, back)), "Invalid LCD")
        require(stock == en == back, f"English fallback differs: {name}")
        if name in RESULTS:
            require(sha256(stock[:896]) == RESULTS[name], f"Wrong native calculation: {name}")
        fields = FIELDS.get(name, ())
        for lo, hi, row in fields:
            require(
                any(
                    pixel(stock, x, y) != pixel(zh, x, y)
                    for x in range(lo * 6, hi * 6)
                    for y in range(row * 8, row * 8 + 7)
                ),
                f"Expected Chinese label: {name}/{row}",
            )
        for y in range(56):
            for x in range(128):
                if any(
                    lo * 6 <= x < hi * 6 and row * 8 <= y < row * 8 + 8 for lo, hi, row in fields
                ):
                    continue
                require(
                    pixel(stock, x, y) == pixel(zh, x, y), f"Native cell changed: {name} {x} {y}"
                )
                outside += 1
        digests[name] = sha256(zh)
    return {
        "pages": len(digests),
        "chinese_frame_sha256": digests,
        "outside_field_pixels": outside,
        "english_fallback": True,
        "boot_os_unchanged": True,
        "storage_byte_identical": True,
        "sequence_fill_verified": True,
        "statistics_verified": True,
        "hardware_tested": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--model", choices=MODELS, required=True)
    parser.add_argument("--work", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="csw-sh3-sheet-") as folder:
        work = args.work.resolve() if args.work else Path(folder)
        if args.work:
            work.mkdir(parents=True, exist_ok=False)
        result = verify_language(args.emu98.resolve(), args.rom.resolve(), args.model, work)
        result.update(verify_sheet(args.emu98.resolve(), args.model, work))
        print(json.dumps(result))


if __name__ == "__main__":
    main()
