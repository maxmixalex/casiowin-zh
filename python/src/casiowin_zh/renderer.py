# SPDX-License-Identifier: GPL-3.0-only
"""Roadstar 2.05 native renderers. Locale strings and glyphs are not embedded here.

The wrappers preserve the original rendering path for unmatched inputs. SH
instructions are emitted using the checked assembler; the table length and
context text bounds are rebuilt from the supplied locale at every build.
"""

import struct
from dataclasses import dataclass

from casiowin_zh.assembler import Assembler
from casiowin_zh.catalog import CONTEXT_GAP_CODE, CONTEXT_GAP_WIDTH

BASE = 0x80000000
PRINT = 0x8014BF30
DRAW = 0x800280B8
VRAM = 0x880085E9
ACTIVE = 0x88006BF8
CURSOR = 0x880085D8
CODE = 0x223000
DATE_CODE = 0x223200
GLYPH = 0x223400
WRAPPER = 0x224400
MATCHES = 0x224904
SPACE = 0x224900
GLYPH_EXTENSION = 0x224A00
PRINT_GRID = 0x14BE42
BODY = 14 + 2 * 1050
NAME = b"Chinese-Z10\0"
MENU_HDR_HOOK = 0x6BD64
MENU_ICON_HOOK = 0x6BE5A
MENU_HDR_CODE = 0x225000
MENU_ICON_CODE = 0x225100
MENU_HDR = 0x225200
MENU_TABLE = 0x225300
MENU_BITMAPS = 0x225400
SEL_CODE = 0x225900
SEL_BITS = 0x225A00
CONTEXT_DIRECTORY = 0x226000
CONTEXT_CODE = 0x227000
CONTEXT_RECORDS = 0x227400
RAW_MENU_CODE = 0x22AB00
RAW_MENU_TABLE = 0x22AC00
CONTEXT_TEXT = 0x22B000
PIXEL_LABEL_CODE = 0x225B00
PIXEL_LABEL_TABLE = 0x225D00


@dataclass(frozen=True)
class NativeLayout:
    """Addresses for one audited native message renderer ABI and placement."""

    print_entry: int = PRINT
    draw: int = DRAW
    vram: int = VRAM
    active: int = ACTIVE
    cursor: int = CURSOR
    code: int = CODE
    glyph: int = GLYPH
    wrapper: int = WRAPPER
    matches: int = MATCHES
    space: int = SPACE
    extension: int = GLYPH_EXTENSION
    grid: int = PRINT_GRID
    body: int = BODY
    return_pc: int = 0x8014BF86
    source_register: int = 12
    grid_prefix: tuple[int, ...] = (0x2F86, 0x2F96, 0x2FA6, 0x2FB6, 0x2FC6)
    context_text: int = CONTEXT_TEXT
    context_directory: int = CONTEXT_DIRECTORY
    context_records: int = CONTEXT_RECORDS
    context_code: int = CONTEXT_CODE
    date_code: int = DATE_CODE
    language_name: bytes = NAME
    language_probe_offset: int = 0
    language_probe: bytes = b""


DEFAULT_LAYOUT = NativeLayout()


@dataclass(frozen=True)
class MainMenuLayout:
    header_hook: int = MENU_HDR_HOOK
    icon_hook: int = MENU_ICON_HOOK
    stock_header: int = 0x1D46F8
    stock_table: int = 0x1D4000
    header_code: int = MENU_HDR_CODE
    icon_code: int = MENU_ICON_CODE
    header: int = MENU_HDR
    table: int = MENU_TABLE
    sh3: bool = False


DEFAULT_MENU_LAYOUT = MainMenuLayout()


def guard(
    a: Assembler, table_len: int, fallback: str, layout: NativeLayout = DEFAULT_LAYOUT
) -> None:
    """r3=active table; r1 is scratch. Read only mapped Flash; exact language marker."""
    emit = a.op
    literal = a.lit
    branch = a.branch
    literal(0, layout.active)
    emit(0x6302)
    literal(0, 0xA0270000)
    emit(0x3302)
    branch("bf", fallback)
    literal(0, 0xA0400000 - table_len)
    emit(0x3306)
    branch("bt", fallback)
    emit(0x6133)
    literal(0, layout.body)
    emit(0x310C)
    for c in layout.language_name:
        emit(0x6014)
        emit(0x8800 | c)
        branch("bf", fallback)
    # Portable packages use the ordinary display name Chinese. Keep an
    # independent exact resource probe so a foreign same-named table
    # does not activate our renderer.
    if layout.language_probe:
        if not 0 < layout.language_probe_offset <= table_len - len(layout.language_probe):
            raise ValueError("Language identity probe outside resource")
        if len(layout.language_probe) != 4 or layout.language_probe_offset % 4:
            raise ValueError("Invalid aligned language identity probe")
        emit(0x6133)
        literal(0, layout.language_probe_offset)
        emit(0x310C)
        emit(0x6013)
        emit(0xC803)
        branch("bf", fallback)
        emit(0x6112)
        literal(0, int.from_bytes(layout.language_probe, "big"))
        emit(0x3100)
        branch("bf", fallback)


