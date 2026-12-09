# SPDX-License-Identifier: GPL-3.0-only
"""Exact labels at the native four-pixel grid-mini entry.

Only the audited graph/conic-status and statistics subname calls are eligible.
The normal mini renderer, formula text and all other callers are untouched.
"""

import struct
from pathlib import Path

from casiowin_zh.assembler import Assembler
from casiowin_zh.catalog import CONTEXT_POOL_LIMIT, LOCALE, Glyph, encode_text, read_tsv, text_width
from casiowin_zh.renderer import BASE, CONTEXT_TEXT, PRINT, guard

GRID_MINI = 0x14C408
GRID_MINI_CODE = 0x225A30
GRID_MINI_CODE_LIMIT = 0xD0
GRID_MINI_SUPPORT = 0x225840
GRID_MINI_SUPPORT_LIMIT = 0xC0
GRID_MINI_DRAW = 0x2258C0
GRID_MINI_STOCK = 0x2258E0
GRID_MINI_TABLE_LIMIT = 0x200
GRID_BOUND_CODE = 0x225F20
GRID_BOUND_LIMIT = 0xE0
LOWER_BOUND_CALLER = 0x80136AA0
UPPER_BOUND_CALLER = 0x80136ACA
BOUND_PREFIXES = (b"LOWER=\0", b"UPPER=\0")
BOUND_LABELS = ("下限 ", "上限 ")
GRID_RECORD = struct.Struct(">IBBBBII")
GRAPH_CALLER = 0x8013592A
STAT_CALLER = 0x8018687E
GRAPH_SOURCES = frozenset(
    {b"  ROOT\0", b"  MAX\0", b" MIN\0", b"Y-ICPT\0", b" ISECT\0", b" Y-CAL\0", b" X-CAL\0"}
)
GRAPH_EXTRA_SITES = frozenset(
    {
        (27, b"LOWER\0"),
        (27, b" UPPER\0"),
        (28, b"FOCUS\0"),
        (23, b"SYMMETRY\0"),
        (24, b"DIRECTRIX\0"),
        (27, b"VERTEX\0"),
        (26, b"LENGTH\0"),
        (20, b"ECCENTRICITY\0"),
        (26, b"CENTER\0"),
        (27, b"RADIUS\0"),
        (27, b"X-ICPT\0"),
    }
)
GRID_SITES = frozenset(
    {(GRAPH_CALLER, 27, 7, 0x10, text) for text in GRAPH_SOURCES}
    | {(GRAPH_CALLER, x, 7, 0x10, text) for x, text in GRAPH_EXTRA_SITES}
    | {(STAT_CALLER, 1, 2, 0x20, b"SUB\0")}
)


def compile_grid_mini(
    glyphs: dict[str, Glyph], base: int, path: Path = LOCALE / "grid-mini-labels.tsv"
) -> tuple[bytes, bytes, int]:
    records, pool = bytearray(), bytearray()
    seen: set[tuple[int, int, int, int, bytes]] = set()

    def intern(data: bytes) -> int:
        offset = pool.find(data)
        if offset < 0:
            offset = len(pool)
            pool.extend(data)
        return base + offset

    for row in read_tsv(path, ["caller", "x", "y", "mode", "source_hex", "translation"]):
        caller, x, y, mode = (
            int(row["caller"], 16),
            int(row["x"]),
            int(row["y"]),
            int(row["mode"], 16),
        )
        source = bytes.fromhex(row["source_hex"])
        site = (caller, x, y, mode, source)
        if site not in GRID_SITES or site in seen:
            raise ValueError("Invalid or duplicate grid-mini label site")
        seen.add(site)
        # A graph status starts at its audited native mini-grid column.
        # SUB has three cells before the statistics-list column divider.
        left, right = (4 * (x - 1), 128) if caller == GRAPH_CALLER else (0, 12)
        text = row["translation"]
        draw_x = right - text_width(text)
        if not text or draw_x < left:
            raise ValueError("Grid-mini label exceeds its audited field")
        records.extend(
            GRID_RECORD.pack(
                caller,
                x,
                y,
                mode,
                draw_x,
                intern(source),
                intern(encode_text(text, glyphs, context=True)),
            )
        )
    if seen != GRID_SITES:
        raise ValueError("Incomplete grid-mini label catalog")
    records.extend(bytes(GRID_RECORD.size))
    if len(records) > GRID_MINI_TABLE_LIMIT:
        raise ValueError("Grid-mini label table exceeds its allocation")
    return bytes(records), bytes(pool), len(seen)


