# SPDX-License-Identifier: GPL-3.0-only
"""Compile native message resources separately from the version-specific renderer."""

import struct
from dataclasses import dataclass
from pathlib import Path

from casiowin_zh.catalog import (
    CONTEXT_GAP_CODE,
    LOCALE,
    PORTABLE_MESSAGE_PROMOTIONS,
    TARGET,
    Glyph,
    context_text_width,
    encode_text,
    load_int_list,
    load_object,
    load_portable_glyphs,
    object_dict,
    text_value,
)
from casiowin_zh.native import (
    NATIVE_HEADER,
    Entries,
    pack_native,
    sha256,
    token_message_table,
    unpack_resource,
    wrap_resource,
)
from casiowin_zh.porting import discover_tables, english_table

# Hash only the 41 replaced message entries, with explicit IDs and lengths.
# All newer reviewed tables agree; 2.02 has two audited plural-word changes.
SOURCE_IDS = {
    (b"GY363\0\0\0", 2, 0, 900): "3977404d23af8e3b40bb211fe1b24da68d3a1ae88d832fd16c1b69bed3432bc5",
    # Slim retains the entire 900-entry UI prefix and appends native token text.
    (
        b"GY363\0\0\0",
        2,
        0,
        6025,
    ): "3977404d23af8e3b40bb211fe1b24da68d3a1ae88d832fd16c1b69bed3432bc5",
    (b"GY363\0\0\0", 2, 1, 900): "3977404d23af8e3b40bb211fe1b24da68d3a1ae88d832fd16c1b69bed3432bc5",
    (b"PowerUSB", 2, 4, 922): "c2baa1de82255bb885fc2e65248bc3d888ff8c203d4139159f32e1101fcaee02",
    (b"PowerUSB", 2, 5, 1050): "c2baa1de82255bb885fc2e65248bc3d888ff8c203d4139159f32e1101fcaee02",
    # OS 2.07 uses the same audited 41 source IDs, with a 2.7 resource header.
    (b"PowerUSB", 2, 7, 1150): "c2baa1de82255bb885fc2e65248bc3d888ff8c203d4139159f32e1101fcaee02",
    (b"PowerUSB", 2, 9, 1150): "c2baa1de82255bb885fc2e65248bc3d888ff8c203d4139159f32e1101fcaee02",
    (b"PowerUSB", 2, 17, 1195): "c2baa1de82255bb885fc2e65248bc3d888ff8c203d4139159f32e1101fcaee02",
}


PORTABLE_LANGUAGE_NAME = b"Chinese\0"
# LINK appends a native value to each of these prefixes in a scratch buffer.
# The message painter only accepts exact resource pointers. Encoding the prefix
# in G1L would make its Han glyphs disappear and defeat the complete-row rules.
LINK_OPTION_PREFIXES = frozenset({553, 554, 555})
PORTABLE_MATCH_LIMIT = (0x2000 - 0x1D04) // 4


# Keep the old, fixed production packet reproducible. Layout-specific
# corrections apply to the portable builder on both CPU families and require
# the full reviewed original string. The original field is 21 six-pixel cells.
RESET_BANNER_SOURCE = b"*****   RESET   *****\0"


def portable_message_text(
    index: int, original: bytes, translations: dict[str, object], layouts: dict[str, object]
) -> str:
    text = text_value(translations.get(str(index)))
    if str(index) not in layouts:
        return text
    if index != 334 or original != RESET_BANNER_SOURCE:
        raise ValueError(f"Unreviewed message layout {index}")
    text = text_value(layouts[str(index)])
    if not text.startswith("***** ") or not text.endswith(" *****"):
        raise ValueError("Reset banner must preserve its original decorations")
    return text


def portable_message_cells(index: int, original: bytes) -> int:
    """Native version-list headings reserve one cell for the scroll arrow."""
    if index in (646, 647, 649):
        expected = {
            646: b"Message              \0",
            647: b"Menu                 \0",
            649: b"User Name            \0",
        }
        if original != expected[index]:
            raise ValueError("Unreviewed native version heading")
        return 20
    return {645: 20, 810: 21}.get(index, min(len(original) - 1, 21))


