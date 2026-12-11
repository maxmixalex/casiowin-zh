# SPDX-License-Identifier: GPL-3.0-only
"""Compare native message getter output for every Slim 02.00 message slot."""

import argparse
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from casiowin_zh.build import ROM_SIZE
from casiowin_zh.catalog import TARGET, load_int_list, load_object
from casiowin_zh.native import (
    HEADER_SIZE,
    NATIVE_HEADER,
    SLIM_MESSAGE_COUNT,
    SLIM_MESSAGE_IDENTITY,
    pack_native,
    unpack_resource,
)
from casiowin_zh.portable_messages import compile_messages
from casiowin_zh.portable_mini import build_mini_experiment
from casiowin_zh.porting import discover_tables, english_table
from casiowin_zh.renderer import BASE
from casiowin_zh.sh3_context import discover_error_rows


def verify(path: Path, harness: Path) -> dict[str, object]:
    rom = path.read_bytes().ljust(ROM_SIZE, b"\xff")
    stock = english_table(discover_tables(rom), "message")
    count = len(stock.entries)
    if count != SLIM_MESSAGE_COUNT or stock.identity != SLIM_MESSAGE_IDENTITY:
        raise ValueError("Expected original Slim token message table")
    compiled = compile_messages(rom)
    entries = unpack_resource(
        compiled.language, "message", count=count, identity=stock.identity, shared_offsets=True
    )
    final = build_mini_experiment(rom)
    if not final.detached_index_bytes or len(final.render.language) > 0xFFFF:
        raise ValueError("Slim resource exceeds native file size or lacks detached index")
    canonical = pack_native(entries, "message", identity=stock.identity)
    protected = {0, *load_int_list(load_object(TARGET)["active_ids"])}
    for i, (before, after) in enumerate(zip(stock.entries, entries, strict=True)):
        if i not in protected and before != after:
            raise ValueError(f"Untranslated native entry changed: {i}")
    native = final.render.abi
    getter = discover_error_rows(rom, native)[0].getter
    offset = 0x270000
    table = 0xA0000000 + offset
    with TemporaryDirectory(prefix="csw-slim-messages-") as folder:
        work = Path(folder)
        outputs = {}
        for name, image, resource, ptr in (
            ("stock", rom, b"", BASE + stock.offset),
            ("canonical", rom, canonical, table),
            ("compact", final.render.image, final.render.language[HEADER_SIZE:], table),
        ):
            staged = bytearray(image)
            staged[offset : offset + len(resource)] = resource
            image_path = work / f"{name}.bin"
            image_path.write_bytes(staged)
            out = work / f"{name}.out"
            subprocess.run(
                [str(harness), "message-inventory", str(image_path), *map(hex, [
                    getter, 0xDEAD0000, native.active, ptr, native.cursor, native.vram, count, 0, 0
                ]), str(out)], check=True, capture_output=True, timeout=60,
            )
            outputs[name] = out.read_bytes()
        record = 1028
        if any(len(data) != count * record for data in outputs.values()):
            raise ValueError("Unexpected native getter inventory size")
        if outputs["canonical"] != outputs["compact"]:
            raise ValueError("Compact native getter output differs from canonical table")
        for i in range(count):
            sl = slice(i * record, (i + 1) * record)
            if i not in protected and outputs["stock"][sl] != outputs["compact"][sl]:
                raise ValueError(f"Untranslated native getter output changed: {i}")
    offsets = {
        int.from_bytes(compiled.language[pos : pos + 2], "big")
        for pos in range(HEADER_SIZE + NATIVE_HEADER.size, HEADER_SIZE + compiled.body_offset, 2)
    }
    return {
        "sample": path.name,
        "slots": count,
        "populated": sum(e is not None for e in entries),
        "absent": sum(e is None for e in entries),
        "distinct_offsets": len(offsets - {0xFFFF}),
        "native_getter_runs": count * 3,
        "unchanged_slots": count - len(protected),
        "canonical_native_bytes": len(canonical) + HEADER_SIZE,
        "compact_native_bytes": len(compiled.language),
        "complete_g1l_bytes": len(final.render.language),
        "detached_index_bytes": final.detached_index_bytes,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--harness", type=Path, required=True)
    parser.add_argument("rom", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.rom, args.harness.resolve())))
