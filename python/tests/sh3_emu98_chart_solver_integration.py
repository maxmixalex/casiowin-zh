# SPDX-License-Identifier: GPL-3.0-only
"""Native SH3 pie/bar, clear-all cells and numerical application replays."""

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

# Populate actual categories A1:A5 and values B1:B5 (twice the category),
# then use the original spreadsheet chart configuration and renderer.
FILL = (
    "MENU",
    "4",
    "1",
    "EXE",
    "2",
    "EXE",
    "3",
    "EXE",
    "4",
    "EXE",
    "5",
    "EXE",
    *("UP",) * 5,
    "RIGHT",
    "2",
    "EXE",
    "4",
    "EXE",
    "6",
    "EXE",
    "8",
    "EXE",
    "1",
    "0",
    "EXE",
    "F6",
    "F1",
    "F6",
    "DOWN",
)
SCENARIOS = {
    "pie": (
        ("type", (*FILL, "F4")),
        ("category", ("DOWN",)),
        ("data", ("DOWN",)),
        ("display", ("DOWN",)),
        ("value", ("F2",)),
        ("percent", ("F1",)),
        ("store", ("DOWN",)),
        ("draw", ("EXIT", "F1")),
    ),
    "bar": (
        ("type", (*FILL, "F6", "F3")),
        ("category", ("DOWN",)),
        ("data1", ("DOWN",)),
        ("data2", ("DOWN",)),
        ("data3", ("DOWN",)),
        ("style", ("DOWN",)),
        ("horizontal", ("F2",)),
        ("vertical", ("F1",)),
        ("draw", ("EXIT", "F1")),
    ),
    "clear": (
        ("new", ("MENU", "4", "F1", "F1", "1", "EXE")),
        ("value", ("2", "EXE")),
        ("dialog", ("F3", "F3")),
        ("cancel", ("F6",)),
        ("dialog2", ("F3",)),
        ("confirm", ("F1",)),
    ),
    "recurrence": (
        ("root", ("MENU", "8", "F3", "F1")),
        ("expr", ("F4", "+", "2", "EXE")),
        ("range", ("F5",)),
        ("table", ("EXIT", "F6")),
    ),
    "solver": (
        ("menu", ("MENU", "A", "F3")),
        ("expr", ("XTT", "-", "2", "EXE")),
        ("lower", ("DOWN",)),
        ("upper", ("DOWN",)),
        ("solved", ("F6",)),
    ),
    "graphsolve": (
        ("root", ("MENU", "5")),
        ("formula", ("XTT", "EXE")),
        ("draw", ("F6",)),
        ("analysis", ("SHIFT", "F5")),
        ("result", ("F1",)),
    ),
}

PIE_FIELDS = ((0, 21, 0), (0, 10, 1), (11, 21, 1), *((0, 10, y) for y in range(2, 6)), (11, 21, 5))
BAR_FIELDS = (
    (0, 21, 0),
    (0, 10, 1),
    (11, 21, 1),
    *((0, 10, y) for y in range(2, 7)),
    *((11, 21, y) for y in range(4, 7)),
)
FIELDS = {
    **{f"pie-{name}": PIE_FIELDS for name, _ in SCENARIOS["pie"] if name != "draw"},
    "pie-value": (*PIE_FIELDS, (11, 21, 4)),
    **{f"bar-{name}": BAR_FIELDS for name, _ in SCENARIOS["bar"] if name != "draw"},
    "clear-dialog": ((2, 19, 1), (2, 19, 3), (2, 19, 4)),
    "clear-dialog2": ((2, 19, 1), (2, 19, 3), (2, 19, 4)),
    "recurrence-root": ((0, 21, 0),),
    "recurrence-expr": ((0, 21, 0),),
    "recurrence-range": ((0, 16, 0), (1, 6, 1), (1, 6, 2)),
    "graphsolve-root": ((0, 12, 0),),
    "graphsolve-formula": ((0, 12, 0),),
}

# Reviewed stock result bodies: five categories and values, a_n=n+2,
# clear-all cancellation and confirmation, X-2=0 and root of y=x.
RESULTS = {
    "pie-draw": "c0970d13b6bf12a62bb91dd621a365f3ee577899c918f28b087a65ecb9668afc",
    "bar-draw": "3f1c5d03d9461463306d115fc5f1888bc9783b746e10999ed66f9c9fdbfc8da1",
    "recurrence-table": "e905c26f8126830d761cec201104564f86665ed53fbb785049511a06588e8bc0",
    "clear-value": "6f33e262346c55b71b6c23d29a5742a6acfecb4cdab0812dc3a300600e949152",
    "clear-cancel": "6f33e262346c55b71b6c23d29a5742a6acfecb4cdab0812dc3a300600e949152",
    "clear-confirm": "5f6bbf7775b3996108ad281dde65dca166dfc5064c239c251f383074ce0cebcd",
    "solver-solved": "e333c4d654930fb5dca7219cacb230d24e94c8150893e21ede32cbd34a55a3df",
}


