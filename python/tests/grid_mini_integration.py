# SPDX-License-Identifier: GPL-3.0-only
"""Opt-in grid-mini field and inactive-locale replay checks."""

from pathlib import Path

from casiowin_zh.catalog import load_glyphs
from coverage_navigation import coverage_navigation
from emu98_integration import keys, replay, require

LABELS = {
    "graph-solve-root-label": "求根",
    "graph-solve-max-label": "最大",
    "graph-solve-min-label": "最小",
    "graph-solve-intercept-label": "截距",
    "graph-solve-intersection-label": "交点",
    "graph-solve-y-label": "求纵",
    "graph-solve-x-label": "求横",
    "stat-list-subname": "名",
    "stat-list-subname-selected": "名",
    "stat-list-subname-next": "名",
    "stat-list-subname-data": "名",
}


def verify_grid_mini(emu: Path, stock: Path, localized: Path, work: Path) -> None:
    glyphs = load_glyphs()
    count = 0
    for name, text in LABELS.items():
        frame = (work / f"coverage-{name}.pbm").read_bytes()
        header = b"P4\n128 64\n"
        require(frame.startswith(header) and len(frame) == len(header) + 1024, "Invalid LCD")
        pixels = frame[len(header) :]
        x, y = (4, 9) if text == "名" else (112, 50)
        for i, char in enumerate(text):
            for row in range(7):
                for col in range(8):
                    xx = x + i * 8 + col
                    actual = bool(pixels[(y + row) * 16 + xx // 8] & (128 >> (xx % 8)))
                    expected = bool(glyphs[char].rows[row] & (128 >> col))
                    require(actual == expected, f"Grid-mini glyph mismatch: {name} {char}")
                    count += 1
    # The original English language remains active. Reproduce the system-menu
    # starting cursor without choosing either of the installed Chinese resources.
    native = [
        "wait 25000000",
        *keys("EXE", "2", "+", "3", "EXE"),
        *keys("MENU", "DOWN", "DOWN", "DOWN", "RIGHT", "EXE", "MENU", "RIGHT", "RIGHT", "EXE"),
        *keys("MENU"),
        "snapshot-save menu.snap",
        "status",
    ]
    routes = coverage_navigation()
    for mode, image in (("stock", stock), ("patched", localized)):
        folder = work / f"grid-mini-{mode}"
        folder.mkdir()
        replay(emu, image, folder, native)
        for name in LABELS:
            replay(
                emu,
                image,
                folder,
                ["snapshot-load menu.snap", *keys(*routes[name]), f"shot {name}.pbm", "status"],
            )
    for name in LABELS:
        a = (work / "grid-mini-stock" / f"{name}.pbm").read_bytes()
        b = (work / "grid-mini-patched" / f"{name}.pbm").read_bytes()
        require(a == b, f"Inactive-locale grid-mini mismatch: {name}")
        require(a != (work / f"coverage-{name}.pbm").read_bytes(), f"Inactive-locale test: {name}")
    print(f"PASS: {count} grid-mini glyph pixels, {len(LABELS)} native fallback frames")
