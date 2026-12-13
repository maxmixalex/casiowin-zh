# SPDX-License-Identifier: GPL-3.0-only
"""Replay SH3 fixed Mini labels and native sensor formatter/preview buffers.

The native formatter and Mini instructions execute in the CPU harness. The
preview screen's call arguments and caller stack are seeded, not a full UI
route. Stock ROMs and composed copies remain private temporary files.
"""

import argparse
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from casiowin_zh.build import OS_END, OS_START, ROM_SIZE
from casiowin_zh.catalog import (
    CONTEXT_GAP_WIDTH, mixed_script_boundary,
    LOCALE,
    load_glyphs,
    load_object,
    object_dict,
    text_value,
    text_width,
)
from casiowin_zh.native import HEADER_SIZE
from casiowin_zh.portable_mini import build_mini_experiment, discover_layout, select_sources
from casiowin_zh.porting import discover_tables, english_table
from casiowin_zh.renderer import BASE


def pixel(frame: bytes, x: int, y: int) -> bool:
    return bool(frame[y * 16 + x // 8] & (128 >> (x % 8)))


def verify_sample(path: Path, harness: Path) -> dict[str, object]:
    data = path.read_bytes()
    if len(data) not in (OS_END, 0x270000, ROM_SIZE):
        raise ValueError("Unexpected archive layout")
    rom = data.ljust(ROM_SIZE, b"\xff")
    layout, callers = discover_layout(rom)
    selected = select_sources(rom, callers, sh3=True)
    result = build_mini_experiment(rom)
    if (result.fixed_mini_labels, result.preview_sensor_selectors) != (11, 59):
        raise ValueError("Incomplete reviewed SH3 preview")
    abi = result.render.abi
    stock_table = english_table(discover_tables(rom), "message")
    glyphs = load_glyphs()
    resource = result.render.language[HEADER_SIZE:]
    localized = bytearray(result.render.image)
    localized[0x270000 : 0x270000 + len(resource)] = resource
    restored = bytearray(result.render.image)
    for offset, before, after in result.render.ranges:
        if restored[offset : offset + len(after)] != after:
            raise ValueError("Reverse source mismatch")
        restored[offset : offset + len(before)] = before
    if (
        bytes(restored) != rom
        or result.render.image[:OS_START] != rom[:OS_START]
        or result.render.image[OS_END:] != rom[OS_END:]
    ):
        raise ValueError("Preview composition failed exact inverse")

    with TemporaryDirectory(prefix="csw-sh3-preview-") as folder:
        work = Path(folder)
        for tag, image in (("stock", rom), ("en", result.render.image), ("zh", localized)):
            (work / f"{tag}.bin").write_bytes(image)
        runs = glyph_pixels = outside_pixels = fallback = native_names = native_copies = 0

        def run(
            tag: str,
            kind: str,
            entry: int,
            caller: int,
            source: int,
            x: int = 0,
            y: int = 0,
            *,
            selector: int | None = None,
            mode: int = 16,
        ) -> bytes:
            nonlocal runs
            table = BASE + stock_table.offset if tag != "zh" else 0xA0270000
            cmd = [
                str(harness),
                kind,
                str(work / f"{tag}.bin"),
                *map(
                    hex,
                    [
                        entry,
                        caller,
                        abi.active,
                        table,
                        abi.cursor,
                        abi.vram,
                        source,
                        mode,
                        x * 256 + y,
                    ],
                ),
                str(work / "frame.bin"),
            ]
            if selector is not None:
                cmd.extend((str(selector), str(int(layout.sensor_padded))))
            done = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
            if done.returncode:
                raise ValueError((path.name, kind, hex(caller), source, selector, done.stderr))
            runs += 1
            return (work / "frame.bin").read_bytes()

        def compare(
            stock: bytes,
            english: bytes,
            chinese: bytes,
            text: str,
            x: int,
            y: int,
            dx: int,
            dy: int,
        ) -> None:
            nonlocal glyph_pixels, outside_pixels
            if (
                len(stock) != 1028
                or stock != english
                or stock[1024:] != chinese[1024:]
                or stock == chinese
            ):
                raise ValueError((path.name, text, "native return/frame mismatch"))
            col = dx
            for index, char in enumerate(text):
                if index and mixed_script_boundary((text)[index - 1], char):
                    col += CONTEXT_GAP_WIDTH
                if ord(char) >= 128:
                    for gy, raster in enumerate(glyphs[char].rows):
                        for gx in range(8):
                            if pixel(chinese, col + gx, dy + gy) != bool(raster & (128 >> gx)):
                                raise ValueError((path.name, text, char, "glyph mismatch"))
                            glyph_pixels += 1
                col += text_width(char)
            left, right = min(x, dx), max(int.from_bytes(stock[1024:], "big"), col)
            for yy in range(64):
                for xx in range(128):
                    if left <= xx < right and min(y - 1, dy) <= yy < max(y + 7, dy + 8):
                        continue
                    if pixel(stock, xx, yy) != pixel(chinese, xx, yy):
                        raise ValueError((path.name, text, "outside field changed", xx, yy))
                    outside_pixels += 1

        catalog = load_object(LOCALE / "help-text.json")["labels"]
        assert isinstance(catalog, list)
        for item in catalog:
            row = object_dict(item)
            key = int(text_value(row["caller"]), 16), int(text_value(row["offset"]), 16)
            if key not in selected.labels:
                continue
            caller, source = selected.labels[key]
            x, y, dx, dy = (int(str(row[k])) for k in ("x", "y", "draw_x", "draw_y"))
            args = (BASE + layout.entry, caller, BASE + source, x, y)
            stock, english, chinese = (
                run(tag, "mini-pixel", *args) for tag in ("stock", "en", "zh")
            )
            compare(stock, english, chinese, text_value(row["translation"]), x, y, dx, dy)
            for kind, changed in (
                ("mini-pixel", (args[0], caller + 2, *args[2:])),
                ("mini-pixel", (*args[:3], x - 1, y)),
                ("mini-pixel-ram", args),
            ):
                if run("zh", kind, *changed) != run("en", kind, *changed):
                    raise ValueError("Fixed label fallback changed")
                fallback += 1

        for row in selected.sh3_sensors:
            raw = rom[row.source : rom.index(0, row.source)]
            if row.selector:
                actual = run("stock", "sensor-name", row.formatter, 0xDEAD0000, row.selector)
                if actual[:64].split(b"\0")[0] != raw or int.from_bytes(actual[64:], "big") != 1:
                    raise ValueError((path.name, row.selector, "native name selection differs"))
                native_names += 1
            if row.copy_formatter:
                actual = run(
                    "stock", "sensor-copy", row.copy_formatter, 0xDEAD0000, BASE + row.source
                )
                cells = len(raw.replace(b"\xe5\xcf", b"x"))
                expected = raw + b" " * (10 - cells) if cells <= 10 else raw[:10]
                if actual[:64].split(b"\0")[0] != expected:
                    raise ValueError((path.name, row.selector, "native padded copy differs"))
                native_copies += 1
            args = (BASE + layout.entry, row.caller, BASE + row.source, 55, 26)
            stock, english, chinese = (
                run(tag, "mini-preview", *args, selector=row.selector)
                for tag in ("stock", "en", "zh")
            )
            compare(stock, english, chinese, row.translation, 55, 26, 55, 25)
            for kind, changed, selector in (
                ("mini-preview-bad", args, row.selector),
                ("mini-preview-ram", args, row.selector),
                ("mini-preview", args, 2001),
                ("mini-preview", (args[0], row.caller + 2, *args[2:]), row.selector),
                ("mini-preview", (*args[:3], 54, 26), row.selector),
            ):
                if run("zh", kind, *changed, selector=selector) != run(
                    "en", kind, *changed, selector=selector
                ):
                    raise ValueError((path.name, row.selector, kind, "preview fallback changed"))
                fallback += 1
    return {
        "sample": path.name,
        "fixed_labels": result.fixed_mini_labels,
        "sensor_selectors": result.preview_sensor_selectors,
        "cpu_runs": runs,
        "native_name_checks": native_names,
        "native_padded_copy_checks": native_copies,
        "glyph_pixels": glyph_pixels,
        "outside_field_pixels": outside_pixels,
        "fallback_checks": fallback,
        "exact_inverse": True,
        "whole_machine_boot_tested": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--harness", type=Path, required=True)
    parser.add_argument("images", type=Path, nargs="+")
    args = parser.parse_args()
    with ThreadPoolExecutor(max_workers=4) as pool:
        for result in pool.map(
            lambda path: verify_sample(path, args.harness.resolve()), args.images
        ):
            print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