def pixel_painter(
    table_len: int,
    dynamic_text_len: int = 0,
    mini_text_start: int = 0,
    mini_trailer_start: int = 0,
    mini_glyph_start: int = 0,
    *,
    layout: NativeLayout = DEFAULT_LAYOUT,
    mini_tag: tuple[int, ...] = (),
    mixed_spacing: bool = False,
) -> bytes:
    a = Assembler(BASE + layout.code)
    emit = a.op
    branch = a.branch
    literal = a.lit
    label = a.label
    emit(0x2A)
    literal(1, layout.return_pc)
    emit(0x3010)
    branch("bf", "fallback")
    guard(a, table_len, "fallback", layout)
    if dynamic_text_len:
        literal(0, BASE + layout.context_text + 2)
        emit(0x3002 | layout.source_register << 8)
        branch("bf", "resource")
        literal(0, BASE + layout.context_text + dynamic_text_len)
        emit(0x3002 | layout.source_register << 8)
        branch("bf", "decode")
        label("resource")
    emit(0x6133)
    literal(0, layout.body + 2)
    emit(0x310C)
    emit(0x3012 | layout.source_register << 8)
    branch("bf", "fallback")
    emit(0x6133)
    literal(0, table_len)
    emit(0x310C)
    emit(0x3012 | layout.source_register << 8)
    branch("bt", "fallback")
    label("decode")
    emit(0x6260)
    emit(0x622C)
    emit(0x4218)
    emit(0x8461)
    emit(0x600C)
    emit(0x220B)
    if mini_text_start:
        # Mini text is pointer-scoped to the verified auxiliary G1L trailer.
        # The auxiliary bank stores only help-exclusive glyphs; a miss
        # searches the two shared firmware banks.
        literal(0, mini_text_start)
        emit(0x303C)
        emit(0x3002 | layout.source_register << 8)
        branch("bf", "normal_bank")
        literal(0, table_len)
        emit(0x303C)
        emit(0x3002 | layout.source_register << 8)
        branch("bt", "fallback")
        literal(0, mini_trailer_start)
        emit(0x303C)
        emit(0x6002)
        literal(1, 0x5A484D36 if mini_tag else 0x5A484D35)
        emit(0x3010)
        branch("bf", "fallback")
        for i, tag in enumerate(mini_tag):
            literal(0, mini_trailer_start + 8 + 4 * i)
            emit(0x303C)
            emit(0x6002)
            literal(1, tag)
            emit(0x3010)
            branch("bf", "fallback")
        if mixed_spacing:
            literal(0, CONTEXT_GAP_CODE)
            emit(0x3020)
            branch("bt", "gap")
        literal(1, mini_glyph_start)
        emit(0x313C)
        literal(0, mini_text_start)
        emit(0x330C)
        label("mini_lookup")
        emit(0x3132)
        branch("bt", "shared_lookup")
        emit(0x6011)
        emit(0x600D)
        emit(0x2008)
        branch("bt", "shared_lookup")
        emit(0x3020)
        branch("bt", "draw")
        emit(0x710A)
        branch("bra", "mini_lookup")
        emit(0x9)
        label("fallback")
        literal(0, layout.draw)
        emit(0x402B)
        emit(0x9)
        label("normal_bank")
        literal(0, mini_trailer_start)
        emit(0x303C)
        emit(0x3002 | layout.source_register << 8)
        branch("bt", "fallback")
    label("shared_lookup")
    if mixed_spacing:
        literal(0, CONTEXT_GAP_CODE)
        emit(0x3020)
        branch("bf", "ordinary_glyph")
        label("gap")
        emit(0xE100)  # sentinel: draw a blank narrow raster, not a stock glyph
        branch("bra", "draw")
        emit(0x0009)
        label("ordinary_glyph")
    literal(1, BASE + layout.glyph)
    label("lookup")
    emit(0x6311)
    emit(0x633D)
    emit(0x2338)
    branch("bt", "next_bank")
    emit(0x3320)
    branch("bt", "scope")
    emit(0x710A)  # 10-byte glyph record
    branch("bra", "lookup")
    emit(0x9)
    label("next_bank")
    literal(0, BASE + layout.extension)
    emit(0x3102)  # cmp/hs r0,r1: second-bank terminator means no glyph
    branch("bt", "fallback")
    emit(0x6103)
    branch("bra", "lookup")
    emit(0x9)
    label("scope")
    emit(0x8419)  # scope stored in the otherwise blank eighth row
    emit(0x2008)
    branch("bt", "draw")
    literal(0, BASE + layout.context_text + 2)
    emit(0x3002 | layout.source_register << 8)
    branch("bf", "fallback")
    literal(0, BASE + layout.context_text + dynamic_text_len)
    emit(0x3002 | layout.source_register << 8)
    branch("bf", "draw")
    if mini_text_start:
        # The decode path already checked the exact trailer marker and upper
        # bound; ordinary native resource pointers are below mini_text_start.
        literal(0, layout.active)
        emit(0x6002)
        literal(3, mini_text_start)
        emit(0x303C)
        emit(0x3002 | layout.source_register << 8)
        branch("bt", "draw")
        branch("bra", "fallback")
        emit(0x9)
    else:
        label("fallback")
        literal(0, layout.draw)
        emit(0x402B)
        emit(0x9)
    label("draw")
    for n in range(8, 15):
        emit(0x2F06 | n << 4)
    emit(0x6843)
    emit(0x6953)
    emit(0x6A13)
    if mixed_spacing:
        emit(0xEC00 | CONTEXT_GAP_WIDTH)
        emit(0x2AA8)
        branch("bt", "width_ready")
        emit(0xEC08)
    emit(0x7A02)
    if mixed_spacing:
        label("width_ready")
    emit(0x6B73)
    emit(0xE608)
    emit(0xE580)
    emit(0x655C)
    label("row")
    if mixed_spacing:
        emit(0x2AA8)
        branch("bt", "blank_row")
    emit(0x6EA4)
    if mixed_spacing:
        branch("bra", "row_ready")
        emit(0x0009)
        label("blank_row")
        emit(0xEE00)
        label("row_ready")
    emit(0x60E3)
    emit(0xC9FE)  # discard scope metadata; preserve every visible pixel
    emit(0x6E03)
    emit(0x60B3)
    emit(0xC801)
    branch("bt", "normal")
    emit(0x60E3)
    emit(0xCAFF)
    emit(0x6E03)
    label("normal")
    emit(0x4911)
    branch("bf", "nextrow")
    emit(0xE040)
    emit(0x3903)
    branch("bt", "nextrow")
    emit(0x6293)
    emit(0x4208)
    emit(0x4208)
    literal(3, layout.vram)
    emit(0x332C)
    emit(0x6D83)
    emit(0x67C3 if mixed_spacing else 0xE708)
    label("pixel")
    emit(0x4D11)
    branch("bf", "nextpixel")
    emit(0xE07F)
    emit(0x3D07)
    branch("bt", "nextpixel")
    emit(0x61D3)
    emit(0x4109)
    emit(0x4101)
    emit(0x313C)
    emit(0x60D3)
    emit(0xC907)
    emit(0x600B)
    emit(0x6253)
    emit(0x420D)
    emit(0x6010)
    emit(0x600C)
    emit(0x2E58)
    branch("bt", "clear")
    emit(0x202B)
    branch("bra", "write")
    emit(0x9)
    label("clear")
    emit(0x6227)
    emit(0x2029)
    label("write")
    emit(0x2100)
    label("nextpixel")
    emit(0x4E00)
    emit(0x7D01)
    emit(0x4710)
    branch("bf", "pixel")
    label("nextrow")
    emit(0x7901)
    emit(0x4610)
    branch("bf", "row")
    emit(0x6083)
    emit(0x30CC if mixed_spacing else 0x7008)  # return x + raster advance
    for n in reversed(range(8, 15)):
        emit(0x60F6 | n << 8)
    emit(0xB)
    emit(0x9)
    return a.finish()


