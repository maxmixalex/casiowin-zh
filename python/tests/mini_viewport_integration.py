# SPDX-License-Identifier: GPL-3.0-only
"""Audit every visible row in the reachable E-CON3 eight-row help viewports."""

from pathlib import Path

from casiowin_zh.catalog import LOCALE, load_object, object_dict, text_value
from casiowin_zh.mini import MINI_ADVANCE, load_mini_glyphs, native_help_lines
from econ_navigation import econ_navigation
from emu98_integration import keys, replay, require

HELP_ROUTES = {
    "main": 0x1DCA64,
    "setup-memory": 0x1F2D98,
    "probe-memory": 0x1F2E99,
    "sample-memory": 0x1F3039,
    "probe-editor": 0x1F314A,
    "converter": 0x1F41BC,
    "sample-first": 0x1F8340,
    "sample-second": 0x1F87F5,
    "trigger-source": 0x1F8CF1,
    "trigger-threshold": 0x1F9185,
    "trigger-edge": 0x1F92F9,
}
ROW_BYTES = 16 * 8


def pixels(path: Path) -> bytes:
    frame = path.read_bytes()
    header = b"P4\n128 64\n"
    require(frame.startswith(header) and len(frame) == len(header) + 1024, "Invalid LCD frame")
    return frame[len(header) :]


def verify_viewports(emu: Path, localized: Path, work: Path, stock: bytes) -> None:
    catalog = load_object(LOCALE / "help-text.json")
    docs = catalog["documents"]
    if not isinstance(docs, list):
        raise ValueError("Invalid help document catalog")
    documents = {int(text_value(d["offset"]), 16): d for d in map(object_dict, docs)}
    glyphs = load_mini_glyphs(LOCALE / "mini-glyphs.json")
    navigation = econ_navigation()
    base = work / "mini-viewports"
    base.mkdir()
    shifts = checks = 0
    for name, offset in HELP_ROUTES.items():
        raw = stock[offset : stock.index(0, offset)]
        translations = documents[offset]["lines"]
        assert isinstance(translations, list)
        visible: list[str | None] = []
        last = -1
        for logical, _, _ in native_help_lines(raw):
            value = translations[logical]
            if value is None:
                visible.append(None)
            else:
                visible.append(text_value(value) if last != logical else "")
            last = logical
        # Test every one-line transition, two extra DOWN presses at EOF,
        # and an equally long return to the first page.
        steps = max(0, len(visible) - 8)
        folder = base / name
        folder.mkdir()
        commands = [
            f"snapshot-load {work / 'main-menu.snap'}",
            *keys(*navigation[f"help-{name}"]),
            "shot 000.pbm",
        ]
        for i in range(1, steps + 3):
            commands.extend([*keys("DOWN"), f"shot {i:03}.pbm"])
        commands.extend([*keys(*("UP",) * (steps + 2)), "shot top.pbm", *keys("EXIT"), "status"])
        replay(emu, localized, folder, commands)
        frames = [pixels(folder / f"{i:03}.pbm") for i in range(steps + 3)]
        require(pixels(folder / "top.pbm") == frames[0], f"Help return to top failed: {name}")
        require(frames[-1] == frames[-2] == frames[-3], f"Help EOF not stable: {name}")
        for i in range(steps):
            require(frames[i + 1][:-ROW_BYTES] == frames[i][ROW_BYTES:], f"Help scroll: {name}")
            shifts += 1
        for i, frame in enumerate(frames[: steps + 1]):
            for row, text in enumerate(visible[i : i + 8]):
                if text is None:  # native model-name line
                    continue
                require(not any(frame[(row * 8 + 7) * 16 : (row + 1) * ROW_BYTES]), "Help row gap")
                for index, char in enumerate(text):
                    if char not in glyphs:
                        continue  # native ASCII retains its native raster
                    for y in range(7):
                        for x in range(MINI_ADVANCE):
                            xx = index * MINI_ADVANCE + x
                            actual = bool(frame[(row * 8 + y) * 16 + xx // 8] & (128 >> (xx % 8)))
                            expected = bool(glyphs[char][y] & (128 >> x))
                            require(actual == expected, f"Mini raster mismatch: {name} {i} {char}")
                            checks += 1
    print(f"PASS: {len(HELP_ROUTES)} complete help documents, {shifts} scrolls, {checks} pixels")
