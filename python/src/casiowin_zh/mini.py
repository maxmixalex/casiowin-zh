# SPDX-License-Identifier: GPL-3.0-only
"""Audited E-CON3 mini-print labels and native scrolling help translations."""

import struct
from dataclasses import dataclass
from pathlib import Path

from casiowin_zh.assembler import Assembler
from casiowin_zh.catalog import (
    Glyph,
    context_text_width,
    encode_text,
    load_object,
    object_dict,
    text_value,
)
from casiowin_zh.native import sha256
from casiowin_zh.renderer import BASE, DEFAULT_LAYOUT, NativeLayout, guard

MINI_PRINT = 0x14C438
MINI_CODE = 0x224600
MINI_LIMIT = 0x300
MINI_MAGIC = b"ZHM5"
MINI_DETACHED_MAGIC = b"ZHM6"
MINI_DETACHED_HEADER = 16
MINI_TRAILER_LIMIT = 0x3000
MINI_LABEL = struct.Struct(">IIBBBBH2x")
# SH3 Mini returns the original next pixel column. These values are from
# the stock font routine for the exact source/coordinate rows, independently
# replayed on every SH3 sample. No unreviewed label may use this table.
SH3_FIXED_RETURN = {
    0x1F9ED8: 128,
    0x1F3FD0: 113,
    0x1F3E1C: 124,
    0x1F3E98: 85,
    0x1DD1F8: 108,
    0x1DD210: 92,
    0x1DD220: 34,
    0x1DD22C: 40,
    0x1DD23C: 48,
    0x1DD248: 83,
    0x1DD250: 42,
}
HELP_GROUP = struct.Struct(">IHH")
HELP_LINE = struct.Struct(">HH")
HELP_CALLERS = (0x801A6866, 0x801A68B0, 0x801A693E)
HELP_PADDING_CALLER = 0x801A6970
HELP_END_CONTINUATION = 0x801A697A
HELP_OFFSETS = frozenset(
    {
        0x1DCA64,
        0x1F2D98,
        0x1F2E99,
        0x1F3039,
        0x1F314A,
        0x1F41BC,
        0x1F8340,
        0x1F87F5,
        0x1F8B98,
        0x1F8CF1,
        0x1F9185,
        0x1F92F9,
        0x1F9489,
        0x1F9535,
    }
)
# In the audited configuration preview, the native routine selects the
# sensor ID at caller SP+44, copies its display name to SP+52 and passes
# that buffer to PrintMini. Custom probes use IDs 2001..2099, never these IDs.
PREVIEW_SENSOR_CALLER = 0x800CE898
PREVIEW_INTERVAL_CALLER = 0x800CE900
PREVIEW_INTERVAL_UNITS = ((b"sec\0", "秒"), (b"min\0", "分钟"), (b"\xe6Ksec\0", "微秒"))
# Native SH3 suffix selectors 1..6, original Mini pixel advances. The
# other selectors (time and Hz) are intentionally retained as stock text.
SH3_INTERVAL_UNITS = (
    (b"\xe6Ksec\0", "微秒", 17),
    (b"msec\0", "毫秒", 18),
    (b"sec\0", "秒", 12),
    (b"min\0", "分钟", 13),
    (b"hr\0", "小时", 9),
    (b"d\0", "天", 4),
)
SH3_INTERVAL_CODE = 0x400
SH3_INTERVAL_LIMIT = 0x400
PREVIEW_SENSOR_OFFSETS = {
    0: 0x1DD234,
    2: 0x1F56A0,
    7: 0x1F5700,
    8: 0x1F5730,
    9: 0x1F5760,
    11: 0x1F59A0,
    12: 0x1F5A00,
    13: 0x1F5AC0,
    14: 0x1F5A90,
    15: 0x1F5BB0,
    16: 0x1F5BE0,
    17: 0x1F5C10,
    18: 0x1F5C40,
    19: 0x1F5C70,
    20: 0x1F5CA0,
    21: 0x1F5CD0,
    22: 0x1F5D00,
    23: 0x1F5DC0,
    24: 0x1F5D90,
    26: 0x1F5F70,
    27: 0x1F6390,
    28: 0x1F6000,
    29: 0x1F5FD0,
    30: 0x1F6240,
    31: 0x1F61E0,
    32: 0x1F62D0,
    33: 0x1F6450,
    41: 0x1F5D30,
    43: 0x1F5DF0,
    52: 0x1F5B20,
    53: 0x1F5AF0,
    58: 0x1F5F10,
    59: 0x1F5E80,
    60: 0x1F5EB0,
    61: 0x1F5E50,
    62: 0x1F5EE0,
    63: 0x1F5F40,
    73: 0x1F6330,
    74: 0x1F6300,
    75: 0x1F6360,
    76: 0x1F63F0,
    77: 0x1F6420,
    79: 0x1F5B50,
    83: 0x1F6090,
    84: 0x1F6180,
    85: 0x1F61B0,
    89: 0x1F6270,
    90: 0x1F59D0,
    91: 0x1F5A30,
    92: 0x1F6060,
    93: 0x1F6030,
    111: 0x1F5850,
    300: 0x1F64E0,
    301: 0x1F6510,
    302: 0x1F6570,
    303: 0x1F65A0,
    304: 0x1F65D0,
    305: 0x1F6600,
    306: 0x1F6630,
    307: 0x1F6660,
    308: 0x1F66C0,
    309: 0x1F66F0,
    310: 0x1F6720,
    311: 0x1F6750,
    312: 0x1F6780,
    313: 0x1F67E0,
    314: 0x1F6810,
    315: 0x1F6840,
    316: 0x1F68A0,
    317: 0x1F68D0,
    318: 0x1F6960,
    319: 0x1F6990,
    320: 0x1F69C0,
    321: 0x1F6900,
    322: 0x1F6A20,
    323: 0x1F6A50,
    324: 0x1F6A80,
    325: 0x1F6AB0,
    326: 0x1F6AE0,
    327: 0x1F6B10,
    328: 0x1F6B70,
    329: 0x1F6BA0,
    330: 0x1F6C00,
    331: 0x1F6C30,
    332: 0x1F6C90,
    333: 0x1F6C60,
    334: 0x1F6CF0,
    335: 0x1F6D20,
    336: 0x1F6D50,
    337: 0x1F6D80,
    338: 0x1F6DE0,
    339: 0x1F6E10,
    340: 0x1F6E40,
    341: 0x1F6E70,
    342: 0x1F6EA0,
    343: 0x1F6F00,
    344: 0x1F6F30,
    345: 0x1F6F60,
    346: 0x1F6F90,
    347: 0x1F6FC0,
    348: 0x1F6FF0,
    349: 0x1F7020,
    350: 0x1F7080,
    351: 0x1F70B0,
    352: 0x1F70E0,
    353: 0x1F7110,
    354: 0x1F7140,
}
MINI_LABEL_SITES = frozenset(
    {
        (0x801BF39E, 0x1F9ED8),
        (0x801AEF1C, 0x1F3FD0),
        (0x801AEF26, 0x1F3E1C),
        (0x801AEF30, 0x1F3E98),
        (0x800CE80E, 0x1DD1F8),
        (0x800CE80E, 0x1DD210),
        (0x800CE81A, 0x1DD220),
        (0x800CE842, 0x1DD22C),
        (0x800CE8A2, 0x1DD23C),
        (0x800CE900, 0x1DD248),
        (0x800CE90A, 0x1DD250),
        *((PREVIEW_SENSOR_CALLER, offset) for offset in PREVIEW_SENSOR_OFFSETS.values()),
    }
)


