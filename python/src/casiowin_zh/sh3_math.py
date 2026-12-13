# SPDX-License-Identifier: GPL-3.0-only
"""Native SH3 equation, graph and table headings using the shared locale.

The source guards are original frame-relative buffers. Verify code anchors,
message IDs and native Grid/getter/Locate destinations before binding them.
Only the reviewed title/label fields are repainted, never formula/number cells.
"""

from dataclasses import replace
from pathlib import Path

from casiowin_zh.build import OS_END, OS_START
from casiowin_zh.catalog import (
    LOCALE,
    ContextRule,
    load_context,
    load_menus,
    portable_context_label,
)
from casiowin_zh.portable_renderer import NativeABI, locate, read_literal
from casiowin_zh.porting import discover_tables, english_table
from casiowin_zh.renderer import BASE
from casiowin_zh.sh3_context import (
    GRAPH_HEADING_SOURCE,
    MATRIX_ROW_PARENT,
    SHEET_ROW_SOURCE,
    ContextGuard,
    discover_error_rows,
)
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


# The original Fill/Store/Recall editor shares a title and two data rows.
# Verify the two compiler layouts, their original literal destinations and
# stack-relative buffers; the middle normal row reuses both buffer origins.
SHEET_TRANSFER = bytes.fromhex(
    "eb02dd261f63d8249a413afce5014d0b6453953d35fc54f2d322430b54416403480be515"
)
SHEET_TRANSFER_LATE = bytes.fromhex(
    "eb02dd251f63d8239a2f3afce5014d0b6453952b35fc54f2d321430b54416403480be515"
)
SHEET_TRANSFER_ROWS = bytes.fromhex(
    "50f588018b2060c388018b0de5024d0be401d31ee515430b64a3e5034d0be401e5159426a02034fc"
    "e5024d0be401e515480b64a3e5034d0be401941ae515d313430b34fca033000960c388018b21e5024d0be401"
    "e515940cd20d420b34fce5034d0be401e51564a3480b0009a01f0009"
)
SHEET_TRANSFER_ROWS_LATE = bytes.fromhex(
    "50f588018b3460c388018b21e5024d0be401e515d30d430b64a3e5034d0be4019403e515a03434fc"
)
SHEET_TRANSFER_TAIL = bytes.fromhex("e5024d0be401e515946d480b34fce5034d0be401d235e515420b64a3")
SHEET_TRANSFER_TAIL_LATE = bytes.fromhex(
    "e5024d0be401e515480b64a3e5034d0be401e5159466d334430b34fca022000960c388018b10e5024d0be401"
    "945ae515d22d420b34fce5034d0be401e51564a3480b0009a00e0009e5024d0be401e5159448480b34fc"
    "e5034d0be401d222e515420b64a3"
)
SHEET_TRANSFER_FIELDS = (
    b"Cell      :",
    b"Cell Range:",
    b"1st Cell  :",
    b"Var Name  :",
    b"List[1~26]:",
    b"File[1~6] :",
    b"Mat Name  :",
)
SHEET_TRANSFER_TITLES = (
    b"Store In Variable Mem\0",
    b"Store In List Memory \0",
    b"Store In File Memory \0",
    b"Store In Mat Memory  \0",
    b"Recall From List Mem \0",
    b"Recall From File Mem \0",
    b"Recall From Mat Mem  \0",
)


# Native jump dialog: early and late builds differ only in literal-pool
# displacements; the original 0x64 buffer and Locate/Grid calls are common.
SHEET_GOTO = bytes.fromhex(
    "d339430b81fed238420be403e503dd374d0b645365f39462d336430b7564d235e51364f3420b7464"
    "e5044d0be403945765f3d32f430b7530e513d22e64f3420b7430e5054d0be408d42cd32c430b0009eb006df37d2862d3"
)
SHEET_GOTO_LATE = bytes.fromhex(
    "d33b430b81fed23a420be403e503dd394d0b645365f39463d338430b7564d237e51364f3420b7464"
    "e5044d0be403945865f3d331430b7530e513d23064f3420b7430e5054d0be408d42ed32e430b0009eb006df37d2862d3"
)
SHEET_DELETE = bytes.fromhex(
    "7fc41f41430be405d23a420be404dc39e5024c0be401db386df3de387d0894604e0b65d34b0b6403"
    "e5034c0be40194594e0b65d34b0b6403e5044c0be40165d34e0be4024b0b6403e5054c0be40165d34e0be4034b0b6403"
)


