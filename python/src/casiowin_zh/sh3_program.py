# SPDX-License-Identifier: GPL-3.0-only
"""SH3 program-manager titles and confirmation dialogs, from the shared locale."""

from dataclasses import replace
from pathlib import Path

from casiowin_zh.catalog import LOCALE, ContextRule, load_context
from casiowin_zh.portable_renderer import NativeABI, locate, read_literal
from casiowin_zh.porting import discover_tables, english_table
from casiowin_zh.renderer import BASE
from casiowin_zh.sh3_context import ContextGuard, discover_error_rows
from casiowin_zh.sh3_link import message_id, validate_rows

PROGRAM_LIST = bytes.fromhex(
    "2fe62fd62fc66d532fb62fa62f962f864f227f902f421f61bafd64d3d234420b0009e501d933490b64536cf3945c"
    "7c0cd331430b65c3e515db304b0b64c3d83052d122288b16ed08ee0265e3490be401e5154b0b64837e013ed28bf6"
    "e504490be4019442d224420b65c3e5154b0b64c3a05e0009"
)

PROGRAM_NEW = bytes.fromhex("d933e501490b6453945465f3d331430b7574e515d23064f3420b7474")

PROGRAM_SEARCH = bytes.fromhex("e501db2e4b0b645365f39445d32d430b7520d22ce51564f3420b7420")

PROGRAM_RENAME = bytes.fromhex("e501dc1a4c0b645365f3941cd319430b7524d218e51564f3420b7424")

PROGRAM_DELETE = bytes.fromhex(
    "2fe66043d3372fd62fc62fb64f227fc880f4430be405d234420be404db336ef384f4dc33dd3388018f0e7e08e502"
    "4c0be401944e4d0b65e34b0b64e3e5034c0be4019447a00d65e3e5024c0be40194424d0b65e34b0b64e3e5034c0b"
    "e40165e3943a4d0b00094b0b64e365e34d0be402e5044c0be4014b0b64e365e34d0be403e5054c0be4014b0b64e3"
)


def bind_program_context(
    rom: bytes, abi: NativeABI, locale: Path = LOCALE
) -> tuple[list[ContextRule], list[ContextGuard]]:
    if abi.architecture != "sh3":
        raise ValueError("Expected SH3 program manager ABI")
    messages = english_table(discover_tables(rom), "message").entries
    catalog = load_context(locale / "context.tsv")
    getter = discover_error_rows(rom, abi)[0].getter
    grid = BASE + abi.grid
    rows: list[ContextRule] = []
    guards: list[ContextGuard] = []

    def targets(base: int, literals: tuple[tuple[int, int], ...]) -> None:
        if any(read_literal(rom, base + off) != dest for off, dest in literals):
            raise ValueError("Unverified SH3 program-manager native target")

    def bind(base: int, call: int, buffer: int, mid: int, shared: int) -> None:
        if not 0 <= mid < len(messages):
            raise ValueError("Missing SH3 program-manager message ID")
        known = [r for r in catalog if r.caller == shared and r.pattern == messages[mid]]
        if len(known) != 1:
            raise ValueError("Unverified SH3 program-manager message")
        caller = BASE + base + call
        rows.append(replace(known[0], caller=caller))
        guards.append(ContextGuard(caller, buffer))

    base = locate(rom, PROGRAM_LIST)
    targets(base, ((0x24, grid - 0x34), (0x30, getter), (0x38, grid + 0x12E), (0x64, getter)))
    if (message_id(rom, base + 0x2C), message_id(rom, base + 0x62)) != (240, 241):
        raise ValueError("Unverified SH3 program list IDs")
    bind(base, 0x3E, 0xC, 240, 0x80106972)
    bind(base, 0x70, 0xC, 241, 0x801069AA)

    for anchor, locate_off, id_off, get_off, grid_off, mid, buffer, shared in (
        (PROGRAM_NEW, 0, 8, 12, 20, 242, 0x74, 0x80108940),
        (PROGRAM_SEARCH, 2, 10, 12, 18, 244, 0x20, 0x8010824E),
        (PROGRAM_RENAME, 2, 10, 12, 18, 245, 0x24, 0x80107F1C),
    ):
        base = locate(rom, anchor)
        targets(base, ((locate_off, grid - 0x34), (get_off, getter), (grid_off, grid + 0x12E)))
        if message_id(rom, base + id_off) != mid:
            raise ValueError("Unverified SH3 program form ID")
        bind(base, len(anchor), buffer, mid, shared)

    base = locate(rom, PROGRAM_DELETE)
    targets(base, ((0x1C, grid + 0xD2), (0x22, grid - 0x34), (0x24, getter)))
    for off, mid in ((0x32, 248), (0x42, 249), (0x4E, 250), (0x60, 251)):
        if message_id(rom, base + off) != mid:
            raise ValueError("Unverified SH3 program deletion message ID")
    for call, mid, shared in (
        (0x3C, 248, 0x80107CB8),
        (0x58, 250, 0x80107CDE),
        (0x6A, 251, 0x80107CF2),
        (0x7A, 2, 0x80107D02),
        (0x8A, 3, 0x80107D12),
    ):
        bind(base, call, 8, mid, shared)
    # Program completion is a native status label, not the user's
    # program text. Preserve the original blank prefix and status field.
    done_frame = bytes.fromhex(
        "903b73ff0f369038d32105fe430be4019434e515480b34fcd31e430b0009a44c0009952c"
    )
    if rom.count(done_frame) == 1:
        caller = locate(rom, done_frame) + 24
        if read_literal(rom, caller - 16) == grid - 0x34:
            rows.append(
                ContextRule(
                    BASE + caller,
                    0,
                    21,
                    17,
                    21,
                    b"                 Done\0",
                    "已完成",
                    0,
                    0,
                    "",
                )
            )
            guards.append(ContextGuard(BASE + caller, 0x17C))
    validate_rows(rows, locale)
    return rows, guards
