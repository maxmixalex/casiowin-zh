# SPDX-License-Identifier: GPL-3.0-only
"""Exact labels at the native four-pixel grid-mini entry.

Only the audited graph/conic-status and statistics subname calls are eligible.
The normal mini renderer, formula text and all other callers are untouched.
"""

import struct
from dataclasses import dataclass
from pathlib import Path

from casiowin_zh.assembler import Assembler
from casiowin_zh.catalog import (
    CONTEXT_POOL_LIMIT,
    LOCALE,
    Glyph,
    context_text_width,
    encode_text,
    read_tsv,
)
from casiowin_zh.renderer import BASE, CONTEXT_TEXT, DEFAULT_LAYOUT, PRINT, NativeLayout, guard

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
SH3_BOUND_LIMIT = 0x240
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


@dataclass(frozen=True)
class GridMiniLayout:
    entry: int = GRID_MINI
    code: int = GRID_MINI_CODE
    support: int = GRID_MINI_SUPPORT
    draw: int = GRID_MINI_DRAW
    stock: int = GRID_MINI_STOCK
    bound: int = GRID_BOUND_CODE
    print_entry: int = PRINT
    pool_start: int = BASE + CONTEXT_TEXT
    pool_end: int = BASE + CONTEXT_TEXT + CONTEXT_POOL_LIMIT
    graph_caller: int = GRAPH_CALLER
    stat_caller: int | None = STAT_CALLER
    lower_caller: int | None = LOWER_BOUND_CALLER
    upper_caller: int | None = UPPER_BOUND_CALLER
    prefix: tuple[int, ...] = (0x4F22, 0x2F76, 0x4508, 0x4500, 0x4408, 0x75FA)
    sh3: bool = False


DEFAULT_GRID_LAYOUT = GridMiniLayout()


def compile_grid_mini(
    glyphs: dict[str, Glyph],
    base: int,
    path: Path = LOCALE / "grid-mini-labels.tsv",
    *,
    mixed_spacing: bool = False,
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
        draw_x = right - context_text_width(text, mixed_spacing)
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
                intern(encode_text(text, glyphs, context=True, mixed_spacing=mixed_spacing)),
            )
        )
    if seen != GRID_SITES:
        raise ValueError("Incomplete grid-mini label catalog")
    records.extend(bytes(GRID_RECORD.size))
    if len(records) > GRID_MINI_TABLE_LIMIT:
        raise ValueError("Grid-mini label table exceeds its allocation")
    return bytes(records), bytes(pool), len(seen)


def grid_mini_support(
    table_len: int,
    *,
    native: NativeLayout = DEFAULT_LAYOUT,
    layout: GridMiniLayout = DEFAULT_GRID_LAYOUT,
    support_limit: int = GRID_MINI_SUPPORT_LIMIT,
) -> bytes:
    """Guard and stock/draw continuations in the existing blank menu gap."""
    a = Assembler(BASE + layout.support)
    guard(a, table_len, "stock", native)
    a.op(0xE001)
    a.op(0x000B)
    a.op(0x0009)
    a.label("stock")
    a.op(0xE000)
    a.op(0x000B)
    a.op(0x0009)
    code = a.finish()
    draw_offset = layout.draw - layout.support
    if len(code) > draw_offset:
        raise ValueError("Grid-mini guard exceeds its slot")
    # PRINT receives pixel coordinates and returns the next pixel column.
    # Reuse the native grid-mini return conversion and its saved stack layout.
    a = Assembler(BASE + layout.draw)
    a.op(0x4F22)
    if layout.sh3:
        # R2 is the audited stock return column for this exact label. Preserve
        # it across the large-glyph Print call rather than converting its width.
        a.op(0x2F26)
        a.lit(0, layout.print_entry)
        a.op(0x400B)
        a.op(0xE700)
        a.op(0x60F6)
        a.op(0x4F26)
        a.op(0x000B)
        a.op(0x0009)
    else:
        a.op(0x2F76)
        a.lit(0, layout.print_entry)
        a.op(0x400B)
        a.op(0xE700)
        a.lit(0, BASE + layout.entry + 18)
        a.op(0x402B)
        a.op(0x0009)
    draw = a.finish()
    if len(draw) > layout.stock - layout.draw:
        raise ValueError("Grid-mini draw continuation exceeds its slot")
    # Reproduce the six overwritten instructions, including the original
    # PR/mode stack frame, then resume the stock grid-mini routine.
    a = Assembler(BASE + layout.stock)
    for op in layout.prefix:
        a.op(op)
    a.lit(0, BASE + layout.entry + 2 * len(layout.prefix))
    a.op(0x402B)
    a.op(0x0009)
    stock = a.finish()
    result = code.ljust(draw_offset, b"\xff") + draw
    result = result.ljust(layout.stock - layout.support, b"\xff") + stock
    if len(result) > support_limit:
        raise ValueError("Grid-mini support exceeds its slot")
    return result


