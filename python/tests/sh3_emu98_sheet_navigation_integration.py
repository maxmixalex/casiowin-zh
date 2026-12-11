# SPDX-License-Identifier: GPL-3.0-only
"""Native SH3 spreadsheet navigation, graph configuration and data replays."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from casiowin_zh.build import OS_END
from casiowin_zh.native import sha256
from casiowin_zh.sh3_math import SHEET_TRANSFER_LATE
from emu98_integration import replay, require
from sh3_emu98_language_integration import MODELS, press
from sh3_emu98_language_integration import verify as verify_language
from sh3_emu98_math_integration import pixel

# Each independent scenario starts from a blank, native staged image.
# Matrix and list-file recall target A2, which has not been populated.
SCENARIOS = {
    "jump": [
        ("dialog", ("MENU", "4", "F2", "F4", "F1")),
        ("jump", ("ALPHA", "LOG", "3", "EXE")),
        ("value", ("7", "EXE")),
        ("back", ("UP",)),
    ],
    "delete": [
        ("new", ("MENU", "4", "F1", "F1", "1", "EXE")),
        ("value", ("2", "EXE")),
        ("open", ("F1", "F2")),
        ("select", ("DOWN",)),
        ("dialog", ("F1",)),
        ("cancel", ("F6",)),
        ("reopen", ("EXE",)),
        ("dialog2", ("F1", "F2", "DOWN", "F1")),
        ("confirm", ("F1",)),
        ("list", ("EXIT",)),
    ],
    "graph": [
        ("set", ("MENU", "4", "F6", "F1", "F6")),
        ("type", ("DOWN",)),
        ("x", ("DOWN",)),
        ("y", ("DOWN",)),
        ("frequency", ("DOWN",)),
        ("mark", ("DOWN",)),
        ("xy", ("UP", "UP", "UP", "UP", "F2")),
        ("scatter", ("F1",)),
    ],
    "matrix": [
        ("fill", ("MENU", "4", "F2", "F6", "F1")),
        ("formula", ("2", "+", "3", "EXE")),
        ("filled", ("F6",)),
        ("store", ("EXIT", "F6", "F3", "F4")),
        ("second", ("DOWN",)),
        ("stored", ("F6",)),
        ("recall", ("EXIT", "DOWN", "F4", "F3")),
        ("recall2", ("DOWN",)),
        ("result", ("F6",)),
    ],
    "file": [
        ("fill", ("MENU", "4", "F2", "F6", "F1")),
        ("formula", ("2", "+", "3", "EXE")),
        ("filled", ("F6",)),
        ("store", ("EXIT", "F6", "F3", "F3")),
        ("second", ("DOWN",)),
        ("stored", ("F6",)),
        ("recall", ("EXIT", "DOWN", "F4", "F2")),
        ("recall2", ("DOWN",)),
        ("result", ("F6",)),
    ],
}

# Exact native repaint bounds in six-pixel grid cells.
FIELDS = {
    "jump-dialog": ((4, 19, 2), (7, 12, 4)),
    **{f"delete-{name}": ((0, 21, 0),) for name in ("open", "select", "cancel", "confirm")},
    **{
        f"delete-{name}": ((0, 21, 0), (2, 19, 1), (2, 19, 3), (2, 19, 4))
        for name in ("dialog", "dialog2")
    },
    **{
        f"graph-{name}": (
            (0, 21, 0),
            (0, 10, 1),
            (11, 21, 1),
            *((0, 10, row) for row in range(2, 6)),
        )
        for name, _ in SCENARIOS["graph"]
    },
    **{
        f"{scenario}-{name}": (
            (0, 21, 0),
            (1 if name in ("fill", "formula") else 0, 10, 1),
            (0, 10, 2),
        )
        for scenario in ("matrix", "file", "vector")
        for name in ("fill", "formula", "store", "second", "recall", "recall2")
    },
}

# Independently inspected stock LCD bodies.
RESULTS = {
    "jump-jump": "02f28c3a2b61a37dfd28e6e73d66a83f8d955baf47c523e4f7ce10d22aba112e",
    "jump-value": "ecfaaca0b70a1a5028f4534df144413997c6a76882f2285554c61a6203533bd2",
    "jump-back": "d017fe6abe7e313fd2bc128fa32da66b6e57909323939238110f975fe09aadb7",
    "delete-reopen": "64b2a7ab56489adae5b47ab7ca0c6b75a8b79bed3b7e724ddf804b6d753ff5f8",
    "delete-confirm": "cd2b6876446172e9238787bc5371d4f9082e0fc7756b7869e9a8481c99103c53",
    "matrix-result": "ea8a3957dc71dc5f4124e161ab2e8cf933bda6dcea098313f74c486fb0c67821",
    "file-result": "ea8a3957dc71dc5f4124e161ab2e8cf933bda6dcea098313f74c486fb0c67821",
    "vector-result": "ea8a3957dc71dc5f4124e161ab2e8cf933bda6dcea098313f74c486fb0c67821",
}


def verify_navigation(emu: Path, model: str, work: Path) -> dict[str, object]:
    choose = press(
        "MENU", "G", "F3", *(["DOWN"] * 5), "F1", "EXIT", "F6", "DOWN", "F1", "EXIT", "EXIT"
    )
    restore = press(
        "MENU", "G", "F3", "F6", "UP", "F1", "EXIT", "F6", *(["UP"] * 5), "F1", "EXIT", "EXIT"
    )
    digests: dict[str, str] = {}
    outside = 0
    scenarios = dict(SCENARIOS)
    # The later compiler layout is not sufficient proof of an exposed VCT
    # menu. Probe the native menu itself before exercising the vector path.
    vector = False
    if (work / "staged.bin").read_bytes().count(SHEET_TRANSFER_LATE) == 1:
        replay(
            emu,
            work / "staged.bin",
            work,
            ["wait 25000000", *press("MENU", "4", "F6", "F3"), "frame nav-vct-probe.raw", "status"],
            ["--strict-mmio", "--model", model],
        )
        probe = (work / "nav-vct-probe.raw").read_bytes()
        vector = any(pixel(probe, x, y) for y in range(56, 64) for x in range(84, 105))
        if vector:
            routes = list(SCENARIOS["matrix"])
            routes[3] = ("store", ("EXIT", "F6", "F3", "F5"))
            routes[6] = ("recall", ("EXIT", "DOWN", "F4", "F4"))
            scenarios["vector"] = routes
    for scenario, routes in scenarios.items():
        final_storage = []
        for tag, image, setup in (
            ("stock", "staged.bin", []),
            ("en", "localized.bin", []),
            ("zh", "localized.bin", choose),
            ("back", "localized.bin", choose + restore),
        ):
            commands = ["wait 25000000", *setup]
            for name, keys in routes:
                commands.extend([*press(*keys), f"frame nav-{scenario}-{tag}-{name}.raw", "status"])
            commands.append(f"flash-save nav-{scenario}-{tag}-final.bin")
            statuses = replay(
                emu, work / image, work, commands, ["--strict-mmio", "--model", model]
            )
            for status in statuses:
                require(status["exceptions"] == 0 and status["unknown_mmio"] == {}, "Native fault")
            original = (work / image).read_bytes()
            final = (work / f"nav-{scenario}-{tag}-final.bin").read_bytes()
            require(final[:OS_END] == original[:OS_END], "Native sheet changed boot/OS")
            final_storage.append(final[OS_END:])
        require(
            all(s == final_storage[0] for s in final_storage), "Native storage contents changed"
        )
        for name, _ in routes:
            key = f"{scenario}-{name}"
            stock, en, zh, back = (
                (work / f"nav-{scenario}-{tag}-{name}.raw").read_bytes()
                for tag in ("stock", "en", "zh", "back")
            )
            require(all(len(f) == 1024 for f in (stock, en, zh, back)), "Invalid LCD")
            require(stock == en == back, f"English fallback differs: {key}")
            if key in RESULTS:
                # Earlier and later original list headings have different
                # spelling; check the exact remaining file rows separately.
                first = 128 if key == "delete-confirm" else 0
                require(sha256(stock[first:896]) == RESULTS[key], f"Unexpected sheet data: {key}")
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
                        f"Native sheet data changed: {key} x={x} y={y}",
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
        "vector_round_trip_verified": vector,
        "hardware_tested": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--model", choices=MODELS, required=True)
    parser.add_argument("--work", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="csw-sh3-nav-") as folder:
        work = args.work.resolve() if args.work else Path(folder)
        if args.work:
            work.mkdir(parents=True, exist_ok=False)
        result = verify_language(args.emu98.resolve(), args.rom.resolve(), args.model, work)
        result.update(verify_navigation(args.emu98.resolve(), args.model, work))
        print(json.dumps(result))


if __name__ == "__main__":
    main()
