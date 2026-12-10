# SPDX-License-Identifier: GPL-3.0-only
"""Audit every visible row in the reachable E-CON3 eight-row help viewports."""

from pathlib import Path

from casiowin_zh.catalog import (
    LOCALE,
    load_glyphs,
    load_object,
    object_dict,
    text_value,
    text_width,
)
from casiowin_zh.mini import PREVIEW_SENSOR_OFFSETS, native_help_lines
from casiowin_zh.portable_mini import select_sources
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


def verify_viewports(
    emu: Path, localized: Path, work: Path, stock: bytes, *, legacy: bool = False
) -> None:
    catalog = load_object(LOCALE / "help-text.json")
    docs = catalog["documents"]
    if not isinstance(docs, list):
        raise ValueError("Invalid help document catalog")
    documents = {int(text_value(d["offset"]), 16): d for d in map(object_dict, docs)}
    glyphs = load_glyphs()
    navigation = econ_navigation()
    if legacy:
        selected = select_sources(stock, {}).documents
        offsets = {key: value[0] for key, value in selected.items()}
        documents = {key: value[1] for key, value in selected.items()}
        navigation["help-probe-editor"] = (*navigation["help-probe-memory"][:-1], "F2", "F6")
    else:
        offsets = {key: key for key in documents}
    base = work / "mini-viewports"
    base.mkdir()
    shifts = checks = 0
    for name, offset in HELP_ROUTES.items():
        source = offsets[offset]
        raw = stock[source : stock.index(0, source)]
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
        if legacy:
            commands.append("flash-save final.bin")
        statuses = replay(emu, localized, folder, commands)
        require(all(s["exceptions"] == 0 for s in statuses), f"Help CPU exception: {name}")
        if legacy:
            require(
                (folder / "final.bin").read_bytes() == localized.read_bytes(),
                f"Legacy help changed Flash: {name}",
            )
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
                        for x in range(8):
                            xx = text_width(text[:index]) + x
                            actual = bool(frame[(row * 8 + y) * 16 + xx // 8] & (128 >> (xx % 8)))
                            expected = bool(glyphs[char].rows[y] & (128 >> x))
                            require(actual == expected, f"Mini raster mismatch: {name} {i} {char}")
                            checks += 1
    print(f"PASS: {len(HELP_ROUTES)} complete help documents, {shifts} scrolls, {checks} pixels")


def verify_sensor_preview_glyphs(work: Path) -> None:
    """Validate all mapped sensor names against their shared-source glyphs."""
    entries = load_object(LOCALE / "help-text.json")["labels"]
    assert isinstance(entries, list)
    names: dict[int, str] = {}
    for value in entries:
        row = object_dict(value)
        if "sensor_id" in row:
            sensor_id = row["sensor_id"]
            assert type(sensor_id) is int
            names[sensor_id] = text_value(row["translation"])
    require(set(names) == set(PREVIEW_SENSOR_OFFSETS), "Sensor name inventory mismatch")
    existing = {
        0: "preview-no-sensor",
        2: "preview",
        7: "preview-temperature",
        8: "preview-temp-fahrenheit",
        9: "preview-casio-optical",
        14: "preview-vernier-barometer",
        111: "preview-mic-sound",
        302: "preview-cma-temperature",
        303: "preview-cma-fahrenheit",
    }
    glyphs = load_glyphs()
    checks = 0
    for sensor_id, text in sorted(names.items()):
        name = existing.get(sensor_id, f"preview-sensor-{sensor_id:04}")
        frame = pixels(work / f"econ-{name}.pbm")
        xx = 55
        for char in text:
            if ord(char) < 128:
                if char == " ":
                    for y in range(25, 33):
                        for x in range(xx, xx + 6):
                            require(
                                not frame[y * 16 + x // 8] & (128 >> (x % 8)),
                                f"Sensor mixed-script gap: {sensor_id}",
                            )
                            checks += 1
                xx += 6
                continue
            for y, raster_row in enumerate(glyphs[char].rows, 25):
                for x in range(8):
                    bit = xx + x
                    actual = bool(frame[y * 16 + bit // 8] & (128 >> (bit % 8)))
                    require(actual == bool(raster_row & (128 >> x)), f"Sensor raster: {sensor_id}")
                    checks += 1
            xx += 8
        for y in range(25, 33):
            for x in range(xx, 115):
                require(not frame[y * 16 + x // 8] & (128 >> (x % 8)), f"Sensor tail: {sensor_id}")
    # In the scrolling CMA chooser, the final UV labels use grid text rather
    # than preview text. Assert the same six-column gap in normal and inverse
    # rows (the background is black for the selected row).
    for name, y, inverse in (
        ("econ-sensor-3-33.pbm", 48, True),
        ("econ-sensor-3-34.pbm", 40, False),
        ("econ-sensor-3-34.pbm", 48, True),
    ):
        frame = pixels(work / name)
        for row_y in range(y, y + 7):
            for x in range(36, 42):
                actual = bool(frame[row_y * 16 + x // 8] & (128 >> (x % 8)))
                require(actual == inverse, f"Sensor chooser mixed-script gap: {name}")
                checks += 1
    print(f"PASS: {len(names)} sensor previews, {checks} glyph and spacing pixels")


# The stock mini routine advances four pixels for each numeric character.
# These routes include user-edited values rather than only mode defaults.
INTERVAL_PREVIEWS = {
    "preview": (4, "秒"),
    "preview-realtime": (1, "秒"),
    "preview-fast": (2, "微秒"),
    "preview-extended": (1, "分钟"),
    "preview-sound": (2, "微秒"),
    "preview-edited-seconds": (2, "秒"),
    "preview-edited-minutes": (2, "分钟"),
}


def verify_interval_units(emu: Path, stock: Path, localized: Path, work: Path) -> None:
    """Check native digits, exact shared glyphs and inactive-language fallback."""
    routes = econ_navigation()
    glyphs = load_glyphs()
    selected = ("sample-fast-selected", "sample-sound-selected")
    unselected = ("sample-fast", "sample-sound")
    names = (*INTERVAL_PREVIEWS, "preview-clock", "preview-period", *selected, *unselected)
    durations = {
        "sample-normal": "[0h00m02s]",
        "sample-fast": "[0h00m00.1s]",
        "sample-realtime": "[0h01m40s]",
        "sample-extended": "[8h20m00s]",
        "sample-sound": "[0h00m02s]",
        "duration-fraction": "[0h00m19.96s]",
        "duration-hours": "[20h00m00s]",
        "duration-day": "[3d11h10m00s]",
        "duration-days": "[34d17h10m00s]",
    }
    duration_names = (*durations, "sample-clock", "sample-period")
    native = [
        "wait 25000000",
        *keys("EXE", "2", "+", "3", "EXE"),
        *keys("MENU", "DOWN", "DOWN", "DOWN", "RIGHT", "EXE", "MENU", "RIGHT", "RIGHT", "EXE"),
        *keys("MENU"),
        "snapshot-save menu.snap",
        "status",
    ]
    for mode, image in (("stock", stock), ("localized", localized)):
        folder = work / f"interval-{mode}"
        folder.mkdir()
        replay(emu, image, folder, native)
        for name in dict.fromkeys((*names, *duration_names)):
            replay(
                emu,
                image,
                folder,
                ["snapshot-load menu.snap", *keys(*routes[name]), f"shot {name}.pbm", "status"],
            )

    def bit(frame: bytes, x: int, y: int) -> bool:
        return bool(frame[y * 16 + x // 8] & (128 >> (x % 8)))

    for name in names:
        original = pixels(work / "interval-stock" / f"{name}.pbm")
        inactive = pixels(work / "interval-localized" / f"{name}.pbm")
        require(original == inactive, f"Inactive interval locale changed LCD: {name}")
        frame = pixels(work / f"econ-{name}.pbm")
        if name in INTERVAL_PREVIEWS:
            count, text = INTERVAL_PREVIEWS[name]
            x, y, first, inverse = 55 + count * 4, 33, 55, False
        elif name in (*selected, *unselected):
            text = "微秒"
            x, y, first, inverse = 84, 16, 72, name in selected
        else:
            # Static trigger text is handled by the existing exact pointer rule.
            text = "触发"
            x, y, first, inverse = 55, 33, 55, False
        for yy in range(y, y + 7):
            for xx in range(first, x):
                require(bit(frame, xx, yy) == bit(original, xx, yy), f"Interval digits: {name}")
        if name in INTERVAL_PREVIEWS or name in (*selected, *unselected):
            for yy in range(y, y + 7):
                for xx in range(x, x + 2):
                    require(bit(frame, xx, yy) == inverse, f"Interval gap: {name}")
            x += 2
        for index, char in enumerate(text):
            for row, raster in enumerate(glyphs[char].rows[:7]):
                for col in range(8):
                    expected = bool(raster & (128 >> col)) != inverse
                    require(
                        bit(frame, x + index * 8 + col, y + row) == expected,
                        f"Interval unit glyph: {name} {char}",
                    )
    print(f"PASS: {len(names)} interval fields, native digits and inactive-locale frames")

    units = dict(zip("dhms", "天时分秒", strict=True))
    for name in duration_names:
        original = pixels(work / "interval-stock" / f"{name}.pbm")
        inactive = pixels(work / "interval-localized" / f"{name}.pbm")
        require(original == inactive, f"Inactive duration locale changed LCD: {name}")
        frame = pixels(work / f"econ-{name}.pbm")
        if name not in durations:
            require(frame[32 * 16 : 40 * 16] == original[32 * 16 : 40 * 16], name)
            continue
        source = durations[name]
        old_x = 126 - 6 * len(source)
        unit_count = sum(char in units for char in source)
        gap = 2 if old_x >= 4 * unit_count else 1
        new_x = old_x - (2 + gap) * unit_count
        for char in source:
            if char in units:
                for row in range(8):
                    for col in range(gap):
                        require(
                            not bit(frame, new_x + col, 32 + row),
                            f"Duration gap: {name} {char}",
                        )
                new_x += gap
            width = 8 if char in units else 6
            for row in range(8):
                for col in range(width):
                    expected = (
                        bool(glyphs[units[char]].rows[row] & (128 >> col))
                        if char in units
                        else bit(original, old_x + col, 32 + row)
                    )
                    require(
                        bit(frame, new_x + col, 32 + row) == expected,
                        f"Duration glyph or native digit: {name} {char}",
                    )
            old_x += 6
            new_x += width
        require(old_x == new_x == 126, f"Duration right alignment: {name}")
    print(f"PASS: {len(duration_names)} duration rows, native digits and inactive-locale frames")
