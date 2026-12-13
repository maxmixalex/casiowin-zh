# SPDX-License-Identifier: GPL-3.0-only
"""Run the same generated display-text policy on the native SH3/SH4A Print ABIs.

Uses the existing flat-bus CPU harness, not a whole-machine boot. Original
ROMs are read only; the copied language resource and probe strings are placed
in disposable storage. Exercise ordinary messages, scoped context labels,
Mini auxiliary text, inverse rendering, and an unrelated raw token in RAM.
"""

import argparse
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from casiowin_zh.build import OS_END, OS_START, ROM_SIZE
from casiowin_zh.catalog import (
    CONTEXT_GAP_CODE,
    CONTEXT_GAP_WIDTH,
    LOCALE,
    encode_text,
    load_glyphs,
    mixed_script_boundary,
    text_width,
    context_text_width,
)
from casiowin_zh.native import HEADER_SIZE
from casiowin_zh.portable_messages import compile_messages
from casiowin_zh.portable_mini import build_mini_experiment
from casiowin_zh.porting import discover_tables, english_table
from casiowin_zh.renderer import BASE


def pixel(frame: bytes, x: int, y: int) -> bool:
    return bool(frame[y * 16 + x // 8] & (128 >> (x % 8)))


def verify(path: Path, harness: Path) -> dict[str, object]:
    rom = path.read_bytes().ljust(ROM_SIZE, b"\xff")
    built = build_mini_experiment(rom).render
    abi = built.abi
    table = english_table(discover_tables(rom), "message")
    resource = built.language[HEADER_SIZE:]
    native_end = len(compile_messages(rom).language) - HEADER_SIZE
    stock_address = BASE + table.offset
    zh_address = 0xA0270000
    probe_at = 0x3FF000
    raw_probe = b"A" + CONTEXT_GAP_CODE.to_bytes(2, "big") + b"B\0"
    glyphs = load_glyphs(
        supplement=LOCALE / "glyphs-sh3.json" if abi.architecture == "sh3" else None
    )
    restored = bytearray(built.image)
    for offset, before, after in built.ranges:
        assert restored[offset : offset + len(after)] == after
        restored[offset : offset + len(before)] = before
    assert (
        restored == rom
        and built.image[:OS_START] == rom[:OS_START]
        and built.image[OS_END:] == rom[OS_END:]
    )

    with TemporaryDirectory(prefix="csw-mixed-global-") as folder:
        work = Path(folder)
        for tag, image in [("stock", rom), ("en", built.image), ("zh", built.image)]:
            data = bytearray(image)
            if tag == "zh":
                data[0x270000 : 0x270000 + len(resource)] = resource
            data[probe_at : probe_at + len(raw_probe)] = raw_probe
            (work / f"{tag}.bin").write_bytes(data)
        runs = checked = gaps = 0

        def run(tag, kind, entry, source, mode, cells):
            nonlocal runs
            out = work / "frame.bin"
            cmd = [
                str(harness),
                kind,
                str(work / f"{tag}.bin"),
                *map(
                    hex,
                    (
                        entry,
                        0xDEAD0000,
                        abi.active,
                        zh_address if tag == "zh" else stock_address,
                        abi.cursor,
                        abi.vram,
                        source,
                        mode,
                        cells,
                    ),
                ),
                str(out),
            ]
            done = subprocess.run(cmd, capture_output=True, timeout=20)
            if done.returncode:
                raise ValueError((path.name, kind, tag, done.stderr))
            runs += 1
            return out.read_bytes()

        def check(frame, text, x, y, inverse):
            nonlocal checked, gaps
            for i, ch in enumerate(text):
                if i and mixed_script_boundary(text[i - 1], ch):
                    for dy in range(8):
                        for dx in range(CONTEXT_GAP_WIDTH):
                            assert pixel(frame, x + dx, y + dy) == inverse, (
                                path.name,
                                text,
                                "gap",
                                x,
                                y,
                                inverse,
                            )
                            gaps += 1
                    x += CONTEXT_GAP_WIDTH
                if ch in glyphs:
                    for dy, row in enumerate(glyphs[ch].rows[:7]):
                        for dx in range(8):
                            assert pixel(frame, x + dx, y + dy) == (
                                bool(row & (128 >> dx)) ^ inverse
                            ), (path.name, text, ch, x, y, inverse)
                            checked += 1
                x += text_width(ch)
            return x

        # Use the actual native resource pointer, with stock and inactive
        # English comparison on every mode. Both labels are audited IDs.
        for ident, text in [(658, "F3:SD卡"), (565, "F1:USB线缆")]:
            for mode in (0, 10):
                frames = []
                for tag, addr, raw in (
                    ("stock", stock_address, rom[table.offset : table.end]),
                    ("en", stock_address, rom[table.offset : table.end]),
                    ("zh", zh_address, resource),
                ):
                    source = (
                        addr
                        + 14
                        + 2 * len(table.entries)
                        + int.from_bytes(raw[14 + 2 * ident : 16 + 2 * ident], "big")
                    )
                    frames.append(run(tag, "grid", BASE + abi.grid, source, mode, 21))
                stock, en, zh = frames
                assert stock == en and zh[:256] == stock[:256] and zh[384:] == stock[384:]
                check(zh, text, 0, 16, bool(mode & 8))

        # Actual generated strings from the ROM context pool and Mini trailer.
        # Start with striped VRAM so an advance-only gap would fail.
        sources = []
        for text in ("统计图1", "通道1", "X最小"):
            encoded = encode_text(text, glyphs, context=True, mixed_spacing=True)
            offset = next(
                (at + data.index(encoded) for at, _, data in built.ranges if encoded in data), None
            )
            if offset is not None:
                sources.append(("context", BASE + offset, text))
        for text in ("[步骤1]", "加速度 低G"):
            encoded = encode_text(text, glyphs, context=True, help_text=True, mixed_spacing=True)
            offset = resource.find(encoded, native_end)
            if offset >= 0:
                sources.append(("mini", zh_address + offset, text))
        assert {"context", "mini"} <= {kind for kind, _, _ in sources}, (path.name, sources)
        for kind, source, text in sources:
            for mode in (0, 1):
                frame = run("zh", "mini-pixel", abi.print_entry, source, mode, 20 * 256 + 16)
                end = check(frame, text, 20, 16, bool(mode & 1))
                assert end == 20 + context_text_width(text, True)
                assert int.from_bytes(frame[1024:], "big") == end, (kind, text, "advance")
                for y in range(64):
                    for x in range(128):
                        if 16 <= y < 24 and 20 <= x < end:
                            continue
                        assert pixel(frame, x, y) == bool(0x55 & (128 >> (x % 8))), (
                            kind,
                            text,
                            "outside",
                            x,
                            y,
                        )
        # A user-originated string containing the same raw code is not an
        # eligible generated translation, even in the Chinese language mode.
        for kind in ("mini-pixel", "mini-pixel-ram"):
            for mode in (0, 1):
                args = (kind, abi.print_entry, BASE + probe_at, mode, 20 * 256 + 16)
                assert run("stock", *args) == run("zh", *args), (path.name, kind, "unscoped token")
        return {
            "sample": path.name,
            "architecture": abi.architecture,
            "legacy": abi.legacy,
            "sources": len(sources) + 2,
            "cpu_runs": runs,
            "glyph_pixels": checked,
            "gap_pixels": gaps,
            "exact_inverse": True,
            "resource_bytes": len(built.language),
        }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--harness", type=Path, required=True)
    parser.add_argument("images", type=Path, nargs="+")
    args = parser.parse_args()
    with ThreadPoolExecutor(max_workers=2) as pool:
        for result in pool.map(lambda p: verify(p, args.harness.resolve()), args.images):
            print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