# Delete all cells, not the spreadsheet file itself. The two compiler
# layouts use distinct stack offsets and literal pools; keep both exact.
SHEET_CLEAR_ALL = bytes.fromhex(
    "2fe26be3d34a430be404e502d249420be40195879487d348430b35fc9482e513d246420b34fc"
    "e504d342430be4019579d24135fc420be4029474e513d33f430b34fc"
    "e505d23b420be401956bd33a35fc430be4039466e513d238420b34fc"
)
SHEET_CLEAR_ALL_LATE = bytes.fromhex(
    "905d0f36d332430be404e502d231420be40195559455d330430b35fc9450e513d22e420b34fc"
    "e504d32a430be4019547d22935fc420be4029442e513d327430b34fc"
    "e505d223420be4019539d32235fc430be4039434e513d220420b34fc"
)


# The native matrix editor has a dedicated deletion frame. Later SH3 builds
# share the Yes/No rows between matrix and vector deletion. Bind both
# original title branches and the shared responses, with the SP+4 source.
MATRIX_DELETE = bytes.fromhex(
    "2fe62fd62fc62fb64f227fc8d34a430be405d24a420be404dd496ef394867e044d0b65e3dc47e5024c0be401db464b0b64e3"
    "947c4d0b65e3e5034c0be4014b0b64e365e34d0be402e5044c0be4014b0b64e365e34d0be403e5054c0be4014b0b64e3"
)
MATRIX_DELETE_LATE = bytes.fromhex(
    "2fe62fd62fc62fb64f227fc8d33c2f42430be405d23b420be4046ef360f2db3adc3a8801dd3a8f0b7e0494624d0b65e3e5024b0be4014c0b64e3"
    "945ba00a65e394594d0b65e3e5024b0be4014c0b64e3945265e34d0b0009e5034b0be4014c0b64e365e34d0be402e5044b0be4014c0b64e365e34d0be403e5054b0be4014c0b64e3"
)
MATRIX_CLEAR = bytes.fromhex(
    "2fe62fd62fc62fb64f22d32b7fc8430be405d22a420be4056ef3944a7e04dd284d0b65e3e502dc274c0be401db274b0b64e3"
    "943f4d0b65e3e5034c0be4014b0b64e394384d0b65e3e5044c0be4014b0b64e365e34d0be402e5054c0be4014b0b64e365e34d0be403e5064c0be4014b0b64e3"
)
MATRIX_CLEAR_LATE = bytes.fromhex(
    "2fe62fd62fc62fb64f22d3147fc82f42430be405d213420be405db126ef360f2dc12dd1288018f267e0494154d0b65e3e5024b0be4014c0b64e3"
    "940e4d0b65e3e5034b0be4014c0b64e39407a02565e3"
)
MATRIX_CLEAR_TAIL = bytes.fromhex(
    "949c4d0b65e3e5024b0be4014c0b64e394954d0b65e3e5034b0be4014c0b64e3948e65e34d0b0009e5044b0be4014c0b64e3"
    "65e34d0be402e5054b0be4014c0b64e365e34d0be403e5064b0be4014c0b64e3"
)


# The row helper saves its caller's PR at SP+4. The normal/inverse Grid
# calls receive only entries of its native row pointer array. Restrict
# matching to the reviewed list/title parents, never other helper callers.
MATRIX_ROW_HELPER = bytes.fromhex(
    "2fe66e632fd62fc62fb66c432fa66b732f967b01da323eb22f864f22d82e7ffcd92e2f528d14ed0065e3480b64f2"
    "53f93e30890560d340084a0b04cea004000960d34008490b04ce7e013eb28fec7d017f044f2668f669f66af66bf66cf66df6000b6ef6"
)
MATRIX_LIST_EARLY = bytes.fromhex(
    "e200905ae701d33166732f266573430b04fe9050e70703fee602905002fe904e323872022f2604fe4408904903fe343cd327430be501"
)
MATRIX_LIST_LATE = bytes.fromhex(
    "2fd6e701906a6673d3386573430b04fe9061e70703fee602906102fe905f323872022f2604fe4408905a03fe343cd32f430be501"
)
MATRIX_DIMENSION = bytes.fromhex("e204d312e7032f26e602e501430b64d3e204d30ee7052f266623e503430b")


