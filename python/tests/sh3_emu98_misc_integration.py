# SPDX-License-Identifier: GPL-3.0-only
"""Exercise native SH3 activity save/reopen, graph headings and conic results.

Use disposable archive copies. Native language files are imported and read
back by the original OS; no emulator patch or physical installation is used.
"""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from casiowin_zh.build import OS_END
from casiowin_zh.catalog import LOCALE, load_glyphs
from casiowin_zh.native import sha256
from emu98_integration import pixels, replay, require
from sh3_emu98_language_integration import MODELS, press
from sh3_emu98_language_integration import verify as verify_language

# Each math route starts at the original main menu on the same snapshot.
MATH = {
    "graph": ("5",),
    "graph-param": ("5", "F3", "F3"),
    "table": ("7",),
    "table-param": ("7", "F3", "F3"),
    "dynamic": ("6",),
    "dynamic-param": ("6", "F3", "F3"),
    "conic": ("9",),
    "conic-focus": ("9", "EXE", "1", "EXE", "F6", "F5", "F1"),
    "conic-vertex": ("9", "EXE", "1", "EXE", "F6", "F5", "F4"),
    "conic-radius": (
        "9",
        *("DOWN",) * 4,
        "EXE",
        "0",
        "EXE",
        "0",
        "EXE",
        "2",
        "EXE",
        "F6",
        "F5",
        "F5",
        "F2",
    ),
}
ACTIVITY = (
    ("empty", ("MENU", "3")),
    ("name-cancel", ("F2",)),
    ("cancelled", ("EXIT",)),
    ("name", ("F2",)),
    ("edit", ("A", "EXE")),
    ("input", ("F3", "2", "+", "3", "EXE")),
    ("files", ("F1",)),
    ("save", ("F1",)),
    ("list", ("EXIT",)),
    ("reopen", ("F1",)),
    ("close", ("EXIT",)),
)