def grid_mini_support(table_len: int) -> bytes:
    """Guard and stock/draw continuations in the existing blank menu gap."""
    a = Assembler(BASE + GRID_MINI_SUPPORT)
    guard(a, table_len, "stock")
    a.op(0xE001)
    a.op(0x000B)
    a.op(0x0009)
    a.label("stock")
    a.op(0xE000)
    a.op(0x000B)
    a.op(0x0009)
    code = a.finish()
    draw_offset = GRID_MINI_DRAW - GRID_MINI_SUPPORT
    if len(code) > draw_offset:
        raise ValueError("Grid-mini guard exceeds its slot")
    # PRINT receives pixel coordinates and returns the next pixel column.
    # Reuse the native grid-mini return conversion and its saved stack layout.
    a = Assembler(BASE + GRID_MINI_DRAW)
    a.op(0x4F22)
    a.op(0x2F76)
    a.lit(0, PRINT)
    a.op(0x400B)
    a.op(0xE700)
    a.lit(0, BASE + GRID_MINI + 18)
    a.op(0x402B)
    a.op(0x0009)
    draw = a.finish()
    if len(draw) > GRID_MINI_STOCK - GRID_MINI_DRAW:
        raise ValueError("Grid-mini draw continuation exceeds its slot")
    # Reproduce the six overwritten instructions, including the original
    # PR/mode stack frame, then resume the stock grid-mini routine.
    a = Assembler(BASE + GRID_MINI_STOCK)
    for op in (0x4F22, 0x2F76, 0x4508, 0x4500, 0x4408, 0x75FA):
        a.op(op)
    a.lit(0, BASE + GRID_MINI + 12)
    a.op(0x402B)
    a.op(0x0009)
    stock = a.finish()
    result = code.ljust(draw_offset, b"\xff") + draw
    result = result.ljust(GRID_MINI_STOCK - GRID_MINI_SUPPORT, b"\xff") + stock
    if len(result) > GRID_MINI_SUPPORT_LIMIT:
        raise ValueError("Grid-mini support exceeds its slot")
    return result


def grid_mini_code(table_address: int) -> bytes:
    """Fast caller gate, exact field/text match, original fallback."""
    pool_start = BASE + CONTEXT_TEXT
    if table_address & 3 or not pool_start <= table_address < pool_start + CONTEXT_POOL_LIMIT:
        raise ValueError("Grid-mini table is outside its aligned context allocation")
    a = Assembler(BASE + GRID_MINI_CODE)
    emit, literal, branch, label = a.op, a.lit, a.branch, a.label
    emit(0x022A)  # sts pr,r2
    for caller in (LOWER_BOUND_CALLER, UPPER_BOUND_CALLER):
        literal(0, caller)
        emit(0x3200)
        branch("bt", "bound")
    literal(0, GRAPH_CALLER)
    emit(0x3200)
    branch("bt", "enter")
    literal(0, STAT_CALLER)
    emit(0x3200)
    branch("bf", "stock")
    label("enter")
    for n in range(8, 12):
        emit(0x2F06 | n << 4)
    emit(0x4F22)
    emit(0x6823)
    literal(0, BASE + GRID_MINI_SUPPORT)
    emit(0x400B)
    emit(0x0009)
    emit(0x2008)
    branch("bt", "miss")
    emit(0x2668)
    branch("bt", "miss")
    literal(9, table_address)
    label("row")
    emit(0x6092)
    emit(0x2008)
    branch("bt", "miss")
    emit(0x3080)
    branch("bf", "next")
    for offset, register in ((4, 4), (5, 5), (6, 7)):
        emit(0x8490 | offset)
        emit(0x600C)
        emit(0x3000 | register << 4)
        branch("bf", "next")
    emit(0x5A92)
    emit(0x6B63)
    label("compare")
    emit(0x60A4)
    emit(0x61B4)
    emit(0x3010)
    branch("bf", "next")
    emit(0x2008)
    branch("bf", "compare")
    emit(0x8497)
    emit(0x640C)
    emit(0x4508)
    emit(0x4500)
    emit(0x75FA)
    # STAT redraws the horizontal divider at y=16 after this call.
    # Lift its full-height glyph one pixel to keep every stroke above it.
    emit(0x6073)
    emit(0x8820)
    branch("bf", "draw_y_ready")
    emit(0x75FF)
    label("draw_y_ready")
    emit(0x5693)
    emit(0x4F26)
    for n in reversed(range(8, 12)):
        emit(0x60F6 | n << 8)
    literal(0, BASE + GRID_MINI_DRAW)
    emit(0x402B)
    emit(0x0009)
    label("next")
    emit(0x7910)
    branch("bra", "row")
    emit(0x0009)
    label("miss")
    emit(0x4F26)
    for n in reversed(range(8, 12)):
        emit(0x60F6 | n << 8)
    label("stock")
    literal(0, BASE + GRID_MINI_STOCK)
    emit(0x402B)
    emit(0x0009)
    label("bound")
    literal(0, BASE + GRID_BOUND_CODE)
    emit(0x402B)
    emit(0x0009)
    result = a.finish()
    if len(result) > GRID_MINI_CODE_LIMIT:
        raise ValueError("Grid-mini dispatcher exceeds its slot")
    return result