# The matrix row-operation dialog uses one native message buffer and four
# fixed ROM strings (43-byte records). Never bind user-entered formulas.
ROW_OP_EARLY = bytes.fromhex(
    "d924e501490b6453da2395379437d323430b35fc64034a0be515ec006ec3e40460e3400803de33b089027e013e438bf7e502490be401e515d319e42b0e47041a4a0b343ce503490be401d4164a0be515"
)
ROW_OP_LATE = bytes.fromhex(
    "e501d924490b6453da2495379437d323430b35fc64034a0be515ec006ec3e40460e3400803de33b089027e013e438bf7e502490be401d31ae515e42b0e47041a4a0b343ce503490be401d4164a0be515"
)
ROW_OP_LABELS = (
    (b" Swap Row m\xe6\x94Row n\0", "交换m行与n行"),
    (b" k\xa9Row m\xe6\x91Row m\0", "m行取k倍"),
    (b" k\xa9Row m+Row n\xe6\x91Row n\0", "将m行的k倍加到n行"),
    (b" Row m+Row n\xe6\x91Row n\0", "将m行加到n行"),
)


# The list-number selector is shared by STAT and other applications. The
# SH3 implementation assembles a variable upper limit in the stack buffer;
# only the reviewed 1..26 list range may use the existing SH4A label.
LIST_NUMBER_DIALOG = bytes.fromhex(
    "2fe62fd62fc66d53d32a2fb62fa64f227fbc2f42430be405d227420be403e503dc264c0be4016ef394407e10"
    "d325db24430b65e34b0b6403e5044c0be4019436d220420b65e34b0b6403d51fd31f430b64e3e60ad21e65f3"
    "7504420b64d365f3da1c75044a0b64e3e30a3d338902d51a4a0b64e3d5194a0b64e3e5054c0be4034b0b64e3"
)
LIST_NUMBER_TITLE = b"\xf9\xc9\xf9\xc9Select List No.  \0"
LIST_NUMBER_RANGE = b"  List[1~26]:   \0"


# The native numeric input dialog has the same frame on all reviewed SH3
# builds. Reuse the existing exact Fix/Sci strings; other numeric input
# prompts are unaffected by these localized rules.
NUMBER_DIALOG = bytes.fromhex(
    "2fe62fd62fc62fb64f227fb8d3391f441f511f621f73430be4056cf3dd36db2fde3650f488038d047c1488048912a02f0009"
    "d333430be403e5034e0be40165c34b0b54f14d0b6403e5044e0be40165c3a01854f2d22a420be404e5024e0be40165c34b0b54f14d0b6403"
    "e5034e0be40165c34b0b54f24d0b6403e5044e0be40154f365c34b0b00094d0b6403a003ec05e2ffa03b2f2265c34e0be403e05c4d0b04fe"
)
NUMBER_TITLE = b"\xf9\xc9\xf9\xc9Select Number    \0"
NUMBER_RANGES = (
    b"    Fix[0~9]:    \0",
    b"    Sci[0~9]:    \0",
    b"  List[1~26]:    \0",
    b"   File[1~6]:    \0",
    b"  Pict[1~20]:    \0",
)
NUMBER_TITLES = (
    NUMBER_TITLE,
    b"\xf9\xc9\xf9\xc9Select List No.  \0",
    b"\xf9\xc9\xf9\xc9Select File No.  \0",
)


# Shared eActivity and CONICS drawing frames. The relocated message getter
# and native Grid calls are verified independently of the instruction bytes.
CONIC_SELECT = bytes.fromhex(
    "2fe62fd62fc62fb62fa62f962f866873db1d4f227fc481f26053e50181f42f614b0b6453"
    "dc1965f3940fd319430b750c64034c0be515"
)
EACT_NAME = bytes.fromhex("e501d92f490b645365f39441d32e430b756cd22d6403420be515")


