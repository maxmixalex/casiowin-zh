# SPDX-License-Identifier: GPL-3.0-only
"""Native SH3 LINK dialog rows, with verified message and option sources."""

from dataclasses import replace
from pathlib import Path

from casiowin_zh.build import OS_END, OS_START
from casiowin_zh.catalog import LOCALE, ContextRule, context_text_width, load_context, load_glyphs
from casiowin_zh.portable_renderer import NativeABI, locate, read_literal
from casiowin_zh.porting import discover_tables, english_table
from casiowin_zh.renderer import BASE
from casiowin_zh.sh3_context import (
    MEMORY_HEADER_SOURCE,
    STAT_STACK_BASE,
    ContextGuard,
    discover_error_rows,
)

# Original LINK row iterator: a message ID is loaded from the page's list,
# the native getter writes into SP+0, and three enumerated IDs append a
# native ROM string before the single unbounded Grid call. No user text.
LINK_FRAME = bytes.fromhex(
    "2fe62fd62fc62fb62fa62f962f864f22d32f7fcc430b6b43d82eea07dd2fe401d92d6c432448"
    "8f026ef3a079000965c3d32b430be40162b22228896bd32965e3430b64b260b2914030108907"
    "913e30108910913c3010891aa0320009628022288f0364e3d520a0010009d5204d0b0009a026"
    "0009d31e603088018f0364e3d51da0010009d51c4d0b0009a0190009d31b603088028f036403"
    "d519a003000924488b04d5184d0b64e3a00a0009604388038f0364e3d514a0010009d5144d0b"
    "0009d313430b64e3a0270009"
)
LINK_APPEND = bytes.fromhex("2fe62fd64f226d437ffc2f52bf8e64536e03bf8b64d364d3340ca00465f27eff")
# Message IDs and exact unpadded originals. Native padding is checked below.
LINK_ROWS = (
    (356, b"Communication", "通信"),
    (359, b"F1:Transmit", "发送"),
    (360, b"F2:Receive", "接收"),
    (361, b"Data Select", "数据选择"),
    (365, b"Transmitting...", "正在发送..."),
    (381, b"AC :Cancel", "取消"),
    (390, b"Receiving...", "正在接收..."),
    (501, b"F1:Main Memory", "主存"),
    (556, b"Select Data Type", "选择数据类型"),
    (563, b"Select Cable Type", "选择线缆类型"),
    (565, b"F1:USB cable", "USB线缆"),
    (566, b"F2:3Pin cable", "三针线缆"),
    (567, b"Wakeup Enable", "唤醒设置"),
    (569, b"F1:On", "开"),
    (570, b"F2:Off", "关"),
    (571, b"Capture Set Mode", "截屏模式设置"),
    (573, b"F1:Memory", "主存"),
    (574, b"F2:ScreenCapture", "截屏"),
    (575, b"F3:Projector", "投影"),
    (576, b"F4:ScreenReceiver", "屏幕接收"),
    (583, b"Select Trans Type", "选择发送方式"),
    (585, b"F1:Select", "选择"),
    (586, b"F2:Current", "当前"),
    (587, b"Select Trans Data", "选择发送数据"),
    (657, b"F2:Storage Memory", "存储区"),
    (658, b"F3:SD Card", "SD卡"),
)
LINK_OPTIONS = (
    (553, b"Cable Type   :", "线缆类型", ((0x64, b"USB", ""), (0x6A, b"3pin", "三针"))),
    (554, b"Wakeup       :", "唤醒设置", ((0x7E, b"On", "开"), (0x84, b"Off", "关"))),
    (
        555,
        b"Capture      :",
        "截屏模式",
        (
            (0x98, b"S.Capt", "屏幕"),
            (0xA2, b"Proj", "投影"),
            (0xB4, b"S.Recv", "接收"),
            (0xBA, b"Memory", "主存"),
        ),
    ),
)


