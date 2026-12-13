# SPDX-License-Identifier: GPL-3.0-only
"""Replay the complete SH3 E-CON row helpers, not whole-machine input."""

import argparse
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from casiowin_zh.build import CHECKSUM, OS_END, OS_START, ROM_SIZE
from casiowin_zh.catalog import CONTEXT_GAP_WIDTH, mixed_script_boundary, load_glyphs, text_width
from casiowin_zh.native import HEADER_SIZE
from casiowin_zh.portable_mini import build_mini_experiment
from casiowin_zh.porting import discover_tables, english_table
from casiowin_zh.renderer import BASE
from casiowin_zh.sh3_context import bind_econ_context, discover_econ_sites


def pixel(frame: bytes, x: int, y: int) -> bool:
    return bool(frame[y * 16 + x // 8] & (128 >> (x % 8)))


def verify_sample(path: Path, harness: Path) -> dict[str, object]:
    rom = path.read_bytes()
    if len(rom) not in (OS_END, 0x270000, ROM_SIZE):
        raise ValueError("Unexpected archive layout")
    rom = rom.ljust(ROM_SIZE, b"\xff")
    result = build_mini_experiment(rom).render
    abi = result.abi
    sites = {site.caller: site for site in discover_econ_sites(rom, abi)}
    rules, guards = bind_econ_context(rom, abi)
    glyphs = load_glyphs()
    table = english_table(discover_tables(rom), "message")
    resource = result.language[HEADER_SIZE:]
    localized = bytearray(result.image)
    localized[0x270000 : 0x270000 + len(resource)] = resource
    restored = bytearray(result.image)
    for offset, before, after in result.ranges:
        if restored[offset : offset + len(after)] != after:
            raise ValueError("Reverse source mismatch")
        restored[offset : offset + len(before)] = before
    if (bytes(restored) != rom or result.image[:OS_START] != rom[:OS_START]
            or result.image[OS_END:] != rom[OS_END:]
            or int.from_bytes(result.image[CHECKSUM:CHECKSUM + 4], "big")
            != sum(result.image[OS_START:CHECKSUM]) & 0xFFFFFFFF):
        raise ValueError("E-CON composition failed inverse or checksum")
    with TemporaryDirectory(prefix="csw-sh3-econ-") as directory:
        work = Path(directory)
        for tag, data in (("stock", rom), ("en", result.image), ("zh", localized)):
            (work / f"{tag}.bin").write_bytes(data)

        def run(tag: str, caller: int, source: int, kind: str = "context-econ") -> bytes:
            site = sites[caller]
            active = BASE + table.offset if tag != "zh" else 0xA0270000
            entry = BASE + abi.grid if kind == "context-grid" else site.entry
            stop = site.caller + 2 if kind == "context-grid" else 0xDEAD0000
            cmd = [str(harness), kind, str(work / f"{tag}.bin"),
                   *map(hex, [entry, stop, abi.active, active, abi.cursor,
                              abi.vram, source, site.mode, site.x * 256 + site.bound]),
                   str(work / "frame.bin")]
            done = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
            if done.returncode:
                raise ValueError((path.name, hex(caller), hex(source), kind, done.stderr))
            frame = (work / "frame.bin").read_bytes()
            if len(frame) != 1033:
                raise ValueError("Invalid E-CON frame")
            return frame

        positive = rejected = glyph_pixels = outside_pixels = 0
        for rule in rules:
            site = sites[rule.caller]
            pointers = [g.value for g in guards if g.caller == rule.caller
                        and rom[g.value - BASE : g.value - BASE + len(rule.pattern)] == rule.pattern]
            if not pointers:
                raise ValueError("No native source pointer for compiled rule")
            for ptr in pointers:
                stock, english, chinese = (run(tag, rule.caller, ptr) for tag in ("stock", "en", "zh"))
                if stock != english or stock[1024:] != chinese[1024:] or stock == chinese:
                    raise ValueError((path.name, rule, "frame or native return mismatch"))
                fields = [(rule.start, rule.end, rule.translation)]
                if rule.secondary_translation:
                    fields.append((rule.secondary_start, rule.secondary_end, rule.secondary_translation))
                for start, end, text in fields:
                    xx = start * 6
                    for index, char in enumerate(text):
                        if index and mixed_script_boundary((text)[index - 1], char):
                            xx += CONTEXT_GAP_WIDTH
                        if ord(char) >= 128:
                            for dy in range(7):
                                for dx in range(8):
                                    expected = bool(glyphs[char].rows[dy] & (128 >> dx)) ^ bool(site.mode & 8)
                                    if pixel(chinese, xx + dx, 16 + dy) != expected:
                                        raise ValueError((path.name, rule, char, xx + dx, dy))
                                    glyph_pixels += 1
                        xx += text_width(char)
                    if xx > end * 6:
                        raise ValueError("Translation exceeds original field")
                for y in range(64):
                    for x in range(128):
                        if 16 <= y < 24 and any(lo * 6 <= x < hi * 6 for lo, hi, _ in fields):
                            continue
                        if pixel(stock, x, y) != pixel(chinese, x, y):
                            raise ValueError((path.name, rule, "outside field", x, y))
                        outside_pixels += 1
                if run("en", rule.caller, ptr, "context-econ-ram") != run("zh", rule.caller, ptr, "context-econ-ram"):
                    raise ValueError((path.name, rule, "RAM source translated"))
                if run("en", rule.caller, ptr, "context-grid") != run("zh", rule.caller, ptr, "context-grid"):
                    raise ValueError((path.name, rule, "Unknown caller translated"))
                positive += 1
                rejected += 2
        unknown = BASE + rom.index(b"SUB\0", OS_START, OS_END)
        for caller in sites:
            if run("en", caller, unknown) != run("zh", caller, unknown):
                raise ValueError("Unknown ROM source translated")
            rejected += 1
    return {"sample": path.name, "econ_call_sites": len(sites), "rules": len(rules),
            "positive_cases": positive, "negative_cases": rejected,
            "cpu_runs": 3 * positive + 2 * rejected, "glyph_pixels": glyph_pixels,
            "outside_field_pixels": outside_pixels, "exact_inverse": True,
            "whole_machine_boot_tested": False}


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
