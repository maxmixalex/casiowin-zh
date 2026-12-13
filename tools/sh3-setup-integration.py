# SPDX-License-Identifier: GPL-3.0-only
"""Replay original SET UP Grid call sites with the audited native stack buffers.

The fixture does not enter the whole setup application or simulate its menu
selection. It checks the native fixed labels and exact enumerated option pairs.
"""

import argparse
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from casiowin_zh.build import CHECKSUM, OS_END, OS_START, ROM_SIZE
from casiowin_zh.catalog import CONTEXT_GAP_WIDTH, mixed_script_boundary, ContextRule, load_glyphs, text_width
from casiowin_zh.native import HEADER_SIZE
from casiowin_zh.portable_context import build_context_experiment
from casiowin_zh.portable_raw_menu import build_raw_menu_experiment
from casiowin_zh.porting import discover_tables, english_table
from casiowin_zh.sh3_context import (
    SETUP_LEFT,
    SETUP_RIGHT,
    bind_setup_context,
    discover_setup_sites,
    setup_table,
)


def pixel(frame: bytes, x: int, y: int) -> bool:
    return bool(frame[y * 16 + x // 8] & (128 >> (x % 8)))


def verify_sample(path: Path, harness: Path) -> dict[str, object]:
    rom = path.read_bytes()
    if len(rom) not in (OS_END, 0x270000, ROM_SIZE):
        raise ValueError("Unexpected archive layout")
    rom = rom.ljust(ROM_SIZE, b"\xff")
    context = build_context_experiment(rom)
    result = build_raw_menu_experiment(rom, context=context).render
    abi = result.abi
    rules, guards = bind_setup_context(rom, abi)
    sites = {site.caller: site for site in discover_setup_sites(rom, abi)}
    strings = setup_table(rom)
    by_pointer = {ptr: raw for raw, ptr in strings.items()}
    by_pointer[strings[b"List File"] + len(b"List ")] = b"File"
    rule_index = {(rule.caller, rule.pattern[:-1]): rule for rule in rules}
    glyphs = load_glyphs()
    stock_table = english_table(discover_tables(rom), "message")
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
        raise ValueError("SET UP composition failed exact inverse or checksum")

    # The original option is dynamically formatted into the native buffer.
    # Seed exact candidates only in disposable storage, not the source OS.
    suffixes = (*[bytes([i]) for i in range(48, 58)], b"X", b"10", b"")
    generated = sorted({prefix + suffix for prefix in (b"Fix", b"Sci", b"File") for suffix in suffixes})
    fixtures = {raw: 0x80350000 + i * 64 for i, raw in enumerate(generated)}
    with TemporaryDirectory(prefix="csw-sh3-setup-") as folder:
        work = Path(folder)
        for name, image in (("stock", rom), ("en", result.image), ("zh", localized)):
            copy = bytearray(image)
            for raw, address in fixtures.items():
                pos = address - 0x80000000
                copy[pos:pos + len(raw) + 1] = raw + b"\0"
            (work / f"{name}.bin").write_bytes(copy)

        runs = 0
        copy_runs = 0

        def run(
            rule: ContextRule, tag: str, source: int, label: int = 0, *, wrong_buffer: bool = False
        ) -> bytes:
            nonlocal runs, copy_runs
            site = sites[rule.caller]
            table = 0x80000000 + stock_table.offset if tag != "zh" else 0xA0270000
            cmd = [
                str(harness),
                "context-setup-wrong-buffer" if wrong_buffer else "context-setup",
                str(work / f"{tag}.bin"),
                *map(
                    hex,
                    [
                        site.start,
                        site.caller,
                        abi.active,
                        table,
                        abi.cursor,
                        abi.vram,
                        source,
                        site.mode,
                        rule.x * 256 + rule.bound,
                    ],
                ),
                str(work / "frame.bin"),
                hex(site.stack_offset),
                hex(label),
                hex(site.copy),
            ]
            completed = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
            runs += 1
            copy_runs += 1 if site.stack_offset == SETUP_LEFT else 2
            if completed.returncode:
                raise ValueError((path.name, hex(rule.caller), tag, completed.stderr))
            frame = (work / "frame.bin").read_bytes()
            if len(frame) != 1033:
                raise ValueError("Invalid fixture frame")
            return frame

        cases = [(rule, strings[rule.pattern[:-1]], 0) for rule in rules if rule.bound == 12]
        cases.extend(
            (rule_index[g.caller, by_pointer[g.value]], g.value, g.left)
            for g in guards
            if g.value and not g.digit_suffix
        )
        for g in guards:
            if g.digit_suffix:
                prefix = by_pointer[g.value]
                if prefix == b"File":
                    cases.extend(
                        (rule_index[g.caller, prefix + bytes([i])], fixtures[prefix + bytes([i])], g.left)
                        for i in range(49, 55)
                    )
                else:
                    rule = rule_index[g.caller, prefix + b"\x01"]
                    cases.extend((rule, fixtures[prefix + bytes([i])], g.left) for i in range(48, 58))
        glyph_pixels = outside_pixels = 0
        for rule, source, label in cases:
            stock, english, chinese = (
                run(rule, tag, source, label) for tag in ("stock", "en", "zh")
            )
            if stock != english or stock[1024:] != chinese[1024:] or stock == chinese:
                raise ValueError(
                    (path.name, rule, by_pointer.get(label), "frame or native return mismatch")
                )
            x = rule.start * 6
            for index, char in enumerate(rule.translation):
                if index and mixed_script_boundary((rule.translation)[index - 1], char):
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
            if x > rule.end * 6:
                raise ValueError("Translated field exceeds allocation")
            for y in range(64):
                for x in range(128):
                    if 16 <= y < 24 and rule.start * 6 <= x < rule.end * 6:
                        continue
                    if pixel(stock, x, y) != pixel(chinese, x, y):
                        raise ValueError((path.name, rule, "outside field", x, y))
                    outside_pixels += 1
        # Each unique rule must fall back with the same text in a different
        # stack buffer. Each right-hand label must also reject the same text
        # attached to the native background-name setting.
        negatives = 0
        for rule in rules:
            if rule.pattern.endswith(b"\x01\0"):
                prefix = rule.pattern[:-2]
                for suffix in (b"0", b"9", b"X", b"10", b""):
                    source = fixtures[prefix + suffix]
                    if suffix in (b"0", b"9"):
                        if run(rule, "zh", source, strings[b"Display"], wrong_buffer=True) != run(
                            rule, "en", source, strings[b"Display"], wrong_buffer=True
                        ):
                            raise ValueError("Generated mode from wrong buffer translated")
                        label = strings[b"Background"]
                    else:
                        label = strings[b"Display"]
                    if run(rule, "zh", source, label) != run(rule, "en", source, label):
                        raise ValueError("Invalid generated mode translated")
                    negatives += 1
                continue
            if rule.pattern.startswith(b"File") and rule.pattern[:-1] in fixtures:
                source = fixtures[rule.pattern[:-1]]
                label = strings[b"List File"]
                if run(rule, "zh", source, label, wrong_buffer=True) != run(rule, "en", source, label, wrong_buffer=True):
                    raise ValueError("Generated file from wrong buffer translated")
                if run(rule, "zh", source, strings[b"Background"]) != run(rule, "en", source, strings[b"Background"]):
                    raise ValueError("Generated file on wrong setting translated")
                negatives += 2
                for raw in (b"File0", b"File7", b"File9", b"File10", b"FileX"):
                    source = fixtures[raw]
                    if run(rule, "zh", source, label) != run(rule, "en", source, label):
                        raise ValueError("Invalid generated file translated")
                    negatives += 1
                continue
            source = strings[rule.pattern[:-1]]
            label = next(
                (g.left for g in guards if g.caller == rule.caller and g.value == source), 0
            )
            if run(rule, "zh", source, label, wrong_buffer=True) != run(
                rule, "en", source, label, wrong_buffer=True
            ):
                raise ValueError((path.name, rule, "wrong buffer translated"))
            negatives += 1
            if rule.bound == 20:
                wrong_label = strings[b"Angle"] if rule.pattern == b"None\0" else strings[b"Background"]
                if run(rule, "zh", source, wrong_label) != run(rule, "en", source, wrong_label):
                    raise ValueError((path.name, rule, "wrong label translated"))
                negatives += 1
        # Reject a known label with a different field's option (e.g. On for Angle).
        for caller, site in sites.items():
            if site.stack_offset != SETUP_RIGHT:
                continue
            rule = rule_index[caller, b"On"]
            if run(rule, "zh", strings[b"On"], strings[b"Angle"]) != run(
                rule, "en", strings[b"On"], strings[b"Angle"]
            ):
                raise ValueError("Cross-setting option translated")
            negatives += 1
    return {
        "sample": path.name,
        "setup_call_sites": len(sites),
        "labels": sum(r.bound == 12 for r in rules) // 2,
        "distinct_options": sum(r.bound == 20 for r in rules) // 2,
        "option_pairs": sum(bool(g.value) for g in guards) // 2,
        "positive_cases": len(cases),
        "negative_cases": negatives,
        "draw_runs": runs,
        "native_copy_runs": copy_runs,
        "cpu_runs": runs + copy_runs,
        "glyph_pixels": glyph_pixels,
        "outside_field_pixels": outside_pixels,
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