def link_caller(rom: bytes, abi: NativeABI) -> int:
    """Require the complete local frame and original native getter/Locate/Grid."""
    start = locate(rom, LINK_FRAME)
    if (
        abi.architecture != "sh3"
        or read_literal(rom, start + 0x30) != BASE + abi.grid - 0x34
        or read_literal(rom, start + 0x3C) != discover_error_rows(rom, abi)[0].getter
        or read_literal(rom, start + 0xC0) != BASE + abi.grid + 0xD2
        or rom[start + 0xCA : start + 0xD0] != bytes.fromhex("0229022a022b")
    ):
        raise ValueError("Unverified SH3 LINK frame targets")
    append = read_literal(rom, start + 0x1C) - BASE
    if (
        not OS_START <= append <= OS_END - len(LINK_APPEND)
        or rom[append : append + len(LINK_APPEND)] != LINK_APPEND
    ):
        raise ValueError("Unverified SH3 LINK native append")
    for _, _, _, options in LINK_OPTIONS:
        for offset, expected, _ in options:
            ptr = read_literal(rom, start + offset) - BASE
            if (
                not OS_START <= ptr <= OS_END - len(expected) - 1
                or rom[ptr : ptr + len(expected) + 1] != expected + b"\0"
            ):
                raise ValueError("Unverified SH3 LINK option source")
    return BASE + start + 0xC6


def shared_main_memory(locale: Path) -> str:
    """Use the existing SH4A title term, independent of display padding."""
    rows = [
        r
        for r in load_context(locale / "context.tsv")
        if r.caller == 0x80192AE8 and r.pattern == b"\xf9\xc9\xf9\xc9 Main Memory     \0"
    ]
    if len(rows) != 1:
        raise ValueError("Missing shared Main Memory translation")
    return rows[0].translation.strip()


def bind_link_context(
    rom: bytes, abi: NativeABI, locale: Path = LOCALE
) -> tuple[list[ContextRule], list[ContextGuard]]:
    caller = link_caller(rom, abi)
    messages = english_table(discover_tables(rom), "message").entries
    rows: list[ContextRule] = []
    for mid, original, translation in LINK_ROWS:
        pattern = messages[mid] if mid < len(messages) else None
        if (
            pattern is None
            or not pattern.endswith(b"\0")
            or pattern[:-1].rstrip(b" ") != original
            or not 21 <= len(pattern) - 1 <= 51
        ):
            raise ValueError("Unverified SH3 LINK message row")
        if mid == 501:
            translation = shared_main_memory(locale)
        # Keep original F-key/AC shortcut and colon untouched.
        start = original.index(b":") + 1 if b":" in original else 0
        rows.append(ContextRule(caller, 0, 0, start, 21, pattern, translation, 0, 0, ""))
    for mid, prefix, translation, options in LINK_OPTIONS:
        if mid >= len(messages) or messages[mid] != prefix + b"\0":
            raise ValueError("Unverified SH3 LINK option prefix")
        for _, suffix, text in options:
            rows.append(
                ContextRule(
                    caller,
                    0,
                    0,
                    0,
                    13,
                    prefix + suffix + b"\0",
                    translation,
                    14 if text else 0,
                    14 + len(suffix) if text else 0,
                    text,
                )
            )
    dialog_rows, dialog_guards = link_dialog_context(rom, abi)
    rows.extend(dialog_rows)
    validate_rows(rows, locale)
    return rows, [ContextGuard(caller, STAT_STACK_BASE), *dialog_guards]


def validate_rows(rows: list[ContextRule], locale: Path) -> None:
    glyphs = load_glyphs(locale / "glyphs.json", supplement=locale / "glyphs-sh3.json")
    for row in rows:
        for text, cells in (
            (row.translation, row.end - row.start),
            (row.secondary_translation, row.secondary_end - row.secondary_start),
        ):
            if context_text_width(text, True) > cells * 6 or any(
                ord(ch) >= 128
                and (ch not in glyphs or glyphs[ch].code is None or glyphs[ch].scope == "help")
                for ch in text
            ):
                raise ValueError("SH3 application translation does not fit the verified field")