def verify_charts(emu: Path, model: str, work: Path) -> dict[str, object]:
    choose = press(
        "MENU", "G", "F3", *(["DOWN"] * 5), "F1", "EXIT", "F6", "DOWN", "F1", "EXIT", "EXIT"
    )
    restore = press(
        "MENU", "G", "F3", "F6", "UP", "F1", "EXIT", "F6", *(["UP"] * 5), "F1", "EXIT", "EXIT"
    )
    for scenario, routes in SCENARIOS.items():
        storage = []
        for tag, image, setup in (
            ("stock", "staged.bin", []),
            ("en", "localized.bin", []),
            ("zh", "localized.bin", choose),
            ("back", "localized.bin", choose + restore),
        ):
            commands = ["wait 25000000", *setup]
            for name, keys in routes:
                commands.extend(
                    [*press(*keys), f"frame charts-{scenario}-{tag}-{name}.raw", "status"]
                )
            commands.append(f"flash-save charts-{scenario}-{tag}-final.bin")
            statuses = replay(
                emu, work / image, work, commands, ["--strict-mmio", "--model", model]
            )
            for status in statuses:
                require(
                    status["exceptions"] == 0
                    and status["illegal"] == 0
                    and status["unknown_mmio"] == {},
                    "Native fault",
                )
            original = (work / image).read_bytes()
            final = (work / f"charts-{scenario}-{tag}-final.bin").read_bytes()
            require(final[:OS_END] == original[:OS_END], "Native math changed boot/OS")
            if scenario in ("recurrence", "solver", "graphsolve"):
                require(final == original, "Native math changed flash")
            storage.append(final[OS_END:])
        require(all(data == storage[0] for data in storage), "Native storage changed")
    return verify_frames(work)


def root_frame(frame: bytes) -> bytes:
    # The native graph cursor blinks at (64,32); only its center pixel
    # differs between these captures. Check full normalized stock/Chinese
    # frames, including coordinate values and all pixels outside the label.
    normalized = bytearray(frame)
    normalized[32 * 16 + 8] &= 0x7F
    return bytes(normalized)


def verify_frames(work: Path) -> dict[str, object]:
    digests: dict[str, str] = {}
    outside = 0
    for scenario, routes in SCENARIOS.items():
        for name, _ in routes:
            key = f"{scenario}-{name}"
            stock, en, zh, back = (
                (work / f"charts-{scenario}-{tag}-{name}.raw").read_bytes()
                for tag in ("stock", "en", "zh", "back")
            )
            require(all(len(f) == 1024 for f in (stock, en, zh, back)), "Invalid LCD")
            if key == "graphsolve-result":
                normalized = [root_frame(f) for f in (stock, en, zh, back)]
                original, english, chinese, restored = normalized
                require(original == english == restored, "English root fallback differs")
                require(
                    sha256(original)
                    == "8445a92e3ae8e807e2495718768989da9b0c2812a00b3392ad2fd992733482cf",
                    "Wrong original root result",
                )
                require(
                    sha256(chinese)
                    == "19c7d9ec3cff4169398d48ab7a0eca0f8f2266acf974f938c0f1369d31998b7b",
                    "Wrong Chinese root result",
                )
                for y in range(64):
                    for x in range(128):
                        if (x, y) == (64, 32) or (112 <= x < 128 and 50 <= y < 57):
                            continue
                        require(
                            pixel(original, x, y) == pixel(chinese, x, y), "Native root changed"
                        )
                        outside += 1
                digests[key] = sha256(chinese)
                continue
            require(stock == en == back, f"English fallback differs: {key}")
            if key in RESULTS:
                require(
                    sha256(stock[:896]) == RESULTS[key],
                    f"Wrong native result: {key} {sha256(stock[:896])}",
                )
            fields = FIELDS.get(key, ())
            for lo, hi, row in fields:
                require(
                    any(
                        pixel(stock, x, y) != pixel(zh, x, y)
                        for x in range(lo * 6, hi * 6)
                        for y in range(row * 8, row * 8 + 7)
                    ),
                    f"Expected Chinese label: {key}/{row}/{lo}",
                )
            for y in range(56):
                for x in range(128):
                    if any(
                        lo * 6 <= x < hi * 6 and row * 8 <= y < row * 8 + 8
                        for lo, hi, row in fields
                    ):
                        continue
                    require(
                        pixel(stock, x, y) == pixel(zh, x, y), f"Native data changed: {key} {x} {y}"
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
        "pie_bar_verified": True,
        "clear_cells_verified": True,
        "recurrence_solver_root_verified": True,
        "hardware_tested": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--model", choices=MODELS, required=True)
    parser.add_argument("--work", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="csw-sh3-charts-") as folder:
        work = args.work.resolve() if args.work else Path(folder)
        if args.work:
            work.mkdir(parents=True, exist_ok=False)
        result = verify_language(args.emu98.resolve(), args.rom.resolve(), args.model, work)
        result.update(verify_charts(args.emu98.resolve(), args.model, work))
        print(json.dumps(result))


if __name__ == "__main__":
    main()
