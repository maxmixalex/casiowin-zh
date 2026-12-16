# SPDX-License-Identifier: GPL-3.0-only
"""Bind the four-row solver failure and DYNA busy dialog to SH4A Grid calls.

The wait string also occurs in two unrelated dialogs. Short call windows
can identify those copies instead. Require a unique complete local frame,
the two native Grid targets and the same message getter in both paths.
A build with different code or text retains the original dialogs.
"""

from dataclasses import replace
from pathlib import Path

from casiowin_zh.build import OS_END, OS_START
from casiowin_zh.catalog import ERROR_TEXT, LOCALE, ContextRule, load_context
from casiowin_zh.portable_renderer import NativeABI, read_literal
from casiowin_zh.porting import discover_tables, english_table
from casiowin_zh.renderer import BASE

# Exact local frames, including the literal-pool displacements. No firmware
# address or whole-ROM identity is used to select a translation.
SOLVER_FRAMES = (
    bytes.fromhex(
        "d29000fe881b8b30de8fdd90420be40565f3e493751c4e0b644c4d0b6403e5034c0be40165f3e494e05c75"
        "1c644c4e0b0f464d0b6403e5044c0be401e05c65f3751c04fee06074014e0b0f464d0b6403e5054c0be401"
        "e06065f3751c04fe4e0b74014d0b6403a065e506420be404"
    ),
    bytes.fromhex(
        "e40160e3881bd28b8b30420be405de8a65f3e493751c4e0b644cdd884d0b6403e5034c0be40165f3e49475"
        "1c644ce0584e0b0f464d0b6403e5044c0be401e05804fe65f3751c7401e05c4e0b0f464d0b6403e5054c0b"
        "e401e05c04fe65f3751c4e0b74014d0b6403a062e506420b"
    ),
    bytes.fromhex(
        "e40160e3881b8b40d291420be405dd9165f3e493751c4d0b644cdb8f4b0b6403e5034c0be40165f3e49475"
        "1c644ce0584d0b0f464b0b6403e5044c0be401e05804fe65f3751c7401e05c4d0b0f464b0b6403e5054c0b"
        "e401e05c04fe65f3751c4d0b74014b0b6403a06fe50664f3"
    ),
)
DYNA_FRAMES = (
    bytes.fromhex(
        "e401d7889479470b65f3d188410b6403e5034e0be40165f364c34b0b7c01d683db84460b6403d180e50441"
        "0be40164c3dc7d4c0b65f3d77ddc7e470b64034b0be4054c0be406d27b"
    ),
    bytes.fromhex(
        "65f3d1826403de7f410bec7fe503e401db7e4e0b4c0865f34b0b64c3d67c460b6403d178e504e401410b7c"
        "0164c3dc764c0b65f3d776db76470b6403dc754b0be4054c0be406d273"
    ),
    bytes.fromhex(
        "65f3d1896403de86410bec7fe503e401db844e0b4c0865f34b0b64c3d682460b6403d17fe504e401410b7c"
        "0164c3dc7d4c0b65f3d77cdb7d470b6403dc7b4b0be4054c0be406d27a"
    ),
)
SOLVER_LINES = (b"Can't Solve!", b"Adjust initial", b" value or bounds.", b"Then try again.")
PREFIX = b"\xf9\xc9" * 2
WAIT = PREFIX + b"One Moment Please\0"


def _locate(rom: bytes, patterns: tuple[bytes, ...]) -> tuple[int, int] | None:
    matches = []
    for number, pattern in enumerate(patterns):
        pos = rom.find(pattern, OS_START, OS_END)
        if pos < 0:
            continue
        if pos % 2 or rom.find(pattern, pos + 1, OS_END) >= 0:
            return None
        matches.append((number, pos))
    return matches[0] if len(matches) == 1 else None


