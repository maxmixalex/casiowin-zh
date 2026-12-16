# SPDX-License-Identifier: GPL-3.0-only
"""Reviewed native message-row batches from the portable UI audit.

Only complete local instruction frames, the original message getter, native
Grid destinations, stack source and exact English message IDs are admitted.
Unknown layouts remain native. These signatures never identify an entire ROM.
"""

from dataclasses import replace
from pathlib import Path

from casiowin_zh.build import OS_END, OS_START
from casiowin_zh.catalog import DATA, LOCALE, ContextRule, load_context
from casiowin_zh.native import sha256
from casiowin_zh.portable_renderer import NativeABI, read_literal
from casiowin_zh.porting import discover_tables, english_table
from casiowin_zh.renderer import BASE
from casiowin_zh.sh3_context import ContextGuard, discover_error_rows

# (frame, stack source, verified literal targets, native row offsets/IDs)
FRAMES = (
    # reset-options
    (
        bytes.fromhex(
            "2fe62fd62fc62fb64f227fccde244e0b64536bf3dc23dd2494384c0b65b34d0b6403e5024e0be401"
            "94374c0b65b34d0b6403e5034e0be40194304c0b65b34d0b6403e5044e0be40194294c0b65b34d0b"
            "6403"
        ),
        0x1,
        ((0xC, "locate"), (0x14, "getter"), (0x16, "grid0")),
        (
            (0x32, 0x28, 650, 0x80192866),
            (0x42, 0x38, 651, 0x80192878),
            (0x52, 0x48, 652, 0x8019288A),
        ),
    ),
    # reset-setup
    (
        bytes.fromhex(
            "4f227fc8d32a430be405d22a420be405dd22e5024d0be401dc226bf3de207b0494364e0b65b34c0b"
            "6403e5034d0be401942f4e0b65b34c0b6403e5054d0be40165b34e0be4024c0b6403"
            "e5064d0be40165b34e0be4034c0b6403"
        ),
        0x4,
        ((0x10, "locate"), (0x18, "grid0"), (0x1C, "getter")),
        (
            (0x2A, 0x20, 527, 0x801929BC),
            (0x3A, 0x30, 340, 0x801929CE),
            (0x4A, 0x44, 2, 0x801929DE),
            (0x5A, 0x54, 3, 0x801929EE),
        ),
    ),
    # reset-main
    (
        bytes.fromhex(
            "430be405d227420be405e502dd274d0be4016bf3dc267b04de2694344e0b65b34c0b6403e5034d0b"
            "e401942d4e0b65b34c0b6403e5054d0be40165b34e0be4024c0b6403"
            "e5064d0be40165b34e0be4034c0b6403"
        ),
        0x4,
        ((0xC, "locate"), (0x14, "grid0"), (0x18, "getter")),
        (
            (0x24, 0x1A, 527, 0x80192AD8),
            (0x34, 0x2A, 341, 0x80192AE8),
            (0x44, 0x3E, 2, 0x80192AF8),
            (0x54, 0x4E, 3, 0x80192B08),
        ),
    ),
    # reset-addin
    (
        bytes.fromhex(
            "430be405d227420be405e502dc274c0be4016df3de277d049435db254b0b65d34e0b6403e5034c0b"
            "e401942d4b0b65d34e0b6403e5054c0be40165d34b0be4024e0b6403"
            "e5064c0be40165d34b0be4034e0b6403"
        ),
        0x4,
        ((0xC, "locate"), (0x14, "grid0"), (0x1A, "getter")),
        (
            (0x24, 0x18, 527, 0x80192BF0),
            (0x34, 0x2A, 343, 0x80192C00),
            (0x44, 0x3E, 2, 0x80192C10),
            (0x54, 0x4E, 3, 0x80192C20),
        ),
    ),
    # reset-storage
    (
        bytes.fromhex(
            "4f22d3447fc8430be405d243420be405e502dd424d0be4016bf3dc417b04de4194724e0b65b34c0b"
            "6403e5034d0be401946b4e0b65b34c0b6403e5054d0be40165b34e0be4024c0b6403"
            "e5064d0be40165b34e0be4034c0b6403"
        ),
        0x4,
        ((0x12, "locate"), (0x1A, "grid0"), (0x1E, "getter")),
        (
            (0x2A, 0x20, 527, 0x80192D4C),
            (0x3A, 0x30, 344, 0x80192D5E),
            (0x4A, 0x44, 2, 0x80192D6E),
            (0x5A, 0x54, 3, 0x80192D7E),
        ),
    ),
    # reset-addin-storage
    (
        bytes.fromhex(
            "4f22d3287fc8430be405d227420be405e502dc264c0be4016df3de267d04943bdb244b0b65d34e0b"
            "6403e5034c0be40194334b0b65d34e0b6403e5044c0be401942c4b0b65d34e0b6403e5054c0be401"
            "65d34b0be4024e0b6403"
            "e5064c0be40165d34b0be4034e0b6403"
        ),
        0x4,
        ((0x12, "locate"), (0x1A, "grid0"), (0x20, "getter")),
        (
            (0x2A, 0x1E, 527, 0x80192EA6),
            (0x3A, 0x30, 343, 0x80192EB8),
            (0x4A, 0x40, 344, 0x80192ECA),
            (0x5A, 0x54, 2, 0x80192EDA),
            (0x6A, 0x64, 3, 0x80192EEA),
        ),
    ),
    # reset-main-storage
    (
        bytes.fromhex(
            "4f22d3287fc8430be406d227420be405e502dd264d0be4016bf3dc257b04de25943a4e0b65b34c0b"
            "6403e5034d0be40194334e0b65b34c0b6403e5044d0be401942c4e0b65b34c0b6403e5054d0be401"
            "65b34e0be4024c0b6403"
            "e5064d0be40165b34e0be4034c0b6403"
        ),
        0x4,
        ((0x12, "locate"), (0x1A, "grid0"), (0x1E, "getter")),
        (
            (0x2A, 0x20, 527, 0x80192FFC),
            (0x3A, 0x30, 341, 0x8019300E),
            (0x4A, 0x40, 344, 0x80193020),
            (0x5A, 0x54, 2, 0x80193030),
            (0x6A, 0x64, 3, 0x80193040),
        ),
    ),
    # reset-all
    (
        bytes.fromhex(
            "4f22d3247fc8430be405d223420be405e502dc224c0be4016df3de227d049433db204b0b65d34e0b"
            "6403e5034c0be401942b4b0b65d34e0b6403e5054c0be40165d34b0be4024e0b6403"
            "e5064c0be40165d34b0be4034e0b6403"
        ),
        0x4,
        ((0x12, "locate"), (0x1A, "grid0"), (0x20, "getter")),
        (
            (0x2A, 0x1E, 527, 0x80193176),
            (0x3A, 0x30, 345, 0x80193186),
            (0x4A, 0x44, 2, 0x80193196),
            (0x5A, 0x54, 3, 0x801931A6),
        ),
    ),
    # reset-sd
    (
        bytes.fromhex(
            "4f22d3447fc8430be405d243420be405e502dc424c0be4016bf3dd417b04de4194714d0b65b34e0b"
            "6403e5034c0be401946a4d0b65b34e0b6403e5054c0be40165b34d0be4024e0b6403"
            "e5064c0be40165b34d0be4034e0b6403"
        ),
        0x4,
        ((0x12, "locate"), (0x1A, "getter"), (0x1E, "grid0")),
        (
            (0x2A, 0x20, 728, 0x801933F0),
            (0x3A, 0x30, 346, 0x80193400),
            (0x4A, 0x44, 2, 0x80193410),
            (0x5A, 0x54, 3, 0x80193420),
        ),
    ),
    # backup
    (
        bytes.fromhex(
            "2fa64f227fbc61f32f327104d33c430be00ae501dd3b4d0b64536af3db3a7a10de3a94664b0b65a3"
            "64034e0be515e5024d0be401dc36e5154e0b64c3e5034d0be401e5154e0b64c3e5044d0be401e515"
            "4e0b64c3e5054d0be401944b4b0b65a364034e0be515e5064d0be40194434b0b65a364034e0be515"
        ),
        0x10,
        ((0x14, "locate"), (0x1C, "getter"), (0x20, "grid21")),
        (
            (0x2E, 0x22, 506, 0x80157C6A),
            (0x66, 0x5A, 510, 0x80157CA4),
            (0x78, 0x6C, 511, 0x80157CBA),
        ),
    ),
)

