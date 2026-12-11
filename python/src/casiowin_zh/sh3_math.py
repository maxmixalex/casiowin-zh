# SPDX-License-Identifier: GPL-3.0-only
"""Native SH3 equation, graph and table headings using the shared locale.

The source guards are original frame-relative buffers. Verify code anchors,
message IDs and native Grid/getter/Locate destinations before binding them.
Only the reviewed title/label fields are repainted, never formula/number cells.
"""

from dataclasses import replace
from pathlib import Path

from casiowin_zh.catalog import LOCALE, ContextRule, load_context
from casiowin_zh.portable_renderer import NativeABI, locate, read_literal
from casiowin_zh.porting import discover_tables, english_table
from casiowin_zh.renderer import BASE
from casiowin_zh.sh3_context import ContextGuard, discover_error_rows
from casiowin_zh.sh3_finance import check_word
from casiowin_zh.sh3_link import LINK_APPEND, validate_rows

EQUA_MENU = bytes.fromhex(
    "2fe6e507d3332fd62fc62fb62fa62f962f864f227fbc430be401e501dd2e4d0b64536ef394507e10db2c4b0b65e3"
    "e515da2b4a0b64e3e5044d0be40194454b0b65e3e5154a0b64e3e5054d0be4016cf3d525d924490b64c3d824480b"
    "64c3e5054d0be40194324b0b65e3e5154a0b64e3e5064d0be401d51e490b64c3480b64c3e5064d0be40194224b0b"
    "65e3e5154a0b64e3e5074d0be401d516490b64c3480b64c3e5074d0be40194124b0b65e3e5154a0b64e3"
)
EQUA_MENU_GII = bytes.fromhex(
    "2fe6e507d3352fd62fc62fb62fa62f962f864f227fbc430be401e501dd304d0b64536ef394547e10db2e4b0b65e3"
    "e515da2d4a0b64e3e5044d0be40194494b0b65e3e5154a0b64e3e5054d0be4016cf3d527d926490b64c3d826480b"
    "64c3e5054d0be40194364b0b65e3e5154a0b64e3e5064d0be401d520490b64c3480b64c3e5064d0be40194264b0b"
    "65e3e5154a0b64e3e5074d0be401d518490b64c3480b64c3e5074d0be40194164b0b65e3e5154a0b64e3"
)
SIM_SETUP = bytes.fromhex(
    "d9356cf3da35ed00db356ef3e301e02c0f347c38a1657e4cd232e507420be401e5014b0b645394424a0b65e3e515490b64e3"
)
SIM_EMPTY = bytes.fromhex(
    "e5024b0be401944d4a0b65e3e515490b64e3e5034b0be40194454a0b65e3e515490b64e3"
    "2fd2e5064b0be401943c4a0b65e3e515490b64e3e5074b0be40194344a0b65e3e515490b64e3"
)
POLY_SETUP = bytes.fromhex("d90f6df3da0f6ef3db0fe301e0307d3c0f34a1817e50")
POLY_TITLE = bytes.fromhex("d227e507420be401e5014b0b64539442490b65e3e5154a0b64e3")
POLY_EMPTY = bytes.fromhex(
    "e5024b0be4019452490b65e3e5154a0b64e3e5034b0be401944a490b65e3e5154a0b64e3"
    "60c381f2e5064b0be4019440490b65e3e5154a0b64e3e5074b0be4019438490b65e3e5154a0b64e3"
)
GRAPH_TABLE = bytes.fromhex(
    "2fe62fd62fc66c53d336e5012fb62fa62f9669632f864f2290563f0c1f411f72430b6453d330e515430b54f1"
)
GRAPH_TABLE_GII = bytes.fromhex(
    "e50052f564f332081f25bf9b7404e50064f3bcce7404afe80009d33ae501430b6453d239e51564e3420b7414"
)
TABLE_TITLE = bytes.fromhex("dd1fe5014d0b6453de1e65f3941ed31e430b754064034e0be515")
TABLE_ROWS = bytes.fromhex(
    "6d4324488d4e7e68d23765d375ff450863f3732c353c6552420b64e360d3880189058802890c88038914a0250009"
    "66f376082f6664f3480b74246503a01354f166f376082f6664f3480b742454f16503a009740c66f376082f6664f3480b7424"
    "54f1650374184b0b66f665c364f34a0b74086503490b64e3d21c65d37503420be40153f133d08b05d319e515430b64e3"
    "a0040009d317e515430b64e3"
)
RECUR_TITLE = bytes.fromhex(
    "2fe6e300903c2fd62fc62fb62fa62f962f864f223f0c1f422f521f611f751f34942fd320430b55f2d21fe501420b6453d31ee515430b54f2"
)
RECUR_TITLE_GII = bytes.fromhex(
    "8b1153f333d78b0ebeb154f1e50052f364f332081f23bfa57404e50064f3beb67404afe90009d32ae501430b6453d229e51564e3420b740c"
)
RECUR_TYPE = bytes.fromhex(
    "d936ea01db3668f3de367818a0076dc365d34e0be401d434490be5157d01e3073d378bf5e5014e0b64539449d32f430b6583e515490b6483"
)
RECUR_TYPE_GII = bytes.fromhex(
    "65c34e0be401e515de3a4a0b64e37c01da39e407de393c478bf2e5014e0b6453d8376cf399617c1465c3480b6493e5154a0b64c3"
)

