# SPDX-License-Identifier: GPL-3.0-only
"""Replay fixed native SH3 call instructions; never a whole-machine test."""

import argparse
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from casiowin_zh.build import CHECKSUM, OS_END, OS_START, ROM_SIZE
from casiowin_zh.catalog import CONTEXT_GAP_WIDTH, mixed_script_boundary, LOCALE, ContextRule, load_glyphs, text_width
from casiowin_zh.native import HEADER_SIZE
from casiowin_zh.portable_context import build_context_experiment
from casiowin_zh.portable_raw_menu import build_raw_menu_experiment
from casiowin_zh.porting import discover_tables, english_table
from casiowin_zh.renderer import BASE
from casiowin_zh.sh3_context import bind_fixed_context


def pixel(frame: bytes, x: int, y: int) -> bool:
    return bool(frame[y * 16 + x // 8] & (128 >> (x % 8)))


def verify_sample(path: Path, harness: Path) -> dict[str, object]:
    rom = path.read_bytes()
    if len(rom) not in (OS_END, 0x270000, ROM_SIZE):
        raise ValueError("Unexpected archive layout")
    rom = rom.ljust(ROM_SIZE, b"\xff")
    ctx = build_context_experiment(rom)
    result = build_raw_menu_experiment(rom, context=ctx).render
    abi = result.abi
    rules, sites = bind_fixed_context(rom, abi)
    glyphs = load_glyphs(supplement=LOCALE / "glyphs-sh3.json")
    stock_table = english_table(discover_tables(rom), "message")
    resource = result.language[HEADER_SIZE:]
    destination = 0x270000
    localized = bytearray(result.image)
    localized[destination : destination + len(resource)] = resource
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
        raise ValueError("Context composition failed exact inverse or checksum")

    with TemporaryDirectory(prefix="csw-sh3-context-") as folder:
        work = Path(folder)
        for name, image in (("stock", rom), ("en", result.image), ("zh", localized)):
            (work / f"{name}.bin").write_bytes(image)

        def run(
            rule: ContextRule, tag: str, kind: str = "context-site", *, wrong_caller: bool = False
        ) -> bytes:
            site = sites[rule.caller]
            if kind == "context-site" and site.call_register is not None:
                kind = "context-grid"  # already verified callee-saved target in ROM
            entry = site.start if kind == "context-site" else BASE + abi.grid
            stop = site.caller + (2 if wrong_caller else 0)
            table = BASE + stock_table.offset if tag != "zh" else 0xA0000000 + destination
            cmd = [
                str(harness), kind, str(work / f"{tag}.bin"),
                *map(hex, [entry, stop, abi.active, table, abi.cursor, abi.vram,
                           site.source, site.mode, rule.x * 256 + rule.bound]),
                str(work / "frame.bin"),
            ]
            run_result = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
            if run_result.returncode:
                raise ValueError((path.name, hex(rule.caller), tag, kind, run_result.stderr))
            frame = (work / "frame.bin").read_bytes()
            if len(frame) != 1033:
                raise ValueError("Invalid fixture frame")
            return frame

        glyph_pixels = outside_pixels = 0
        for rule in rules:
            stock, english, chinese = (run(rule, tag) for tag in ("stock", "en", "zh"))
            if stock != english or stock[1024:] != chinese[1024:] or stock == chinese:
                raise ValueError((path.name, rule, "frame or native return mismatch"))
            fields = [(rule.start, rule.end, rule.translation)]
            if rule.secondary_translation:
                fields.append((rule.secondary_start, rule.secondary_end, rule.secondary_translation))
            for start, end, text in fields:
                x = start * 6
                for index, char in enumerate(text):
                    if index and mixed_script_boundary((text)[index - 1], char):
                        x += CONTEXT_GAP_WIDTH
                    if ord(char) >= 128:
                        for y in range(7):
                            for dx in range(8):
                                expected = bool(glyphs[char].rows[y] & (128 >> dx))
                                expected ^= bool(sites[rule.caller].mode & 8)
                                if pixel(chinese, x + dx, 16 + y) != expected:
                                    raise ValueError((path.name, rule, char, x + dx, y))
                                glyph_pixels += 1
                    x += text_width(char)
                if x > end * 6:
                    raise ValueError("Translated field exceeds its allocation")
            for y in range(64):
                for x in range(128):
                    if 16 <= y < 24 and any(lo * 6 <= x < hi * 6 for lo, hi, _ in fields):
                        continue
                    if pixel(stock, x, y) != pixel(chinese, x, y):
                        raise ValueError((path.name, rule, "outside field", x, y))
                    outside_pixels += 1
            # Same text from RAM or a different caller must remain native.
            if run(rule, "zh", "context-ram") != run(rule, "en", "context-ram"):
                raise ValueError((path.name, rule, "RAM pointer incorrectly translated"))
            if run(rule, "zh", "context-grid", wrong_caller=True) != run(
                rule, "en", "context-grid", wrong_caller=True
            ):
                raise ValueError((path.name, rule, "unknown caller incorrectly translated"))
    return {
        "sample": path.name, "native_call_sites": len(sites), "coordinate_cases": len(rules),
        "cpu_runs": 7 * len(rules), "glyph_pixels": glyph_pixels,
        "outside_field_pixels": outside_pixels, "english_matches": len(rules),
        "ram_pointer_rejections": len(rules), "unknown_caller_rejections": len(rules),
        "exact_inverse": True, "whole_machine_boot_tested": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--harness", type=Path, required=True)
    parser.add_argument("images", type=Path, nargs="+")
    args = parser.parse_args()
    with ThreadPoolExecutor(max_workers=4) as pool:
        for result in pool.map(lambda path: verify_sample(path, args.harness.resolve()), args.images):
            print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