# Category-selector frame variants: classic/GII and Slim. The numeric prefix
# is assembled by the original renderer; the message-ID table is verified.
CATEGORY_FRAMES = (
    (
        bytes.fromhex(
            "6cf37c7063c362331f386133720171031f2963f31f1a62f3735c725d1f3361f31f24715e1f15e501"
            "d231420b6453945cd330430b65c36403d22f420be515"
        ),
        bytes.fromhex(
            "6593d22a7501420be401d32be631e500430b64c368e3389ce20a38238d066483e32051f866232130"
            "a00255f9662365c3d323430b0009d522d223420b64c355fa6483d02174ffd31a4408430b044e3d90"
            "8b05d31ee515430b64c3a0040009d315e515430b64c3790162e353f7329c32378bc6"
        ),
        0x42,
        0x84,
        0x9C,
        0xA8,
        (0x28, 0x30, 0x38, 0x44, 0x88, 0x94, 0xA0),
    ),
    (
        bytes.fromhex(
            "6cf37c7063c362331f386133720171031f2963f31f1a62f3735c725d1f3361f31f24715e1f15e501"
            "d21d420b6453941fd31c430b65c36403d21b420be515"
        ),
        bytes.fromhex(
            "662365c3d33f430b0009d53fd23f420b64c36483d03e74ffd33e440855fa430b044e3d908b05e515"
            "d33b430b64c3a0040009e515d339430b64c3790153f762e3329c32378ba5"
        ),
        0xB0,
        0xC4,
        0xDE,
        0xEA,
        (0x28, 0x30, 0x38, 0x44, 0xC8, 0xD8, 0xE4),
    ),
)