# Original four-line LINK completion panel. The middle and final message
# slots come from the native getter, with a separate SP+0x10 buffer.
LINK_DIALOG_FRAME = bytes.fromhex(
    "2fe62fd62fc62fb64f227fbcd3241f431f511f62430be405d222420be404e502dc214c0be401"
    "6df3de217d10db1f65d34e0b54f34b0b6403e5034c0be40165d34e0b54f14b0b6403e504"
    "4c0be40165d34e0b54f24b0b6403e5054c0be40165d34e0be4014b0b6403"
)
MEMORY_ROOT = bytes.fromhex(
    "2fe6e5012fd62fc62fb64f22dd4b7fcc4d0b6453dc4a6bf3de4a94874c0b65b364034e0be515"
    "e5024d0be401d4464e0be515e5034d0be40194794c0b65b364034e0be515e5044d0be4019471"
    "4c0b65b364034e0be515e5054d0be401d33b430b00092008890594644c0b65b36403a002e515"
    "e515d4364e0b0009e5064d0be40194584c0b65b364034e0be515e5074d0be40194504c0b65b3"
    "64034e0be5157f344f266bf66cf66df6000b6ef6"
)
# Formatter creates seven ASCII number/space cells before appending one of
# two native resource strings. Verify all numeric branches and the Grid call.
MEMORY_FREE_FRAME = bytes.fromhex(
    "2fe6e630d5202fd62fc6ed01d31f2fb62fa6eb004f226ab37fcc6cf36e42430b64c3d21b3e228b024e194e09ea01e420d6183e628f0d65c3d21761e3420b6063d316703025006063430b61e36e03a0016db32540d712e53066c33e728f0d7601d20d61e3420b6073d30c703026006073430b61e36e03a0166db32dd88912a0122640"
)
MEMORY_FREE_TAIL = bytes.fromhex(
    "265066c397753e728f0d7602d23b61e3420b6073d33a703026006073430b61e36e03a0056db32dd88901a00126402650976066c33e728f0d760361e3d22f420b60737030d32e26006073430b61e36e03a0056db32dd88901a00126402650e76466c33e728f0d7604d22461e3420b6073d323703026006073430b61e36e03a0056db32dd88901a00126402650e70a66c33e728f0c760561e3d218420b60737030d31726006073430b61e3a0056e032dd88901a0012640265060e3703080c665c32aa88d0375079416a00100099414d20d420b0009d30ce507430be401d20b420b64c37f344f266af66bf66cf66df6000b6ef6"
)
MEMORY_ROWS = (
    (0x1A, 0x26, 500, b"Memory Manager", "存储管理"),
    (0x38, 0x44, 501, b"F1:Main Memory", "主存"),
    (0x4A, 0x56, 657, b"F2:Storage Memory", "存储区"),
    (0x66, 0x7A, 658, b"F3:SD Card", "SD卡"),
    (0x80, 0x8C, 502, b"F4:Backup", "备份"),
    (0x92, 0x9E, 503, b"F5:Optimization", "优化"),
)


def message_id(rom: bytes, pos: int) -> int:
    if rom[pos] != 0x94:
        raise ValueError("Expected native message ID load")
    addr = pos + 4 + 2 * rom[pos + 1]
    if not OS_START <= addr <= OS_END - 2:
        raise ValueError("Message ID outside OS")
    return int.from_bytes(rom[addr : addr + 2], "big")


def exact_message(messages: list[bytes | None], mid: int, expected: bytes) -> bytes:
    if mid >= len(messages) or messages[mid] != expected:
        raise ValueError("Unverified SH3 application message")
    return expected


