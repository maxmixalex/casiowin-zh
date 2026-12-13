# SPDX-License-Identifier: GPL-3.0-only
"""Read-only Mini label and softkey census against native LCD pixels.

Mini labels use the original return column instead of assuming a fixed font
width. Softkeys use the native 19-pixel raster in each 21-pixel slot, not OCR.
Ambiguous/unmatched bitmaps and overwritten draws remain review evidence.
"""

from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from casiowin_zh.audit import text_preview
from casiowin_zh.catalog import LOCALE, PROGRAM_COMMAND_MENU_IDS, load_menus
from casiowin_zh.native import unpack_resource
from casiowin_zh.porting import build_menu_only, discover_tables, english_table
from emu98_integration import pixels


@dataclass(frozen=True)
class MiniRow:
    caller: int
    x: int
    y: int
    mode: int
    end: int
    origin: int
    source: bytes
    raster: bytes
    extent: str = "return"

    @classmethod
    def parse(cls, line: str) -> "MiniRow":
        marker, caller, x, y, mode, end, origin, source, raster, *extent = line.split()
        if len(extent) > 1:
            raise ValueError("Malformed Mini extent")
        row = cls(
            int(caller, 16),
            int(x, 16),
            int(y, 16),
            int(mode, 16),
            int(end, 16),
            int(origin, 16),
            bytes.fromhex(source),
            bytes.fromhex(raster),
            extent[0] if extent else "return",
        )
        if (
            marker != "UIMINI"
            or not 0 <= row.x < row.end <= 128
            or not 0 <= row.y < 64
            or not row.source.endswith(b"\0")
            or row.extent not in ("return", "delta", "grid-delta")
            or len(row.raster) not in {16 * min(h, 64 - row.y) for h in (7, 8)}
        ):
            raise ValueError("Malformed Mini observation")
        return row

    def retained(self, frame: bytes) -> bool:
        if len(frame) != 1024:
            raise ValueError("Expected full LCD")
        height = len(self.raster) // 16
        image = pixels(self.raster, self.x, 0, self.end - self.x, height)
        return len(set(image)) > 1 and image == pixels(
            frame, self.x, self.y, self.end - self.x, height
        )


def mini_observations(path: Path) -> dict[str, list[MiniRow]]:
    pending: set[MiniRow] = set()
    result = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("UIMINI "):
            pending.add(MiniRow.parse(line))
        elif line.startswith("UIPAGE "):
            result[Path(line.split(maxsplit=1)[1]).stem] = sorted(
                pending,
                key=lambda r: (
                    r.caller,
                    r.x,
                    r.y,
                    r.mode,
                    r.source,
                    r.origin,
                    r.end,
                    r.raster,
                    r.extent,
                ),
            )
            pending.clear()
    return result


def mini_report(work: Path, routes: dict[str, tuple[str, ...]]) -> dict[str, object]:
    rows = mini_observations(work / "stock" / "grid.trace")
    candidates: dict[tuple[int, bytes], list[str]] = defaultdict(list)
    observed = visible = unchanged = 0
    extents: dict[str, int] = defaultdict(int)
    visible_extents: dict[str, int] = defaultdict(int)
    for name in routes:
        stock, zh = ((work / tag / f"{name}.raw").read_bytes() for tag in ("stock", "zh"))
        for row in rows.get(name, []):
            observed += 1
            extents[row.extent] += 1
            if not row.retained(stock):
                continue
            visible += 1
            visible_extents[row.extent] += 1
            if row.retained(zh):
                unchanged += 1
                if name not in candidates[row.caller, row.source]:
                    candidates[row.caller, row.source].append(name)
    return {
        "observations": observed,
        "extent_methods": dict(extents),
        "visible_extent_methods": dict(visible_extents),
        "visible_stock_labels": visible,
        "unchanged_visible_labels": unchanged,
        "unique_unchanged_sources": len(candidates),
        "candidates": [
            {
                "caller": f"{caller:08x}",
                "source_hex": source.hex(),
                "source": text_preview(source),
                "routes": names,
            }
            for (caller, source), names in sorted(
                candidates.items(), key=lambda p: (-len(p[1]), p[0])
            )
        ],
    }


# The native G1N entries are 24-bit rows, but only their first 19 columns
# are displayed. The six slots begin at x=2,23,...,107, y=56.
def menu_raster(bitmap: bytes) -> tuple[int, ...]:
    if len(bitmap) != 24:
        raise ValueError("Expected native menu raster")
    return tuple(int.from_bytes(bitmap[y : y + 3], "big") >> 5 for y in range(0, 24, 3))


def softkey_raster(frame: bytes, slot: int) -> tuple[int, ...]:
    if len(frame) != 1024 or not 0 <= slot < 6:
        raise ValueError("Invalid LCD/slot")
    shift = 128 - 19 - (2 + slot * 21)
    return tuple(
        (int.from_bytes(frame[y * 16 : (y + 1) * 16], "big") >> shift) & 0x7FFFF
        for y in range(56, 64)
    )


def softkey_report(rom: bytes, work: Path, routes: dict[str, tuple[str, ...]]) -> dict[str, object]:
    table = english_table(discover_tables(rom), "menu")
    by_raster: dict[tuple[int, ...], list[int]] = defaultdict(list)
    for index, entry in enumerate(table.entries):
        if entry is not None and len(entry) == 24:
            by_raster[menu_raster(entry)].append(index)
    catalog = {
        r.index: r.translation for r in load_menus() + load_menus(LOCALE / "menus-portable.tsv")
    }
    expected_entries = unpack_resource(
        build_menu_only(rom)[0], "menu", count=len(table.entries), identity=table.identity
    )
    expected = {
        i: menu_raster(entry)
        for i, entry in enumerate(expected_entries)
        if entry is not None and len(entry) == 24
    }
    records: dict[tuple[int, ...], list[tuple[str, int]]] = defaultdict(list)
    matched = changed = empty = exact = review = ambiguous = 0
    for name in routes:
        stock, zh = ((work / tag / f"{name}.raw").read_bytes() for tag in ("stock", "zh"))
        for slot in range(6):
            key = softkey_raster(stock, slot)
            if not any(key):
                empty += 1
                continue
            matched += int(key in by_raster)
            localized = softkey_raster(zh, slot)
            alternatives = {expected[i] for i in by_raster.get(key, []) if i in expected}
            if len(alternatives) == 1:
                if localized in alternatives:
                    exact += 1
                else:
                    review += 1
            elif alternatives:
                ambiguous += 1
            if key != localized:
                changed += 1
            else:
                records[key].append((name, slot + 1))
    return {
        "slots": 6 * len(routes),
        "empty_stock_slots": empty,
        "stock_slots_matching_native_table": matched,
        "changed_slots": changed,
        "exact_expected_native_slots": exact,
        "different_expected_native_slots_review": review,
        "ambiguous_native_slots": ambiguous,
        "unique_unchanged_rasters": len(records),
        "candidates": [
            {
                "raster": list(raster),
                "native_ids": by_raster.get(raster, []),
                "catalog_translations": sorted(
                    {catalog[i] for i in by_raster.get(raster, []) if i in catalog}
                ),
                "program_command": bool(by_raster.get(raster))
                and all(i in PROGRAM_COMMAND_MENU_IDS for i in by_raster[raster]),
                "uses": [{"route": name, "slot": slot} for name, slot in uses],
            }
            for raster, uses in sorted(records.items(), key=lambda p: (-len(p[1]), p[0]))
        ],
    }