def bind_dialogs(rom: bytes, abi: NativeABI) -> list[ContextRule]:
    if abi.architecture != "sh4a":
        return []
    solver = _locate(rom, SOLVER_FRAMES)
    dyna = _locate(rom, DYNA_FRAMES)
    if solver is None or dyna is None:
        return []
    s_layout, s = solver
    d_layout, d = dyna
    early = s_layout == 0
    if (s_layout, d_layout) not in {(0, 0), (1, 1), (2, 1), (2, 2)}:
        return []
    # Include the preceding MOV.W and all literal slots in the OS interval.
    if min(s, d - 4) < OS_START or max(s, d) + 0x300 > OS_END:
        return []
    grid = BASE + abi.grid
    getter = read_literal(rom, s + (8 if early else 14))
    mid = d + (4 if early else -4)
    address = mid + 4 + 2 * rom[mid + 1]
    # MOV.W loads zero-based message 507. Resource entries include the
    # language name at index zero. The getter returns entry 508.
    if (
        not BASE + OS_START <= getter < BASE + OS_END
        or read_literal(rom, d + (2 if early else 16)) != getter
        or read_literal(rom, s + (10 if early else 26)) != grid + (0xA8 if early else 0xA0)
        or read_literal(rom, d + (30 if early else 28)) != grid + (0xA8 if early else 0xA0)
        or read_literal(rom, d + (38 if early else 34)) != grid - 0x22
        or rom[mid] != 0x94
        or address + 2 > OS_END
        or int.from_bytes(rom[address : address + 2], "big") != 507
    ):
        return []
    entries = english_table(discover_tables(rom), "message").entries
    sources = [PREFIX + line.ljust(17) + b"\0" for line in SOLVER_LINES]
    if len(entries) <= 508 or list(entries[147:151]) != sources or entries[508] != WAIT:
        return []
    start = BASE + s + (30 if early else 32)
    result = [
        ContextRule(start + offset, 0, 0, 2, 19, source, ERROR_TEXT[line.strip()], 0, 0, "")
        for offset, source, line in zip((0, 24, 50, 72), sources, SOLVER_LINES, strict=True)
    ]
    caller = BASE + d + (38 if early else 34)
    result.append(
        ContextRule(caller, 0, 0, 2, 19, WAIT, ERROR_TEXT[WAIT[len(PREFIX) : -1]], 0, 0, "")
    )
    return result


# Linear-mode solver calls use the same field widths and built-in
# English tokens as the earlier 02.02 layout. Validate the complete
# set of normalized destinations before using those catalog entries.
LINEAR_CALLS = (
    (
        bytes.fromhex("40080bfe64f3d57b450b34bce056400806fe976836708b01"),
        bytes.fromhex("e050400804fed15b410be515e050400804fed254420b65a3"),
        bytes.fromhex("e050400804fed135410be515e050400804fed62e460b65b3"),
        bytes.fromhex("e050400804fed727470be515d728470b0009e248420864f3"),
        bytes.fromhex("e0734008d24a04fe420be515a1570009e0734008d24704fe"),
        bytes.fromhex("e0734008d24704fe420be515a14f0009e36f430833fc6232"),
        bytes.fromhex("e0734008d24e04fe420be51560a388018b0de076400801fd"),
    ),
    (
        bytes.fromhex("40080bfe64f3d542450b34bce056400806fe974236708b01"),
        bytes.fromhex("e050400804fed1ae410be515e050400804fed2ac420b65a3"),
        bytes.fromhex("e050400804fed188410be515e050400804fed686460b65b3"),
        bytes.fromhex("e050400804fed779470be515d77e470b0009e248420864f3"),
        bytes.fromhex("e0734008d22004fe420be515a1770009e0734008d21d04fe"),
        bytes.fromhex("e0734008d21d04fe420be515a16f0009e16f410831fc6512"),
        bytes.fromhex("e0734008d24304fe420be515609388018b0de076400807fd"),
    ),
)
LINEAR_SOURCES = (
    0x800EF6E0,
    0x800F0D8E,
    0x800F0E26,
    0x800F0E60,
    0x800F15C4,
    0x800F15D4,
    0x800F17FA,
)
LINEAR_TARGETS = (0xA0, 0xDE, 0xDE, 0xDE, 0xE6, 0xDE, 0xDE)


def bind_linear_calls(rom: bytes, abi: NativeABI, locale: Path = LOCALE) -> list[ContextRule]:
    if abi.architecture != "sh4a" or abi.legacy:
        return []
    first = _locate(rom, tuple(row[0] for row in LINEAR_CALLS))
    if first is None:
        return []
    sites = {}
    for i, (frame, source, target) in enumerate(
        zip(LINEAR_CALLS[first[0]], LINEAR_SOURCES, LINEAR_TARGETS, strict=True)
    ):
        match = _locate(rom, (frame,))
        if match is None:
            return []
        caller = match[1] + 12
        if (
            caller > OS_END - 0x400
            or read_literal(rom, caller - (6 if i < 4 else 8)) != BASE + abi.grid + target
        ):
            return []
        sites[source] = BASE + caller
    if list(sites.values()) != sorted(set(sites.values())):
        return []
    return [
        replace(r, caller=sites[r.caller])
        for r in load_context(locale / "context-legacy.tsv")
        if r.caller in sites
    ]