def grid_wrapper(table_len: int, count: int, *, layout: NativeLayout = DEFAULT_LAYOUT) -> bytes:
    a = Assembler(BASE + layout.wrapper)
    emit = a.op
    literal = a.lit
    branch = a.branch
    label = a.label
    emit(0x6043)
    emit(0x8800)
    branch("bt", "modeok")
    emit(0x880A)
    branch("bt", "modeok")
    emit(0x8801)
    branch("bt", "modeok")
    emit(0x880B)
    branch("bf", "fallback")
    label("modeok")
    emit(0x2558)
    branch("bt", "fallback")
    guard(a, table_len, "fallback", layout)
    literal(1, layout.cursor)
    emit(0x6010)
    emit(0x2008)
    branch("bf", "fallback")
    branch("bra", "save")
    emit(0x9)
    label("fallback")
    for word in layout.grid_prefix:
        emit(word)
    literal(0, BASE + layout.grid + 2 * len(layout.grid_prefix))
    emit(0x402B)
    emit(0x9)
    label("save")
    for n in range(8, 15):
        emit(0x2F06 | n << 4)
    emit(0x4F22)
    emit(0x6863)
    emit(0x6953)
    emit(0x6C33)
    literal(0, layout.body)
    emit(0x3C0C)
    emit(0x6D43)
    literal(10, BASE + layout.matches)
    if not 0 < count <= 191:
        raise ValueError("Message match directory count outside allocation")
    if count < 128:
        emit(0xEB00 | count)
    else:
        literal(11, count)
    label("candidate")
    emit(0x60A1)
    emit(0x600D)
    emit(0x6EC3)
    emit(0x3E0C)
    emit(0x61E3)
    emit(0x6293)
    label("cmp")
    emit(0x6014)
    emit(0x6324)
    emit(0x3030)
    branch("bf", "next")
    emit(0x2008)
    branch("bf", "cmp")
    branch("bra", "match")
    emit(0x9)
    label("next")
    emit(0x7A04)
    emit(0x4B10)
    branch("bf", "candidate")
    label("restorefallback")
    emit(0x4F26)
    for n in reversed(range(8, 15)):
        emit(0x60F6 | n << 8)
    branch("bra", "fallback")
    emit(0x9)
    label("match")
    emit(0x84A2)
    emit(0x6B0C)
    emit(0x60D3)
    emit(0xC801)
    branch("bt", "widthok")
    emit(0x38B0)
    branch("bf", "restorefallback")
    label("widthok")
    literal(1, layout.cursor + 1)
    emit(0x6910)
    emit(0x699C)
    emit(0x4908)
    emit(0x4900)
    emit(0x64D3)
    emit(0x6043)
    emit(0xCB01)
    emit(0x6403)
    emit(0x66B3)
    literal(5, BASE + layout.space + 1)
    literal(0, BASE + layout.grid)
    emit(0x400B)
    emit(0x9)
    emit(0xE400)
    emit(0x6593)
    emit(0x66E3)
    emit(0xE700)
    emit(0x60D3)
    emit(0xC808)
    branch("bt", "normal")
    emit(0xE701)
    label("normal")
    literal(0, layout.print_entry)
    emit(0x400B)
    emit(0x9)
    emit(0x4F26)
    for n in reversed(range(8, 15)):
        emit(0x60F6 | n << 8)
    emit(0xB)
    emit(0xE000)
    return a.finish()