def grid_mini_code(table_address: int, *, layout: GridMiniLayout = DEFAULT_GRID_LAYOUT) -> bytes:
    """Fast caller gate, exact field/text match, original fallback."""
    if table_address & 3 or not layout.pool_start <= table_address < layout.pool_end:
        raise ValueError("Grid-mini table is outside its aligned context allocation")
    a = Assembler(BASE + layout.code)
    emit, literal, branch, label = a.op, a.lit, a.branch, a.label
    emit(0x022A)  # sts pr,r2
    if (layout.lower_caller is None) != (layout.upper_caller is None):
        raise ValueError("Incomplete grid-bound caller pair")
    for caller in (layout.lower_caller, layout.upper_caller):
        if caller is not None:
            literal(0, caller)
            emit(0x3200)
            branch("bt", "bound")
    literal(0, layout.graph_caller)
    emit(0x3200)
    branch("bt", "enter")
    if layout.stat_caller is not None:
        literal(0, layout.stat_caller)
        emit(0x3200)
        branch("bf", "stock")
    else:
        branch("bra", "stock")
        emit(0x0009)
    label("enter")
    for n in range(8, 12):
        emit(0x2F06 | n << 4)
    emit(0x4F22)
    emit(0x6823)
    literal(0, BASE + layout.support)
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
    if layout.sh3:
        emit(0x5294)  # exact native return column, appended to each SH3 row
    emit(0x4F26)
    for n in reversed(range(8, 12)):
        emit(0x60F6 | n << 8)
    literal(0, BASE + layout.draw)
    emit(0x402B)
    emit(0x0009)
    label("next")
    emit(0x7914 if layout.sh3 else 0x7910)
    branch("bra", "row")
    emit(0x0009)
    label("miss")
    emit(0x4F26)
    for n in reversed(range(8, 12)):
        emit(0x60F6 | n << 8)
    label("stock")
    literal(0, BASE + layout.stock)
    emit(0x402B)
    emit(0x0009)
    label("bound")
    literal(0, BASE + layout.bound)
    emit(0x402B)
    emit(0x0009)
    result = a.finish()
    if len(result) > GRID_MINI_CODE_LIMIT:
        raise ValueError("Grid-mini dispatcher exceeds its slot")
    return result


def grid_bound_code(
    prefixes: tuple[int, int],
    labels: tuple[int, int],
    *,
    layout: GridMiniLayout = DEFAULT_GRID_LAYOUT,
) -> bytes:
    """Replace only LOWER/UPPER; preserve the original equals and numeric suffix.

    At the audited callers the field starts at x=1 or x=17 (4px cells),
    y=7, mode 0x20. The suffix retains exactly its original pixel position
    and native return value. The caller supplies a NUL-terminated native buffer.
    """
    if layout.lower_caller is None or layout.upper_caller is None:
        raise ValueError("Missing integral-bound callers")
    a = Assembler(BASE + layout.bound)
    emit, literal, branch, label = a.op, a.lit, a.branch, a.label
    emit(0x6053)
    emit(0x8807)
    branch("bf", "stock")
    emit(0x6073)
    emit(0x8820)
    branch("bf", "stock")
    emit(0x2668)
    branch("bt", "stock")
    literal(0, layout.lower_caller)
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
    literal(0, BASE + layout.support)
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
    literal(0, BASE + layout.stock)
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
    literal(0, layout.print_entry)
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
    literal(0, BASE + layout.stock)
    emit(0x402B)
    emit(0x0009)
    code = a.finish()
    if len(code) > GRID_BOUND_LIMIT:
        raise ValueError(f"Grid-bound renderer exceeds its slot: {len(code)}")
    return code


