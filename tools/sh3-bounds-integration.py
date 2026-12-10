# SPDX-License-Identifier: GPL-3.0-only
"""Replay actual native SH3 integral-field argument setup and GridMini draws.

Only the native display path is tested. Values are seeded into the original
padding formatter, not computed by the calculator's integration engine.
"""

import argparse
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from casiowin_zh.build import CHECKSUM, OS_END, OS_START, ROM_SIZE
from casiowin_zh.catalog import load_glyphs
from casiowin_zh.native import HEADER_SIZE
from casiowin_zh.portable_grid_mini import (
    SH3_BOUND_ROUTES,
    discover_sh3_bounds,
    discover_sh3_grid_mini,
)
from casiowin_zh.portable_mini import build_mini_experiment
from casiowin_zh.portable_renderer import locate, read_literal
from casiowin_zh.porting import discover_tables, english_table
from casiowin_zh.renderer import BASE

VALUES = (b"0", b"-1.23", b"12.3456789", b"-0.000001", b"1.23E-07", b"9876543210")
SOURCE = 0x3F0000
LANGUAGE = 0x270000


def pixel(frame: bytes, x: int, y: int) -> bool:
    return bool(frame[y * 16 + x // 8] & (128 >> (x % 8)))


def verify_sample(path: Path, harness: Path) -> dict[str, object]:
    source = path.read_bytes()
    if len(source) not in (OS_END, 0x270000, ROM_SIZE):
        raise ValueError("Unexpected archive layout")
    rom = source.ljust(ROM_SIZE, b"\xff")
    result = build_mini_experiment(rom).render
    abi = result.abi
    entry, _ = discover_sh3_grid_mini(rom, abi)
    sites = discover_sh3_bounds(rom, entry)
    stock_table = english_table(discover_tables(rom), "message")
    # Each audited caller applies the same original 16-cell pad routine.
    formatters = []
    for (prefix, _, _, _, _, _), relative in zip(
        SH3_BOUND_ROUTES, (0x170, 0x2E0, 0x44), strict=True
    ):
        formatters.append(read_literal(rom, locate(rom, bytes.fromhex(prefix)) + relative))
    if len(set(formatters)) != 1:
        raise ValueError(f"Different native formatter targets: {formatters!r}")
    formatter = formatters[0]
    glyphs = load_glyphs()
    restored = bytearray(result.image)
    for offset, before, after in result.ranges:
        if restored[offset : offset + len(after)] != after:
            raise ValueError("Reverse source mismatch")
        restored[offset : offset + len(before)] = before
    if (
        bytes(restored) != rom
        or result.image[:OS_START] != rom[:OS_START]
        or result.image[OS_END:] != rom[OS_END:]
        or int.from_bytes(result.image[CHECKSUM : CHECKSUM + 4], "big")
        != sum(result.image[OS_START:CHECKSUM]) & 0xFFFFFFFF
    ):
        raise ValueError("Integral composition failed exact inverse or checksum")

    with TemporaryDirectory(prefix="csw-sh3-integral-") as folder:
        work = Path(folder)
        localized = bytearray(result.image)
        resource = result.language[HEADER_SIZE:]
        localized[LANGUAGE : LANGUAGE + len(resource)] = resource
        images = {"stock": bytearray(rom), "en": bytearray(result.image), "zh": localized}
        # Seed the native formatter with the field text; keep its padded output
        # rather than fabricating the final buffer in the fixture.
        stock = images["stock"]
        for index, value in enumerate(VALUES):
            for kind, prefix in enumerate((b"LOWER=", b"UPPER=")):
                at = SOURCE + 128 * (2 * index + kind)
                raw = prefix + value + b"\0"
                stock[at : at + len(raw)] = raw
        (work / "stock.bin").write_bytes(stock)

        def call(
            tag: str,
            kind: str,
            pc: int,
            stop: int,
            source_ptr: int,
            mode: int,
            cells: int,
            extra: int,
        ) -> bytes:
            table = BASE + stock_table.offset if tag != "zh" else 0xA0270000
            cmd = [
                str(harness),
                kind,
                str(work / f"{tag}.bin"),
                *map(
                    hex,
                    [pc, stop, abi.active, table, abi.cursor, abi.vram, source_ptr, mode, cells],
                ),
                str(work / "frame.bin"),
                str(extra),
            ]
            run = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
            if run.returncode:
                raise ValueError((path.name, kind, tag, hex(stop), run.stderr))
            return (work / "frame.bin").read_bytes()

        for index, value in enumerate(VALUES):
            for kind, prefix in enumerate((b"LOWER=", b"UPPER=")):
                at = SOURCE + 128 * (2 * index + kind)
                frame = call("stock", "interval-format", formatter, 0xDEAD0000, BASE + at, 0, 0, 16)
                padded = frame[:64].split(b"\0", 1)[0]
                if len(frame) != 68 or padded != (prefix + value).ljust(16):
                    raise ValueError((path.name, value, "native padding differs", padded))
                for image in images.values():
                    image[at + 32 : at + 32 + len(padded) + 1] = padded + b"\0"
        invalid_at = SOURCE + 128 * 2 * len(VALUES)
        for tag, image in images.items():
            image[invalid_at : invalid_at + 17] = b"OTHER=1.0       \0"
            (work / f"{tag}.bin").write_bytes(image)

        cases = glyph_pixels = outside_pixels = value_pixels = rejected = 0
        for caller, x, offset in sites:
            left = (x - 1) * 4
            width = 22 if x == 1 else 20
            text = "下限" if x == 1 else "上限"
            for index, value in enumerate(VALUES):
                source_at = SOURCE + 128 * (2 * index + (x == 17)) + 32
                frames = [
                    call(
                        tag,
                        "mini-integral-site",
                        BASE + entry,
                        caller,
                        BASE + source_at,
                        0x20,
                        x * 256 + 7,
                        offset,
                    )
                    for tag in ("stock", "en", "zh")
                ]
                original, english, chinese = frames
                if (
                    len(original) != 1028
                    or original != english
                    or original[1024:] != chinese[1024:]
                    or original == chinese
                ):
                    raise ValueError((path.name, hex(caller), value, "frame or return mismatch"))
                for i, char in enumerate(text):
                    for dy, raster in enumerate(glyphs[char].rows[:7]):
                        for dx in range(8):
                            if pixel(chinese, left + i * 8 + dx, 49 + dy) != bool(
                                raster & (128 >> dx)
                            ):
                                raise ValueError((path.name, hex(caller), value, char, dx, dy))
                            glyph_pixels += 1
                for yy in range(64):
                    for xx in range(128):
                        if 49 <= yy < 56 and left <= xx < left + width:
                            if xx >= left + 16 and pixel(chinese, xx, yy):
                                raise ValueError("Old prefix pixels remain")
                            continue
                        if pixel(original, xx, yy) != pixel(chinese, xx, yy):
                            raise ValueError(
                                (path.name, hex(caller), value, "outside field", xx, yy)
                            )
                        outside_pixels += 1
                        if 49 <= yy < 56 and left + width <= xx < min(left + 64, 128):
                            value_pixels += 1
                cases += 1
            # The original source pointer, exact PR, coordinates, prefix and
            # mode must all match; the fixture also verifies source bytes,
            # callee-save registers and native stack restoration in C++.
            source_at = SOURCE + 128 * (x == 17) + 32
            negatives = (
                ("mini-integral-ram", caller, source_at, 0x20, x, 7, offset),
                ("mini-integral", caller + 2, source_at, 0x20, x, 7, offset),
                ("mini-integral", caller, source_at, 0x20, x + 1, 7, offset),
                ("mini-integral", caller, source_at, 0x20, x, 6, offset),
                ("mini-integral", caller, source_at, 0x10, x, 7, offset),
                ("mini-integral", caller, invalid_at, 0x20, x, 7, offset),
                ("mini-integral", caller, source_at, 0x20, x, 7, 76 if offset == 12 else 12),
            )
            for kind, stop, at, mode, xx, yy, off in negatives:
                args = (kind, BASE + entry, stop, BASE + at, mode, xx * 256 + yy, off)
                if call("en", *args) != call("zh", *args):
                    raise ValueError(
                        (path.name, hex(caller), "incorrect negative translation", args)
                    )
                rejected += 1
    return {
        "sample": path.name,
        "sites": len(sites),
        "native_formatter_cases": 2 * len(VALUES),
        "integral_cases": cases,
        "cpu_runs": 2 * len(VALUES) + 3 * cases + 2 * rejected,
        "glyph_pixels": glyph_pixels,
        "outside_field_pixels": outside_pixels,
        "equals_value_pixels": value_pixels,
        "english_matches": cases,
        "exact_native_returns": cases,
        "fallback_checks": rejected,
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