def sh3_menu_code(table_len: int, kind: str, layout: NativeLayout, menu: MainMenuLayout) -> bytes:
    """Use the audited SH3 copy loop and icon pointer selection path."""
    a = Assembler(BASE + (menu.header_code if kind == "header" else menu.icon_code))
    emit, literal, branch, label = a.op, a.lit, a.branch, a.label
    guard(a, table_len, "english", layout)
    register = 7 if kind == "header" else 0
    literal(register, BASE + (menu.header if kind == "header" else menu.table))
    branch("bra", "draw")
    emit(0x0009)
    label("english")
    literal(register, BASE + (menu.stock_header if kind == "header" else menu.stock_table))
    label("draw")
    if kind == "header":
        for word in (0xE900, 0xE670, 0x6593, 0xE400, 0x34EC):
            emit(word)
        label("copy")
        for word in (0x7501, 0x6374, 0x3562, 0x2430, 0x7401):
            emit(word)
        branch("bf", "copy")
        literal(0, BASE + menu.header_hook + 24)
    else:
        for word in (0x61E3, 0x4108, 0x4108, 0x031E, 0x2F32):
            emit(word)
        literal(0, BASE + menu.icon_hook + 0x22)
    emit(0x402B)
    emit(0x0009)
    return a.finish()


def menu_code(
    table_len: int,
    kind: str,
    *,
    layout: NativeLayout = DEFAULT_LAYOUT,
    menu: MainMenuLayout = DEFAULT_MENU_LAYOUT,
) -> bytes:
    if menu.sh3:
        return sh3_menu_code(table_len, kind, layout, menu)
    a = Assembler(BASE + (menu.header_code if kind == "header" else menu.icon_code))
    emit = a.op
    literal = a.lit
    branch = a.branch
    label = a.label
    guard(a, table_len, "english", layout)
    if kind == "header":
        literal(5, BASE + menu.header)
    else:
        literal(6, BASE + menu.table)
    branch("bra", "draw")
    emit(0x9)
    label("english")
    if kind == "header":
        literal(5, BASE + menu.stock_header)
    else:
        literal(6, BASE + menu.stock_table)
    label("draw")
    if kind == "header":
        emit(0xE170)
        emit(0xE600)
        label("copy")
        for x in (0x7601, 0x6254, 0x3612, 0x2420, 0x7401):
            emit(x)
        branch("bf", "copy")
        literal(0, BASE + menu.header_hook + 18)
        emit(0x402B)
        emit(0x9)
    else:
        for x in (0x60E3, 0x4008, 0x4008, 0x26E):
            emit(x)
        literal(1, BASE + menu.icon_hook + 10)
        emit(0x412B)
        emit(0x9)
    return a.finish()


def sell_menu_code() -> bytes:
    a = Assembler(BASE + SEL_CODE)
    emit = a.op
    literal = a.lit
    branch = a.branch
    label = a.label
    emit(0x2A)
    literal(1, 0x80088072)
    emit(0x3010)
    branch("bf", "fallback")
    emit(0x6043)
    emit(0x8837)
    branch("bf", "fallback")
    emit(0x35F0)
    branch("bf", "fallback")
    emit(0x50F1)
    literal(1, 0x800B4156)
    emit(0x3010)
    branch("bf", "fallback")
    emit(0x2F86)
    emit(0x4F22)
    emit(0x6853)
    literal(0, 0x80043A5C)
    emit(0x400B)
    emit(0x9)
    emit(0x8801)
    branch("bf", "done")
    emit(0x6182)
    literal(2, 0xA0270000)
    emit(0x3122)
    branch("bf", "done")
    literal(2, 0xA0400000 - 23)
    emit(0x3122)
    branch("bt", "done")
    literal(2, BASE + SEL_BITS)
    emit(0xE318)
    label("compare")
    emit(0x6414)
    emit(0x6524)
    emit(0x3450)
    branch("bf", "done")
    emit(0x4310)
    branch("bf", "compare")
    literal(1, BASE + SEL_BITS + 24)
    emit(0x2812)
    label("done")
    emit(0x4F26)
    emit(0x68F6)
    emit(0xB)
    emit(0x9)
    label("fallback")
    literal(0, 0x80043A5C)
    emit(0x402B)
    emit(0x9)
    return a.finish()


