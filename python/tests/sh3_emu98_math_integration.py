# SPDX-License-Identifier: GPL-3.0-only
"""Opt-in SH3 math UI regression with native language import and calculations."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from casiowin_zh.native import sha256
from emu98_integration import replay, require
from sh3_emu98_language_integration import MODELS, press
from sh3_emu98_language_integration import verify as verify_language

# Each scenario starts with a fresh boot, and uses the original applications.
SCENARIOS = {
    "equation": (
        ("root", ("MENU", "A")),
        ("sim-select", ("F1",)),
        (
            "sim-input",
            ("F1", "1", "EXE", "1", "EXE", "3", "EXE", "1", "EXE", "NEG", "1", "EXE", "1", "EXE"),
        ),
        ("sim-result", ("F1",)),
        ("poly-select", ("EXIT", "EXIT", "EXIT", "MENU", "A", "F2")),
        ("poly-input", ("F1", "1", "EXE", "NEG", "3", "EXE", "2", "EXE")),
        ("poly-result", ("F1",)),
    ),
    "graph": (
        ("root", ("MENU", "5")),
        ("type", ("F3",)),
        ("param", ("F3",)),
        ("return", ("F3", "F1")),
        ("function", ("XTT", "EXE")),
        ("draw", ("F6",)),
    ),
    "table": (
        ("root", ("MENU", "7")),
        ("settings-start", ("F5",)),
        ("settings-end", ("DOWN",)),
        ("settings-step", ("DOWN",)),
        ("function", ("EXIT", "XTT", "EXE")),
        ("values", ("F6",)),
    ),
    "recursion": (
        ("root", ("MENU", "8")),
        ("type", ("F3",)),
    ),
}


# The precise field(s) of the LCD allowed to differ, in grid cell units;
# the native soft-key area (y=56..63) is handled independently.
# Formula lists, expression type suffixes, coefficients and results are exact.
FIELDS = {
    "equation-root": ((0, 21, 0), (0, 21, 3), (3, 21, 4), (3, 21, 5), (3, 21, 6)),
    "equation-sim-select": ((0, 21, 0), (0, 21, 1), (0, 21, 6)),
    "equation-poly-select": ((0, 21, 0), (0, 21, 1), (0, 21, 6)),
    "graph-root": ((0, 12, 0),),
    "graph-type": ((0, 12, 0),),
    "graph-param": ((0, 12, 0), (13, 21, 0)),
    "graph-return": ((0, 12, 0),),
    "graph-function": ((0, 12, 0),),
    "table-root": ((0, 12, 0),),
    "table-function": ((0, 12, 0),),
    "table-settings-start": ((0, 21, 0), (1, 6, 3), (1, 6, 4), (1, 6, 5)),
    "table-settings-end": ((0, 21, 0), (1, 6, 3), (1, 6, 4), (1, 6, 5)),
    "table-settings-step": ((0, 21, 0), (1, 6, 3), (1, 6, 4), (1, 6, 5)),
    "recursion-root": ((0, 21, 0),),
    "recursion-type": ((0, 21, 0),),
}


# Reviewed native LCD bodies for the system x+y=3, x-y=1, the polynomial
# x^2-3x+2=0 and the graph/table of y=x. These exclude the soft-key row.
RESULT_GOLDENS = {
    "equation-sim-result": "d1223b0fff731060e65bc86fe997c056b6944ca0ddb56cbe0ff1247603d1ab10",
    "equation-poly-result": "9e42c87366c266575c9062dbb95acc0b6d9d2230328612a9c7bf2b38e252e2d9",
    "graph-draw": "3aec941d3fc53c778b97cb520e16c601d8cc722eaddfa236fc8b084e59292ad7",
    "table-values": "a84077c268ed26f2a3083f3aafb3013dd4989d937d8f8c037e8ab165c7ddeda9",
}


# GII's native equation result indicator "2" is two pixels farther right.
# Keep the exact body golden for that native layout; do not mask the number.
GII_RESULT_GOLDENS = {
    "equation-sim-result": "de45901a5a4e24fbdb8d3a48e09e7be0aa3186bf430015533e61ddaf0960b632",
    "equation-poly-result": "b3978a910f8a52b4c5ae5cad0da402b2ff1e3a90231e588fc4046ae3b1ebb969",
}


def pixel(frame: bytes, x: int, y: int) -> bool:
    return bool(frame[y * 16 + x // 8] & (128 >> (x % 8)))


def verify_math(emu: Path, model: str, work: Path) -> dict[str, object]:
    choose = press(
        "MENU", "G", "F3", *(["DOWN"] * 5), "F1", "EXIT", "F6", "DOWN", "F1", "EXIT", "EXIT"
    )
    restore = press(
        "MENU", "G", "F3", "F6", "UP", "F1", "EXIT", "F6", *(["UP"] * 5), "F1", "EXIT", "EXIT"
    )
    goldens = (
        {**RESULT_GOLDENS, **GII_RESULT_GOLDENS}
        if model == "fx-sh3-gii-experimental"
        else RESULT_GOLDENS
    )
    digests = {}
    outside = 0
    for scenario, routes in SCENARIOS.items():
        for tag, image, setup in (
            ("stock", "staged.bin", []),
            ("en", "localized.bin", []),
            ("zh", "localized.bin", choose),
            ("back", "localized.bin", choose + restore),
        ):
            commands = ["wait 25000000", *setup]
            for name, keys in routes:
                commands.extend(
                    [*press(*keys), f"frame math-{scenario}-{tag}-{name}.raw", "status"]
                )
            commands.append(f"flash-save math-{scenario}-{tag}-final.bin")
            statuses = replay(
                emu, work / image, work, commands, ["--strict-mmio", "--model", model]
            )
            for status in statuses:
                require(
                    status["exceptions"] == 0 and status["unknown_mmio"] == {}, "Native math fault"
                )
            require(
                (work / f"math-{scenario}-{tag}-final.bin").read_bytes()
                == (work / image).read_bytes(),
                "Native math changed flash",
            )
        for name, _ in routes:
            key = f"{scenario}-{name}"
            stock, en, zh, back = (
                (work / f"math-{scenario}-{tag}-{name}.raw").read_bytes()
                for tag in ("stock", "en", "zh", "back")
            )
            require(all(len(f) == 1024 for f in (stock, en, zh, back)), "Invalid math frame")
            require(stock == en == back, f"English fallback differs: {key}")
            if key in goldens:
                require(
                    sha256(stock[:896]) == sha256(zh[:896]) == goldens[key],
                    f"Unexpected native mathematical result: {key}",
                )
            fields = FIELDS.get(key, ())
            for lo, hi, row in fields:
                require(
                    any(
                        pixel(stock, x, y) != pixel(zh, x, y)
                        for x in range(lo * 6, hi * 6)
                        for y in range(row * 8, row * 8 + 7)
                    ),
                    f"Expected Chinese math label: {key}/{row}",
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
                        f"Native math data changed: {key} x={x} y={y}",
                    )
                    outside += 1
            digests[key] = sha256(zh)
    return {
        "model": model,
        "pages": len(digests),
        "chinese_frame_sha256": digests,
        "outside_field_pixels": outside,
        "english_fallback": True,
        "flash_unchanged": True,
        "hardware_tested": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--model", choices=MODELS, required=True)
    parser.add_argument("--work", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="csw-sh3-math-") as folder:
        work = args.work.resolve() if args.work else Path(folder)
        if args.work:
            work.mkdir(parents=True, exist_ok=False)
        result = verify_language(args.emu98.resolve(), args.rom.resolve(), args.model, work)
        result.update(verify_math(args.emu98.resolve(), args.model, work))
        print(json.dumps(result))


if __name__ == "__main__":
    main()
