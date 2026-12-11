# SPDX-License-Identifier: GPL-3.0-only
"""Exercise SH3 native time-unit formatter and preview Mini rendering.

The original formatter is called with a preformatted decimal number. The
native Mini caller's stack frame is seeded; this does not claim full E-CON
UI or physical-device qualification. Input ROMs are never modified.
"""

import argparse
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from casiowin_zh.build import OS_END, OS_START, ROM_SIZE
from casiowin_zh.catalog import encode_text, load_glyphs, text_width
from casiowin_zh.mini import HELP_GROUP, HELP_LINE, MINI_DETACHED_HEADER, MINI_LABEL, SH3_INTERVAL_UNITS
from casiowin_zh.native import HEADER_SIZE
from casiowin_zh.portable_messages import compile_messages
from casiowin_zh.portable_mini import build_mini_experiment, discover_layout
from casiowin_zh.porting import discover_tables, english_table
from casiowin_zh.renderer import BASE

# Test all decimal glyphs, varying lengths, a decimal point and maximum
# supported numeric length. No real firmware data is replaced in the OS.
NUMBERS = (*[str(n).encode() for n in range(10)], b"12.345", b"0.00001", b"1234567")
INVALID = (
    b"1..1sec",
    b".1sec",
    b"1.sec",
    b"-1sec",
    b"1secx",
    b"1time",
    b"1Hz",
    b"12345678sec",
    b"sec",
    b"1msecx",
    b"1.2.3min",
    b"1\xe6Xsec",
)
SCRATCH = 0x3F0000


