# SPDX-License-Identifier: GPL-3.0-only
"""Run the real SH3 viewer render loop at every legal viewport offset.

The fixture seeds the native frame after its screen clear. It does not
simulate the machine's key dispatcher or claim a full application boot.
"""

import argparse
import json
import struct
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from casiowin_zh.build import CHECKSUM, OS_END, OS_START, ROM_SIZE
from casiowin_zh.catalog import load_glyphs, text_value, text_width, context_text_width
from casiowin_zh.mini import MINI_DETACHED_MAGIC, MINI_MAGIC, native_help_lines
from casiowin_zh.native import HEADER_SIZE
from casiowin_zh.portable_messages import compile_messages
from casiowin_zh.portable_mini import build_mini_experiment, discover_sh3_viewer, select_sources
from casiowin_zh.porting import discover_tables, english_table
from casiowin_zh.renderer import BASE


def pixel(frame: bytes, x: int, y: int) -> bool:
    return bool(frame[y * 16 + x // 8] & (128 >> (x % 8)))


def verify_sample(path: Path, harness: Path) -> dict[str, object]:
    rom = path.read_bytes()
    if len(rom) not in (OS_END, 0x270000, ROM_SIZE):
        raise ValueError("Unexpected archive layout")
    rom = rom.ljust(ROM_SIZE, b"\xff")
    layout, callers = discover_sh3_viewer(rom)
    selected = select_sources(rom, callers)
    result = build_mini_experiment(rom)
    abi = result.render.abi
    if result.documents != len(selected.documents):
        raise ValueError("Unexpected SH3 help composition")
    viewer = layout.help_callers[-1] - 0x14E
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
        or int.from_bytes(result.render.image[CHECKSUM : CHECKSUM + 4], "big")
        != sum(result.render.image[OS_START:CHECKSUM]) & 0xFFFFFFFF
    ):
        raise ValueError("Help composition failed exact inverse or checksum")

    with TemporaryDirectory(prefix="csw-sh3-help-") as folder:
        work = Path(folder)
        for tag, image in (("stock", rom), ("en", result.render.image), ("zh", localized)):
            (work / f"{tag}.bin").write_bytes(image)

        native_length = len(compile_messages(rom).language) - HEADER_SIZE
        trailer = (native_length + 3) & ~3
        detached = bool(result.detached_index_bytes)
        if resource[trailer : trailer + 4] != (MINI_DETACHED_MAGIC if detached else MINI_MAGIC):
            raise ValueError("Missing expected language trailer")
        damaged = bytearray(localized)
        damaged[0x270000 + trailer] ^= 1
        (work / "bad-magic.bin").write_bytes(damaged)
        damaged = bytearray(localized)
        damaged[0x270000 + trailer + 7] ^= 1
        (work / "bad-length.bin").write_bytes(damaged)

        bad_tags = ["bad-magic", "bad-length"]
        if detached:
            for delta in (8, 12):
                damaged = bytearray(localized)
                damaged[0x270000 + trailer + delta] ^= 1
                tag = f"bad-tag-{delta}"
                (work / f"{tag}.bin").write_bytes(damaged)
                bad_tags.append(tag)

        def run(tag: str, source: int, top: int) -> tuple[bytes, int, int, int]:
            table = BASE + stock_table.offset if tag in ("stock", "en") else 0xA0270000
            cmd = [
                str(harness), "help-view", str(work / f"{tag}.bin"),
                *map(hex, [viewer + 0xCE, viewer + 0x188, abi.active, table,
                           abi.cursor, abi.vram, BASE + source, 0, top]),
                str(work / "frame.bin"),
            ]
            done = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
            if done.returncode:
                raise ValueError((path.name, hex(source), top, tag, done.stderr))
            frame = (work / "frame.bin").read_bytes()
            if len(frame) != 1036:
                raise ValueError("Invalid viewer frame")
            return frame[:1024], *struct.unpack(">3I", frame[1024:])

        # Reject unknown documents and damaged trailer metadata before the
        # viewport geometry is touched. Unrelated Mini calls remain native.
        unknown = rom.find(b"SUB\0", OS_START, OS_END)
        if unknown < 0 or unknown in {p for p, _ in selected.documents.values()}:
            raise ValueError("Missing independent stock text")
        if run("stock", unknown, 1) != run("zh", unknown, 1):
            raise ValueError("Unknown document was translated")
        first = next(iter(selected.documents.values()))[0]
        for tag in bad_tags:
            if run("stock", first, 1) != run(tag, first, 1):
                raise ValueError("Corrupt help trailer changed native rendering")

        def unrelated(tag: str, mode: int) -> bytes:
            table = BASE + stock_table.offset if tag == "stock" else 0xA0270000
            cmd = [str(harness), "mini-pixel", str(work / f"{tag}.bin"),
                   *map(hex, [BASE + layout.entry, 0xDEAD0000, abi.active, table,
                              abi.cursor, abi.vram, BASE + unknown, mode, 15 * 256 + 9]),
                   str(work / "frame.bin")]
            done = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
            if done.returncode:
                raise ValueError((path.name, tag, mode, done.stderr))
            return (work / "frame.bin").read_bytes()

        for mode in (0, 0x10, 0x11):
            if unrelated("stock", mode) != unrelated("zh", mode):
                raise ValueError("Unrelated Mini caller changed")

        cases = shifts = glyph_pixels = row_gap_pixels = 0
        for source, row in selected.documents.values():
            raw = rom[source : rom.index(0, source)]
            lines = row["lines"]
            assert isinstance(lines, list)
            visible: list[str | None] = []
            last = -1
            for logical, _, _ in native_help_lines(raw):
                value = lines[logical]
                visible.append(None if value is None else text_value(value) if last != logical else "")
                last = logical
            pages = max(1, len(visible) - 7)
            previous: bytes | None = None
            for top in range(1, pages + 1):
                stock = run("stock", source, top)
                english = run("en", source, top)
                chinese, eof, _, _ = run("zh", source, top)
                if english != stock:
                    raise ValueError((path.name, hex(source), top, "English viewer changed"))
                if eof != int(top == pages):
                    raise ValueError((path.name, hex(source), top, "EOF mismatch", eof, pages))
                if previous is not None:
                    if previous[128:] != chinese[:-128]:
                        raise ValueError((path.name, hex(source), top, "one-line shift mismatch"))
                    shifts += 1
                previous = chinese
                for y, text in enumerate(visible[top - 1 : top + 7]):
                    if text is None:
                        continue  # intentionally retained native model text
                    if any(chinese[(y * 8 + 7) * 16 : (y + 1) * 128]):
                        raise ValueError((path.name, hex(source), top, y, "row gap changed"))
                    row_gap_pixels += 128
                    for index, char in enumerate(text):
                        if ord(char) < 128:
                            continue
                        xx = context_text_width(text[:index + 1], True) - text_width(char)
                        for dy, raster in enumerate(glyphs[char].rows):
                            for dx in range(8):
                                if pixel(chinese, xx + dx, y * 8 + dy) != bool(raster & (128 >> dx)):
                                    raise ValueError((path.name, hex(source), top, y, char, dx, dy))
                                glyph_pixels += 1
                cases += 1
    return {
        "sample": path.name, "documents": result.documents, "line_records": result.lines,
        "viewports": cases, "one_line_shifts": shifts, "cpu_runs": 3 * cases + 12 + (4 if detached else 0),
        "glyph_pixels": glyph_pixels, "row_gap_pixels": row_gap_pixels,
        "english_matches": cases, "eof_checks": cases, "exact_inverse": True,
        "fallback_checks": 6 + (2 if detached else 0),
        "whole_machine_boot_tested": False,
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