def link_dialog_context(rom: bytes, abi: NativeABI) -> tuple[list[ContextRule], list[ContextGuard]]:
    base = locate(rom, LINK_DIALOG_FRAME)
    getter = discover_error_rows(rom, abi)[0].getter
    if (
        read_literal(rom, base + 0x20) != BASE + abi.grid - 0x34
        or read_literal(rom, base + 0x28) != getter
        or read_literal(rom, base + 0x2C) != BASE + abi.grid + 0xD2
    ):
        raise ValueError("Unverified SH3 LINK dialog targets")
    messages = list(english_table(discover_tables(rom), "message").entries)
    rows = []
    for offset, mid, text, translated in (
        (0x48, 374, b"   Terminated!   ", "      已终止"),
        (0x48, 371, b"    Complete!    ", "      已完成"),
        (0x68, 1, b"   Press:[EXIT]  ", "    按[EXIT]键"),
    ):
        pattern = exact_message(messages, mid, b"\xf9\xc9\xf9\xc9" + text + b"\0")
        rows.append(
            ContextRule(BASE + base + offset, 0, 0, 2, 2 + len(text), pattern, translated, 0, 0, "")
        )
    guards = [ContextGuard(BASE + base + offset, 0x10) for offset in (0x48, 0x68)]
    return rows, guards


# Native directory header, empty-list, search, and storage wait routes.
# The call sequences exclude relocated absolute literal pools; all original
# message IDs, source stack layouts and native renderer targets are verified.
MEMORY_TITLE = bytes.fromhex(
    "2fe66e53d37f2fd62fc62fb62fa62f962f864f227ff81f41430b2f62dc7ae5014c0b6453db79e5154b0b54f1d878"
    "e029"
)

MEMORY_EMPTY = bytes.fromhex(
    "2fe62fd62fc62fb62fa64f226a53de0e7fc82f426bf360a0600cc9f088008d047b0488108903a0200009a01e0009"
    "9404a01d65b3"
)

MEMORY_EMPTY_TAIL = bytes.fromhex(
    "94a265b34e0b0009de51e5014e0b6453dd50e5154d0b64f2e5024e0be401e515dc4d4d0b64c3e5034e0be401e515"
    "4d0b64c3e5044e0be401e5154d0b64b3"
)

MEMORY_FOLDER = bytes.fromhex("db34e5014b0b645395449444d332430b35fc6403d231420be515")

MEMORY_SEARCH = bytes.fromhex("da33e5014a0b645395429442d331430b35fc6403d230420be515")

MEMORY_WAIT = bytes.fromhex(
    "2fc62fb64f224f127fdc8b00645324488b2fd337430b0009d237420be405de36e5024e0be401dc356bf3dd35945c"
    "4c0b65b34d0b6403e5034e0be40194554c0b65b34d0b6403e5044e0be401944e4c0b65b34d0b6403"
)

MEMORY_MAIN_CALL = bytes.fromhex("d825992665f37520480b64936403d32265e3430b66d3")

MEMORY_STORAGE_CALL = bytes.fromhex("950c35fcd20a420b64e365e3d309960536fc430b64b3ade5")