def bind_math_context(
    rom: bytes, abi: NativeABI, locale: Path = LOCALE
) -> tuple[list[ContextRule], list[ContextGuard]]:
    if abi.architecture != "sh3":
        raise ValueError("Expected SH3 math application ABI")
    messages = english_table(discover_tables(rom), "message").entries
    catalog = load_context(locale / "context.tsv") + [
        r
        for r in load_context(locale / "context-portable.tsv")
        if r.caller in (0x8016C5D8, 0x8016C5E4)
    ]
    getter = discover_error_rows(rom, abi)[0].getter
    grid = BASE + abi.grid + 0x12E
    locate_grid = BASE + abi.grid - 0x34
    rules: list[ContextRule] = []
    guards: dict[int, ContextGuard] = {}
    shared_source_guards: list[ContextGuard] = []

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

    # Check the complete original dialog and its message/format literals.
    # Unknown firmware layouts retain native text; a numeric range other
    # than 26 is deliberately not rewritten to the canonical list range.
    if rom.count(LIST_NUMBER_DIALOG, OS_START, OS_END) == 1:
        base = locate(rom, LIST_NUMBER_DIALOG)
        targets(
            base,
            ((0x20, locate_grid), (0x2C, getter), (0x2E, BASE + abi.grid + 0xD2), (0x40, getter)),
        )
        check_word(rom, base + 0x28, 439)
        check_word(rom, base + 0x3E, 440)
        if (
            messages[439] != LIST_NUMBER_TITLE
            or messages[440] != b"\xf9\xc9\xf9\xc9                 \0"
        ):
            raise ValueError("Unverified SH3 list-number dialog messages")
        for offset, expected in ((0x4A, b"  List[1~\0"), (0x6E, b" \0"), (0x74, b"]:   \0")):
            pos = read_literal(rom, base + offset) - BASE
            if (
                not OS_START <= pos <= OS_END - len(expected)
                or rom[pos : pos + len(expected)] != expected
            ):
                raise ValueError("Unverified SH3 list-number format literal")
        use(base + 0x38, 0x10, 0x80169BE0, LIST_NUMBER_TITLE)
        use(base + 0x84, 0x10, 0x80169C3A, b"  List[1~26]:    \0", original=LIST_NUMBER_RANGE)

    if rom.count(NUMBER_DIALOG, OS_START, OS_END) == 1:
        base = locate(rom, NUMBER_DIALOG)
        targets(
            base,
            (
                (0xC, BASE + abi.grid + 0x4E8),
                (0x1C, BASE + abi.grid + 0xD2),
                (0x1E, getter),
                (0x20, locate_grid),
            ),
        )
        if messages[437] != NUMBER_TITLE:
            raise ValueError("Unverified SH3 numeric selector message")
        # Both title branches call the same native getter; the third call
        # receives the complete caller-owned range buffer at SP+0x78.
        for pattern in NUMBER_TITLES:
            use(base + 0x48, 0x14, 0x80169BE0, pattern)
        use(base + 0x6A, 0x14, 0x80169BE0, NUMBER_TITLE)
        use(base + 0x6A, 0x14, 0x80169C08, b"\xf9\xc9\xf9\xc9Select           \0")
        for pattern in NUMBER_RANGES:
            use(base + 0xA2, 0x78, 0x80169C3A, pattern)

    base = locate(rom, CONIC_SELECT)
    targets(base, ((0x10, locate_grid), (0x24, grid), (0x2A, getter)))
    message(base, len(CONIC_SELECT), 0xC, 0x28, 0x11B, 0x8009886C)

    base = locate(rom, EACT_NAME)
    targets(base, ((2, locate_grid), (0xC, getter), (0x12, grid)))
    message(base, len(EACT_NAME), 0x6C, 0xA, 0x21F, 0x8010F284)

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

    # GRAPH, TABLE and DYNA share a heading function. Preserve the original colon
    # and function-type suffix (Y=, r=, Param, ...).
    if rom.count(GRAPH_TABLE) == 1:
        base = locate(rom, GRAPH_TABLE)
        targets(base, ((8, locate_grid), (0x24, grid)))
        buffer = 0x1EC
        dynamic_buffer = 0x264
        check_word(rom, base + 0x18, 0xFE98)
    else:
        base = locate(rom, GRAPH_TABLE_GII)
        targets(base, ((0x1A, locate_grid), (0x22, grid)))
        buffer = 0x78
        dynamic_buffer = 0x1F0
    for pattern in (
        b"Graph Func  :Param\0",
        b"Table Func  :Param\0",
        b"Graph Func  :\x02",
        b"Table Func  :\x02",
        b"Dynamic Func:Param\0",
        b"Dynamic Func:\x02",
    ):
        use(base + 0x2C, buffer, 0x80168356, pattern)
    caller = BASE + base + 0x2C
    del guards[caller]
    shared_source_guards.extend(
        ContextGuard(caller, GRAPH_HEADING_SOURCE, value=offset)
        for offset in (buffer, dynamic_buffer)
    )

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
        for pattern in dict.fromkeys(VIEW_PREFIXES):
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
        use(row + call, 0xB4, 0x80170170, b" a\xe5\xdeStr:\x02")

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
    sequence_table = locate(
        rom, b"".join(label.ljust(12, b"\0") for label in SHEET_SEQUENCE_PREFIXES)
    )
    # The five inline editors use the same native immutable label table.
    # Match the two observed compiler layouts and original Grid destination;
    # preserve the source label, numeric input and edit behavior.
    editor_frames = (
        bytes.fromhex("65b3d341430be4019078d340430b04fe6ef32fa260a31fa17e202ea0"),
        bytes.fromhex("65b3d341430be4019078d340430b04fe6ef32fa260a31fa17e282ea0"),
    )
    editor_sites = [locate(rom, frame) + 16 for frame in editor_frames if rom.count(frame) == 1]
    if len(editor_sites) == 1:
        editor = editor_sites[0]
        targets(editor, ((-6, BASE + abi.grid + 0xD2),))
        for index, label in enumerate(SHEET_SEQUENCE_PREFIXES[:5]):
            rule = next(r for r in catalog if r.caller == 0x801B71FC and r.pattern == label + b"\0")
            rules.append(replace(rule, caller=BASE + editor))
            shared_source_guards.append(
                ContextGuard(BASE + editor, 0, value=BASE + sequence_table + index * 12)
            )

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

    # Bind the original shared Fill/Store/Recall frame, not the file or
    # calculator model identity. R10 is SP+0x1e4; the second source is
    # SP+0x1b0. Store and recall exchange which row owns each buffer.
    late = rom.count(SHEET_TRANSFER) != 1
    head = SHEET_TRANSFER_LATE if late else SHEET_TRANSFER
    base = locate(rom, head)
    targets(base, ((2, locate_grid), (6, grid), (0x18, getter)))
    check_word(rom, base + 8, 0x1E4)
    check_word(rom, base + 0x12, 0x24C)
    transfer_title = base + len(head)
    row_frame, tail = (
        (SHEET_TRANSFER_ROWS_LATE, SHEET_TRANSFER_TAIL_LATE)
        if late
        else (SHEET_TRANSFER_ROWS, SHEET_TRANSFER_TAIL)
    )
    row, rest = (0x152, 0x1A2) if late else (0x12C, 0x1BE)
    if (
        rom[transfer_title + row : transfer_title + row + len(row_frame)] != row_frame
        or rom[transfer_title + rest : transfer_title + rest + len(tail)] != tail
    ):
        raise ValueError("Unverified SH3 spreadsheet transfer row frame")
    if late:
        targets(
            transfer_title,
            (
                (0x166, grid + 0x10),
                (0x1B8, grid + 0x10),
                (0x1D2, grid + 0x10),
                (0x1FE, grid + 0x10),
            ),
        )
        offsets = (0x16C, 0x1AE, 0x1BE, 0x1D8, 0x1E6, 0x1F8, 0x206)
        words = (0x172, 0x1B6, 0x1CE, 0x1F2)
    else:
        targets(
            transfer_title,
            (
                (0x13E, grid + 0x10),
                (0x16A, grid + 0x10),
                (0x184, grid + 0x10),
                (0x1D2, grid + 0x10),
            ),
        )
        offsets = (0x146, 0x160, 0x170, 0x18A, 0x198, 0x1CC, 0x1DA)
        words = (0x14E, 0x166, 0x182, 0x1C6)
    for offset in words:
        check_word(rom, transfer_title + offset, 0x1B0)
    fields = (*SHEET_TRANSFER_FIELDS, *((b"Vct Name  :",) if late else ()), b" Formula  :")
    locate(rom, b"".join(label + b"\0" for label in fields))
    for mid, pattern in enumerate(SHEET_TRANSFER_TITLES, 0x27A):
        if messages[mid] != pattern:
            raise ValueError("Unverified SH3 spreadsheet transfer title")
        use(transfer_title, 0x24C, 0x801B9AC6, pattern)

    # The shared soft-key vocabulary also supplies the Fill title; its
    # original full message is distinct from the existing SH4A call rules.
    menus = load_menus(locale / "menus.tsv")
    fill = next(m.translation for m in menus if m.index == 207 and m.source == "Fill")
    formula = next(
        r.translation for r in catalog if r.caller == 0x8016AB2A and r.pattern == b"Formula\0"
    )

    def bind_label(
        caller: int, buffer: int, start: int, end: int, pattern: bytes, translation: str
    ) -> None:
        caller += BASE
        rules.append(ContextRule(caller, 0, 21, start, end, pattern, translation, 0, 0, ""))
        guards[caller] = ContextGuard(caller, buffer)

    if messages[0x278] != b"Fill                 \0":
        raise ValueError("Unverified SH3 Fill title")
    bind_label(transfer_title, 0x24C, 0, 21, messages[0x278], fill)
    if late:
        if (
            messages[0x38D] != b"Recall From Vct Mem  \0"
            or messages[0x38B] != b"Store In Vct Memory  \0"
        ):
            raise ValueError("Unverified SH3 vector transfer title")
        use(transfer_title, 0x24C, 0x801B9AC6, messages[0x38D])
        # Later SH3 has a vector store title absent from the older SH4A
        # context rows. Compose the existing Store In and Vct vocabulary.
        store = next(
            r.translation
            for r in catalog
            if r.caller == 0x8014007E and r.pattern == b"\xf9\xc9\xf9\xc9Store In         \0"
        )
        vector = next(m.translation for m in menus if m.index == 1113 and m.source == "Vct")
        bind_label(transfer_title, 0x24C, 0, 21, messages[0x38B], store + vector)

    (
        store_first,
        store_first_normal,
        store_second,
        recall_first,
        common_normal,
        recall_first_normal,
        recall_second,
    ) = offsets
    for call, shared in ((store_first, 0x801B9BE4), (store_first_normal, 0x801B9C74)):
        for field in fields[:2]:
            use(transfer_title + call, 0x1E4, shared, field + b"\x02")
    for call, buffer, shared in (
        (store_second, 0x1B0, 0x801B9BF2),
        (common_normal, SHEET_ROW_SOURCE, 0x801B9C84),
    ):
        for field in fields[3:7]:
            use(transfer_title + call, buffer, shared, field + b"\x02")
        if late:
            use(transfer_title + call, buffer, 0x801B9C9E, b"Vct Name  :\x02")
    for call, shared in ((recall_first, 0x801B9C9E), (recall_first_normal, 0x801B9CBC)):
        for field in fields[4:-1]:
            use(transfer_title + call, 0x1B0, shared, field + b"\x02")
        bind_label(transfer_title + call, 0x1B0, 1, 10, b" Formula  :\x02", formula)
    for call, buffer, shared in (
        (recall_second, 0x1E4, 0x801B9CAC),
        (common_normal, SHEET_ROW_SOURCE, 0x801B9CCC),
    ):
        use(transfer_title + call, buffer, shared, b"1st Cell  :\x02")
        use(transfer_title + call, buffer, 0x801B9BE4, b"Cell Range:\x02")

    # Jump title and file deletion confirmation use their own verified
    # native buffers. Cell: is already handled by bind_fixed_context; do
    # not register a second hook for the same fixed ROM source.
    jump = SHEET_GOTO if rom.count(SHEET_GOTO) == 1 else SHEET_GOTO_LATE
    base = locate(rom, jump) + 0x28
    targets(
        base,
        (
            (-0x1A, locate_grid),
            (-0x10, getter),
            (-0xA, grid),
            (0xA, getter),
            (0x12, grid),
            (0x22, grid - 0x5C),
        ),
    )
    check_word(rom, base - 0x12, 0x275)
    check_word(rom, base + 6, 0x276)
    cell = read_literal(rom, base + 0x20) - BASE
    if rom[cell : cell + 6] != b"Cell:\0":
        raise ValueError("Unverified SH3 jump cell label")
    message(base, 0, 0x64, -0x12, 0x275, 0x8017B922)

    base = locate(rom, SHEET_DELETE) + 0x28
    targets(base, ((-0x1A, locate_grid), (-0x12, grid - 0x5C), (-0xE, getter)))
    check_word(rom, base - 0xA, 0x272)
    check_word(rom, base + 6, 0x273)
    for call, mid, shared in (
        (0, 0x272, 0x801B7AA8),
        (0x20, 2, 0x801B7AC8),
        (0x30, 3, 0x801B7AD8),
    ):
        original = messages[mid]
        if original is None:
            raise ValueError("Missing SH3 sheet deletion message")
        use(base + call, 8, shared, original)

    clear = SHEET_CLEAR_ALL if rom.count(SHEET_CLEAR_ALL) == 1 else SHEET_CLEAR_ALL_LATE
    base = locate(rom, clear)
    buffer = 0xB0 if clear == SHEET_CLEAR_ALL else 0xC8
    targets(
        base,
        tuple((offset, locate_grid) for offset in (0xC, 0x28, 0x44))
        + tuple((offset, getter) for offset in (0x16, 0x30, 0x4C))
        + tuple((offset, grid) for offset in (0x20, 0x3C, 0x58)),
    )
    for offset in (0x12, 0x1C, 0x2E, 0x38, 0x4A, 0x54):
        check_word(rom, base + offset, buffer)
    check_word(rom, base + 0x14, 0x279)
    for call, mid, shared in (
        (0x26, 0x279, 0x8017B184),
        (0x42, 2, 0x8017B19A),
        (0x5E, 3, 0x8017B1B0),
    ):
        original = messages[mid]
        if original is None:
            raise ValueError("Missing SH3 clear-all-cells message")
        use(base + call, buffer, shared, original)

    # Matrix list and dimension title: verify the complete native helper,
    # both callers of the list and the independent dimension-title frame.
    helper = locate(rom, MATRIX_ROW_HELPER)
    targets(
        helper,
        ((0x14, BASE + abi.grid + 0xD2), (0x1C, locate_grid), (0x20, BASE + abi.grid + 0xDE)),
    )
    late_list = rom.count(MATRIX_LIST_LATE) == 1
    list_frame = MATRIX_LIST_LATE if late_list else MATRIX_LIST_EARLY
    listing = locate(rom, list_frame)
    first_load, second_load = (8, 0x2E) if late_list else (6, 0x30)
    targets(listing, ((first_load, BASE + helper), (second_load, BASE + helper)))
    first_parent = listing + (0x10 if late_list else 0x12)
    body_parent = listing + len(list_frame)
    dimension = locate(rom, MATRIX_DIMENSION)
    targets(dimension, ((2, BASE + helper), (0x12, BASE + helper)))
    if rom[dimension + len(MATRIX_DIMENSION) : dimension + len(MATRIX_DIMENSION) + 2] != (
        b"\x54\xf3" if late_list else b"\x54\xf6"
    ):
        raise ValueError("Unverified SH3 dimension row frame")
    # The dimension title is rendered by the first call; the remaining rows
    # contain live numerical values and must remain native.
    # Selection changes, scroll and deletion use five further calls in the
    # same original list controller. Verify both the call setup and the
    # PC-relative loads of the preserved helper registers before admitting
    # these return addresses.
    loads: tuple[int, ...]
    if late_list:
        refresh = (
            (0x47A, "53e254414408490b343c"),
            (0x4AC, "544153e24408490b343c"),
            (0x6E8, "770266c376024a0be501"),
            (0x6FE, "2f16e70766134a0be501"),
            (0x724, "1f4253f144084a0b343c"),
        )
        loads = (0x2D8, 0x6C0)
    else:
        refresh = (
            (0x396, "669353e24408420b343c"),
            (0x3C8, "52e254414408410b342c"),
            (0x588, "3c9866c376024a0be501"),
            (0x59E, "e7072f1666134a0be501"),
            (0x5C4, "1f42440853f14a0b343c"),
        )
        loads = (0x37A, 0x3AA, 0x556)
    targets(listing, tuple((offset, BASE + helper) for offset in loads))
    for offset, setup in refresh:
        code = bytes.fromhex(setup)
        if rom[listing + offset - len(code) : listing + offset] != code:
            raise ValueError("Unverified SH3 matrix refresh call")
    body_parents = (body_parent, *(listing + offset for offset, _ in refresh))
    title_parents: tuple[int, ...] = (first_parent, dimension + 0x10)
    if late_list:
        # The native Matrix/Vector switch reuses r9 (loaded at 0x2D8)
        # for both the title and the selected/unselected list rows.
        switch = bytes.fromhex(
            "0009e70162e2667322b2657363e213b12fd6490b54e2"
            "e7076ae2e60263a2e50152a1323872022f2664a2440853e2490b343c7f08"
        )
        if rom[listing + 0x4CC : listing + 0x4CC + len(switch)] != switch:
            raise ValueError("Unverified SH3 matrix/vector switch frame")
        title_parents += (listing + 0x4E2,)
        body_parents += (listing + 0x4FE,)
    parents = (*title_parents, *body_parents)
    shared_rows = [r for r in catalog if r.caller in (0x8014FD9A, 0x8014FDA4)]
    for call, shared, permitted in ((0x3C, 0x8014FD9A, parents), (0x48, 0x8014FDA4, body_parents)):
        caller = BASE + helper + call
        for rule in shared_rows:
            if rule.caller != shared:
                continue
            matrix = rule.pattern.startswith((b"Matrix", b"Mat ", b"\xf9\xc9\xf9\xc9Dimension"))
            vector_row = late_list and rule.pattern.startswith((b"Vector", b"Vct "))
            if matrix or vector_row:
                rules.append(replace(portable_context_label(rule), caller=caller))
        # This helper can be reached from other applications; its parent's
        # saved PR must match one of the exact verified callers at runtime.
        shared_source_guards.extend(
            ContextGuard(caller, MATRIX_ROW_PARENT, value=BASE + parent) for parent in permitted
        )

    # Single/all matrix deletion; use the original message IDs and the
    # ordinary unbounded Grid wrapper, not a global string replacement.
    matrix_grid = BASE + abi.grid + 0xD2
    late_matrix = rom.count(MATRIX_DELETE_LATE) == 1
    base = locate(rom, MATRIX_DELETE_LATE if late_matrix else MATRIX_DELETE)
    if late_matrix:
        targets(base, ((0x24, getter), (0x1E, locate_grid), (0x20, matrix_grid)))
        for offset, mid in ((0x3A, 0xA5), (0x40, 0x391), (0x50, 0x392)):
            check_word(rom, base + offset, mid)
        title_call, literal, yes, no = 0x3A, 0x2A, 0x72, 0x82
    else:
        targets(base, ((0x18, getter), (0x24, locate_grid), (0x2C, matrix_grid)))
        check_word(rom, base + 0x32, 0xA5)
        title_call, literal, yes, no = 0x32, 0x1C, 0x52, 0x62
    message(base, title_call, 4, literal, 0xA4, 0x80150DB6)
    if late_matrix:
        message(base, 0x50, 4, 0x40, 0x391, 0x80150DD8)
    for call, mid, shared in ((yes, 2, 0x80150DF8), (no, 3, 0x80150E08)):
        original = messages[mid]
        if original is None:
            raise ValueError("Missing SH3 matrix confirmation message")
        use(base + call, 4, shared, original)

    base = locate(rom, MATRIX_CLEAR_LATE if late_matrix else MATRIX_CLEAR)
    if late_matrix:
        targets(base, ((0x22, getter), (0x1A, locate_grid), (0x20, matrix_grid)))
        if rom[base + 0x76 : base + 0x76 + len(MATRIX_CLEAR_TAIL)] != MATRIX_CLEAR_TAIL:
            raise ValueError("Unverified SH3 matrix/vector clear tail")
        for offset, mid in ((0x4A, 0xA8), (0x76, 0x393), (0x86, 0x394), (0x96, 0x395)):
            check_word(rom, base + offset, mid)
        first_call, second_call, literal, yes, no = 0x3A, 0x4A, 0x2A, 0xB8, 0xC8
    else:
        targets(base, ((0x1E, getter), (0x26, locate_grid), (0x2C, matrix_grid)))
        check_word(rom, base + 0x42, 0xA8)
        first_call, second_call, literal, yes, no = 0x32, 0x42, 0x1A, 0x62, 0x72
    message(base, first_call, 4, literal, 0xA6, 0x80150E5E)
    message(base, second_call, 4, first_call, 0xA7, 0x80150E72)
    if late_matrix:
        message(base, 0x86, 4, 0x76, 0x393, 0x80150EE2)
        message(base, 0x96, 4, 0x86, 0x394, 0x80150EF4)
    for call, mid, shared in ((yes, 2, 0x80150F14), (no, 3, 0x80150F24)):
        original = messages[mid]
        if original is None:
            raise ValueError("Missing SH3 matrix confirmation message")
        use(base + call, 4, shared, original)

    # The full instruction anchors and literal targets establish the native
    # call context. The second call additionally requires the exact ROM
    # source address of one of the four reviewed table records.
    row_op = ROW_OP_EARLY if rom.count(ROW_OP_EARLY) == 1 else ROW_OP_LATE
    base = locate(rom, row_op)
    targets(base, ((0 if row_op == ROW_OP_EARLY else 2, locate_grid), (8, grid), (0xE, getter)))
    check_word(rom, base + 0xA, 0x94)
    check_word(rom, base + 0xC, 0xA3)
    title = b"Row Operation        \0"
    if messages[0xA3] != title:
        raise ValueError("Unverified SH3 row operation title")
    caller = BASE + base + 0x1A
    rules.append(ContextRule(caller, 0, 21, 0, 21, title, "行变换", 0, 0, ""))
    guards[caller] = ContextGuard(caller, 0x94)
    table = read_literal(rom, base + (0x38 if row_op == ROW_OP_EARLY else 0x36))
    caller = BASE + base + 0x44
    for index, (pattern, text) in enumerate(ROW_OP_LABELS):
        ptr = table + 43 * index
        pos = ptr - BASE
        if not OS_START <= pos <= OS_END - len(pattern) or rom[pos : pos + len(pattern)] != pattern:
            raise ValueError("Unverified SH3 row operation text")
        rules.append(ContextRule(caller, 0, 21, 1, 21, pattern, text, 0, 0, ""))
        shared_source_guards.append(ContextGuard(caller, 0, value=ptr))

    validate_rows(rules, locale)
    return rules, [*guards.values(), *shared_source_guards]
