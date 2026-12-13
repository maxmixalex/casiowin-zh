# SPDX-License-Identifier: GPL-3.0-only
"""Replay SH3 STAT native row instructions with source-scoped fixture values."""

import argparse
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from casiowin_zh.build import CHECKSUM, OS_END, OS_START, ROM_SIZE
from casiowin_zh.catalog import CONTEXT_GAP_WIDTH, mixed_script_boundary, LOCALE, ContextRule, load_glyphs, text_width
from casiowin_zh.native import HEADER_SIZE
from casiowin_zh.portable_mini import build_mini_experiment
from casiowin_zh.porting import discover_tables, english_table
from casiowin_zh.renderer import BASE
from casiowin_zh.sh3_context import bind_stat_context, discover_stat_sites, discover_inference_titles, result_titles, discover_error_rows, SHEET_CHART_FIELDS


def pixel(frame: bytes, x: int, y: int) -> bool:
    return bool(frame[y * 16 + x // 8] & (128 >> (x % 8)))


def source_rows(rule: ContextRule) -> list[bytes]:
    if not rule.pattern.endswith(b"\x02"):
        return [rule.pattern]
    prefix = rule.pattern[:-1]
    if prefix.startswith(b"Graph Type"):
        suffixes = (b"Sinusoidal", b"Exp")
    elif prefix.startswith(b"Mark Type"):
        suffixes = (b"\xe5\xa5", b"\xe5\xa6", b"\xe5\xa7")
    elif prefix.startswith(b"Display"):
        suffixes = (b"%", b"Data")
    elif any(prefix == field[0] for field in SHEET_CHART_FIELDS):
        suffixes = (b"A1:A5", b"C12", b"Unknown")
    elif prefix.endswith(b"="):
        suffixes = (b"1         ", b"-123.456  ", b"0.81649658", b"1.2345E-20")
    elif prefix.startswith((b"Lower", b"Upper", b"Area", b"C-Level")):
        suffixes = (b"0         ", b"0.975      ")
    elif prefix.startswith((b"n:df", b"d:df", b"df", b"Numtrial", b"How Many")):
        suffixes = (b"1         ", b"26        ")
    elif prefix.startswith(b"Pooled"):
        suffixes = (b"On", b"Off", b"Unknown")
    elif prefix.startswith(b"Prop"):
        suffixes = (b"\x11p0", b">p0")
    elif prefix.startswith(b"Tail"):
        suffixes = (b"Left", b"Right", b"Central")
    elif prefix.startswith(b"Data    :"):
        suffixes = (b"List", b"Variable")
    elif prefix.startswith(b"Save Res:"):
        suffixes = (b"None", b"List26")
    elif b"Freq" in prefix:
        suffixes = (b"1", b"List26")
    else:
        suffixes = (b"List1", b"List26")
    return [prefix + suffix + b"\0" for suffix in suffixes]


def verify_sample(path: Path, harness: Path, inference_only: bool = False, result_only: bool = False, sheet_chart_only: bool = False) -> dict[str, object]:
    raw = path.read_bytes()
    if len(raw) not in (OS_END, 0x270000, ROM_SIZE):
        raise ValueError("Unexpected archive layout")
    rom = raw.ljust(ROM_SIZE, b"\xff")
    result = build_mini_experiment(rom).render
    abi = result.abi
    sites = {site.caller: site for site in discover_stat_sites(rom, abi)}
    rules, _ = bind_stat_context(rom, abi)
    if sheet_chart_only:
        prefixes = tuple(field[0] for field in SHEET_CHART_FIELDS)
        rules = [rule for rule in rules if rule.pattern.startswith(prefixes)]
        sites = {caller: site for caller, site in sites.items() if caller in {r.caller for r in rules}}
    elif result_only:
        sites = {caller: site for caller, site in sites.items() if site.family.startswith("result_")}
        rules = [rule for rule in rules if rule.caller in sites]
    elif inference_only:
        sites = {caller: site for caller, site in sites.items() if site.family.startswith("inference_")}
        rules = [rule for rule in rules if rule.caller in sites]
    else:
        sites = {caller: site for caller, site in sites.items() if not site.family.startswith(("inference_", "result_"))}
        rules = [rule for rule in rules if rule.caller in sites]
    titles = {title.pattern: title for title in discover_inference_titles(rom, abi)}
    results = {(title.site.caller, title.pattern): title for title in result_titles(rom, abi)} if result_only else {}
    getter = discover_error_rows(rom, abi)[0].getter
    glyphs = load_glyphs(supplement=LOCALE / "glyphs-sh3.json")
    table = english_table(discover_tables(rom), "message")
    restored = bytearray(result.image)
    for offset, before, after in result.ranges:
        if restored[offset:offset + len(after)] != after:
            raise ValueError("Reverse source mismatch")
        restored[offset:offset + len(before)] = before
    if (bytes(restored) != rom or result.image[:OS_START] != rom[:OS_START]
            or result.image[OS_END:] != rom[OS_END:]
            or int.from_bytes(result.image[CHECKSUM:CHECKSUM + 4], "big")
            != sum(result.image[OS_START:CHECKSUM]) & 0xFFFFFFFF):
        raise ValueError("STAT composition failed inverse or checksum")
    exact = {(rule.caller, rule.pattern) for rule in rules if not rule.pattern.endswith(b"\x02")}
    cases = [(rule, text) for rule in rules for text in source_rows(rule)
             if not rule.pattern.endswith(b"\x02") or (rule.caller, text) not in exact]
    # Explicit fallback examples exercise a recognized label with non-enum values.
    for rule in rules:
        if sites[rule.caller].family == "inference_fields" and rule.pattern in (b"Data    :\x02", b"Tail    :\x02"):
            cases.append((rule, rule.pattern[:-1] + b"Unknown\0"))
    # Put fixture strings in disposable, erased storage, not the original OS.
    fixture = 0x350000
    texts = sorted({text for _, text in cases} | {b"Unrelated label\0"})
    pointers = {text: BASE + fixture + i * 32 for i, text in enumerate(texts)}
    resource = result.language[HEADER_SIZE:]
    if 0x270000 + len(resource) > fixture or fixture + 32 * len(texts) > ROM_SIZE:
        raise ValueError("Fixture data overlaps language or image boundary")
    with TemporaryDirectory(prefix="csw-sh3-stat-") as directory:
        work = Path(directory)
        for tag, data in (("stock", rom), ("en", result.image), ("zh", result.image)):
            image = bytearray(data)
            if tag == "zh":
                image[0x270000:0x270000 + len(resource)] = resource
            for text, ptr in pointers.items():
                image[ptr - BASE:ptr - BASE + len(text)] = text
            (work / f"{tag}.bin").write_bytes(image)
        runs = 0

        def run(tag: str, caller: int, text: bytes, kind: str = "context-stat") -> bytes:
            nonlocal runs
            site = sites[caller]
            active = BASE + table.offset if tag != "zh" else 0xA0270000
            title = site.family == "inference_title" and kind == "context-stat" and text in titles
            result = results.get((caller, text)) if kind == "context-stat" else None
            if result is not None:
                kind = ("context-stat-result-tail" if result.code in (19, 20) else
                        "context-stat-result-title" if result.code is not None else "context-stat-result-first")
            elif title:
                kind = "context-stat-title"
            elif site.family.startswith("inference_") and kind in ("context-stat-wrong-buffer", "context-stat"):
                # The actual form call computes SP+0x98; a synthetic wrong
                # pointer must enter Grid directly with the same native PR.
                if kind == "context-stat-wrong-buffer":
                    kind = "context-stat-direct-wrong-buffer"
                elif site.family == "inference_title":
                    kind = "context-stat-direct"
            elif site.family.startswith("result_") and kind == "context-stat-wrong-buffer":
                kind = "context-stat-direct-wrong-buffer"
            elif site.family in ("result_title", "result_first") and kind == "context-stat":
                kind = "context-stat-direct"
            wrong_caller = kind == "context-stat-wrong-caller"
            direct = wrong_caller or kind in ("context-stat-direct", "context-stat-direct-wrong-buffer")
            entry = BASE + abi.grid if direct else caller - 10 if kind == "context-stat-result-tail" else site.start
            stop = 0xDEAD0000 if title or kind == "context-stat-result-title" else caller + 2 if wrong_caller else caller
            cmd = [str(harness), kind, str(work / f"{tag}.bin"),
                   *map(hex, [entry, stop, abi.active, active, abi.cursor, abi.vram,
                              result.message_id if kind == "context-stat-result-tail" and result is not None else result.code if kind == "context-stat-result-title" and result is not None else titles[text].code if title else pointers[text], site.mode, site.bound]),
                   str(work / "frame.bin")]
            if result is not None and kind in ("context-stat-result-first", "context-stat-result-tail"):
                cmd.extend(map(hex, (getter, BASE + abi.grid + 0x12E)))
            elif result is None and not title:
                cmd.append(hex(site.buffer))
            done = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
            if done.returncode:
                raise ValueError((path.name, hex(caller), tag, kind, text, done.stderr))
            frame = (work / "frame.bin").read_bytes()
            if len(frame) != (1065 if title or result is not None else 1033):
                raise ValueError("Invalid STAT frame")
            if (title or result is not None) and not frame[1033:].startswith(text):
                raise ValueError((path.name, text, "Native title getter differs", frame[1033:]))
            runs += 1
            return frame

        glyph_pixels = outside_pixels = rejected = 0
        for rule, text in cases:
            stock, english, chinese = (run(tag, rule.caller, text) for tag in ("stock", "en", "zh"))
            if stock != english or stock[1024:] != chinese[1024:] or stock == chinese:
                raise ValueError((path.name, rule, text, "frame or native state mismatch"))
            fields = [(rule.start, rule.end, rule.translation)]
            if rule.secondary_translation:
                fields.append((rule.secondary_start, rule.secondary_end, rule.secondary_translation))
            for start, end, translation in fields:
                x = start * 6
                draw_y = 0 if sites[rule.caller].family in ("inference_title", "result_title", "result_first") else 16
                for index, char in enumerate(translation):
                    if index and mixed_script_boundary((translation)[index - 1], char):
                        x += CONTEXT_GAP_WIDTH
                    if ord(char) >= 128:
                        for y, raster in enumerate(glyphs[char].rows[:7]):
                            for dx in range(8):
                                expected = bool(raster & (128 >> dx)) ^ bool(sites[rule.caller].mode & 8)
                                if pixel(chinese, x + dx, draw_y + y) != expected:
                                    raise ValueError((path.name, rule, text, char, dx, y))
                                glyph_pixels += 1
                    x += text_width(char)
                if x > end * 6:
                    raise ValueError("Translation exceeds its field")
            for y in range(64):
                for x in range(128):
                    if (0 if sites[rule.caller].family in ("inference_title", "result_title", "result_first") else 16) <= y < (8 if sites[rule.caller].family in ("inference_title", "result_title", "result_first") else 24) and any(lo * 6 <= x < hi * 6 for lo, hi, _ in fields):
                        continue
                    if pixel(stock, x, y) != pixel(chinese, x, y):
                        raise ValueError((path.name, rule, text, "outside field", x, y))
                    outside_pixels += 1
            for kind in ("context-stat-wrong-buffer", "context-stat-wrong-caller"):
                if run("en", rule.caller, text, kind) != run("zh", rule.caller, text, kind):
                    raise ValueError((path.name, rule, text, kind, "invalid source translated"))
                rejected += 1
        for caller in sites:
            if run("en", caller, b"Unrelated label\0") != run("zh", caller, b"Unrelated label\0"):
                raise ValueError("Unknown STAT label translated")
            rejected += 1
    if raw != path.read_bytes():
        raise ValueError("Original archive changed")
    return {"sample": path.name, "stat_sites": len(sites), "stat_rules": len(rules),
            "positive_cases": len(cases), "negative_cases": rejected, "cpu_runs": runs,
            "glyph_pixels": glyph_pixels, "outside_field_pixels": outside_pixels,
            "exact_inverse": True, "whole_machine_boot_tested": False}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--harness", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--inference-only", action="store_true")
    mode.add_argument("--result-only", action="store_true")
    mode.add_argument("--sheet-chart-only", action="store_true")
    parser.add_argument("images", type=Path, nargs="+")
    args = parser.parse_args()
    with ThreadPoolExecutor(max_workers=4) as pool:
        for row in pool.map(lambda path: verify_sample(path, args.harness.resolve(), args.inference_only, args.result_only, args.sheet_chart_only), args.images):
            print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
