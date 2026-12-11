# SPDX-License-Identifier: GPL-3.0-only
"""Opt-in actual SH3 spreadsheet fill and memory-transfer regression."""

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

# Fill A1 with 2+3, store the result in variable A and List 1, then
# recall List 1 to A2. Visit both selected/unselected rows of each
# transfer form, including file/matrix, without modifying their data.
ROUTES = (
    ("fill", ("MENU", "4", "F2", "F6", "F1")),
    ("formula", ("2", "+", "3", "EXE")),
    ("filled", ("F6",)),
    ("storevar", ("EXIT", "F6", "F3", "F1")),
    ("varsecond", ("DOWN",)),
    ("varstored", ("F6",)),
    ("storelist", ("F2",)),
    ("listsecond", ("DOWN",)),
    ("stored", ("F6",)),
    ("storefile", ("F3",)),
    ("filesecond", ("DOWN",)),
    ("storemat", ("EXIT", "F4")),
    ("matsecond", ("DOWN",)),
)
RECALL_ROUTES = (
    ("recalllist", ("EXIT", "EXIT", "DOWN", "F4", "F1")),
    ("recallsecond", ("DOWN",)),
    ("recalled", ("F6",)),
    ("recallfile", ("F2",)),
    ("rfile2", ("DOWN",)),
    ("recallmat", ("EXIT", "F3")),
    ("rmat2", ("DOWN",)),
)
STORE_VECTOR = (("storevct", ("EXIT", "F5")), ("vctsecond", ("DOWN",)))
RECALL_VECTOR = (("recallvct", ("EXIT", "F4")), ("rvct2", ("DOWN",)))
RESULTS = {
    "varread": "44d338e094b65cc8553d8ba37e69b8a0f2286c97c46175ec4ba822335ae2db92",
    "filled": "ad8ede0f1c8658b849dc572897f074bc0d500ca38129f851786009f7611515e5",
    "varstored": "ad8ede0f1c8658b849dc572897f074bc0d500ca38129f851786009f7611515e5",
    "stored": "ad8ede0f1c8658b849dc572897f074bc0d500ca38129f851786009f7611515e5",
    "recalled": "ea8a3957dc71dc5f4124e161ab2e8cf933bda6dcea098313f74c486fb0c67821",
}


def verify_transfer(emu: Path, model: str, work: Path) -> dict[str, object]:
    late = (work / "staged.bin").read_bytes().count(SHEET_TRANSFER_LATE) == 1
    # A later compiler layout also exists in ROMs whose original menu
    # does not expose VCT. Determine availability from the native menu,
    # not a version string or ROM digest.
    vector = False
    if late:
        replay(
            emu,
            work / "staged.bin",
            work,
            [
                "wait 25000000",
                *press("MENU", "4", "F6", "F3"),
                "frame transfer-vct-probe.raw",
                "status",
            ],
            ["--strict-mmio", "--model", model],
        )
        probe = (work / "transfer-vct-probe.raw").read_bytes()
        vector = any(pixel(probe, x, y) for y in range(56, 64) for x in range(84, 105))
    routes = (
        *ROUTES,
        *(STORE_VECTOR if vector else ()),
        *RECALL_ROUTES,
        *(RECALL_VECTOR if vector else ()),
        ("varread", ("EXIT", "EXIT", "MENU", "1", "ALPHA", "XTT", "EXE")),
    )
    fields = {
        name: ((0, 21, 0), (1 if name in ("fill", "formula") else 0, 10, 1), (0, 10, 2))
        for name, _ in routes
        if name not in RESULTS
    }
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
        for name, keys in routes:
            commands.extend([*press(*keys), f"frame transfer-{tag}-{name}.raw", "status"])
        commands.append(f"flash-save transfer-{tag}-final.bin")
        statuses = replay(emu, work / image, work, commands, ["--strict-mmio", "--model", model])
        for status in statuses:
            require(status["exceptions"] == 0 and status["unknown_mmio"] == {}, "Native fault")
        original = (work / image).read_bytes()
        final = (work / f"transfer-{tag}-final.bin").read_bytes()
        require(final[:OS_END] == original[:OS_END], "Native transfer changed boot/OS")
        storage.append(final[OS_END:])
    require(all(s == storage[0] for s in storage), "Different storage contents")
    digests: dict[str, str] = {}
    outside = 0
    for name, _ in routes:
        stock, en, zh, back = (
            (work / f"transfer-{tag}-{name}.raw").read_bytes()
            for tag in ("stock", "en", "zh", "back")
        )
        require(all(len(f) == 1024 for f in (stock, en, zh, back)), "Invalid LCD")
        require(stock == en == back, f"English fallback differs: {name}")
        if name in RESULTS:
            expected = RESULTS[name]
            if name == "varread" and model == "fx-sh3-gii-experimental":
                # GII retains a visible cursor on the next input line.
                expected = "83c1da5be81f01623e660681f18ff9f44cd39ca51dd16f3772229539b174dae8"
            require(sha256(stock[:896]) == expected, f"Wrong native result: {name}")
        frame_fields = fields.get(name, ())
        for lo, hi, row in frame_fields:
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
                    lo * 6 <= x < hi * 6 and row * 8 <= y < row * 8 + 8
                    for lo, hi, row in frame_fields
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
        "formula_fill_verified": True,
        "list_round_trip_verified": True,
        "variable_readback_verified": True,
        "vector_forms_tested": vector,
        "hardware_tested": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--model", choices=MODELS, required=True)
    parser.add_argument("--work", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="csw-sh3-transfer-") as folder:
        work = args.work.resolve() if args.work else Path(folder)
        if args.work:
            work.mkdir(parents=True, exist_ok=False)
        result = verify_language(args.emu98.resolve(), args.rom.resolve(), args.model, work)
        result.update(verify_transfer(args.emu98.resolve(), args.model, work))
        print(json.dumps(result))


if __name__ == "__main__":
    main()
