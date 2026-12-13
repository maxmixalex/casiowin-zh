# SPDX-License-Identifier: GPL-3.0-only
"""Replay original SH3 message getter and dialog Grid calls in isolation."""

import argparse
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from casiowin_zh.build import CHECKSUM, OS_END, OS_START, ROM_SIZE
from casiowin_zh.catalog import CONTEXT_GAP_WIDTH, mixed_script_boundary, LOCALE, load_glyphs, text_width, context_leading_padding
from casiowin_zh.native import HEADER_SIZE
from casiowin_zh.portable_mini import build_mini_experiment
from casiowin_zh.porting import discover_tables, english_table
from casiowin_zh.renderer import BASE
from casiowin_zh.sh3_context import ErrorRow, discover_error_rows


def pixel(frame: bytes, x: int, y: int) -> bool:
    return bool(frame[y * 16 + x // 8] & (128 >> (x % 8)))


def verify_sample(path: Path, harness: Path) -> dict[str, object]:
    archive = path.read_bytes()
    if len(archive) not in (OS_END, 0x270000, ROM_SIZE):
        raise ValueError("Unexpected archive layout")
    rom = archive.ljust(ROM_SIZE, b"\xff")
    built = build_mini_experiment(rom)
    result = built.render
    abi = result.abi
    rows = discover_error_rows(rom, abi)
    glyphs = load_glyphs(supplement=LOCALE / "glyphs-sh3.json")
    table = english_table(discover_tables(rom), "message")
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
        raise ValueError("Error context composition failed exact inverse or checksum")
    with TemporaryDirectory(prefix="csw-sh3-errors-") as directory:
        work = Path(directory)
        for tag, data in (("stock", rom), ("en", result.image), ("zh", localized)):
            (work / f"{tag}.bin").write_bytes(data)
        runs = 0

        def run(row: ErrorRow, tag: str, kind: str = "context-error", message_id: int | None = None) -> bytes:
            nonlocal runs
            rule = row.rule
            active = BASE + table.offset if tag != "zh" else 0xA0270000
            wrong_caller = kind == "context-error-wrong-caller"
            entry = row.grid if wrong_caller else rule.caller - 4
            stop = rule.caller + 2 if wrong_caller else rule.caller
            cmd = [str(harness), kind, str(work / f"{tag}.bin"),
                   *map(hex, [entry, stop, abi.active, active, abi.cursor, abi.vram,
                              row.message_id if message_id is None else message_id, 0,
                              rule.x * 256 + rule.bound]), str(work / "frame.bin"),
                   hex(row.getter), hex(row.grid + 0xD2)]
            done = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
            if done.returncode:
                raise ValueError((path.name, row.message_id, tag, kind, done.stderr))
            frame = (work / "frame.bin").read_bytes()
            if len(frame) != 1081:
                raise ValueError("Invalid native error frame")
            expected = table.entries[row.message_id if message_id is None else message_id]
            if expected is None or not frame[1033:].startswith(expected):
                raise ValueError((path.name, row.message_id, tag, "native getter differs"))
            runs += 1
            return frame

        glyph_pixels = outside_pixels = rejected = 0
        for row in rows:
            rule = row.rule
            stock, english, chinese = (run(row, tag) for tag in ("stock", "en", "zh"))
            if stock != english or stock[1024:] != chinese[1024:] or stock == chinese:
                raise ValueError((path.name, rule, "frame, buffer or return mismatch"))
            x = rule.start * 6 + context_leading_padding(rule, mixed_spacing=True)
            for index, char in enumerate(rule.translation):
                if index and mixed_script_boundary((rule.translation)[index - 1], char):
                    x += CONTEXT_GAP_WIDTH
                if ord(char) >= 128:
                    for y in range(7):
                        for dx in range(8):
                            expected = bool(glyphs[char].rows[y] & (128 >> dx))
                            if pixel(chinese, x + dx, 16 + y) != expected:
                                raise ValueError((path.name, row.message_id, char, dx, y))
                            glyph_pixels += 1
                x += text_width(char)
            if x > rule.end * 6:
                raise ValueError("Translated error field exceeds allocation")
            for y in range(64):
                for x in range(128):
                    if 16 <= y < 24 and rule.start * 6 <= x < rule.end * 6:
                        continue
                    if pixel(stock, x, y) != pixel(chinese, x, y):
                        raise ValueError((path.name, rule, "outside field", x, y))
                    outside_pixels += 1
            for kind in ("context-error-wrong-buffer", "context-error-wrong-caller"):
                if run(row, "en", kind) != run(row, "zh", kind):
                    raise ValueError((path.name, row.message_id, kind, "invalid source translated"))
                rejected += 1
        # Blank native error row must stay blank in every matched caller.
        for caller in {row.rule.caller for row in rows}:
            row = next(r for r in rows if r.rule.caller == caller)
            if run(row, "en", message_id=55) != run(row, "zh", message_id=55):
                raise ValueError("Unknown message translated")
            rejected += 1
    return {"sample": path.name, "error_sites": len({r.rule.caller for r in rows}),
            "error_rules": len(rows), "positive_cases": len(rows), "negative_cases": rejected,
            "draw_runs": runs, "native_getter_runs": runs, "cpu_runs": runs * 2,
            "glyph_pixels": glyph_pixels, "outside_field_pixels": outside_pixels,
            "exact_inverse": True, "whole_machine_boot_tested": False}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--harness", type=Path, required=True)
    parser.add_argument("images", type=Path, nargs="+")
    args = parser.parse_args()
    with ThreadPoolExecutor(max_workers=4) as pool:
        for row in pool.map(lambda path: verify_sample(path, args.harness.resolve()), args.images):
            print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