@dataclass(frozen=True)
class MiniLayout:
    """Audited native wrapper and viewer call addresses."""

    entry: int = MINI_PRINT
    code: int = MINI_CODE
    help_callers: tuple[int, int, int] = HELP_CALLERS
    padding_caller: int = HELP_PADDING_CALLER
    end_continuation: int = HELP_END_CONTINUATION
    sensor_caller: int = PREVIEW_SENSOR_CALLER
    interval_caller: int = PREVIEW_INTERVAL_CALLER
    legacy_viewer: bool = False
    sensor_buffer_offset: int = 52
    code_limit: int = MINI_LIMIT
    sh3: bool = False
    sensor_padded: bool = False
    interval_buffer_offset: int = 0
    interval_formatter: int = 0


DEFAULT_MINI_LAYOUT = MiniLayout()


@dataclass(frozen=True)
class Sh3SensorLabel:
    caller: int
    source: int
    selector: int
    translation: str
    return_column: int
    formatter: int
    copy_formatter: int = 0


@dataclass(frozen=True)
class MiniSelection:
    """Verified target addresses and optional independently reviewed documents."""

    labels: dict[tuple[int, int], tuple[int, int]]
    documents: dict[int, tuple[int, dict[str, object]]]
    sh3_sensors: tuple[Sh3SensorLabel, ...] = ()


def legacy_sensor_records(rom: bytes) -> dict[int, int]:
    """Find the audited E-CON2 range records used by the Mini preview.

    The earlier conductivity labels use different spacing and units. Gate
    and Pulley also occur in a second table. Require a unique complete block,
    including its neighbor for the duplicate pair, before binding by ID.
    """
    result: dict[int, int] = {}
    for prefix, ids, count, digest in (
        (
            b"Conductivity\0",
            (15, 16, 17, 18, 19, 20),
            7,
            "67c95b472d5c6a1c9336afad9208fcb454c861e8f738875a1bd7597f2c456f0b",
        ),
        (
            b"Photogate\0",
            (30, 89),
            4,
            "62d7a91e8470103696305f1ef3a2f200dcca19cba1e93b6066492a3180e3ecde",
        ),
    ):
        size = 48 * count
        matches = []
        start = 0x10000 - 1
        while (start := rom.find(prefix, start + 1, 0x250000)) >= 0:
            if (
                start % 4 == 0
                and start + size <= 0x250000
                and sha256(rom[start : start + size]) == digest
            ):
                matches.append(start)
        if len(matches) == 1:
            for i, sensor in enumerate(ids, 1):
                offset = matches[0] + 48 * i
                if struct.unpack_from(">H", rom, offset + 28)[0] != sensor:
                    raise ValueError("Legacy preview sensor ID differs")
                result[sensor] = offset
    return result


def preview_interval_translation(source: bytes) -> str | None:
    """Mirror the bounded numeric prefix and complete unit match in the native hook."""
    for suffix, translation in PREVIEW_INTERVAL_UNITS:
        if source.endswith(suffix):
            number = source[: -len(suffix)]
            if (
                1 <= len(number) <= 7
                and 48 <= number[0] <= 57
                and all(48 <= byte <= 57 or byte == 46 for byte in number)
            ):
                return translation
    return None


def native_help_lines(source: bytes) -> list[tuple[int, int, bytes]]:
    """Return (logical line, source end index, rendered source bytes).

    The native viewer splits at a pipe or after 30 bytes. The delimiter itself
    is consumed; an exact-width line followed by a pipe creates a blank row.
    The last partial line is terminated by NUL, at index len(source).
    """
    result: list[tuple[int, int, bytes]] = []
    logical = begin = 0
    for index, value in enumerate(source):
        if value == 0x7C:
            result.append((logical, index, source[begin:index]))
            logical += 1
            begin = index + 1
        elif index - begin + 1 == 30:
            result.append((logical, index, source[begin : index + 1]))
            begin = index + 1
    result.append((logical, len(source), source[begin:]))
    return result