# Dynamic message IDs are selected by the original memory-dialog routine.
# Only the reviewed message IDs at these original row sites are admitted.
DYNAMIC_FRAMES = (
    (
        bytes.fromhex(
            "db2f6df3de30dc2f52f422288d087d2ce5024b0be40165d34c0b54f44e0b640353f123388907e503"
            "4b0be40165d34c0b54f14e0b640353f223388907e5044b0be40165d34c0b54f24e0b640353f32338"
            "8907e5054b0be40165d34c0b54f34e0b6403"
        ),
        0x2C,
        ((0, "locate"), (4, "grid0"), (6, "getter")),
        (
            (0x36, 0x80113562, (674, 677, 485, 133, 371)),
            (0x62, 0x8011359A, (1,)),
        ),
    ),
    (
        bytes.fromhex(
            "2fe62fd62fc62fb62fa64f22d32a7fb81f44e4001f516e431f621f732f42430be404e502da254a0b"
            "e4016cf3dd257c14db2365c34b0b54f44d0b6403e5034a0be40165c34b0b54f14d0b6403e5044a0b"
            "e40165c34b0b54f24d0b6403e5054a0be40165c34b0b54f34d0b6403"
        ),
        0x14,
        ((36, "locate"), (44, "grid0"), (48, "getter")),
        (
            (0x3C, 0x8011362A, (660, 682, 684, 680)),
            (0x5C, 0x8011364A, (662, 664)),
            (0x6C, 0x8011365A, (663,)),
        ),
    ),
)


def unique(rom: bytes, frame: bytes) -> int | None:
    return rom.find(frame, OS_START, OS_END) if rom.count(frame, OS_START, OS_END) == 1 else None


def message_id(rom: bytes, at: int) -> int:
    if rom[at] == 0xE4:
        return rom[at + 1]
    if rom[at] != 0x94:
        raise ValueError("Expected original message ID load")
    pos = at + 4 + 2 * rom[at + 1]
    return int.from_bytes(rom[pos : pos + 2], "big")