# These frames are identical in the eight independent SH3 archives; only
# their native literal pools relocate. Both selected/unselected drawing
# paths retain the same original stack-relative string buffer.
VIEW_TITLE = bytes.fromhex(
    "e501d221420b64536cf39d2d60b3d91f7c4cd4203dfcda1e88008d0865e3881189058801890c88028939a0470009"
    "d315614362537238430be0089416a00865c36143d31062537230430be00865c3940d490b000964034a0be515"
)
VIEW_ROW_FRAME = bytes.fromhex(
    "2fe673ff90676233de3943002fd6332c2fc64308dd356c632fb63c3c2fa6ea022f962f864f223f0cd82f6bf3"
    "1f527b301f712f42d32f65a3430be40159f1e630d22d39ac79fe659363934500353c4508d32a352c430b64b3"
)
VIEW_ROWS = bytes.fromhex(
    "d33f65f3756c64f3430b7418d23d6503420b64b353f262f232308b05d23ae515420b64b3a0040009d238e515420b64b363f2e207"
)
VIEW_PREFIXES = (
    b"Xmin  :",
    b" max  :",
    b" scale:",
    b" dot  :",
    b"Ymin  :",
    b" max  :",
    b" scale:",
    b"T\xe6Gmin :",
    b"  max :",
    b"  ptch:",
)
RECUR_SETTINGS = bytes.fromhex(
    "9b413bfc9440d325430b65b360c3880089098801890d8802890b8803891288048910a0170009"
    "d51ed21e420b64b3a00ee401d51dd31b430b64b3d21c420be400a0080009d51ad217420b64b3e400d317430b0009"
    "d317e501430b6453d216e515420b64b3"
)
RECUR_SETTINGS_ROWS = bytes.fromhex(
    "65e3d21d63f375ff4508737c353c6552420b64b366f3d319764c2f6664f3430b7468d217650364f37474420b66f6"
    "d31565f3751864f3430b744cd21365f37518420b64b33d808b0ce515d210420b64b362f3d30f7270910a31fc430be00ca0202fe2d20ce515420b64b3"
)
SHEET_NAME = bytes.fromhex(
    "e501de344e0b645365f39457d333430b7544d232e51564f3420b7444e5024e0be401d42fd32e430be515"
)
SHEET_LIST = bytes.fromhex("d230e501420b645395479447d32e430b35fce5159441d92d490b34fc")


# Two compiler layouts of the original Sequence form. The buffers and
# getter/Locate/Grid ABI are identical; late builds put the normal branch
# beyond the local literal pool.
SHEET_SEQUENCE = bytes.fromhex(
    "2fe62fd62fc62fb62fa62f962f864f2290593f0c2f421f511f62e501d92d490b645365f39450d32c430b750cd22be51564f3420b740c"
    "e806db296cf39e45ed017c403efcbf5564d3d2266503420b64e360d38806890d66c355f2be8964d34b0b64e365e3d22064c3350c420be615a00800094b0b64e36a03d31c650335ec430b54f165d37501490be40162f232d08b05d217e515420b64e3"
    "a0040009d20fe515420b64e37d013d878bcc910f3f1c4f26"
)
SHEET_SEQUENCE_LATE = bytes.fromhex(
    "2fe62fd62fc62fb62fa62f962f864f229048d9273f0c2f421f511f62e501490b6453944065f3d323430b750ce515d22264f3420b740c"
    "db216cf39e35ed01e8067c403efcbf5664d36503d21d420b64e360d38806890d55f266c3be7064d34b0b64e3d21865e3350c64c3420be615a00800094b0b64e3d3146a03650335ec430b54f165d37501490be40162f232d08b20e515d20e420b64e3a01f0009"
)
SHEET_SEQUENCE_PREFIXES = (
    b" Expr   :",
    b" Var    :",
    b" Start  :",
    b" End    :",
    b" Incre  :",
    b"1st Cell:",
)