def context_code(
    table_len: int,
    duration_labels: tuple[int, int, int, int],
    *,
    layout: NativeLayout = DEFAULT_LAYOUT,
    field_offsets: bool = False,
) -> bytes:
    a = Assembler(BASE + layout.context_code)
    emit = a.op
    literal = a.lit
    branch = a.branch
    label = a.label
    emit(0x6043)
    emit(0x8800)
    branch("bt", "modeok")
    emit(0x8801)
    branch("bt", "modeok")
    emit(0x880A)
    branch("bt", "modeok")
    emit(0x880B)
    branch("bf", "fallback")
    label("modeok")
    emit(0x2558)
    branch("bt", "fallback")
    guard(a, table_len, "fallback", layout)
    branch("bra", "save")
    emit(0x9)
    label("fallback")
    literal(0, BASE + layout.wrapper)
    emit(0x402B)
    emit(0x9)
    label("save")
    for n in range(8, 15):
        emit(0x2F06 | n << 4)
    emit(0x4F22)
    emit(0x6843)
    emit(0x6953)
    emit(0x6A63)
    emit(0xB2A)
    literal(12, BASE + layout.context_directory)
    label("group")
    emit(0x60C2)  # caller address
    emit(0x2008)
    branch("bt", "notfound")
    emit(0x30B0)
    branch("bt", "group_found")
    emit(0x7C08)
    branch("bra", "group")
    emit(0x9)
    label("group_found")
    emit(0x85C2)  # begin byte offset
    emit(0x610D)
    emit(0x85C3)  # exclusive end byte offset
    emit(0x6B0D)
    literal(12, BASE + layout.context_records)
    emit(0x3BCC)  # r11 = exclusive end pointer
    emit(0x3C1C)  # r12 = first record
    label("record")
    emit(0x3CB2)  # cmp/hs r11,r12
    branch("bt", "notfound")
    emit(0x84C4)  # x
    emit(0x600C)
    literal(1, layout.cursor)
    emit(0x6210)
    emit(0x622C)
    emit(0x3020)
    branch("bf", "next")
    emit(0x84C5)  # bound
    emit(0x600C)
    emit(0x30A0)
    branch("bf", "next")
    emit(0x85C0)  # pattern offset at +0, unsigned halfword
    emit(0x610D)
    literal(0, BASE + layout.context_text)
    emit(0x310C)
    emit(0x6293)
    label("compare")
    emit(0x6014)
    emit(0x600C)
    emit(0x8802)
    branch("bt", "match")
    emit(0x8801)
    branch("bt", "digit")
    emit(0x8803)
    branch("bt", "uppercase")
    emit(0x8804)
    branch("bt", "space_run")
    emit(0x8805)
    branch("bt", "padding_run")
    emit(0x8806)
    branch("bt", "suffix")
    emit(0x6324)
    emit(0x633C)
    emit(0x3030)
    branch("bf", "next")
    emit(0x2008)
    branch("bf", "compare")
    branch("bra", "match")
    emit(0x9)
    label("digit")
    emit(0x6024)
    emit(0x600C)
    emit(0x8820)
    branch("bt", "compare")
    emit(0xE330)
    emit(0x3032)
    branch("bf", "next")
    emit(0xE339)
    emit(0x3036)
    branch("bt", "next")
    branch("bra", "compare")
    emit(0x9)
    label("uppercase")
    # Pattern byte 03 matches one uppercase ASCII variable letter only.
    emit(0x6024)
    emit(0x600C)
    emit(0xE341)
    emit(0x3032)
    branch("bf", "next")
    emit(0xE35A)
    emit(0x3036)
    branch("bt", "next")
    branch("bra", "compare")
    emit(0x9)
    # Pattern-only run opcodes compare the exact stock bytes; no relaxation
    # of padding or terminator semantics. Counts are unsigned and nonzero.
    label("space_run")
    emit(0x6314)
    emit(0x633C)
    emit(0x2338)
    branch("bt", "next")
    label("space_byte")
    emit(0x6024)
    emit(0x8820)
    branch("bf", "next")
    emit(0x4310)
    branch("bf", "space_byte")
    branch("bra", "compare")
    emit(0x9)
    label("padding_run")
    emit(0x6314)
    emit(0x633C)
    emit(0x2338)
    branch("bt", "next")
    label("padding_pair")
    emit(0x6024)
    emit(0x88F9)
    branch("bf", "next")
    emit(0x6024)
    emit(0x88C9)
    branch("bf", "next")
    emit(0x4310)
    branch("bf", "padding_pair")
    branch("bra", "compare")
    emit(0x9)
    # Terminal suffix link: big-endian pool-relative byte offset. The
    # compiler only links backward to an unlinked pattern token boundary.
    # The source pointer r2 and current record r12 remain untouched.
    label("suffix")
    emit(0x6014)  # mov.b @r1+,r0
    emit(0x600C)  # extu.b r0,r0
    emit(0x4018)  # shll8 r0
    emit(0x6314)  # mov.b @r1+,r3
    emit(0x633C)  # extu.b r3,r3
    emit(0x203B)  # or r3,r0
    literal(1, BASE + layout.context_text)
    emit(0x310C)  # add r0,r1
    branch("bra", "compare")
    emit(0x9)
    label("next")
    emit(0x7C0C)  # 12-byte context record
    branch("bra", "record")
    emit(0x9)
    label("notfound")
    emit(0x4F26)
    for n in reversed(range(8, 15)):
        emit(0x60F6 | n << 8)
    branch("bra", "fallback")
    emit(0x9)
    label("match")
    emit(0x6483)
    emit(0x6593)
    emit(0x66A3)
    literal(0, BASE + layout.wrapper)
    emit(0x400B)
    emit(0x9)
    emit(0x6E03)
    literal(1, layout.cursor)
    emit(0x6D11)
    emit(0x6DDD)
    emit(0x84C6)  # bit 7 marks a complete, audited date row
    emit(0xC880)
    branch("bt", "fields")
    literal(0, BASE + layout.date_code)
    emit(0x400B)
    emit(0x9)
    branch("bra", "done")
    emit(0x9)
    label("fields")
    emit(0x84C6)  # bit 6 marks a complete, audited duration row
    emit(0xC840)
    branch("bt", "ordinary_fields")
    branch("bra", "duration")
    emit(0x9)
    label("ordinary_fields")

    def draw_field(first: bool = True) -> None:
        st, en = (0x84C6, 0x84C7) if first else (0x84CA, 0x84CB)
        tag = "normal1" if first else "normal2"
        literal(1, layout.cursor)
        emit(st)
        if not first:
            emit(0xC97F)  # strip the secondary-field gap flag
        emit(0x2100)
        emit(0x6083)
        emit(0xCB01)
        emit(0x6403)
        literal(5, BASE + layout.space + 1)
        emit(en)
        emit(0x660C)
        literal(0, BASE + layout.wrapper)
        emit(0x400B)
        emit(0x9)
        literal(1, layout.cursor)
        emit(0x21D1)
        emit(st)
        if not first:
            emit(0xC97F)
        emit(0x640C)
        emit(0x6043)
        emit(0x4400)
        emit(0x4008)
        emit(0x340C)
        if first and field_offsets:
            emit(0x85C4)  # second string offset, zero for a single field
            emit(0x2008)
            branch("bf", "first_positioned")
            emit(0x84CB)  # single field's pixel inset, 0..126
            emit(0x340C)
            label("first_positioned")
        if not first:
            emit(st)
            emit(0xC880)
            branch("bt", "secondary_position")
            emit(0x7402)  # independent two-pixel gap, including inverse rows
            label("secondary_position")
        literal(1, layout.cursor + 1)
        emit(0x6510)
        emit(0x655C)
        emit(0x4508)
        emit(0x4500)
        emit(0x85C1 if first else 0x85C4)  # translated string offset
        emit(0x660D)
        literal(0, BASE + layout.context_text)
        emit(0x360C)
        emit(0xE700)
        emit(0x6083)
        emit(0xC808)
        branch("bt", tag)
        emit(0xE701)
        label(tag)
        literal(0, layout.print_entry)
        emit(0x400B)
        emit(0x9)

    draw_field()
    emit(0x85C4)
    emit(0x2008)
    branch("bt", "done")
    draw_field(False)
    label("done")
    emit(0x60E3)
    emit(0x4F26)
    for n in reversed(range(8, 15)):
        emit(0x60F6 | n << 8)
    emit(0xB)
    emit(0x9)
    # A duration rule has already matched every byte of a complete 21-cell
    # row, including brackets and the NUL. Its digit wildcard also accepts
    # spaces for historical rules, so reject internal spaces before drawing.
    # Restrict to the normal sampling-result row, not configuration names.
    label("duration")
    emit(0x60D3)
    emit(0x600C)  # post-draw cursor may have advanced horizontally
    emit(0x8804)  # native cursor row 4
    branch("bf", "done")
    emit(0x6083)
    emit(0x8801)  # only the observed normal grid mode
    branch("bf", "done")
    emit(0x6A93)  # r10 = source
    emit(0xEB00)  # r11 = destination x
    label("duration_padding")
    emit(0x60A4)
    emit(0x8820)
    branch("bf", "duration_body")
    emit(0x7B06)
    branch("bra", "duration_padding")
    emit(0x9)
    label("duration_body")
    emit(0x7AFF)  # point at opening bracket
    emit(0x61A3)
    emit(0xE260)
    emit(0xEC00)  # r12 = unit count; record pointer is no longer needed
    label("duration_validate")
    emit(0x6014)
    emit(0x2008)
    branch("bt", "duration_clear")
    emit(0x8820)
    branch("bt", "done")
    emit(0x3026)  # only d/h/m/s exceed 0x60 in the matched grammar
    branch("bf", "duration_validate")
    emit(0x7BFD)  # eight-pixel CJK cell plus one blank pixel, replacing six
    emit(0x7C01)
    branch("bra", "duration_validate")
    emit(0x9)
    label("duration_clear")
    emit(0x4B11)  # cmp/pz r11: defensive width guard
    branch("bf", "done")
    # Prefer two blank pixels before every unit. Tight rows fall back to
    # one; never sacrifice a digit, bracket, or fractional precision.
    emit(0x3BC2)  # cmp/hs r12,r11: extra padding fits all unit gaps
    branch("bf", "duration_compact")
    emit(0x3BC8)  # sub r12,r11
    emit(0xEC02)
    branch("bra", "duration_position")
    emit(0x9)
    label("duration_compact")
    emit(0xEC01)
    label("duration_position")
    literal(1, layout.cursor)
    emit(0xE000)
    emit(0x2100)  # clear from the beginning of the duration row
    emit(0xE401)
    literal(5, BASE + layout.space + 1)
    emit(0xE615)
    literal(0, BASE + layout.wrapper)
    emit(0x400B)
    emit(0x9)
    literal(1, layout.cursor)
    emit(0x21D1)
    emit(0x7FFC)  # private NUL-terminated native character buffer
    emit(0xE000)
    emit(0x80F1)
    label("duration_character")
    emit(0x60A4)
    emit(0x2008)
    branch("bt", "duration_end")
    for unit in b"dhms":
        emit(0x8800 | unit)
        branch("bt", f"duration_unit_{unit}")
    emit(0x80F0)
    emit(0x66F3)
    emit(0xE906)
    branch("bra", "duration_print")
    emit(0x9)
    for unit, address in zip(b"dhms", duration_labels, strict=True):
        label(f"duration_unit_{unit}")
        literal(6, address)
        emit(0x3BCC)  # independent blank columns before each unit
        branch("bra", "duration_print")
        emit(0xE908)  # delay slot sets the Chinese glyph advance
    label("duration_print")
    emit(0x64B3)
    emit(0xE520)
    literal(0, layout.print_entry)
    emit(0x400B)
    emit(0xE700)
    emit(0x3B9C)
    branch("bra", "duration_character")
    emit(0x9)
    label("duration_end")
    emit(0x7F04)
    branch("bra", "done")
    emit(0x9)
    result = a.finish()
    if len(result) > CONTEXT_RECORDS - CONTEXT_CODE:
        raise ValueError("Context renderer exceeds its slot")
    return result