def bind_audit_rows(
    rom: bytes, abi: NativeABI, locale: Path = LOCALE
) -> tuple[list[ContextRule], list[ContextGuard]]:
    getter = discover_error_rows(rom, abi)[0].getter
    targets = {
        "locate": BASE + abi.grid - 0x34,
        "getter": getter,
        "grid0": BASE + abi.grid + 0xD2,
        "grid21": BASE + abi.grid + 0x12E,
    }
    messages = english_table(discover_tables(rom), "message").entries
    catalog = {(r.caller, r.pattern): r for r in load_context(locale / "context.tsv")}
    rules: list[ContextRule] = []
    guards: list[ContextGuard] = []
    for frame, buffer, loads, rows in FRAMES:
        base = unique(rom, frame)
        if base is None or any(read_literal(rom, base + at) != targets[t] for at, t in loads):
            continue
        found = []
        for call, at, mid, shared in rows:
            if message_id(rom, base + at) != mid or mid >= len(messages):
                break
            msg = messages[mid]
            if msg is None:
                break
            rule = catalog.get((shared, msg))
            # The early original OS used plural wording for these same
            # two verified reset message IDs and the same field geometry.
            singular = {
                (
                    341,
                    b"\xf9\xc9\xf9\xc9 Main Memories   \0",
                ): b"\xf9\xc9\xf9\xc9 Main Memory     \0",
                (
                    344,
                    b"\xf9\xc9\xf9\xc9 Storage Memories\0",
                ): b"\xf9\xc9\xf9\xc9 Storage Memory  \0",
            }.get((mid, msg))
            if rule is None and singular is not None:
                original = catalog.get((shared, singular))
                if original is not None:
                    rule = replace(original, pattern=msg)
            if rule is None:
                break
            found.append(replace(rule, caller=BASE + base + call))
        else:
            rules.extend(found)
            guards.extend(ContextGuard(r.caller, buffer) for r in found)
    for frame, buffer, dynamic_loads, dynamic_rows in DYNAMIC_FRAMES:
        base = unique(rom, frame)
        if base is None or any(
            read_literal(rom, base + at) != targets[t] for at, t in dynamic_loads
        ):
            continue
        for call, shared, ids in dynamic_rows:
            caller = BASE + base + call
            found = []
            for mid in ids:
                msg = messages[mid]
                rule = catalog.get((shared, msg)) if msg is not None else None
                # The eActivity optimizer uses the shared storage
                # notification with the original completion message ID.
                if rule is None and shared == 0x80113562 and mid == 371 and msg is not None:
                    rule = catalog.get((0x8014D366, msg))
                if rule is not None:
                    found.append(replace(rule, caller=caller))
            if found:
                rules.extend(found)
                guards.append(ContextGuard(caller, buffer))
    for head, tail, delta, table_at, reverse, normal, category_loads in CATEGORY_FRAMES:
        base = unique(rom, head)
        if base is None or rom[base + delta : base + delta + len(tail)] != tail:
            continue
        expected = (
            targets["locate"],
            getter,
            targets["grid21"],
            targets["locate"],
            getter,
            BASE + abi.grid + 0x13E,
            targets["grid21"],
        )
        if any(
            read_literal(rom, base + at) != v
            for at, v in zip(category_loads, expected, strict=True)
        ):
            continue
        table = read_literal(rom, base + table_at) - BASE
        ids = (*range(731, 742), 793, 794)
        if (
            not OS_START <= table <= OS_END - 52
            or rom[table : table + 52] != b"".join(i.to_bytes(4, "big") for i in ids)
            or message_id(rom, base + 0x2E) != 730
        ):
            continue
        found = []
        title_msg = messages[730]
        if title_msg is None:
            continue
        title = catalog.get((0x80092982, title_msg))
        if title is None:
            continue
        found.append(replace(title, caller=BASE + base + 0x3E))
        for number, mid in enumerate(ids, 1):
            msg = messages[mid]
            if msg is None:
                break
            pattern = f"{number:2d}:".encode("ascii") + msg
            for call, shared in ((reverse, 0x80092A54), (normal, 0x80092A60)):
                rule = catalog.get((shared, pattern))
                if rule is not None:
                    found.append(replace(rule, caller=BASE + base + call))
        if len(found) == 27:
            rules.extend(found)
            guards.extend(
                ContextGuard(caller, 0x70) for caller in sorted({r.caller for r in found})
            )
    # The original eActivity strip chooser shares its immutable type names
    # with the SH4A catalogue. The generated display rows retain scroll marks.
    strip_head = bytes.fromhex("73fe33a08b22d310430b64e3a02100090000fffe")
    strip_tail = bytes.fromhex("d335430b64e37d01e2063d278901af6b000964f3d331")
    strip_base = unique(rom, strip_head)
    if strip_base is not None:
        selected = strip_base + 12
        normal = selected + 0x46
        if (
            rom[normal - 6 : normal - 6 + len(strip_tail)] == strip_tail
            and read_literal(rom, selected - 6) == BASE + abi.grid + 0xDE
            and read_literal(rom, normal - 6) == BASE + abi.grid + 0xD2
        ):
            originals = {
                msg[4:-1].strip()
                for msg in messages
                if msg is not None and msg.startswith(b"\xf9\xc9\xf9\xc9")
            }
            for call, shared in ((selected, 0x800D62CE), (normal, 0x800D62D8)):
                for (site, pattern), rule in catalog.items():
                    if site != shared:
                        continue
                    text = pattern[4:-1].strip()
                    if text == b"Spreadsheet" and text not in originals:
                        text = b"SpreadSheet"
                        rule = replace(rule, pattern=pattern.replace(b"Spreadsheet", text))
                    if text in originals:
                        rules.append(replace(rule, caller=BASE + call))
                guards.append(ContextGuard(BASE + call, 0x18))

    solver, solver_guards = bind_linear_solver(rom, abi, locale)
    rules.extend(solver)
    guards.extend(solver_guards)
    extra, extra_guards = bind_scan_rows(rom, locale)
    rules.extend(extra)
    guards.extend(extra_guards)
    return rules, guards