def bind_math_context(
    rom: bytes, abi: NativeABI, locale: Path = LOCALE
) -> tuple[list[ContextRule], list[ContextGuard]]:
    if abi.architecture != "sh3":
        raise ValueError("Expected SH3 math application ABI")
    messages = english_table(discover_tables(rom), "message").entries
    catalog = load_context(locale / "context.tsv")
    getter = discover_error_rows(rom, abi)[0].getter
    grid = BASE + abi.grid + 0x12E
    locate_grid = BASE + abi.grid - 0x34
    rules: list[ContextRule] = []
    guards: dict[int, ContextGuard] = {}

    def targets(base: int, entries: tuple[tuple[int, int], ...]) -> None:
        if any(read_literal(rom, base + offset) != target for offset, target in entries):
            raise ValueError("Unverified SH3 math native target")

    def use(
        caller: int, buffer: int, shared: int, pattern: bytes, *, original: bytes | None = None
    ) -> None:
        known = [r for r in catalog if r.caller == shared and r.pattern == pattern]
        if len(known) != 1:
            raise ValueError("Missing reviewed shared math label")
        caller += BASE
        rules.append(replace(known[0], caller=caller, pattern=original or pattern))
        guards[caller] = ContextGuard(caller, buffer)

    def message(base: int, call: int, buffer: int, literal: int, mid: int, shared: int) -> None:
        check_word(rom, base + literal, mid)
        original = messages[mid] if mid < len(messages) else None
        if original is None:
            raise ValueError("Missing SH3 math message")
        use(base + call, buffer, shared, original)

    # Complete five-row equation selection frame, including original menu
    # F-key markers. Only the message-getter buffers are bound.
    menu = EQUA_MENU if rom.count(EQUA_MENU) == 1 else EQUA_MENU_GII
    base = locate(rom, menu)
    targets(
        base, ((0x1C, locate_grid), (0x28, getter), (0x30, grid), (0x58, BASE + abi.grid + 0xD2))
    )
    for call, literal, mid, shared in (
        (0x36, 0x24, 0xB3, 0x800EB442),
        (0x48, 0x3C, 0xB4, 0x800EB456),
        (0x70, 0x64, 0xB5, 0x800EB484),
        (0x92, 0x86, 0xB6, 0x800EB4AC),
        (0xB4, 0xA8, 0xB7, 0x800EB4D4),
    ):
        message(base, call, 0x10, literal, mid, shared)

    base = locate(rom, SIM_SETUP)
    targets(base, ((0, grid), (4, getter), (8, locate_grid)))
    message(base, 0x32, 0x4C, 0x26, 0xB8, 0x800ED340)
    if rom[base + 0xFC : base + 0xFC + len(SIM_EMPTY)] != SIM_EMPTY:
        raise ValueError("Unverified SH3 simultaneous equation row frame")
    message(base + 0xFC, 0x12, 0x4C, 6, 0xB9, 0x800ED3E4)
    message(base + 0xFC, 0x4A, 0x4C, 0x3E, 0xBF, 0x800ED428)

    base = locate(rom, POLY_SETUP)
    targets(base, ((0, getter), (4, grid), (8, locate_grid)))
    if rom[base + 0x4C : base + 0x4C + len(POLY_TITLE)] != POLY_TITLE:
        raise ValueError("Unverified SH3 polynomial title")
    message(base + 0x4C, 0x1A, 0x50, 0xE, 0xC0, 0x800EB6DC)
    if rom[base + 0x104 : base + 0x104 + len(POLY_EMPTY)] != POLY_EMPTY:
        raise ValueError("Unverified SH3 polynomial row frame")
    message(base + 0x104, 0x12, 0x50, 6, 0xB9, 0x800EB786)
    message(base + 0x104, 0x4C, 0x50, 0x40, 0xC3, 0x800EB7CA)

    # GRAPH and TABLE share a heading function. Preserve the original colon
    # and function-type suffix (Y=, r=, Param, ...).
    if rom.count(GRAPH_TABLE) == 1:
        base = locate(rom, GRAPH_TABLE)
        targets(base, ((8, locate_grid), (0x24, grid)))
        buffer = 0x1EC
        check_word(rom, base + 0x18, 0xFE98)
    else:
        base = locate(rom, GRAPH_TABLE_GII)
        targets(base, ((0x1A, locate_grid), (0x22, grid)))
        buffer = 0x78
    for pattern in (b"Graph Func  :\x02", b"Table Func  :\x02"):
        use(base + 0x2C, buffer, 0x80168356, pattern)

    base = locate(rom, TABLE_TITLE)
    targets(base, ((0, locate_grid), (8, grid), (0xE, getter)))
    message(base, 0x1A, 0x40, 0xC, 0x131, 0x8013FDE4)
    base = locate(rom, TABLE_ROWS)
    targets(base, ((0x78, locate_grid), (0x88, grid + 0x10), (0x94, grid)))
    for call, shared in ((0x90, 0x8014175C), (0x9C, 0x80141768)):
        for pattern in (b" Start:\x02", b" End  :\x02", b" Step :\x02"):
            use(base + call, 0x68, shared, pattern)

    if rom.count(RECUR_TITLE) == 1:
        base = locate(rom, RECUR_TITLE)
        targets(base, ((0x22, getter), (0x28, locate_grid), (0x30, grid)))
        message(base, 0x38, 0x218, 0x20, 0x130, 0x8016D946)
        base = locate(rom, RECUR_TYPE)
        targets(base, ((0, grid), (8, locate_grid), (0x2C, getter)))
        message(base, 0x38, 0x18, 0x2A, 0xB4, 0x8016F71C)
    else:
        base = locate(rom, RECUR_TITLE_GII)
        targets(base, ((0x26, locate_grid), (0x2E, grid)))
        original = messages[0x130] if len(messages) > 0x130 else None
        if original is None:
            raise ValueError("Missing SH3 recurrence title")
        use(base + 0x38, 0x70, 0x8016D946, original)
        base = locate(rom, RECUR_TYPE_GII)
        targets(base, ((0x10, grid), (0x14, locate_grid), (0x20, getter)))
        message(base, len(RECUR_TYPE_GII), 0x14, 0x24, 0xB4, 0x8016F71C)

    # View Window: validate the original message getter, buffer origin and
    # both native Grid wrappers. Only the normal title is covered by SH4A.
    base = locate(rom, VIEW_TITLE)
    targets(base, ((2, locate_grid), (0xE, getter), (0x16, grid)))
    check_word(rom, base + 0x3A, 0x1B0)
    check_word(rom, base + 0x4E, 0x1B1)
    title = messages[0x1B0]
    if title != b"View Window          \0":
        raise ValueError("Unverified SH3 View Window title")
    use(base + len(VIEW_TITLE), 0x4C, 0x8016BE60, title)

    frame = locate(rom, VIEW_ROW_FRAME)
    check_word(rom, frame + 4, 0xFF60)
    targets(frame, ((0x34, locate_grid),))
    table = read_literal(rom, frame + 0x40) - BASE
    expected = b"".join(prefix.ljust(12, b"\0") for prefix in VIEW_PREFIXES)
    if rom[table : table + len(expected)] != expected:
        raise ValueError("Unverified SH3 View Window row labels")
    base = frame + 0x154
    if rom[base : base + len(VIEW_ROWS)] != VIEW_ROWS:
        raise ValueError("Unverified SH3 View Window row frame")
    targets(base, ((0x1C, grid + 0x10), (0x28, grid)))
    append = read_literal(rom, base + 0xC)
    if rom[append - BASE : append - BASE + len(LINK_APPEND)] != LINK_APPEND:
        raise ValueError("Unverified SH3 math native append")
    formatter = read_literal(rom, base)
    for call, shared in ((0x24, 0x8016C5D8), (0x30, 0x8016C5E4)):
        for pattern in dict.fromkeys(VIEW_PREFIXES[:7]):
            use(base + call, 0x30, shared, pattern + b"\x02")

    # Recurrence setup preserves the original n/n+1/n+2 suffix, variable
    # names and initial-condition values. Only shared start/end labels change.
    base = locate(rom, RECUR_SETTINGS)
    check_word(rom, base, 0xB4)
    check_word(rom, base + 4, 0x131)
    targets(
        base,
        (
            (6, getter),
            (0x28, append),
            (0x34, append),
            (0x46, append),
            (0x54, locate_grid),
            (0x5C, grid),
        ),
    )
    if messages[0x131] != b"Table Setting   \0":
        raise ValueError("Unverified SH3 recursion setting title")
    suffixes = ((0x26, b"n\0"), (0x32, b"n+1\0"), (0x44, b"n+2\0"))
    for offset, original in suffixes:
        ptr = read_literal(rom, base + offset) - BASE
        if rom[ptr : ptr + len(original)] != original:
            raise ValueError("Unverified SH3 recursion setting suffix")
    prefix = read_literal(rom, base + 0x44) - BASE + 4
    if rom[prefix : prefix + 16] != b" Start:\0 End  :\0":
        raise ValueError("Unverified SH3 recursion start/end labels")
    use(base + len(RECUR_SETTINGS), 0xB4, 0x8016FFD8, b"Table Setting   \x02")
    row = locate(rom, RECUR_SETTINGS_ROWS) + 0x2E
    targets(row, ((0, formatter), (0xC, append), (0x1C, grid + 0x10), (0x34, grid)))
    for call, shared in ((0x22, 0x8014175C), (0x3C, 0x80141768)):
        for pattern in (b" Start:\x02", b" End  :\x02"):
            use(row + call, 0xB4, shared, pattern)

    # Original firmware spells "Spread Sheet" on earlier revisions. The
    # exact message IDs, padded alternatives and native buffer are verified;
    # both spellings use the single SH4A translation, not a parallel catalog.
    for sheet_frame, call, buffer, mid, shared, canonical, legacy in (
        (
            SHEET_NAME,
            0x1C,
            0x44,
            0x270,
            0x801B778A,
            b"Spreadsheet Name     \0",
            b"Spread Sheet Name    \0",
        ),
        (
            SHEET_LIST,
            len(SHEET_LIST),
            0xBC,
            0x271,
            0x801B7CE2,
            b"Spreadsheet List     \0",
            b"Spread Sheet List    \0",
        ),
    ):
        base = locate(rom, sheet_frame)
        if sheet_frame == SHEET_NAME:
            targets(base, ((2, locate_grid), (0xC, getter), (0x12, grid)))
            check_word(rom, base + 0xA, mid)
        else:
            targets(base, ((0, locate_grid), (0xC, getter), (0x16, grid)))
            check_word(rom, base + 8, buffer)
            check_word(rom, base + 0xA, mid)
            check_word(rom, base + 0x14, buffer)
        original = messages[mid]
        if original not in (canonical, legacy):
            raise ValueError("Unverified SH3 spreadsheet message")
        use(base + call, buffer, shared, canonical, original=original)

    # The Sequence entry form uses the original six labels and a dedicated
    # 0x140-byte frame-relative source. Never repaint the editable expression,
    # variable, start/end/increment value or target cell.
    locate(rom, b"".join(label.ljust(12, b"\0") for label in SHEET_SEQUENCE_PREFIXES))
    late = rom.count(SHEET_SEQUENCE) != 1
    base = locate(rom, SHEET_SEQUENCE_LATE if late else SHEET_SEQUENCE)
    targets(
        base,
        ((0x12 if late else 0x1C, locate_grid), (0x26, getter), (0x2E if late else 0x2C, grid)),
    )
    check_word(rom, base + (0x22 if late else 0x24), 0x277)
    if late:
        row = base + 0xD2
        if rom[row : row + 16] != bytes.fromhex("d240e515420b64e37d013d878bb19175"):
            raise ValueError("Unverified late SH3 sequence normal row")
        targets(base, ((0x92, grid + 0x10), (0xD2, grid)))
        selected, normal = base + 0x98, base + 0xDA
    else:
        targets(base, ((0x90, grid + 0x10), (0x9C, grid)))
        selected, normal = base + 0x98, base + 0xA4
    message(base, 0x36, 0xC, 0x22 if late else 0x24, 0x277, 0x801B867A)
    for call, shared in ((selected, 0x801B86E6), (normal, 0x801B86F2)):
        for label in SHEET_SEQUENCE_PREFIXES:
            use(call, 0x140, shared, label + b"\x02")

    validate_rows(rules, locale)
    return rules, list(guards.values())