def sh3_help_renderer(
    table_len: int,
    trailer_base: int,
    group_base: int,
    line_base: int,
    text_base: int,
    line_bytes: int,
    *,
    layout: MiniLayout,
    native: NativeLayout,
    interval_rows: tuple[tuple[bytes, int, bytes, int, int], ...] = (),
    index_address: int = 0,
    index_tag: tuple[int, ...] = (),
) -> bytes:
    """Render the audited SH3 viewer's original source line and row state.

    Fixed labels use exact caller/source/coordinate matching; every
    unrelated Mini call executes the displaced native wrapper. The document and line index are at caller SP+28 and SP+8;
    the native scratch line buffer is at SP+56. The viewer's own parser,
    scroll state and keys are unchanged.
    """
    a = Assembler(BASE + layout.code)
    emit, literal, branch, label = a.op, a.lit, a.branch, a.label
    for word in (0x2F46, 0x2F56, 0x2F76, 0x6073, 0x8810):
        emit(word)
    branch("bf", "fallback")
    guard(a, table_len, "fallback", native)
    emit(0x6133)
    literal(0, trailer_base)
    emit(0x310C)
    emit(0x6012)
    literal(2, int.from_bytes(MINI_DETACHED_MAGIC if index_address else MINI_MAGIC, "big"))
    emit(0x3020)
    branch("bf", "fallback")
    emit(0x5011)
    literal(2, table_len - trailer_base)
    emit(0x3020)
    branch("bf", "fallback")
    for i, tag in enumerate(index_tag):
        emit(0x5012 + i)
        literal(2, tag)
        emit(0x3020)
        branch("bf", "fallback")
    emit(0x022A)  # native PR
    for caller in (*layout.help_callers, layout.padding_caller):
        literal(0, caller)
        emit(0x3200)
        branch("bt", "help")
    branch("bra", "fixed_labels")
    emit(0x0009)
    label("fallback")
    # Restore native arguments, then reproduce the complete SH3 wrapper's
    # stack setup and call the original Mini core, not the overwritten entry.
    for word in (0x67F6, 0x65F6, 0x64F6, 0x4F22, 0x6373, 0x7FFC, 0x2F72, 0x2F76):
        emit(word)
    literal(0, BASE + layout.entry + 22)
    for word in (0x400B, 0xE7FF, 0x7F08, 0x4F26, 0x000B, 0x0009):
        emit(word)
    label("help")
    emit(0x2448)  # native x=0
    branch("bf", "fallback")
    emit(0x4D15)
    branch("bf", "fallback")
    emit(0xE009)
    emit(0x3D06)
    branch("bt", "fallback")
    emit(0x60F3)
    emit(0x7044)  # original SP+56 after three saved arguments
    emit(0x3600)
    branch("bf", "fallback")
    emit(0x54FA)  # immutable document pointer at original SP+28
    if index_address:
        literal(1, group_base)
        literal(3, line_base)
    else:
        emit(0x6133)
        literal(0, group_base)
        emit(0x310C)
        literal(0, line_base)
        emit(0x330C)
    label("group")
    emit(0x3132)
    branch("bt", "fallback")
    emit(0x6012)
    emit(0x2008)
    branch("bt", "fallback")
    emit(0x3040)
    branch("bt", "found")
    emit(0x7108)
    branch("bra", "group")
    emit(0x0009)
    label("found")
    emit(0xE400)
    emit(0xE009)
    emit(0x3D00)
    branch("bt", "ninth")
    # Native fallback rows also use the eight-pixel spacing.
    emit(0x65D3)
    emit(0x4508)
    emit(0x4500)
    emit(0x75F9)
    emit(0x1F51)
    literal(0, layout.padding_caller)
    emit(0x3200)
    branch("bt", "fallback")
    emit(0x57F5)  # source line end index at original SP+8
    literal(0, layout.help_callers[-1])
    emit(0x3200)
    branch("bf", "index")
    emit(0xE7FF)
    emit(0x677D)
    label("index")
    emit(0x8512)
    emit(0x620D)
    emit(0x8513)
    emit(0x630D)
    literal(0, line_bytes)
    emit(0x3306)
    branch("bt", "miss")
    emit(0x3322)  # end >= begin; reject malformed group bounds
    branch("bf", "miss")
    emit(0x6023)
    emit(0x203B)
    emit(0xC803)
    branch("bf", "miss")
    if index_address:
        literal(1, line_base)
    else:
        literal(1, native.active)
        emit(0x6112)
        literal(0, line_base)
        emit(0x310C)
    emit(0x321C)
    emit(0x331C)
    label("line")
    emit(0x3232)
    branch("bt", "miss")
    emit(0x6021)
    emit(0x600D)
    emit(0x3070)
    branch("bt", "line_found")
    emit(0x7204)
    branch("bra", "line")
    emit(0x0009)
    label("line_found")
    emit(0x8521)
    emit(0x600D)
    emit(0x75FF)
    label("draw")
    literal(2, table_len - text_base)
    emit(0x3022)
    branch("bt", "miss")
    literal(1, native.active)
    emit(0x6112)
    literal(2, text_base)
    emit(0x312C)
    emit(0x301C)
    emit(0x6103)
    literal(2, native.active)
    emit(0x6222)
    literal(0, table_len)
    emit(0x320C)
    emit(0x6313)
    label("terminator")
    emit(0x3322)
    branch("bt", "miss")
    emit(0x6034)
    emit(0x2008)
    branch("bf", "terminator")
    emit(0x6613)
    emit(0x7F0C)
    literal(0, native.print_entry)
    emit(0x402B)
    emit(0xE700)
    label("ninth")
    # On a hidden content row, return after the original EOF assignment;
    # this lets DOWN expose the row. Padding follows the original EOF path.
    literal(0, layout.padding_caller)
    emit(0x3200)
    branch("bt", "skip")
    literal(0, layout.end_continuation)
    emit(0x402A)
    label("skip")
    emit(0x7F0C)
    emit(0x000B)
    emit(0x0009)
    label("miss")
    branch("bra", "fallback")
    emit(0x0009)
    label("fixed_labels")
    # R1 still points at the validated trailer; R2 is native PR and R3
    # the active resource. Static labels must retain the original ROM pointer.
    if interval_rows:
        literal(0, layout.interval_caller)
        emit(0x3200)
        branch("bf", "ordinary_labels")
        emit(0xE037)
        emit(0x3040)
        branch("bf", "ordinary_labels")
        emit(0xE022)
        emit(0x3050)
        branch("bf", "ordinary_labels")
        emit(0x60F3)
        emit(0x7000 | (12 + layout.interval_buffer_offset))
        emit(0x3060)
        branch("bf", "ordinary_labels")
        literal(0, BASE + layout.code + SH3_INTERVAL_CODE)
        emit(0x402B)
        emit(0x0009)
        label("ordinary_labels")
    if index_address:
        literal(1, index_address)
    else:
        emit(0x7108)
    if layout.sensor_caller:
        literal(0, layout.sensor_caller)
        emit(0x3200)
        branch("bf", "fixed_lookup")
        branch("bra", "sensor_lookup")
        emit(0x0009)
    label("fixed_lookup")
    emit(0x6763)
    if index_address:
        literal(3, group_base)
    else:
        literal(0, group_base)
        emit(0x330C)
    label("label_record")
    emit(0x3132)
    branch("bt", "label_miss")
    emit(0x6012)
    emit(0x2008)
    branch("bt", "label_miss")
    emit(0x3200)
    branch("bf", "label_next")
    emit(0x5011)
    emit(0x3070)
    branch("bf", "label_next")
    emit(0x8418)
    emit(0x600C)
    emit(0x3040)
    branch("bf", "label_next")
    emit(0x8419)
    emit(0x600C)
    emit(0x3050)
    branch("bf", "label_next")
    emit(0x841A)
    emit(0x640C)
    emit(0x841B)
    emit(0x650C)
    emit(0x841F)  # audited original Mini return column in the unused byte
    emit(0x670C)
    emit(0x8516)
    emit(0x600D)
    branch("bra", "fixed_draw")
    emit(0x0009)
    label("label_next")
    emit(0x7110)
    branch("bra", "label_record")
    emit(0x0009)
    label("label_miss")
    branch("bra", "fallback")
    emit(0x0009)
    label("fixed_draw")
    literal(2, table_len - text_base)
    emit(0x3022)
    branch("bt", "label_miss")
    literal(1, native.active)
    emit(0x6112)
    literal(2, text_base)
    emit(0x312C)
    emit(0x301C)
    emit(0x6103)
    literal(2, native.active)
    emit(0x6222)
    literal(0, table_len)
    emit(0x320C)
    emit(0x6313)
    label("fixed_terminator")
    emit(0x3322)
    branch("bt", "label_miss")
    emit(0x6034)
    emit(0x2008)
    branch("bf", "fixed_terminator")
    emit(0x6613)
    emit(0x7F0C)
    # Pixel Print and the original Mini have different advances. Keep the
    # stock return in a private stack word and preserve the native PR.
    emit(0x2F76)
    emit(0x4F22)
    literal(0, native.print_entry)
    emit(0x400B)
    emit(0xE700)
    emit(0x4F26)
    emit(0x60F6)
    emit(0x000B)
    emit(0x0009)
    if layout.sensor_caller:
        label("sensor_lookup")
        # The native preview copies a maximum of ten bytes to SP+28 on
        # both SH3 frames. Guard the original coordinates, buffer and ID.
        emit(0xE037)
        emit(0x3040)
        branch("bf", "sensor_miss")
        emit(0xE01A)
        emit(0x3050)
        branch("bf", "sensor_miss")
        emit(0x60F3)
        emit(0x7028)
        emit(0x3060)
        branch("bf", "sensor_miss")
        emit(0x50F4)  # native SP+4 (enabled sensor flag)
        emit(0x2008)
        branch("bf", "sensor_enabled")
        emit(0xE700)
        branch("bra", "sensor_id_ready")
        emit(0x0009)
        label("sensor_enabled")
        emit(0x57F3)  # native SP+0 (selected sensor ID)
        emit(0x2778)
        branch("bt", "sensor_miss")
        label("sensor_id_ready")
        if index_address:
            literal(3, group_base)
        else:
            literal(0, group_base)
            emit(0x330C)
        label("sensor_record")
        emit(0x3132)
        branch("bt", "sensor_miss")
        emit(0x6012)
        emit(0x2008)
        branch("bt", "sensor_miss")
        emit(0x3200)
        branch("bf", "sensor_next")
        emit(0x841E)
        emit(0x600C)
        emit(0x3070)
        branch("bf", "sensor_next")
        emit(0x5511)  # audited original ROM name, not the subtype label
        literal(0, BASE + 0x10000)
        emit(0x3502)
        branch("bf", "sensor_miss")
        literal(0, BASE + 0x250000 - 21)
        emit(0x3506)
        branch("bt", "sensor_miss")
        emit(0x6363)
        emit(0xE40A)
        label("sensor_bytes")
        emit(0x6054)
        if layout.sensor_padded:
            emit(0x2008)
            branch("bt", "sensor_pad")
        emit(0x6234)
        emit(0x3020)
        branch("bf", "sensor_miss")
        emit(0x2008)
        branch("bt", "sensor_match")
        if layout.sensor_padded:
            # The reviewed CO2/O2 token takes two bytes but one native
            # character cell. The later formatter pads by character count.
            emit(0x88E5)
            branch("bf", "sensor_count")
            emit(0x6054)
            emit(0x6234)
            emit(0x3020)
            branch("bf", "sensor_miss")
            emit(0x88CF)
            branch("bf", "sensor_miss")
            label("sensor_count")
        emit(0x4410)
        branch("bf", "sensor_bytes")
        if layout.sensor_padded:
            branch("bra", "sensor_end")
            emit(0x0009)
            label("sensor_pad")
            emit(0x6034)
            emit(0x8820)
            branch("bf", "sensor_miss")
            emit(0x4410)
            branch("bf", "sensor_pad")
        label("sensor_end")
        emit(0x6030)
        emit(0x2008)
        branch("bf", "sensor_miss")
        label("sensor_match")
        emit(0x841A)
        emit(0x640C)
        emit(0x841B)
        emit(0x650C)
        emit(0x841F)
        emit(0x670C)
        emit(0x8516)
        emit(0x600D)
        branch("bra", "fixed_draw")
        emit(0x0009)
        label("sensor_next")
        emit(0x7110)
        branch("bra", "sensor_record")
        emit(0x0009)
        label("sensor_miss")
        branch("bra", "fallback")
        emit(0x0009)
    code = a.finish()
    if len(code) > SH3_INTERVAL_CODE:
        raise ValueError("SH3 help renderer exceeds its code slot")
    if interval_rows:
        helper = sh3_interval_renderer(
            interval_rows, layout=layout, native=native, fallback=a.labels["fallback"]
        )
        code = code.ljust(SH3_INTERVAL_CODE, b"\xff") + helper
    if len(code) > layout.code_limit:
        raise ValueError("SH3 Mini renderer exceeds its code slot")
    return code


