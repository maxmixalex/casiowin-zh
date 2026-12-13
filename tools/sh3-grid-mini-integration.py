# SPDX-License-Identifier: GPL-3.0-only
"""Test exact native SH3 GridMini labels, not complete graph applications."""

import argparse
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from casiowin_zh.build import CHECKSUM, OS_END, OS_START, ROM_SIZE
from casiowin_zh.catalog import CONTEXT_GAP_WIDTH, mixed_script_boundary, context_text_width, LOCALE, load_glyphs, read_tsv, text_width
from casiowin_zh.grid_mini import GRAPH_CALLER, STAT_CALLER
from casiowin_zh.native import HEADER_SIZE
from casiowin_zh.portable_grid_mini import build_grid_mini_experiment, discover_sh3_grid_mini
from casiowin_zh.portable_raw_menu import build_raw_menu_experiment
from casiowin_zh.porting import discover_tables, english_table
from casiowin_zh.renderer import BASE


def pixel(frame: bytes, x: int, y: int) -> bool:
    return bool(frame[y * 16 + x // 8] & (128 >> (x % 8)))


def verify_sample(path: Path, harness: Path) -> dict[str, object]:
    rom = path.read_bytes()
    if len(rom) not in (OS_END, 0x270000, ROM_SIZE):
        raise ValueError("Unexpected archive layout")
    rom = rom.ljust(ROM_SIZE, b"\xff")
    grid = build_grid_mini_experiment(rom)
    result = build_raw_menu_experiment(rom, context=grid.context).render
    abi = result.abi
    entry, callers = discover_sh3_grid_mini(rom, abi)
    stock_table = english_table(discover_tables(rom), "message")
    glyphs = load_glyphs()
    rows = read_tsv(LOCALE / "grid-mini-labels.tsv", ["caller", "x", "y", "mode", "source_hex", "translation"])
    resource = result.language[HEADER_SIZE:]
    localized = bytearray(result.image)
    localized[0x270000 : 0x270000 + len(resource)] = resource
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
        raise ValueError("Grid-mini composition failed exact inverse or checksum")
    with TemporaryDirectory(prefix="csw-sh3-grid-mini-") as folder:
        work = Path(folder)
        for tag, image in (("stock", rom), ("en", result.image), ("zh", localized)):
            (work / f"{tag}.bin").write_bytes(image)

        def run(tag: str, caller: int, x: int, y: int, mode: int, source: bytes, *, wrong: bool = False) -> bytes:
            addr = rom.find(source, OS_START, OS_END)
            if addr < 0:
                raise ValueError("Missing stock label")
            stop = callers[caller] + (2 if wrong else 0)
            table = BASE + stock_table.offset if tag != "zh" else 0xA0270000
            cmd = [str(harness), "mini-grid", str(work / f"{tag}.bin"), *map(hex, [BASE + entry, stop, abi.active, table, abi.cursor, abi.vram, BASE + addr, mode, x * 256 + y]), str(work / "frame.bin")]
            completed = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
            if completed.returncode:
                raise ValueError((path.name, source, tag, completed.stderr))
            frame = (work / "frame.bin").read_bytes()
            if len(frame) != 1028:
                raise ValueError("Invalid fixture frame")
            return frame

        glyph_pixels = outside_pixels = cases = 0
        for row in rows:
            caller = int(row["caller"], 16)
            if caller not in callers:
                continue
            x, y, mode = int(row["x"]), int(row["y"]), int(row["mode"], 16)
            source, text = bytes.fromhex(row["source_hex"]), row["translation"]
            stock, english, chinese = (run(tag, caller, x, y, mode, source) for tag in ("stock", "en", "zh"))
            if stock != english or stock[1024:] != chinese[1024:] or stock == chinese:
                raise ValueError((path.name, source, "frame or native return mismatch"))
            left, right = (4 * (x - 1), 128) if caller == GRAPH_CALLER else (0, 12)
            draw_x = right - context_text_width(text, True)
            draw_y = y * 8 - 6 - (1 if caller == STAT_CALLER else 0)
            for index, char in enumerate(text):
                if index and mixed_script_boundary((text)[index - 1], char):
                    draw_x += CONTEXT_GAP_WIDTH
                for dy in range(7):
                    for dx in range(8):
                        if pixel(chinese, draw_x + dx, draw_y + dy) != bool(glyphs[char].rows[dy] & (128 >> dx)):
                            raise ValueError((path.name, source, "glyph mismatch", char, dx, dy))
                        glyph_pixels += 1
                draw_x += text_width(char)
            # Native Mini includes a one-pixel margin above/below the cell.
            for yy in range(64):
                for xx in range(128):
                    if left <= xx < right and y * 8 - 8 <= yy <= y * 8 + 1:
                        continue
                    if pixel(stock, xx, yy) != pixel(chinese, xx, yy):
                        raise ValueError((path.name, source, "outside field", xx, yy))
                    outside_pixels += 1
            if run("zh", caller, x, y, mode, source, wrong=True) != run("en", caller, x, y, mode, source, wrong=True):
                raise ValueError((path.name, source, "unknown caller incorrectly translated"))
            cases += 1
    if cases != grid.labels:
        raise ValueError("Missing compiled label")
    return {"sample": path.name, "grid_mini_cases": cases, "cpu_runs": cases * 5, "glyph_pixels": glyph_pixels, "outside_field_pixels": outside_pixels, "english_matches": cases, "exact_native_returns": cases, "unknown_caller_rejections": cases, "exact_inverse": True, "whole_machine_boot_tested": False}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--harness", required=True, type=Path)
    parser.add_argument("images", nargs="+", type=Path)
    args = parser.parse_args()
    with ThreadPoolExecutor(max_workers=4) as pool:
        for result in pool.map(lambda path: verify_sample(path, args.harness.resolve()), args.images):
            print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
