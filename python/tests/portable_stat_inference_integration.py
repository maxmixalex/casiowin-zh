# SPDX-License-Identifier: GPL-3.0-only
"""Native pooled-variance toggle regression on a disposable USB-staged ROM.

The stock G1L/G1N resources must match the current portable builder. The
02.05 factory screen is exited using the original EXIT key. No physical
calculator or installation admission is involved.
"""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from casiowin_zh.build import OS_END
from casiowin_zh.catalog import LOCALE, load_glyphs, object_dict
from casiowin_zh.portable_mini import build_mini_experiment
from casiowin_zh.porting import build_menu_only
from emu98_integration import pixels, replay, require
from sh3_emu98_language_integration import press

ROUTES = {
    "ttest": ("MENU", "2", "F3", "F2", "F2"),
    "tinterval": ("MENU", "2", "F4", "F2", "F2"),
}
# Native row positions change when the form scrolls to Save Res.
STATES = (
    ("off", (), 48, "关", True),
    ("on", ("F1",), 48, "开", True),
    ("on-normal", ("DOWN",), 40, "开", False),
    ("selected", ("UP",), 40, "开", True),
    ("off-again", ("F2",), 40, "关", True),
    ("off-normal", ("DOWN",), 40, "关", False),
)


def verify(emu: Path, staged: Path, work: Path) -> dict[str, object]:
    original = staged.read_bytes()
    result = build_mini_experiment(original).render
    sh3 = result.abi.architecture == "sh3"
    require(original[OS_END:].count(result.language) == 1, "Missing staged G1L")
    require(original[OS_END:].count(build_menu_only(original)[0]) == 1, "Missing staged G1N")
    localized = work / "localized.bin"
    localized.write_bytes(result.image)
    require(result.image[OS_END:] == original[OS_END:], "Changed storage")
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
    unknown: set[str] = set()
    for tag, image, setup in (
        ("stock", staged, []),
        ("en", localized, []),
        ("zh", localized, choose),
        ("back", localized, choose + restore),
    ):
        snapshot = f"pooled-{tag}.snap"
        commands = [*boot, *setup, f"snapshot-save {snapshot}"]
        for scenario, route in ROUTES.items():
            commands += [f"snapshot-load {snapshot}", *press(*route, *("DOWN",) * 6)]
            for state, keys, _, _, _ in STATES:
                commands += [*press(*keys), f"frame {tag}-{scenario}-{state}.raw", "status"]
            commands += [f"flash-save {tag}-{scenario}.bin"]
        statuses = replay(emu, image, work, commands, extra)
        for status in statuses:
            require(status["exceptions"] == 0, "Native inference fault")
            mmio = set(object_dict(status["unknown_mmio"]))
            if tag == "stock":
                unknown.update(mmio)
            else:
                require(mmio <= unknown, "New unknown MMIO")
        if sh3:
            require(not unknown, "Unexpected SH3 MMIO")
        for scenario in ROUTES:
            require(
                (work / f"{tag}-{scenario}.bin").read_bytes() == image.read_bytes(),
                "Inference UI wrote flash",
            )
    glyphs = load_glyphs(supplement=LOCALE / "glyphs-sh3.json")
    count = 0
    for scenario in ROUTES:
        stock_states = {}
        for state, _, y, label, inverse in STATES:
            stock, en, zh, back = (
                (work / f"{tag}-{scenario}-{state}.raw").read_bytes()
                for tag in ("stock", "en", "zh", "back")
            )
            require(stock == en == back and len(zh) == 1024, "English fallback differs")
            stock_states[state] = pixels(stock, 54, y, 18, 7)
            for x, text in ((0, "合并方差"), (54, label)):
                for ch in text:
                    expected = tuple(
                        int(bool(row & (128 >> bit)) ^ inverse)
                        for row in glyphs[ch].rows[:7]
                        for bit in range(8)
                    )
                    require(pixels(zh, x, y, 8, 7) == expected, f"Wrong glyph {state}/{ch}")
                    x += 8
                    count += 56
            require(pixels(stock, 48, y, 6, 8) == pixels(zh, 48, y, 6, 8), "Colon changed")
            require(pixels(stock, 120, y, 8, 8) == pixels(zh, 120, y, 8, 8), "Scroll arrow changed")
            require(all(v == inverse for v in pixels(zh, 62, y, 10, 7)), "Stale enum pixels")
            # Rows 1 through 5 (except the relocated Pooled row) retain
            # their original numeric values, list names and math symbols.
            for row in range(1, 7 if y == 48 else 5):
                if row * 8 != y:
                    require(
                        pixels(stock, 54, row * 8, 66, 8) == pixels(zh, 54, row * 8, 66, 8),
                        "Native inference value changed",
                    )
        require(stock_states["off"] != stock_states["on"], "Native toggle did not change")
        require(stock_states["off"] == stock_states["off-again"], "Native Off did not restore")
    return {
        "architecture": result.abi.architecture,
        "frames": 4 * len(ROUTES) * len(STATES),
        "glyph_pixels": count,
        "english_fallback": True,
        "flash_unchanged": True,
        "strict_mmio": sh3,
        "unknown_mmio": sorted(unknown),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--staged", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="csw-inference-") as directory:
        work = (args.out or Path(directory)).resolve()
        work.mkdir(exist_ok=True)
        print(json.dumps(verify(args.emu98.resolve(), args.staged.resolve(), work), indent=2))


if __name__ == "__main__":
    main()