def reviewed_message_entries(
    entries: Entries, active_ids: list[int], locale: Path = LOCALE
) -> dict[int, str]:
    """Select additional complete UI messages by ID and exact original bytes.

    Unknown or changed source variants remain native. These are display
    resources, never replacements for command tokens or editable data.
    """
    path = locale / "messages-portable-extra.json"
    if not path.exists():
        return {}
    selected: dict[int, str] = {}
    for key, value in load_object(path).items():
        index = int(key)
        row = object_dict(value)
        if (
            str(index) != key
            or not 0 < index < 1195
            or index in active_ids
            or index in LINK_OPTION_PREFIXES
            or set(row) != {"source", "translation"}
        ):
            raise ValueError(f"Invalid portable message entry {key}")
        source = text_value(row["source"])
        translation = text_value(row["translation"])
        if not source.strip() or not all(32 <= ord(c) < 127 for c in source):
            raise ValueError(f"Invalid portable message source {key}")
        if not translation.strip():
            raise ValueError(f"Empty portable message translation {key}")
        if index < len(entries) and entries[index] == source.encode("ascii") + b"\0":
            selected[index] = translation
    # Complete multi-line messages must retain their meaning even on a
    # variant whose source differs on one line. Never localize half a warning.
    for group in ((758, 759), tuple(range(536, 542)), (918, 919, 920)):
        if not all(index in selected for index in group):
            for index in group:
                selected.pop(index, None)
    return selected


def check_promoted_codes(entries: Entries, glyphs: dict[str, Glyph]) -> None:
    """A promoted glyph must not reinterpret an untouched native token."""
    for char in PORTABLE_MESSAGE_PROMOTIONS:
        glyph = glyphs[char]
        if glyph.code is None:
            raise ValueError(f"Missing portable message code {char!r}")
        code = glyph.code.to_bytes(2, "big")
        if any(entry is not None and code in entry for entry in entries):
            raise ValueError(f"Portable message glyph collides with native resource: {char!r}")


@dataclass(frozen=True)
class MessageResource:
    language: bytes
    matches: bytes
    table_length: int
    body_offset: int
    translated_count: int


def compile_messages(data: bytes, locale: Path = LOCALE) -> MessageResource:
    """Generate renderer input, not a stock-compatible Chinese language pack."""
    table = english_table(discover_tables(data), "message")
    count = len(table.entries)
    expected = SOURCE_IDS.get((*table.identity, count))
    if expected is None:
        raise ValueError("Message format has not been audited")
    entries = list(table.entries)
    ids = load_int_list(load_object(TARGET)["active_ids"])
    source = bytearray()
    for index in sorted(ids):
        entry = entries[index] if 0 < index < count else None
        if entry is None:
            raise ValueError(f"Missing audited message entry {index}")
        source.extend(struct.pack(">HH", index, len(entry)))
        source.extend(entry)
    if sha256(bytes(source)) != expected:
        raise ValueError("Replaced message entries differ from the audited catalog")
    glyphs = load_portable_glyphs(locale, "sh4a")
    check_promoted_codes(table.entries, glyphs)
    reviewed = reviewed_message_entries(table.entries, ids, locale)
    translations = load_object(locale / "messages.json")
    layout_file = locale / "messages-portable.json"
    layouts = load_object(layout_file) if layout_file.exists() else {}
    if set(layouts) - {str(i) for i in ids}:
        raise ValueError("Unknown portable message layout")
    # The gap token must never reinterpret an untouched stock resource entry.
    token = CONTEXT_GAP_CODE.to_bytes(2, "big")
    if any(entry is not None and token in entry for entry in entries):
        raise ValueError("Reserved localized spacing token collides with native resource")
    ids += sorted(reviewed)
    if not 0 < len(ids) <= PORTABLE_MATCH_LIMIT:
        raise ValueError("Portable message match directory exceeds capacity")
    entries[0] = PORTABLE_LANGUAGE_NAME
    widths: dict[int, int] = {}
    for index in ids:
        old = entries[index]
        if old is None or not all(32 <= c <= 126 for c in old[:-1]):
            raise ValueError(f"Unsupported message {index}")
        text = (
            reviewed[index]
            if index in reviewed
            else portable_message_text(index, old, translations, layouts)
        )
        cells = portable_message_cells(index, old)
        if context_text_width(text, True) > cells * 6:
            raise ValueError(f"Message {index} exceeds native field")
        encoded = encode_text(text, glyphs, mixed_spacing=True)
        if index in reviewed and len(encoded) > len(old):
            raise ValueError(f"Portable message {index} exceeds original byte length")
        entries[index] = encoded
        widths[index] = cells
    compact = token_message_table("message", table.identity, count)
    native = pack_native(
        entries,
        "message",
        identity=table.identity,
        share_except=frozenset(ids) if compact else None,
    )
    matches = b"".join(
        struct.pack(
            ">HBB",
            struct.unpack_from(">H", native, NATIVE_HEADER.size + 2 * i)[0],
            widths[i],
            0,
        )
        for i in ids
    )
    resource = wrap_resource(native)
    if (
        unpack_resource(
            resource, "message", count=count, identity=table.identity, shared_offsets=compact
        )
        != entries
    ):
        raise ValueError("Message resource round-trip mismatch")
    return MessageResource(resource, matches, len(native), NATIVE_HEADER.size + 2 * count, len(ids))