def sh3_interval_renderer(
    rows: tuple[tuple[bytes, int, bytes, int, int], ...],
    *,
    layout: MiniLayout,
    native: NativeLayout,
    fallback: int,
) -> bytes:
    """Draw stock digits first; replace only the exact native time suffix.

    The caller, mode, coordinates, active trailer and exact stack-buffer
    identity were checked by the Mini dispatcher. Never modify that buffer.
    The native return is preserved, and a changed stock advance falls back
    after the original render, before any pixel replacement.
    """
    a = Assembler(BASE + layout.code + SH3_INTERVAL_CODE)
    emit, literal, branch, label = a.op, a.lit, a.branch, a.label
    for n in range(8, 15):
        emit(0x2F06 | n << 4)
    emit(0x4F22)
    branch("bra", "scan_start")
    emit(0x0009)
    label("miss")
    emit(0x4F26)
    for n in reversed(range(8, 15)):
        emit(0x60F6 | n << 8)
    literal(0, fallback)
    emit(0x402B)
    emit(0x0009)
    label("scan_start")
    emit(0x6863)  # source scan pointer
    emit(0xE900)  # numeric length
    emit(0xEA00)  # one decimal point at most
    emit(0xEB00)  # last character was a digit
    label("scan")
    emit(0x6080)
    emit(0x600C)
    emit(0x6103)
    emit(0x70D0)
    emit(0xE209)
    emit(0x3026)
    branch("bf", "digit")
    emit(0x6013)
    emit(0x882E)
    branch("bf", "suffix")
    emit(0x2BB8)
    branch("bt", "miss")
    emit(0x2AA8)
    branch("bf", "miss")
    emit(0xEA01)
    emit(0xEB00)
    branch("bra", "more")
    emit(0x0009)
    label("digit")
    emit(0xEB01)
    label("more")
    emit(0x7801)
    emit(0x7901)
    emit(0xE007)
    emit(0x3906)
    branch("bt", "miss")
    branch("bra", "scan")
    emit(0x0009)
    label("suffix")
    emit(0x2BB8)
    branch("bt", "miss")
    for index, (suffix, offset, encoded, stock_width, width) in enumerate(rows):
        next_row = f"unit_next_{index}"
        emit(0x6183)
        for byte in suffix:
            emit(0x6014)
            emit(0x8800 | byte)
            branch("bf", next_row)
        literal(10, native.active)
        emit(0x6AA2)
        literal(0, offset)
        emit(0x3A0C)
        emit(0x61A3)
        for byte in encoded:
            emit(0x6014)
            emit(0x8800 | byte)
            branch("bf", next_row)
        emit(0xEB00 | stock_width)
        emit(0xED00 | width)
        branch("bra", "matched")
        emit(0x0009)
        label(next_row)
    branch("bra", "miss")
    emit(0x0009)
    label("matched")
    emit(0x4908)  # every audited native digit and decimal point advances 4px
    emit(0x7937)  # x=55
    # Draw the full original Mini string with its original arguments and
    # stack ABI. The local stub never re-enters the localization dispatcher.
    literal(0, BASE + layout.entry + 22)
    emit(0x4F22)
    emit(0x6373)
    emit(0x7FFC)
    emit(0x2F72)
    emit(0x2F76)
    emit(0x400B)
    emit(0xE7FF)
    emit(0x7F08)
    emit(0x4F26)
    emit(0x6C03)  # original return
    emit(0x6093)
    emit(0x30BC)
    emit(0x30C0)
    branch("bf", "done")
    emit(0x6893)
    emit(0x38DC)  # end of translated suffix
    literal(0, 128)
    emit(0x3806)
    branch("bt", "done")
    emit(0x38C2)
    branch("bt", "paint")
    # Clear the old suffix's trailing columns that the shorter Chinese
    # label won't overwrite. Limit changes to the stock seven scanlines.
    label("clear_col")
    emit(0x6183)
    emit(0x4109)
    emit(0x4101)
    literal(3, native.vram + 33 * 16)
    emit(0x313C)
    emit(0x6083)
    emit(0xC907)
    emit(0x600B)
    emit(0xE280)
    emit(0x622C)
    emit(0x420D)
    emit(0x6227)
    emit(0xE307)
    label("clear_row")
    emit(0x6010)
    emit(0x2029)
    emit(0x2100)
    emit(0x7110)
    emit(0x4310)
    branch("bf", "clear_row")
    emit(0x7801)
    emit(0x38C2)
    branch("bf", "clear_col")
    label("paint")
    emit(0x6493)
    emit(0xE521)
    emit(0x66A3)
    literal(0, native.print_entry)
    emit(0x400B)
    emit(0xE700)
    label("done")
    emit(0x60C3)
    emit(0x4F26)
    for n in reversed(range(8, 15)):
        emit(0x60F6 | n << 8)
    emit(0x7F0C)
    emit(0x000B)
    emit(0x0009)
    code = a.finish()
    if len(code) > SH3_INTERVAL_LIMIT:
        raise ValueError("SH3 interval renderer exceeds its code slot")
    return code