# Verified prologues of the two older Print implementations. Both use
# position-independent instructions in exactly the displaced twelve bytes.
SH3_PRINT_PREFIX = bytes.fromhex("2fe62fd66e432fc66d632fb6")
LEGACY_PRINT_PREFIX = bytes.fromhex("2fb62fc62fd64f227fec2668")


def pixel_label_code(
    table_len: int,
    callers: tuple[int, ...],
    table: bytes,
    *,
    layout: NativeLayout = DEFAULT_LAYOUT,
    code_offset: int = PIXEL_LABEL_CODE,
    table_offset: int = PIXEL_LABEL_TABLE,
) -> bytes:
    """Substitute exact labels at audited pixel-print call sites, then use PRINT.

    The entry trampoline replaces six callee-save pushes, reproduced here.
    The original PRINT body and its return address are otherwise untouched.
    The original source pointer is changed only for an exact caller, screen
    coordinate, mode, and complete NUL-terminated label in Chinese mode.
    """
    a = Assembler(BASE + code_offset)
    emit = a.op
    literal = a.lit
    branch = a.branch
    label = a.label
    for n in range(8, 14):
        emit(0x2F06 | n << 4)
    emit(0x2778)  # tst r7,r7: only native normal pixel-print mode
    branch("bf", "resume")
    emit(0x082A)  # sts pr,r8
    for caller in callers:
        literal(0, caller)
        emit(0x3080)
        branch("bt", "guard")
    branch("bra", "resume")
    emit(0x9)
    label("guard")
    guard(a, table_len, "resume", layout)
    literal(9, BASE + table_offset)
    label("row")
    emit(0x6092)  # caller
    emit(0x2008)
    branch("bt", "resume")
    emit(0x3080)
    branch("bf", "next")
    emit(0x8494)  # match x (uint8)
    emit(0x600C)
    emit(0x3040)
    branch("bf", "next")
    emit(0x8495)  # match y (uint8)
    emit(0x600C)
    emit(0x3050)
    branch("bf", "next")
    emit(0x2668)  # null source cannot match
    branch("bt", "resume")
    emit(0x5B92)  # original string
    emit(0x6A63)  # input string
    label("compare")
    emit(0x60B4)
    emit(0x61A4)
    emit(0x3010)
    branch("bf", "next")
    emit(0x2008)
    branch("bf", "compare")
    emit(0x8496)  # aligned destination x (uint8)
    emit(0x640C)
    emit(0x5693)  # replacement string, passed directly to PRINT
    branch("bra", "resume")
    emit(0x9)
    label("next")
    emit(0x7910)
    branch("bra", "row")
    emit(0x9)
    label("resume")
    if layout.source_register in (11, 13):
        # The temporary register saves above match modern Print exactly.
        # For older Print, undo them and execute its own prologue, preserving
        # the native stack layout, source register and initial null test.
        for n in range(13, 7, -1):
            emit(0x60F6 | (n << 8))
        prefix = SH3_PRINT_PREFIX if layout.source_register == 13 else LEGACY_PRINT_PREFIX
        for (word,) in struct.iter_unpack(">H", prefix):
            emit(word)
    literal(0, layout.print_entry + 12)
    emit(0x402B)
    emit(0x9)
    code = a.finish()
    offset = table_offset - code_offset
    if len(code) > offset or len(table) > 0x220:
        raise ValueError("Pixel label renderer exceeds its slot")
    return code.ljust(offset, b"\xff") + table