def bind_memory_directory_context(
    rom: bytes, abi: NativeABI, locale: Path = LOCALE
) -> tuple[list[ContextRule], list[ContextGuard]]:
    if abi.architecture != "sh3":
        raise ValueError("Expected SH3 MEMORY ABI")
    messages = list(english_table(discover_tables(rom), "message").entries)
    catalog = load_context(locale / "context.tsv")
    getter = discover_error_rows(rom, abi)[0].getter
    grid = BASE + abi.grid
    rows: list[ContextRule] = []
    guards: list[ContextGuard] = []

    def targets(base: int, literals: tuple[tuple[int, int], ...]) -> None:
        if any(read_literal(rom, base + off) != dest for off, dest in literals):
            raise ValueError("Unverified SH3 directory native target")

    def shared(source: int, pattern: bytes) -> ContextRule:
        known = [r for r in catalog if r.caller == source and r.pattern == pattern]
        if len(known) != 1:
            raise ValueError("Missing shared directory translation")
        return known[0]

    def add(row: ContextRule, caller: int, buffer: int) -> None:
        rows.append(replace(row, caller=BASE + caller))
        guard = ContextGuard(BASE + caller, buffer or STAT_STACK_BASE)
        if guard not in guards:
            guards.append(guard)

    title = locate(rom, MEMORY_TITLE)
    targets(title, ((0x1C, grid - 0x34), (0x24, grid + 0x12E)))
    # Verify the original main-memory message getter and storage path both
    # pass their native title buffers to the shared title-only function.
    main = locate(rom, MEMORY_MAIN_CALL)
    targets(main, ((0, getter), (0xE, BASE + title)))
    pos = main + 2  # MOV.W ...,r9; message ID 504
    if (
        rom[pos] != 0x99
        or int.from_bytes(rom[pos + 4 + 2 * rom[pos + 1] : pos + 6 + 2 * rom[pos + 1]], "big")
        != 504
    ):
        raise ValueError("Unverified SH3 main directory title ID")
    storage = locate(rom, MEMORY_STORAGE_CALL)
    targets(storage, ((0xC, BASE + title),))
    main_text = exact_message(messages, 504, b"Main Mem             \0")
    exact_message(messages, 505, b"Storage Mem\0")
    add(
        ContextRule(0, 0, 21, 0, 21, main_text, shared_main_memory(locale), 0, 0, ""),
        title + 0x2C,
        MEMORY_HEADER_SOURCE,
    )
    storage_rule = shared(0x80112958, b"Storage Mem[\x02")
    add(storage_rule, title + 0x2C, MEMORY_HEADER_SOURCE)

    empty = locate(rom, MEMORY_EMPTY)
    tail = empty + 0x6A
    if rom[tail : tail + len(MEMORY_EMPTY_TAIL)] != MEMORY_EMPTY_TAIL:
        raise ValueError("Unverified SH3 empty-directory frame")
    targets(empty, ((0xE, getter), (0x72, grid - 0x34), (0x7A, grid + 0x12E)))
    if message_id(rom, tail) != 672:
        raise ValueError("Unverified SH3 empty-directory message ID")
    no_data = exact_message(messages, 672, b"       No Data       \0")
    translated = shared(0x80113562, b"\xf9\xc9\xf9\xc9     No Data     \0").translation.strip()
    add(ContextRule(0, 0, 21, 0, 21, no_data, "        " + translated, 0, 0, ""), tail + 0x3E, 4)
    add(storage_rule, tail + 0x18, 0x8C)
    # The empty-directory helper also serves eActivity. Check its alternate
    # native message ID and reuse the same original stack-buffer guards.
    if message_id(rom, empty + 0x2E) != 535:
        raise ValueError("Unverified SH3 empty-activity message ID")
    exact_message(messages, 534, b"eAct List  \0")
    no_files = exact_message(messages, 535, b"     No Files        \0")
    add(shared(0x8010E314, no_files), tail + 0x3E, 4)
    activity_rule = shared(0x8010E2F0, b"eAct List  [\x02")
    add(activity_rule, tail + 0x18, 0x8C)
    add(activity_rule, title + 0x2C, MEMORY_HEADER_SOURCE)

    search = locate(rom, MEMORY_SEARCH)
    targets(search, ((0, grid - 0x34), (0xC, getter), (0x14, grid + 0x12E)))
    pos = search + 8  # MOV.W ...,r5; stack offset 0xb8
    if (
        rom[pos] != 0x95
        or int.from_bytes(rom[pos + 4 + 2 * rom[pos + 1] : pos + 6 + 2 * rom[pos + 1]], "big")
        != 0xB8
        or message_id(rom, search + 0xA) != 544
    ):
        raise ValueError("Unverified SH3 directory search buffer")
    add(
        shared(0x80112E20, exact_message(messages, 544, b"Search               \0")),
        search + len(MEMORY_SEARCH),
        0xB8,
    )

    folder = locate(rom, MEMORY_FOLDER)
    targets(folder, ((0, grid - 0x34), (0xC, getter), (0x14, grid + 0x12E)))
    pos = folder + 8
    if (
        rom[pos] != 0x95
        or int.from_bytes(rom[pos + 4 + 2 * rom[pos + 1] : pos + 6 + 2 * rom[pos + 1]], "big")
        != 0xDC
        or message_id(rom, folder + 0xA) != 329
    ):
        raise ValueError("Unverified SH3 folder name buffer or message ID")
    add(
        shared(0x8010FDEA, exact_message(messages, 329, b"Folder Name          \0")),
        folder + len(MEMORY_FOLDER),
        0xDC,
    )

    wait = locate(rom, MEMORY_WAIT)
    targets(wait, ((0x1E, grid - 0x34), (0x26, getter), (0x2A, grid + 0xD2)))
    if message_id(rom, wait + 0x3C) != 508:
        raise ValueError("Unverified SH3 directory wait message ID")
    add(
        shared(0x8010E23C, exact_message(messages, 508, b"\xf9\xc9\xf9\xc9One Moment Please\0")),
        wait + 0x46,
        0,
    )
    validate_rows(rows, locale)
    return rows, guards


