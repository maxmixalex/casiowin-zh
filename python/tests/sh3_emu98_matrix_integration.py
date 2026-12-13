# SPDX-License-Identifier: GPL-3.0-only
"""Native SH3 matrix list, dimension and delete/cancel data regression."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from casiowin_zh.build import OS_END
from casiowin_zh.catalog import (
    CONTEXT_GAP_WIDTH,
    LOCALE,
    load_glyphs,
    mixed_script_boundary,
    text_width,
)
from casiowin_zh.native import sha256
from casiowin_zh.sh3_math import ROW_OP_LABELS
from emu98_integration import pixels, replay, require
from sh3_emu98_language_integration import MODELS, press
from sh3_emu98_language_integration import verify as verify_language
from sh3_emu98_math_integration import pixel

# Reviewed stock body: empty list, A(1,1)=5, and reopened 2x2 matrix.
# Exclude only the native softkeys from these data/result goldens.
RESULTS = {
    "list": "9653df228c232b471a7cd9527aeed555cf73aef26b2ddad804adda52c82c9cde",
    "value": "4fc43ea8cbd3d445f6c19205e6956f91992273ea633df318acfe6296a92b6e2a",
    "reopen": "deae5bb86050908ff6d97744a8e48d49f15f850bf3d3930c95f1f2c91aea2398",
}
RESULTS.update(
    {
        "confirm-single": RESULTS["list"],
        "confirm-all": RESULTS["list"],
        "recreate": RESULTS["value"],
        "reopen-all": RESULTS["reopen"],
    }
)


# The classic and Slim enter Matrix through the RUN-MAT submenu; GII enters
# the matrix list directly. Populate A before testing either deletion path.
def verify_matrix(emu: Path, model: str, work: Path) -> dict[str, object]:
    choose = press(
        "MENU", "G", "F3", *(["DOWN"] * 5), "F1", "EXIT", "F6", "DOWN", "F1", "EXIT", "EXIT"
    )
    restore = press(
        "MENU", "G", "F3", "F6", "UP", "F1", "EXIT", "F6", *(["UP"] * 5), "F1", "EXIT", "EXIT"
    )
    entry: tuple[str, ...] = ("MENU", "1", "F3")
    if model != "fx-sh3-gii-experimental":
        entry += ("F1",)
    routes = (
        ("list", entry),
        ("move", ("DOWN",)),
        ("move-back", ("UP",)),
        ("scroll", ("DOWN",) * 6),
        ("ans", ("DOWN",) * 20),
        ("wrap", ("DOWN",)),
        ("dimension", ("F3",)),
        ("editor", ("2", "EXE", "2", "EXE", "EXE")),
        ("value", ("5", "EXE")),
        ("single", ("EXIT", "F1")),
        ("cancel", ("F6",)),
        ("reopen", ("EXE",)),
        ("all", ("EXIT", "F2")),
        ("cancel-all", ("F6",)),
        ("reopen-all", ("EXE",)),
        ("confirm-single", ("EXIT", "F1", "F1")),
        ("recreate", ("F3", "2", "EXE", "2", "EXE", "EXE", "5", "EXE")),
        ("confirm-all", ("EXIT", "F2", "F1")),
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
            commands.extend([*press(*keys), f"frame mat-{tag}-{name}.raw", "status"])
        commands.append(f"flash-save mat-{tag}-final.bin")
        statuses = replay(emu, work / image, work, commands, ["--strict-mmio", "--model", model])
        for status in statuses:
            require(
                status["exceptions"] == 0 and status["unknown_mmio"] == {}, "Native matrix fault"
            )
        original = (work / image).read_bytes()
        final = (work / f"mat-{tag}-final.bin").read_bytes()
        require(original[:OS_END] == final[:OS_END], "Matrix replay changed boot/OS")
        storage.append(final[OS_END:])
    require(all(s == storage[0] for s in storage), "Matrix replay storage differs")
    return validate_matrix_frames(work, [name for name, _ in routes])


def validate_matrix_frames(work: Path, names: list[str]) -> dict[str, object]:
    fields = {
        "single": ((2, 19, 1), (2, 19, 3), (2, 19, 4)),
        "all": ((2, 19, 1), (3, 19, 2), (3, 19, 4), (3, 19, 5)),
    }
    # On a list page the name, colon, selection background and any actual
    # dimensions must stay native. Only the six-character title and the
    # four-character None field may change. Dialogs obscure the middle rows.
    empty_list = {
        "list",
        "move",
        "move-back",
        "scroll",
        "ans",
        "wrap",
        "confirm-single",
        "confirm-all",
    }
    populated_list = {"cancel", "cancel-all"}
    dialogs = {"dimension", "single", "all"}
    expected_undefined: dict[bool, tuple[int, ...]] = {}
    expected_title: tuple[int, ...] | None = None
    digests: dict[str, str] = {}
    outside = 0
    for name in names:
        stock, en, zh, back = (
            (work / f"mat-{tag}-{name}.raw").read_bytes() for tag in ("stock", "en", "zh", "back")
        )
        require(all(len(f) == 1024 for f in (stock, en, zh, back)), "Invalid LCD")
        require(stock == en == back, f"English fallback differs: {name}")
        if name in RESULTS:
            require(
                sha256(stock[:896]) == RESULTS[name]
                and (name in empty_list or sha256(zh[:896]) == RESULTS[name]),
                f"Unexpected native matrix data: {name}",
            )
        if name in empty_list | populated_list | dialogs:
            title = pixels(zh, 0, 0, 36, 8)
            if name == "list":
                require(title != pixels(stock, 0, 0, 36, 8), "Missing matrix title")
                expected_title = title
                expected_undefined = {
                    True: pixels(zh, 78, 8, 24, 8),
                    False: pixels(zh, 78, 16, 24, 8),
                }
                require(
                    all(
                        expected_undefined[rev] != pixels(stock, 78, y, 24, 8)
                        for rev, y in ((True, 8), (False, 16))
                    ),
                    "Missing normal/inverse undefined status",
                )
            if name not in dialogs:
                require(title == expected_title, f"Matrix title changed on refresh: {name}")
                for row in range(1, 7):
                    if name in populated_list and row == 1:
                        require(
                            pixels(zh, 78, row * 8, 48, 8) == pixels(stock, 78, row * 8, 48, 8),
                            "Defined matrix dimensions changed",
                        )
                        continue
                    reverse = pixel(stock, 120, row * 8)
                    require(
                        pixels(zh, 78, row * 8, 24, 8) == expected_undefined[reverse],
                        f"Missing/incorrect undefined status on refresh: {name}/{row}",
                    )
        dialog_fields = fields.get(name, ())
        if name == "dimension":
            dialog_fields = ((2, 12, 1),)
        for lo, hi, row in dialog_fields:
            require(
                any(
                    pixel(stock, x, y) != pixel(zh, x, y)
                    for x in range(lo * 6, hi * 6)
                    for y in range(row * 8, row * 8 + 8)
                ),
                f"Missing Chinese matrix label: {name}/{row}",
            )
        for y in range(56):
            for x in range(128):
                if any(
                    lo * 6 <= x < hi * 6 and row * 8 <= y < row * 8 + 8
                    for lo, hi, row in dialog_fields
                ):
                    continue
                if name in empty_list | populated_list | dialogs and y < 8 and x < 36:
                    continue
                if (
                    name in empty_list | populated_list
                    and 78 <= x < 102
                    and 8 <= y < 56
                    and (name in empty_list or y >= 16)
                ):
                    continue
                if name in dialogs and 78 <= x < 102 and (y >= (53 if name == "all" else 45)):
                    continue
                require(
                    pixel(stock, x, y) == pixel(zh, x, y),
                    f"Matrix nontranslation pixel changed: {name}/{x}/{y}",
                )
                outside += 1
        digests[name] = sha256(zh)
    return {
        "pages": len(names),
        "chinese_frame_sha256": digests,
        "outside_field_pixels": outside,
        "english_fallback": True,
        "boot_os_unchanged": True,
        "storage_byte_identical": True,
        "hardware_tested": False,
    }


def validate_row_spacing(work: Path, prefix: str = "rowop-") -> int:
    """Check every translated glyph and the exact blank columns against native LCD."""
    glyphs = load_glyphs(supplement=LOCALE / "glyphs-sh3.json")
    stock1 = (work / f"{prefix}stock-row1.raw").read_bytes()
    stock2 = (work / f"{prefix}stock-row2.raw").read_bytes()
    # Native lowercase letters already appear in the original input labels.
    ascii_glyphs = {
        "m": tuple(1 - value for value in pixels(stock1, 18, 24, 6, 7)),
        "n": pixels(stock1, 18, 32, 6, 7),
        "k": tuple(1 - value for value in pixels(stock2, 18, 24, 6, 7)),
    }
    checks = 0
    for index, (_, text) in enumerate(ROW_OP_LABELS, 1):
        frame = (work / f"{prefix}zh-row{index}.raw").read_bytes()
        x = 6  # original leading Grid cell is preserved
        for i, ch in enumerate(text):
            if i and mixed_script_boundary(text[i - 1], ch):
                gap = pixels(frame, x, 8, CONTEXT_GAP_WIDTH, 8)
                require(not any(gap), f"Missing blank mixed-script columns: row{index}/{i}")
                checks += len(gap)
                x += CONTEXT_GAP_WIDTH
            advance = text_width(ch)
            expected = (
                ascii_glyphs[ch]
                if ch.isascii()
                else tuple(
                    int(bool(row & (128 >> dx))) for row in glyphs[ch].rows[:7] for dx in range(8)
                )
            )
            require(
                pixels(frame, x, 8, advance, 7) == expected,
                f"Wrong native glyph/advance: row{index}/{i}",
            )
            checks += len(expected)
            x += advance
        require(
            x <= 126 and not any(pixels(frame, x, 8, 126 - x, 8)),
            "Mixed row clipped or stale pixels",
        )
    return checks


def verify_row_operations(emu: Path, model: str, work: Path) -> dict[str, object]:
    """Four native dialogs, cancellation, real execution and reopened matrix results."""
    choose = press(
        "MENU", "G", "F3", *(["DOWN"] * 5), "F1", "EXIT", "F6", "DOWN", "F1", "EXIT", "EXIT"
    )
    restore = press(
        "MENU", "G", "F3", "F6", "UP", "F1", "EXIT", "F6", *(["UP"] * 5), "F1", "EXIT", "EXIT"
    )
    entry: tuple[str, ...] = ("MENU", "1", "F3")
    if model != "fx-sh3-gii-experimental":
        entry += ("F1",)
    routes = (
        (
            "editor",
            (
                *entry,
                "F3",
                "2",
                "EXE",
                "2",
                "EXE",
                "EXE",
                "5",
                "EXE",
                "6",
                "EXE",
                "7",
                "EXE",
                "8",
                "EXE",
            ),
        ),
        ("row", ("F1",)),
        ("row1", ("F1",)),
        ("row2", ("EXIT", "F2")),
        ("row3", ("EXIT", "F3")),
        ("row4", ("EXIT", "F4")),
        ("return", ("EXIT", "EXIT")),
        ("swap-input", ("F1", "F1", "1", "EXE", "2", "EXE")),
        ("swap-done", ("EXE",)),
        ("multiply-input", ("F2", "2", "EXE", "1", "EXE")),
        ("multiply-done", ("EXE",)),
        ("multiply-add-input", ("F3", "2", "EXE", "1", "EXE", "2", "EXE")),
        ("multiply-add-done", ("EXE",)),
        ("add-input", ("F4", "1", "EXE", "2", "EXE")),
        ("add-done", ("EXE",)),
        ("list-after", ("EXIT", "EXIT")),
        ("reopen", ("EXE",)),
    )
    # Visually reviewed native matrix results: [5,6;7,8], swap ->
    # [7,8;5,6], scale R1 by 2 -> [14,16;5,6], R2 += 2*R1 ->
    # [14,16;33,38], R2 += R1 -> [14,16;47,54]. Reopen must retain it.
    results = {
        "editor": "b0761f066866ff378feae50fed4440f61d02141946587f754a980143ea6329ad",
        "swap-done": "3b22e7cb7d2dfc3f26955fdbb9e912be6f8e90000c3b865eccf949e41c6ed8b4",
        "multiply-done": "93e827a57e8b67d7b8111275d4a73e932f57252f892edfa70e239bbf19126855",
        "multiply-add-done": "96b48df9535d96f4691b6c8d20e9de4cb420b6b65213e5e290e0b6c472c9c3e9",
        "add-done": "d6168ba9b2286cb1345296c327b9de5804870542705174e75f177fc5865d59b9",
        "reopen": "90f27eea787170fa73dc4113917143323adccec0b6a11e97d160fe624df0530c",
    }
    storage = []
    for tag, image, setup in (
        ("stock", "staged.bin", []),
        ("en", "localized.bin", []),
        ("zh", "localized.bin", choose),
        ("back", "localized.bin", choose + restore),
    ):
        commands = ["wait 25000000", *setup]
        for name, keys in routes:
            commands.extend([*press(*keys), f"frame rowop-{tag}-{name}.raw", "status"])
        commands.append(f"flash-save rowop-{tag}-final.bin")
        statuses = replay(emu, work / image, work, commands, ["--strict-mmio", "--model", model])
        require(
            all(s["exceptions"] == 0 and s["unknown_mmio"] == {} for s in statuses),
            "Row operation replay fault",
        )
        final = (work / f"rowop-{tag}-final.bin").read_bytes()
        require(
            final[:OS_END] == (work / image).read_bytes()[:OS_END], "Row operation changed boot/OS"
        )
        storage.append(final[OS_END:])
    require(all(s == storage[0] for s in storage), "Row operation storage differs")
    outside = 0
    for name, _ in routes:
        stock, en, zh, back = (
            (work / f"rowop-{tag}-{name}.raw").read_bytes() for tag in ("stock", "en", "zh", "back")
        )
        require(stock == en == back, f"Row operation English fallback differs: {name}")
        if name in results:
            require(sha256(stock[:896]) == results[name], f"Unexpected matrix result: {name}")
            require(stock[:896] == zh[:896], f"Matrix result changed by translation: {name}")
            outside += 128 * 56
        if name in {
            "row1",
            "row2",
            "row3",
            "row4",
            "swap-input",
            "multiply-input",
            "multiply-add-input",
            "add-input",
        }:
            require(
                stock[:128] != zh[:128] and stock[128:256] != zh[128:256],
                f"Row operation translation missing: {name}",
            )
            require(stock[256:896] == zh[256:896], f"Row operation input area changed: {name}")
            outside += 128 * 40
    return {
        "pages": len(routes),
        "english_fallback": True,
        "input_area_pixels": outside,
        "mixed_spacing_pixels": validate_row_spacing(work),
        "executed_row_operations": 4,
        "reopened_matrix": [[14, 16], [47, 54]],
        "storage_byte_identical": True,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--model", choices=MODELS, required=True)
    parser.add_argument("--work", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="csw-sh3-matrix-") as folder:
        work = (args.work or Path(folder)).resolve()
        work.mkdir(parents=True, exist_ok=True)
        result = verify_language(args.emu98.resolve(), args.rom.resolve(), args.model, work)
        result["matrix"] = verify_matrix(args.emu98.resolve(), args.model, work)
        result["row_operations"] = verify_row_operations(args.emu98.resolve(), args.model, work)
        print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