def grid_bound_code(prefixes: tuple[int, int], labels: tuple[int, int]) -> bytes:
    """Replace only LOWER/UPPER; preserve the original equals and numeric suffix.

    At the audited callers the field starts at x=1 or x=17 (4px cells),
    y=7, mode 0x20. The suffix retains exactly its original pixel position
    and native return value. The caller supplies a NUL-terminated native buffer.
    """
    a = Assembler(BASE + GRID_BOUND_CODE)
    emit, literal, branch, label = a.op, a.lit, a.branch, a.label
    emit(0x6053)
    emit(0x8807)
    branch("bf", "stock")
    emit(0x6073)
    emit(0x8820)
    branch("bf", "stock")
    emit(0x2668)
    branch("bt", "stock")
    literal(0, LOWER_BOUND_CALLER)
    emit(0x3200)
    branch("bf", "upper")
    emit(0x6043)
    emit(0x8801)
    branch("bf", "stock")
    literal(1, prefixes[0])
    branch("bra", "match")
    emit(0x0009)
    label("upper")
    emit(0x6043)
    emit(0x8811)
    branch("bf", "stock")
    literal(1, prefixes[1])
    label("match")
    emit(0x6363)
    label("compare")
    emit(0x6014)
    emit(0x2008)
    branch("bt", "guard")
    emit(0x6234)
    emit(0x3020)
    branch("bf", "stock")
    branch("bra", "compare")
    emit(0x0009)
    label("guard")
    emit(0x4F22)
    literal(0, BASE + GRID_MINI_SUPPORT)
    emit(0x400B)
    emit(0x0009)
    emit(0x4F26)
    emit(0x2008)
    branch("bt", "stock")
    emit(0x4F22)
    for register in range(4, 8):
        emit(0x2F06 | register << 4)
    # Draw the original field first: its clipping/clear behavior includes
    # the blank scanlines above the miniature raster. Then cover just the
    # five-letter prefix and redraw the untouched suffix with stock code.
    literal(0, BASE + GRID_MINI_STOCK)
    emit(0x400B)
    emit(0x0009)
    emit(0x2F06)  # preserve original native return value
    for register in range(4, 8):
        emit(0x50F0 | register << 8 | (8 - register))
    emit(0x6043)
    emit(0x8801)
    branch("bf", "upper_label")
    literal(6, labels[0])
    branch("bra", "draw")
    emit(0x0009)
    label("upper_label")
    literal(6, labels[1])
    label("draw")
    emit(0x4408)
    emit(0x74FC)
    emit(0x4508)
    emit(0x4500)
    # The following integral-value row clears y=56. Use the full seven
    # rows at y=49..55, without touching the graph or the numeric suffix.
    emit(0x75F9)
    literal(0, PRINT)
    emit(0x400B)
    emit(0xE700)
    emit(0x62F6)
    for register in reversed(range(4, 8)):
        emit(0x60F6 | register << 8)
    emit(0x4F26)
    # LOWER uses a variable-width native W: its '=' begins at x=22,
    # exactly beyond the translated 22-pixel field. Do not re-render it.
    # UPPER uses five four-pixel letters; redraw its original suffix to
    # restore the two pixels temporarily covered by the trailing blank.
    emit(0x6043)
    emit(0x8801)
    branch("bf", "upper_suffix")
    emit(0x000B)
    emit(0x6023)
    label("upper_suffix")
    emit(0x7405)
    emit(0x7605)
    label("stock")
    literal(0, BASE + GRID_MINI_STOCK)
    emit(0x402B)
    emit(0x0009)
    code = a.finish()
    if len(code) > GRID_BOUND_LIMIT:
        raise ValueError(f"Grid-bound renderer exceeds its slot: {len(code)}")
    return code
