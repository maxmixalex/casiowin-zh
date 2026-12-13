# SPDX-License-Identifier: GPL-3.0-only
"""Native SH3 form renderer, including wrong-parent/buffer rejection.

The CPU fixture supplies original UI rows in disposable RAM. The actual
whole-machine input and numeric formatter are covered by the companion replay.
"""

import argparse
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from casiowin_zh.build import ROM_SIZE
from casiowin_zh.native import HEADER_SIZE
from casiowin_zh.portable_mini import build_mini_experiment
from casiowin_zh.porting import discover_tables, english_table
from casiowin_zh.renderer import BASE
from casiowin_zh.sh3_context import discover_econ_form_parents, discover_econ_sites

# Distinct row families, including numeric inputs and both known/unknown
# suffixes. The latter must preserve the original numeric/custom value.
ROWS = {
    0x1C4: (b"Channel Setup\0", b" CH 1  :Voltage\0", b" CH 2  :\0", b"Range:123V\0"),
    0x1E4: (b" Mode      :Fast\0", b" Interval  :0.02sec\0", b" Number    :123\0", b" Warm-up   :Auto\0"),
    0x19C: (b" Source   :CountDown\0", b" Timer    :5sec\0", b" Threshold:0\0", b" Edge     :Falling\0"),
    0x15C: (b"Graph Setup\0", b"Graph Func  :Off\0", b"Coord       :On\0", b"Econ Axes   :Off\0"),
    0x2F4: (b"Mode:Graph Analysis\0", b" Gph1:\0"),
}
UNKNOWN = b"Unrelated label\0"


def verify(path: Path, harness: Path) -> dict[str, object]:
    raw = path.read_bytes()
    rom = raw.ljust(ROM_SIZE, b"\xff")
    result = build_mini_experiment(rom).render
    abi = result.abi
    parents = discover_econ_form_parents(rom, abi)
    if len(parents) != 22:
        raise ValueError("Incomplete reviewed native E-CON form sites")
    table = english_table(discover_tables(rom), "message")
    sites = discover_econ_sites(rom, abi)[:2]
    cases = sorted({s for rows in ROWS.values() for s in rows} | {UNKNOWN})
    pointers = {s: BASE + 0x350000 + i * 64 for i, s in enumerate(cases)}
    with TemporaryDirectory(prefix="csw-econ-forms-") as directory:
        work = Path(directory)
        for tag, image in (("stock", rom), ("en", result.image), ("zh", result.image)):
            data = bytearray(image)
            if tag == "zh":
                resource = result.language[HEADER_SIZE:]
                data[0x270000 : 0x270000 + len(resource)] = resource
            for text, pointer in pointers.items():
                data[pointer - BASE : pointer - BASE + len(text)] = text
            (work / f"{tag}.bin").write_bytes(data)
        runs = 0

        def run(tag: str, site: int, parent: int, offset: int, text: bytes, kind: str = "context-econ-form") -> bytes:
            nonlocal runs
            s = sites[site]
            active = BASE + table.offset if tag != "zh" else 0xA0270000
            command = [str(harness), kind, str(work / f"{tag}.bin"), *map(hex, (BASE + abi.grid, s.caller, abi.active, active, abi.cursor, abi.vram, pointers[text], s.mode, 21)), str(work / "frame.bin"), hex(offset), hex(parent)]
            p = subprocess.run(command, capture_output=True, timeout=20)
            if p.returncode:
                raise ValueError((path.name, tag, text, kind, p.stderr))
            runs += 1
            return (work / "frame.bin").read_bytes()

        positive = negative = 0
        # Test every verified parent in both drawing modes, plus all row
        # variants at the first parent of each family.
        seen: set[int] = set()
        for parent, offset in parents:
            rows = ROWS[offset] if offset not in seen else ROWS[offset][:1]
            seen.add(offset)
            for site in range(2):
                for text in rows:
                    stock, en, zh = (run(tag, site, parent, offset, text) for tag in ("stock", "en", "zh"))
                    if len(zh) != 1033 or stock != en or en == zh or stock[1024:] != zh[1024:]:
                        raise ValueError((path.name, hex(parent), text, "Native form render differs"))
                    positive += 1
                    for kind in ("context-econ-form-wrong-parent", "context-econ-form-wrong-buffer"):
                        if run("en", site, parent, offset, text, kind) != run("zh", site, parent, offset, text, kind):
                            raise ValueError((path.name, kind, text, "Unrelated input translated"))
                        negative += 1
                if run("en", site, parent, offset, UNKNOWN) != run("zh", site, parent, offset, UNKNOWN):
                    raise ValueError("Unknown label translated")
                negative += 1
    if path.read_bytes() != raw:
        raise ValueError("Original archive modified")
    return {"sample": path.name, "parent_sites": len(parents), "positive": positive, "negative": negative, "cpu_runs": runs}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--harness", type=Path, required=True)
    parser.add_argument("images", nargs="+", type=Path)
    args = parser.parse_args()
    with ThreadPoolExecutor(max_workers=4) as pool:
        for result in pool.map(lambda p: verify(p, args.harness.resolve()), args.images):
            print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