def sh3_grid_bound_code(
    sites: tuple[tuple[int, int, int], ...],
    labels: tuple[int, int],
    *,
    native: NativeLayout,
    layout: GridMiniLayout,
) -> bytes:
    """Overlay only the proven stock prefix, leaving the equals and value intact.

    Exact native PR, coordinates, mode and caller-stack pointer are required.
    The original call executes first, and its return value and source buffer
    are preserved. The two Chinese glyphs occupy 16 of the 22/20 stock pixels.
    """
    if not layout.sh3 or len(sites) != 6 or len({row[0] for row in sites}) != 6:
        raise ValueError("Invalid SH3 integral caller inventory")
    a = Assembler(BASE + layout.bound)
    emit, literal, branch, label = a.op, a.lit, a.branch, a.label
    emit(0x022A)  # sts pr,r2
    for i, (caller, _, _) in enumerate(sites):
        literal(0, caller)
        emit(0x3200)
        branch("bt", f"site_{i}")
    label("stock")
    literal(0, BASE + layout.code)
    emit(0x402B)
    emit(0x0009)
    for i, (_, x, offset) in enumerate(sites):
        if x not in (1, 17) or offset not in (12, 76, 268):
            raise ValueError("Invalid SH3 integral field layout")
        label(f"site_{i}")
        literal(1, offset)
        emit(0x31FC)  # add sp,r1
        emit(0x3160)  # cmp/eq r6,r1
        branch("bf", "stock")
        emit(0x6043)
        emit(0x8800 | x)
        branch("bf", "stock")
        branch("bra", "field")
        emit(0x0009)
    label("field")
    emit(0x6053)
    emit(0x8807)
    branch("bf", "stock")
    emit(0x6073)
    emit(0x8820)
    branch("bf", "stock")
    emit(0x6163)
    emit(0x6043)
    emit(0x8801)
    branch("bf", "upper")
    for byte in BOUND_PREFIXES[0][:-1]:
        emit(0x6014)
        emit(0x8800 | byte)
        branch("bf", "stock")
    branch("bra", "guard")
    emit(0x0009)
    label("upper")
    for byte in BOUND_PREFIXES[1][:-1]:
        emit(0x6014)
        emit(0x8800 | byte)
        branch("bf", "stock")
    label("guard")
    emit(0x4F22)
    literal(0, BASE + layout.support)
    emit(0x400B)
    emit(0x0009)
    emit(0x4F26)
    emit(0x2008)
    branch("bt", "stock")
    for n in range(8, 12):
        emit(0x2F06 | n << 4)
    emit(0x4F22)
    emit(0x6843)  # x in native grid cells
    literal(0, BASE + layout.stock)
    emit(0x400B)
    emit(0x0009)
    emit(0x6903)  # original return
    emit(0x6083)
    emit(0x8801)
    branch("bf", "upper_field")
    literal(10, native.vram + 49 * 16)
    literal(11, labels[0])
    emit(0xE203)  # preserve low 2 bits after 22-column prefix
    branch("bra", "clear")
    emit(0xE800)
    label("upper_field")
    literal(10, native.vram + 49 * 16 + 8)
    literal(11, labels[1])
    emit(0xE20F)  # preserve low 4 bits after 20-column prefix
    emit(0xE840)
    label("clear")
    emit(0xE307)
    label("clear_row")
    emit(0xE000)
    emit(0x2A00)  # clear first byte (VRAM need not be halfword aligned)
    emit(0x80A1)  # mov.b r0,@(1,r10)
    emit(0x84A2)  # mov.b @(2,r10),r0
    emit(0x2029)  # and r2,r0
    emit(0x80A2)
    emit(0x7A10)
    emit(0x4310)
    branch("bf", "clear_row")
    # Native Print clears the eighth spacing row too. Preserve that row
    # exactly: it belongs to the adjacent graph/result line, not this label.
    for offset in range(3):
        emit(0x84A0 | offset)
        emit(0x2F06)
    emit(0x6483)
    emit(0xE531)
    emit(0x66B3)
    literal(0, native.print_entry)
    emit(0x400B)
    emit(0xE700)
    for offset in reversed(range(3)):
        emit(0x60F6)
        emit(0x80A0 | offset)
    emit(0x6093)
    emit(0x4F26)
    for n in reversed(range(8, 12)):
        emit(0x60F6 | n << 8)
    emit(0x000B)
    emit(0x0009)
    code = a.finish()
    if len(code) > SH3_BOUND_LIMIT:
        raise ValueError("SH3 integral renderer exceeds its slot")
    return code