def bind_scan_rows(
    rom: bytes, locale: Path = LOCALE, path: Path = DATA / "targets" / "sh3-audit-extra.tsv"
) -> tuple[list[ContextRule], list[ContextGuard]]:
    """Bind reviewed rows from native replay by unique complete local windows.

    The manifest records only small local instruction frames, observed native
    stack offsets or verified immutable literal loads, and existing catalogue
    identities. It is not a wildcard string replacement or OS fingerprint.
    Missing/ambiguous variants remain native; the normal caller/source guard
    and exact/prefix catalogue grammar still apply at every draw.
    """
    catalog = {
        (r.caller, r.pattern): r
        for r in (
            load_context(locale / "context.tsv") + load_context(locale / "context-legacy.tsv")
        )
    }
    rules: list[ContextRule] = []
    guards: dict[int, ContextGuard] = {}
    matched: set[tuple[int, bytes, int, int]] = set()
    for line in path.read_text(encoding="ascii").splitlines():
        if not line or line.startswith("#"):
            continue
        reference, offset, source, raw, shared, pattern = line.split("\t")
        frame = bytes.fromhex(raw)
        delta = int(offset, 16)
        kind, value = source.split(":")
        if (
            not BASE + OS_START <= int(reference, 16) < BASE + OS_END
            or not 12 <= delta <= len(frame) - 8
            or delta % 2
            or len(frame) % 2
            or not (
                frame[delta - 4] >> 4 == 0xB
                or (frame[delta - 4] >> 4 == 4 and frame[delta - 3] == 0x0B)
            )
        ):
            raise ValueError("Invalid reviewed SH3 scan frame")
        rule = catalog[int(shared, 16), bytes.fromhex(pattern)]
        if rule.date_layout or rule.duration_layout or rule.numeric_unit_gap:
            raise ValueError("Special layout requires an independent native binding")
        base = unique(rom, frame)
        if base is None:
            continue
        caller = BASE + base + delta
        if kind == "sp":
            stack = int(value, 16)
            if not 0 <= stack < 0x400:
                raise ValueError("Invalid reviewed SH3 scan stack source")
            guard = ContextGuard(caller, stack or 1)
        elif kind == "rom":
            load = int(value)
            if not -delta <= load <= -4 or load % 2 or rom[base + delta + load] >> 4 != 0xD:
                raise ValueError("Invalid reviewed SH3 scan literal load")
            ptr = read_literal(rom, base + delta + load)
            pos = ptr - BASE
            if (
                not rule.pattern.endswith(b"\0")
                or not OS_START <= pos <= OS_END - len(rule.pattern)
                or rom[pos : pos + len(rule.pattern)] != rule.pattern
            ):
                continue
            guard = ContextGuard(caller, ptr)
        else:
            raise ValueError("Unknown reviewed SH3 scan source")
        key = (caller, rule.pattern, rule.x, rule.bound)
        if key in matched or (caller in guards and guards[caller] != guard):
            raise ValueError("Conflicting reviewed SH3 scan frame")
        matched.add(key)
        guards[caller] = guard
        rules.append(replace(rule, caller=caller))
    return rules, list(guards.values())