def pixel(frame: bytes, x: int, y: int) -> bool:
    return bool(frame[y * 16 + x // 8] & (128 >> (x % 8)))


def verify_sample(path: Path, harness: Path) -> dict[str, object]:
    data = path.read_bytes()
    if len(data) not in (OS_END, 0x270000, ROM_SIZE):
        raise ValueError("Unexpected archive layout")
    rom = data.ljust(ROM_SIZE, b"\xff")
    layout, _ = discover_layout(rom)
    result = build_mini_experiment(rom)
    if result.preview_interval_units != 6 or not layout.interval_formatter:
        raise ValueError("Incomplete time-unit binding")
    abi = result.render.abi
    stock_table = english_table(discover_tables(rom), "message")
    glyphs = load_glyphs()
    language = result.render.language[HEADER_SIZE:]
    localized = bytearray(result.render.image)
    localized[0x270000 : 0x270000 + len(language)] = language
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
        raise ValueError("Interval build failed exact inverse")

    with TemporaryDirectory(prefix="csw-sh3-interval-") as folder:
        work = Path(folder)
        # This scratch slot only supplies fixture bytes to the isolated CPU.
        images = {"stock": rom, "en": result.render.image, "zh": bytes(localized)}
        runs = cases = outside = numeric = glyph_pixels = residue = fallbacks = formatter = 0

        def run(
            tag: str,
            source: bytes,
            *,
            selector: int | None = None,
            kind: str = "mini-interval",
            caller: int | None = None,
            x: int = 55,
            y: int = 34,
            mode: int = 16,
        ) -> bytes:
            nonlocal runs
            image = bytearray(images[tag])
            image[SCRATCH : SCRATCH + len(source) + 1] = source + b"\0"
            (work / "fixture.bin").write_bytes(image)
            entry = BASE + layout.entry
            table = BASE + stock_table.offset if tag in ("stock", "en") else 0xA0270000
            stop = layout.interval_caller if caller is None else caller
            extra = layout.interval_buffer_offset
            if selector is not None:
                kind, entry, stop, extra = (
                    "interval-format",
                    layout.interval_formatter,
                    0xDEAD0000,
                    selector,
                )
            cmd = [
                str(harness),
                kind,
                str(work / "fixture.bin"),
                *map(
                    hex,
                    [
                        entry,
                        stop,
                        abi.active,
                        table,
                        abi.cursor,
                        abi.vram,
                        BASE + SCRATCH,
                        mode,
                        x * 256 + y,
                    ],
                ),
                str(work / "frame.bin"),
                str(extra),
            ]
            completed = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
            if completed.returncode:
                raise ValueError((path.name, tag, source, kind, completed.stderr))
            runs += 1
            return (work / "frame.bin").read_bytes()

        for number in NUMBERS:
            digits = run("stock", number)
            start = int.from_bytes(digits[1024:], "big")
            if start != 55 + 4 * len(number):
                raise ValueError("Native digit advance differs")
            for selector, (suffix, text, stock_width) in enumerate(SH3_INTERVAL_UNITS, 1):
                expected = number + suffix[:-1]
                actual = run("stock", number, selector=selector)
                if actual[:64].split(b"\0")[0] != expected:
                    raise ValueError((path.name, number, selector, "native suffix differs"))
                formatter += 1
                stock, english, chinese = (run(tag, expected) for tag in ("stock", "en", "zh"))
                old_end = int.from_bytes(stock[1024:], "big")
                if (
                    stock != english
                    or stock[1024:] != chinese[1024:]
                    or old_end != start + stock_width
                ):
                    raise ValueError("Native frame/return mismatch")
                end = start + text_width(text)
                for index, char in enumerate(text):
                    for dy, raster in enumerate(glyphs[char].rows):
                        for dx in range(8):
                            if pixel(chinese, start + 8 * index + dx, 33 + dy) != bool(
                                raster & (128 >> dx)
                            ):
                                raise ValueError(
                                    (path.name, expected, char, dx, dy, "glyph mismatch")
                                )
                            glyph_pixels += 1
                for yy in range(64):
                    for xx in range(128):
                        if 33 <= yy <= 40 and start <= xx < max(old_end, end):
                            continue
                        if pixel(stock, xx, yy) != pixel(chinese, xx, yy):
                            raise ValueError((path.name, expected, xx, yy, "outside field changed"))
                        outside += 1
                        if 33 <= yy <= 39 and 55 <= xx < start:
                            if pixel(digits, xx, yy) != pixel(chinese, xx, yy):
                                raise ValueError("Stock numeric pixels changed")
                            numeric += 1
                for yy in range(33, 40):
                    for xx in range(end, old_end):
                        if pixel(chinese, xx, yy):
                            raise ValueError("Residual original unit pixel")
                        residue += 1
                cases += 1
        for source in INVALID:
            if run("en", source) != run("zh", source):
                raise ValueError((source, "invalid number or unsupported unit translated"))
            fallbacks += 1
        for kwargs in (
            {"kind": "mini-interval-ram"},
            {"caller": layout.interval_caller + 2},
            {"x": 54},
            {"y": 35},
            {"mode": 0},
        ):
            if run("en", b"1sec", **kwargs) != run("zh", b"1sec", **kwargs):
                raise ValueError((kwargs, "wrong route translated"))
            fallbacks += 1
        # A corrupted encoded unit must leave the whole original frame intact.
        native_len = len(compile_messages(rom).language) - HEADER_SIZE
        text_base = (
            ((native_len + 3) & ~3)
            + 8
            + (result.labels + 1) * MINI_LABEL.size
            + (result.documents + 1) * HELP_GROUP.size
            + result.lines * HELP_LINE.size
            + (result.glyphs + 1) * 10
            + (MINI_DETACHED_HEADER - 8 - result.detached_index_bytes if result.detached_index_bytes else 0)
        )
        for suffix, text, _ in SH3_INTERVAL_UNITS:
            encoded = encode_text(text, glyphs, context=True, help_text=True)
            pos = language.find(encoded, text_base + 1)
            if pos < 0:
                raise ValueError("Missing compiled time unit")
            corrupt = bytearray(localized)
            corrupt[0x270000 + pos] ^= 1
            images["bad"] = bytes(corrupt)
            if run("en", b"1" + suffix[:-1]) != run("bad", b"1" + suffix[:-1]):
                raise ValueError("Damaged unit was used")
            fallbacks += 1
    return {
        "sample": path.name,
        "units": 6,
        "cases": cases,
        "native_formatters": formatter,
        "cpu_runs": runs,
        "glyph_pixels": glyph_pixels,
        "numeric_pixels": numeric,
        "outside_pixels": outside,
        "cleared_residual_pixels": residue,
        "fallback_checks": fallbacks,
        "exact_inverse": True,
        "whole_machine_boot_tested": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--harness", required=True, type=Path)
    parser.add_argument("images", nargs="+", type=Path)
    args = parser.parse_args()
    with ThreadPoolExecutor(max_workers=4) as pool:
        for result in pool.map(
            lambda path: verify_sample(path, args.harness.resolve()), args.images
        ):
            print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