def date_code(labels: tuple[int, int, int, int], *, layout: NativeLayout = DEFAULT_LAYOUT) -> bytes:
    """Reorder a matched date row without modifying the original text buffer.

    The context dispatcher owns the saved registers. r8 is native mode, r9
    the original string, r12 the matched record and r13 the saved grid cursor.
    ASCII digit segments live on the stack; Chinese labels are immutable pool
    strings, so the scoped glyph renderer does not accept RAM Chinese tokens.
    """
    a = Assembler(BASE + layout.date_code)
    emit, literal, branch, label = a.op, a.lit, a.branch, a.label
    # Do not reformat partially entered or space-padded dates.
    emit(0xE130)
    emit(0xE239)
    for index in (4, 5, 7, 8, 10, 11, 12, 13):
        emit(0x8490 | index)
        emit(0x600C)
        emit(0x3012)  # cmp/hs r1,r0
        branch("bf", "invalid")
        emit(0x3026)  # cmp/hi r2,r0
        branch("bt", "invalid")
    branch("bra", "valid")
    emit(0x9)
    label("invalid")
    emit(0xB)
    emit(0x9)
    label("valid")
    emit(0x4F22)
    emit(0x7FF8)  # eight-byte temporary digit string
    literal(1, layout.cursor)
    emit(0xE004)
    emit(0x2100)
    emit(0x6083)
    emit(0xCB01)
    emit(0x6403)
    literal(5, BASE + layout.space + 1)
    emit(0xE615)
    literal(0, BASE + layout.wrapper)
    emit(0x400B)
    emit(0x9)
    literal(1, layout.cursor)
    emit(0x21D1)
    literal(1, layout.cursor + 1)
    emit(0x6A10)
    emit(0x6AAC)
    emit(0x4A08)
    emit(0x4A00)
    emit(0xEB00)
    emit(0x6083)
    emit(0xC808)
    branch("bt", "normal")
    emit(0xEB01)
    label("normal")

    def print_at(x: int) -> None:
        emit(0xE400 | x)
        emit(0x65A3)
        emit(0x67B3)
        literal(0, layout.print_entry)
        emit(0x400B)
        emit(0x9)

    for x, start, count, suffix in ((24, 10, 4, 0), (56, 4, 2, 1), (76, 7, 2, 2)):
        for i in range(count):
            emit(0x8490 | (start + i))
            emit(0x80F0 | i)
        emit(0xE000)
        emit(0x80F0 | count)
        emit(0x66F3)
        print_at(x)
        literal(6, labels[suffix])
        print_at(x + count * 6)
    emit(0x85C1)
    emit(0x660D)
    literal(0, BASE + layout.context_text)
    emit(0x360C)
    print_at(102)
    literal(6, labels[3])
    print_at(118)
    emit(0x7F08)
    emit(0x4F26)
    emit(0xB)
    emit(0x9)
    return a.finish()