def verify_misc(emu: Path, model: str, work: Path) -> dict[str, object]:
    choose = press(
        "MENU", "G", "F3", *("DOWN",) * 5, "F1", "EXIT", "F6", "DOWN", "F1", "EXIT", "EXIT"
    )
    restore = press(
        "MENU", "G", "F3", "F6", "UP", "F1", "EXIT", "F6", *("UP",) * 5, "F1", "EXIT", "EXIT"
    )
    tags = ("stock", "en", "zh", "back")
    storages = []
    for tag, image, setup in (
        ("stock", "staged.bin", []),
        ("en", "localized.bin", []),
        ("zh", "localized.bin", choose),
        ("back", "localized.bin", choose + restore),
    ):
        snapshot = f"misc-{tag}.snap"
        commands = ["wait 25000000", *setup, *press("MENU"), f"snapshot-save {snapshot}"]
        for name, route in MATH.items():
            commands.extend(
                [
                    f"snapshot-load {snapshot}",
                    *press(*route),
                    f"frame misc-{tag}-{name}.raw",
                    "status",
                ]
            )
        commands.extend([f"snapshot-load {snapshot}", f"flash-save misc-{tag}-math.bin"])
        statuses = replay(emu, work / image, work, commands, ["--strict-mmio", "--model", model])
        # Boot afresh for the stateful file test; MENU toggles between
        # the app and main menu, so a saved menu snapshot is not equivalent.
        commands = ["wait 25000000", *setup]
        for name, route in ACTIVITY:
            commands.extend([*press(*route), f"frame misc-{tag}-{name}.raw", "status"])
        commands.append(f"flash-save misc-{tag}-activity.bin")
        statuses.extend(
            replay(emu, work / image, work, commands, ["--strict-mmio", "--model", model])
        )
        require(
            all(s["exceptions"] == 0 and s["unknown_mmio"] == {} for s in statuses),
            "Native UI fault",
        )
        original = (work / image).read_bytes()
        require((work / f"misc-{tag}-math.bin").read_bytes() == original, "Math changed flash")
        final = (work / f"misc-{tag}-activity.bin").read_bytes()
        require(final[:OS_END] == original[:OS_END], "Activity changed boot or OS")
        require(final[OS_END:] != original[OS_END:], "Activity file was not saved")
        storages.append(final[OS_END:])
    require(all(s == storages[0] for s in storages), "Activity storage differs between languages")

    glyphs = load_glyphs(supplement=LOCALE / "glyphs-sh3.json")
    preserved = checked = 0
    hashes = {}
    names = (*MATH, *(name for name, _ in ACTIVITY))
    for name in names:
        stock, en, zh, back = ((work / f"misc-{tag}-{name}.raw").read_bytes() for tag in tags)
        require(all(len(f) == 1024 for f in (stock, en, zh, back)), "Invalid LCD")
        require(stock == en == back, f"English fallback differs: {name}")
        fields: list[tuple[int, int, int]] = []  # x start, x end, native row y
        labels: list[tuple[int, int, str]] = []
        if name.startswith(("graph", "table", "dynamic")):
            heading = {"graph": "绘图函数", "table": "数表函数", "dynamic": "动态函数"}[
                name.split("-")[0]
            ]
            labels.append((0, 0, heading))
            fields.append((0, 72, 0))
            if name.endswith("-param"):
                labels.append((78, 0, "参数"))
                fields.append((78, 126, 0))
        elif name == "conic":
            labels.append((0, 0, "选择方程"))
            fields.append((0, 126, 0))
        elif name.startswith("conic-"):
            # Previously qualified result tags occupy only the Mini text
            # strip at the lower right. Preserve graph, coordinates and icon.
            fields.append((104, 128, 48))
            require(stock != zh, f"Missing conic result localization: {name}")
        elif name in ("empty", "cancelled", "list", "close"):
            labels.append((0, 0, "活动列表"))
            fields.append((0, 66, 0))
            if name in ("empty", "cancelled"):
                labels.append((48, 24, "无文件"))
                fields.append((0, 126, 24))
        elif name in ("name", "name-cancel"):
            labels.append((0, 0, "活动名称"))
            fields.append((0, 126, 0))
        elif name == "save":
            # Native input cursor at x=0,row 3 may blink once during save.
            # Compare all other pixels, and verify the expression and result.
            fields.append((0, 1, 24))
        for x, y, text in labels:
            for ch in text:
                expected = tuple(
                    int(bool(row & (128 >> bit))) for row in glyphs[ch].rows[:7] for bit in range(8)
                )
                require(pixels(zh, x, y, 8, 7) == expected, f"Wrong glyph: {name}/{ch}")
                x += 8
                checked += 56
        for y in range(56):
            for x in range(128):
                if any(lo <= x < hi and row <= y < row + 8 for lo, hi, row in fields):
                    continue
                require(
                    pixels(stock, x, y, 1, 1) == pixels(zh, x, y, 1, 1),
                    f"Native data differs: {name}/{x}/{y}",
                )
                preserved += 1
        hashes[name] = sha256(zh)
    require(
        (work / "misc-stock-empty.raw").read_bytes()
        == (work / "misc-stock-cancelled.raw").read_bytes(),
        "Cancel changed the empty list",
    )
    require(
        (work / "misc-stock-list.raw").read_bytes() == (work / "misc-stock-close.raw").read_bytes(),
        "Reopened file did not return to the same directory",
    )
    # Match the exact result body after reopen against the reviewed 2+3=5
    # fixture, not merely equality of the English and Chinese outputs.
    require(
        sha256((work / "misc-stock-reopen.raw").read_bytes()[:896])
        == "43836072ee6a131df35366df52f8700877ab5c9f1730d63c40b0541cc69c5044",
        "Unexpected reopened activity result",
    )
    return {
        "model": model,
        "pages": len(names),
        "frames": 4 * len(names),
        "glyph_pixels": checked,
        "outside_field_pixels": preserved,
        "activity_storage_identical": True,
        "math_flash_unchanged": True,
        "strict_mmio": True,
        "chinese_frames": hashes,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--model", choices=MODELS, required=True)
    parser.add_argument("--work", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="csw-sh3-misc-") as directory:
        work = (args.work or Path(directory)).resolve()
        work.mkdir(exist_ok=True)
        result = verify_language(args.emu98.resolve(), args.rom.resolve(), args.model, work)
        result["misc"] = verify_misc(args.emu98.resolve(), args.model, work)
        print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