# The old bounds window included relocated data before the actual
# instructions, so it worked on just one model. Match code only and check
# all four target literals and stack sources as one linear-mode layout.
SOLVER_ENTRY = (
    bytes.fromhex("d30b430b0009d5109411d210420b34fc940dd30f430b34fc62f232808b01a0810009a07f2ce0"),
    bytes.fromhex("d311430b0009d515941cd215420b34fc9418d314430b34fc62f232808b01a0810009a07f2ce0"),
    bytes.fromhex("d311430b0009d516941dd216420b34fc9419d315430b34fc62f232808b01a0820009a0802de0"),
)
SOLVER_EDIT = (
    bytes.fromhex(
        "480b64e365d34a0b64e362b222288b05d319e515430b64e3a12e0009d317e515430b64e3a1280009"
    ),
    bytes.fromhex(
        "480b64e365d34a0b64e362b222288b05d319e515430b64e3a1510009d317e515430b64e3a14b0009"
    ),
)
SOLVER_LIMITS = (
    bytes.fromhex(
        "d345e515430b64e3609388018b1953f143158b3955f6d341430be41552f49379223073ac52f3223052f2e300223052f163b2"
    ),
    bytes.fromhex(
        "e515d31f430b64e3609388018b3f53f143158b5f55f6d31b430be41552f49312223052f373ac2230e30052f2223052f17201"
    ),
)


def bind_linear_solver(
    rom: bytes, abi: NativeABI, locale: Path = LOCALE
) -> tuple[list[ContextRule], list[ContextGuard]]:
    if abi.architecture != "sh3":
        return [], []
    starts = [
        (i, rom.find(frame, OS_START, OS_END))
        for i, frame in enumerate(SOLVER_ENTRY)
        if frame in rom[OS_START:OS_END]
    ]
    if len(starts) != 1:
        return [], []
    index, entry = starts[0]
    late = int(index == 2)
    edit = unique(rom, SOLVER_EDIT[late])
    bounds = unique(rom, SOLVER_LIMITS[late])
    if (
        edit is None
        or bounds is None
        or unique(rom, SOLVER_ENTRY[index]) is None
        or not OS_START <= entry < edit < bounds < OS_END - 512
        or (entry | edit | bounds) % 2
    ):
        return [], []
    for at, target in (
        (entry + 18, 0xD2),
        (edit + 16, 0x13E),
        (edit + 28, 0x12E),
        (bounds + 2 * late, 0x12E),
    ):
        if read_literal(rom, at) != BASE + abi.grid + target:
            return [], []
    # Lft and Rgt reuse the same Print target loaded before the first
    # row. Include every intervening instruction through the last call.
    result = unique(rom, bytes.fromhex("da404a0b6453e515d83f480b64e3d53f4b0b64e3"))
    if (
        result is None
        or result % 2
        or result > OS_END - 512
        or sha256(rom[result : result + 160])
        != "70343bbc957eabc7fed5acb5d89394a8fb953da77ef848ba3ad99f40d573dafb"
        or read_literal(rom, result + 8) != BASE + abi.grid + 0x12E
    ):
        return [], []
    sites = {
        0x800F0D8E: BASE + result + 14,
        0x800F0E26: BASE + result + 112,
        0x800F0E60: BASE + result + 148,
        0x800EF6E0: BASE + entry + 24,
        0x800F15C4: BASE + edit + 24,
        0x800F15D4: BASE + edit + 36,
        0x800F17EA: BASE + bounds + 8,
    }
    rows = [
        replace(row, caller=sites[row.caller])
        for row in load_context(locale / "context-legacy.tsv")
        if row.caller in sites
    ]
    offsets = {
        0x800EF6E0: 0xB0 if late else 0xA8,
        0x800F0D8E: 0xFC,
        0x800F0E26: 0xFC,
        0x800F0E60: 0xFC,
    }
    guards = [ContextGuard(caller, offsets.get(source, 0x1A8)) for source, caller in sites.items()]
    return rows, guards