def raw_menu_code(table_len: int, table: bytes) -> bytes:
    """Redirect exact ROM icon pointers only when the Chinese locale is active.

    Hook after the original slot-range check, before the native 24-byte copy.
    r1/r5 hold the source; r4 is the slot number. Preserve r0/r3 and replay the
    five displaced instructions, including the original RAM base literal.
    Unlisted pointers and every non-Chinese language use the stock bitmap.
    """
    a = Assembler(BASE + RAW_MENU_CODE)
    emit, literal, branch, label = a.op, a.lit, a.branch, a.label
    emit(0x2F06)  # mov.l r0,@-r15
    emit(0x2F36)
    literal(2, BASE + RAW_MENU_TABLE)
    label("lookup")
    emit(0x6022)
    emit(0x2008)
    branch("bt", "native")
    emit(0x3050)
    branch("bt", "candidate")
    emit(0x721C)
    branch("bra", "lookup")
    emit(0x9)
    label("candidate")
    guard(a, table_len, "native")
    emit(0x7204)
    emit(0x6123)
    branch("bra", "resume")
    emit(0x9)
    label("native")
    emit(0x6153)
    label("resume")
    emit(0x63F6)
    emit(0x60F6)
    for word in (0x6643, 0x4600, 0x364C, 0x4608):
        emit(word)
    literal(2, 0x8008775C)
    emit(0x422B)
    literal(2, 0x88010180)  # original mov.l in the JMP delay slot
    code = a.finish()
    offset = RAW_MENU_TABLE - RAW_MENU_CODE
    if len(code) > offset or len(table) > 0x400:
        raise ValueError("Raw menu renderer exceeds its slot")
    return code.ljust(offset, b"\xff") + table