def mini_renderer(
    table_len: int,
    trailer_base: int,
    group_base: int,
    line_base: int,
    text_base: int,
    line_bytes: int,
    interval_offsets: tuple[int, int, int],
    *,
    layout: MiniLayout = DEFAULT_MINI_LAYOUT,
    native: NativeLayout = DEFAULT_LAYOUT,
) -> bytes:
    """Exact native call sites only; leave all other mini-print calls untouched.

    In the stock E-CON3 scrolling viewer, r9 is its immutable document pointer
    and r14 is the byte index of the current line terminator. Both registers
    are callee-saved. Match that pair at the audited drawing and padding calls.
    Only the visible row geometry and end-of-viewport transition change; the
    viewer retains its original one-line scrolling, key and return behavior.
    """
    a = Assembler(BASE + layout.code)
    emit, literal, branch, label = a.op, a.lit, a.branch, a.label
    emit(0x2F46)  # preserve coordinates for every fallback path
    emit(0x2F56)
    emit(0x2F76)
    emit(0x6073)
    emit(0x8810)
    branch("bf", "fallback")
    guard(a, table_len, "fallback", native)
    # The stock loader maps G1L data directly. Require our aligned trailer
    # header before consulting any of the extra resources.
    emit(0x6133)
    literal(0, trailer_base)
    emit(0x310C)
    emit(0x6012)
    literal(2, int.from_bytes(MINI_MAGIC, "big"))
    emit(0x3020)
    branch("bf", "fallback")
    emit(0x5011)
    literal(2, table_len - trailer_base)
    emit(0x3020)
    branch("bf", "fallback")
    emit(0x7108)
    emit(0x022A)  # sts pr,r2
    for caller in (*layout.help_callers, layout.padding_caller):
        literal(0, caller)
        emit(0x3200)
        branch("bt", "help")
    # The interval formatter writes to the caller's own stack buffer.
    # Never treat a title, a custom sensor name, or the static TRIGGER
    # label as a numeric unit. The latter still uses the pointer table.
    literal(0, layout.interval_caller)
    emit(0x3200)
    branch("bf", "interval_skip")
    emit(0x60F3)
    emit(0x700C)
    emit(0x3600)
    branch("bf", "interval_skip")
    branch("bra", "interval")
    emit(0x0009)
    label("interval_skip")
    # Default selector is the immutable stock string pointer. Only the
    # preview sensor caller may instead select by the native stack's ID.
    emit(0x6763)  # mov r6,r7; original mode is saved on the stack
    literal(0, layout.sensor_caller)
    emit(0x3200)
    branch("bf", "label_start")
    emit(0x60F3)
    emit(0x7000 | (layout.sensor_buffer_offset + 12))  # after three saved words
    emit(0x3600)
    branch("bf", "fallback")
    emit(0x50FD)  # original SP+40: enabled sensor count
    emit(0x2008)
    branch("bf", "sensor_id")
    emit(0xE700)  # no enabled sensor
    branch("bra", "label_start")
    emit(0x9)
    label("sensor_id")
    emit(0x57FE)  # original SP+44: selected sensor ID
    label("label_start")
    literal(0, group_base)
    emit(0x330C)
    label("label_record")
    emit(0x3132)
    branch("bt", "fallback")
    emit(0x6012)
    emit(0x2008)
    branch("bt", "fallback")
    emit(0x3200)
    branch("bf", "label_next")
    emit(0x5011)  # source pointer or verified built-in sensor ID
    emit(0x3070)
    branch("bf", "label_next")
    emit(0x8418)
    emit(0x600C)
    emit(0x3040)
    branch("bf", "label_next")
    emit(0x8419)
    emit(0x600C)
    emit(0x3050)
    branch("bf", "label_next")
    emit(0x841A)
    emit(0x640C)
    emit(0x841B)
    emit(0x650C)
    emit(0x8516)
    emit(0x600D)
    branch("bra", "draw")
    emit(0x9)
    label("label_next")
    emit(0x7110)
    branch("bra", "label_record")
    emit(0x9)
    label("fallback")
    # Reproduce the native PrintMini wrapper including its fifth stack arg.
    emit(0x67F6)
    emit(0x65F6)
    emit(0x64F6)
    emit(0x4F22)
    emit(0x2F76)
    literal(0, BASE + layout.entry + 16)
    emit(0x400B)
    emit(0xE7FF)
    emit(0x7F04)
    emit(0x4F26)
    emit(0xB)
    emit(0x9)
    label("help")
    # The native terminal-row call overwrites r14 with the padded width.
    # Distinguish that call by PR and match the document terminal record.
    emit(0x67E3)
    literal(0, layout.help_callers[-1])
    emit(0x3200)
    branch("bf", "help_index")
    emit(0xE7FF)
    emit(0x677D)
    label("help_index")
    emit(0x2448)
    branch("bf", "fallback")
    emit(0x4D15)  # native viewer's visible row index must be positive
    branch("bf", "fallback")
    emit(0xE009)
    emit(0x3D06)
    branch("bt", "fallback")
    emit(0x6133)
    literal(0, group_base)
    emit(0x310C)
    literal(0, line_base)
    emit(0x330C)
    label("group")
    emit(0x3132)
    branch("bt", "fallback")
    emit(0x6012)
    emit(0x2008)
    branch("bt", "fallback")
    if layout.legacy_viewer:
        # Original viewer keeps its immutable document at caller SP+76.
        # The hook saved three words, so the slot is now SP+88.
        emit(0x64F3)
        emit(0x7458)
        emit(0x6442)
        emit(0x3040)
    else:
        emit(0x3090)
    branch("bt", "group_found")
    emit(0x7108)
    branch("bra", "group")
    emit(0x9)
    label("group_found")
    if layout.legacy_viewer:
        emit(0xE400)  # restore the verified zero x-coordinate
    # The stock viewer computes y=7*r13-6 and fits nine rows. Use eight
    # rows of eight pixels instead; preserve its line-by-line scroll state.
    emit(0xE009)
    emit(0x3D00)
    branch("bt", "ninth_row")
    emit(0x65D3)
    emit(0x4508)
    emit(0x4500)
    emit(0x75F9)  # y=8*r13-7, native mini coordinate convention
    emit(0x1F51)  # update saved y for deliberately native model-name rows
    literal(0, layout.padding_caller)
    emit(0x3200)
    branch("bt", "fallback")
    emit(0x8512)
    emit(0x620D)
    emit(0x8513)
    emit(0x630D)
    literal(0, line_bytes)
    emit(0x3306)
    branch("bt", "fallback")
    emit(0x6023)
    emit(0x203B)
    emit(0xC803)
    branch("bf", "fallback")
    # Reload the active resource base after r3 was reused for the end offset.
    literal(1, native.active)
    emit(0x6112)
    literal(0, line_base)
    emit(0x310C)
    emit(0x321C)
    emit(0x331C)
    label("line")
    emit(0x3232)
    branch("bt", "fallback")
    emit(0x6021)
    emit(0x600D)
    emit(0x3070)
    branch("bt", "line_found")
    emit(0x7204)
    branch("bra", "line")
    emit(0x9)
    label("line_found")
    emit(0x8521)
    emit(0x600D)
    emit(0x75FF)  # eight 8-pixel rows at y=0,8,...56
    label("draw")
    literal(2, table_len - text_base)
    emit(0x3022)
    branch("bt", "fallback")
    literal(1, native.active)
    emit(0x6112)
    literal(2, text_base)
    emit(0x312C)
    emit(0x301C)
    emit(0x6103)  # candidate text pointer, keep original r6 until validated
    literal(2, native.active)
    emit(0x6222)
    literal(0, table_len)
    emit(0x320C)
    emit(0x6313)
    label("terminator")
    emit(0x3322)
    branch("bt", "fallback")
    emit(0x6034)
    emit(0x2008)
    branch("bf", "terminator")
    emit(0x6613)
    emit(0x7F0C)  # discard saved arguments before tail-call
    literal(0, native.print_entry)
    emit(0x402B)
    emit(0xE700)  # normal pixel text; no change to input or document
    label("ninth_row")
    # Stop scanning at the first hidden content row, even if it is the
    # terminal row. This avoids the native nine-row end-of-document flag
    # preventing DOWN from revealing the last row. The native EOF flag is
    # still clear (R8 on modern viewers, R9 on the legacy viewer).
    # Pure padding after EOF must keep the native end-of-document state.
    literal(0, layout.padding_caller)
    emit(0x3200)
    branch("bt", "skip_row")
    literal(0, layout.end_continuation)
    emit(0x402A)  # lds r0,pr
    label("skip_row")
    emit(0x7F0C)
    emit(0xB)
    emit(0x9)
    label("interval")
    # At this point the active language/trailer and exact caller/stack
    # source were checked. Limit the numeric prefix to seven bytes and
    # accept the original two-byte micro sign only before a seconds unit.
    # The audited call at 800CE8FC itself fixes x=55, y=34.
    emit(0x6163)
    emit(0xE209)
    emit(0x6010)
    emit(0x70D0)
    emit(0x3026)  # cmp/hi r2,r0 (unsigned digit range)
    branch("bt", "interval_miss")
    emit(0xE308)
    label("interval_scan")
    emit(0x6014)
    emit(0x882E)
    branch("bt", "interval_more")
    emit(0x88E6)
    branch("bt", "interval_micro")
    emit(0x8873)
    branch("bt", "interval_sec")
    emit(0x886D)
    branch("bt", "interval_min")
    emit(0x70D0)
    emit(0x3026)
    branch("bt", "interval_miss")
    label("interval_more")
    emit(0x4310)  # dt r3
    branch("bf", "interval_scan")
    label("interval_miss")
    branch("bra", "fallback")
    emit(0x0009)
    label("interval_micro")
    emit(0x6313)
    emit(0x73FF)
    emit(0x6014)
    emit(0x884B)
    branch("bf", "interval_miss")
    emit(0x6014)
    emit(0x8873)
    branch("bf", "interval_miss")
    literal(2, interval_offsets[2])
    branch("bra", "interval_seconds")
    emit(0x0009)
    label("interval_sec")
    emit(0x6313)
    emit(0x73FF)
    literal(2, interval_offsets[0])
    label("interval_seconds")
    emit(0x6014)
    emit(0x8865)
    branch("bf", "interval_miss")
    emit(0x6014)
    emit(0x8863)
    branch("bf", "interval_miss")
    branch("bra", "interval_end")
    emit(0x0009)
    label("interval_min")
    emit(0x6313)
    emit(0x73FF)
    emit(0x6014)
    emit(0x8869)
    branch("bf", "interval_miss")
    emit(0x6014)
    emit(0x886E)
    branch("bf", "interval_miss")
    literal(2, interval_offsets[1])
    label("interval_end")
    emit(0x6010)
    emit(0x2008)
    branch("bf", "interval_miss")
    # Copy just the original numeric bytes into a private stack buffer.
    # Do not rewrite the caller's string, and use native PrintMini for
    # its digits and decimal point. Its return is the
    # next pixel column, so no guessed ASCII advance is involved.
    emit(0x2F86)
    emit(0x4F22)
    emit(0x6823)
    emit(0x7FF4)
    emit(0x61F3)
    emit(0x6263)
    label("interval_copy")
    emit(0x6024)
    emit(0x2100)
    emit(0x7101)
    emit(0x3230)
    branch("bf", "interval_copy")
    emit(0xE000)
    emit(0x2100)
    emit(0x66F3)
    emit(0x2F76)
    literal(0, BASE + layout.entry + 16)
    emit(0x400B)
    emit(0xE7FF)
    emit(0x6403)
    emit(0x7402)  # two blank pixels after native digits
    emit(0xE521)
    emit(0x6083)
    emit(0x7F10)
    emit(0x4F26)
    emit(0x68F6)
    emit(0x66F3)
    emit(0x760C)  # restore the original buffer for the checked draw/fallback path
    branch("bra", "draw")
    emit(0x0009)
    code = a.finish()
    if len(code) > layout.code_limit:
        raise ValueError("Mini renderer exceeds its code slot")
    return code