def bind_memory_context(
    rom: bytes, abi: NativeABI, locale: Path = LOCALE
) -> tuple[list[ContextRule], list[ContextGuard]]:
    base = locate(rom, MEMORY_ROOT)
    free = locate(rom, MEMORY_FREE_FRAME)
    getter = discover_error_rows(rom, abi)[0].getter
    if (
        abi.architecture != "sh3"
        or read_literal(rom, base + 0xC) != BASE + abi.grid - 0x34
        or read_literal(rom, base + 0x14) != getter
        or read_literal(rom, base + 0x18) != BASE + abi.grid + 0x12E
        or rom[free + 0xA4 : free + 0xA4 + len(MEMORY_FREE_TAIL)] != MEMORY_FREE_TAIL
        or read_literal(rom, free + 0x172) != getter
        or read_literal(rom, free + 0x178) != BASE + abi.grid - 0x34
        or read_literal(rom, free + 0x180) != BASE + abi.grid + 0xD2
        or message_id(rom, free + 0x16A) != 347
        or message_id(rom, free + 0x170) != 339
    ):
        raise ValueError("Unverified SH3 MEMORY targets")
    messages = list(english_table(discover_tables(rom), "message").entries)
    rows = []
    for load, caller, mid, original, translated in MEMORY_ROWS:
        if message_id(rom, base + load) != mid:
            raise ValueError("Unverified SH3 MEMORY message ID")
        if mid == 501:
            translated = shared_main_memory(locale)
        pattern = exact_message(messages, mid, original.ljust(21) + b"\0")
        start = original.index(b":") + 1 if b":" in original else 0
        rows.append(
            ContextRule(BASE + base + caller, 0, 21, start, 21, pattern, translated, 0, 0, "")
        )
    for mid, suffix, translated in (
        (339, b" Bytes Free  ", " 字节可用"),
        (347, b" KBytes Free  ", " KB可用"),
    ):
        exact_message(messages, mid, suffix + b"\0")
        for count in range(1, 8):
            pattern = b" " * (7 - count) + b"\x01" * count + suffix + b"\0"
            rows.append(
                ContextRule(
                    BASE + free + 0x186, 0, 0, 7, 7 + len(suffix), pattern, translated, 0, 0, ""
                )
            )
    validate_rows(rows, locale)
    guards = [ContextGuard(caller, STAT_STACK_BASE) for caller in sorted({r.caller for r in rows})]
    directory_rows, directory_guards = bind_memory_directory_context(rom, abi, locale)
    return rows + directory_rows, guards + directory_guards