def compile_mini(
    rom: bytes,
    path: Path,
    glyphs: dict[str, Glyph],
    native_table_len: int,
    *,
    selection: MiniSelection | None = None,
    layout: MiniLayout = DEFAULT_MINI_LAYOUT,
    native_layout: NativeLayout = DEFAULT_LAYOUT,
    index_address: int = 0,
    mixed_spacing: bool = False,
) -> tuple[bytes, bytes, int, int, int, int, int, bytes]:
    """Compile pointer-bound labels and help line offsets from verified stock text."""
    if index_address and (not layout.sh3 or index_address % 4):
        raise ValueError("Detached Mini index requires an aligned SH3 ROM address")
    catalog = load_object(path)
    labels, documents = catalog["labels"], catalog["documents"]
    if not isinstance(labels, list) or not isinstance(documents, list):
        raise ValueError("Invalid mini text catalog")
    pool = bytearray(b"\0")
    used_glyphs: set[str] = set()

    def width(text: str) -> int:
        return context_text_width(text, mixed_spacing)

    def intern(text: str) -> int:
        used_glyphs.update(char for char in text if ord(char) >= 128)
        encoded = encode_text(
            text, glyphs, context=True, help_text=True, mixed_spacing=mixed_spacing
        )
        offset = pool.find(encoded, 1)
        if offset < 0:
            offset = len(pool)
            pool.extend(encoded)
        if len(pool) > MINI_TRAILER_LIMIT:
            raise ValueError("Mini text pool exceeds its target allocation")
        return offset

    def number(value: object) -> int:
        if type(value) is not int:
            raise ValueError("Invalid mini coordinate")
        return value

    def source_at(offset: int, fingerprint: object) -> bytes:
        end = rom.index(0, offset)
        source = rom[offset:end]
        if sha256(source + b"\0") != text_value(fingerprint):
            raise ValueError("Mini source digest mismatch")
        return source

    label_table, group_table, line_table = bytearray(), bytearray(), bytearray()
    early_records = legacy_sensor_records(rom) if layout.legacy_viewer else {}
    seen_labels: set[tuple[int, int]] = set()
    for item in labels:
        row = object_dict(item)
        caller, offset = int(text_value(row["caller"]), 16), int(text_value(row["offset"]), 16)
        x, y = number(row["x"]), number(row["y"])
        dx, dy = number(row["draw_x"]), number(row["draw_y"])
        translation = text_value(row["translation"])
        site = (caller, offset)
        if (
            site not in MINI_LABEL_SITES
            or site in seen_labels
            or not 0 <= x < 128
            or not 0 <= y < 64
            or not 0 <= dx < 128
            or not 0 <= dy <= 56
            or dx + width(translation) > 128
            or not translation
        ):
            raise ValueError("Invalid mini label")
        if selection is not None and site not in selection.labels:
            continue
        target_caller, target_offset = (
            (caller, offset) if selection is None else selection.labels[site]
        )
        # For these legacy subtypes the full source record and surrounding
        # group are authenticated above in place of the modern label digest.
        if (
            caller != PREVIEW_SENSOR_CALLER
            or early_records.get(number(row["sensor_id"])) != target_offset
        ):
            source_at(target_offset, row["sha256"])
        source_key = BASE + target_offset
        if caller == PREVIEW_SENSOR_CALLER:
            sensor_id = number(row["sensor_id"])
            if (
                PREVIEW_SENSOR_OFFSETS.get(sensor_id) != offset
                or (
                    sensor_id != 0
                    and struct.unpack_from(">H", rom, target_offset + 28)[0] != sensor_id
                )
                or (x, y, dx, dy) != (55, 26, 55, 25)
                or width(translation) > 60
            ):
                raise ValueError("Invalid built-in preview sensor")
            source_key = sensor_id
        elif "sensor_id" in row:
            raise ValueError("Unexpected dynamic mini selector")
        seen_labels.add(site)
        label_table.extend(
            MINI_LABEL.pack(target_caller, source_key, x, y, dx, dy, intern(translation))
        )
        if layout.sh3:
            if offset not in SH3_FIXED_RETURN:
                raise ValueError("Unreviewed SH3 Mini return column")
            struct.pack_into(
                ">H", label_table, len(label_table) - 2, 0xFF00 | SH3_FIXED_RETURN[offset]
            )
    expected_labels = MINI_LABEL_SITES if selection is None else selection.labels.keys()
    if seen_labels != expected_labels:
        raise ValueError("Incomplete mini label catalog")
    if selection is not None and selection.sh3_sensors:
        if not layout.sh3:
            raise ValueError("SH3 sensor rows require the SH3 ABI")
        seen_sensors: set[int] = set()
        for sensor in selection.sh3_sensors:
            if (
                sensor.caller != layout.sensor_caller
                or not 0 <= sensor.selector < 255
                or sensor.selector in seen_sensors
                or not 55 <= sensor.return_column <= 128
                or not sensor.translation
                or width(sensor.translation) > 60
            ):
                raise ValueError("Invalid SH3 preview sensor row")
            seen_sensors.add(sensor.selector)
            label_table.extend(
                MINI_LABEL.pack(
                    sensor.caller, BASE + sensor.source, 55, 26, 55, 25, intern(sensor.translation)
                )
            )
            struct.pack_into(
                ">H",
                label_table,
                len(label_table) - 2,
                sensor.selector * 256 + sensor.return_column,
            )
    label_table.extend(bytes(MINI_LABEL.size))
    seen_documents: set[int] = set()
    for item in documents:
        row = object_dict(item)
        offset = int(text_value(row["offset"]), 16)
        if offset not in HELP_OFFSETS or offset in seen_documents:
            raise ValueError("Unknown or duplicate help document")
        if selection is not None and offset not in selection.documents:
            continue
        seen_documents.add(offset)
        target_offset, row = (offset, row) if selection is None else selection.documents[offset]
        source = source_at(target_offset, row["sha256"])
        lines = row["lines"]
        if not isinstance(lines, list) or len(lines) != len(source.split(b"|")):
            raise ValueError("Help line inventory mismatch")
        begin = len(line_table)
        last = -1
        for logical, end, native in native_help_lines(source):
            value = lines[logical]
            if value is None:
                continue
            translation = text_value(value) if logical != last else ""
            last = logical
            if width(translation) > 128:
                raise ValueError("Help line exceeds LCD width")
            if native or translation:
                line_table.extend(
                    HELP_LINE.pack(0xFFFF if end == len(source) else end, intern(translation))
                )
        group_table.extend(HELP_GROUP.pack(BASE + target_offset, begin, len(line_table)))
    expected_documents = HELP_OFFSETS if selection is None else selection.documents.keys()
    if seen_documents != expected_documents:
        raise ValueError("Incomplete help document catalog")
    group_table.extend(bytes(HELP_GROUP.size))
    interval_offsets = (
        intern(PREVIEW_INTERVAL_UNITS[0][1]),
        intern(PREVIEW_INTERVAL_UNITS[1][1]),
        intern(PREVIEW_INTERVAL_UNITS[2][1]),
    )
    interval_pool = (
        tuple(
            (
                suffix,
                intern(text),
                encode_text(
                    text, glyphs, context=True, help_text=True, mixed_spacing=mixed_spacing
                ),
                stock_width,
                width(text),
            )
            for suffix, text, stock_width in SH3_INTERVAL_UNITS
        )
        if layout.sh3 and layout.interval_caller and layout.interval_formatter
        else ()
    )
    padding = bytes((-native_table_len) % 4)
    trailer_base = native_table_len + len(padding)
    index_data = label_table + group_table + line_table
    group_base = (index_address or trailer_base + 8) + len(label_table)
    line_base = group_base + len(group_table)
    header_size = MINI_DETACHED_HEADER if index_address else 8
    glyph_base = trailer_base + header_size + (0 if index_address else len(index_data))
    compact = bytearray()
    auxiliary_glyphs = {char for char in used_glyphs if glyphs[char].scope == "help"}
    for char in sorted(auxiliary_glyphs):
        glyph = glyphs[char]
        if glyph.code is None:
            raise ValueError("Missing coded mini glyph")
        compact.extend(struct.pack(">H", glyph.code))
        compact.extend(glyph.rows)  # exact shared Fusion Pixel 7x7 raster
    compact.extend(bytes(10))
    text_base = glyph_base + len(compact)
    data = (bytearray() if index_address else index_data) + compact + pool
    # A detached index belongs to this exact generated Mini payload. Bind
    # both sides with an asset tag; this is not a stock OS admission hash.
    tag_bytes = bytes.fromhex(sha256(bytes(index_data + data)))[:8] if index_address else b""
    index_tag = struct.unpack(">II", tag_bytes) if index_address else ()
    magic = MINI_DETACHED_MAGIC if index_address else MINI_MAGIC
    trailer = magic + struct.pack(">I", len(data) + header_size) + tag_bytes + data
    if len(trailer) > MINI_TRAILER_LIMIT:
        raise ValueError("Mini text data exceeds its target allocation")
    table_len = trailer_base + len(trailer)
    if layout.sh3:
        code = sh3_help_renderer(
            table_len,
            trailer_base,
            group_base,
            line_base,
            text_base,
            len(line_table),
            layout=layout,
            native=native_layout,
            index_address=index_address,
            index_tag=index_tag,
            interval_rows=tuple(
                (suffix, text_base + offset, encoded, stock_width, width)
                for suffix, offset, encoded, stock_width, width in interval_pool
            ),
        )
    else:
        code = mini_renderer(
            table_len,
            trailer_base,
            group_base,
            line_base,
            text_base,
            len(line_table),
            interval_offsets,
            layout=layout,
            native=native_layout,
        )
    return (
        code,
        padding + trailer,
        text_base,
        glyph_base,
        len(auxiliary_glyphs),
        len(seen_documents),
        len(line_table) // HELP_LINE.size,
        bytes(index_data) if index_address else b"",
    )
