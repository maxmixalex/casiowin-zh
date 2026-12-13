# SPDX-License-Identifier: GPL-3.0-only
"""Compile native message resources separately from the version-specific renderer."""

import struct
from dataclasses import dataclass
from pathlib import Path

from casiowin_zh.catalog import (
    CONTEXT_GAP_CODE,
    LOCALE,
    TARGET,
    context_text_width,
    encode_text,
    load_glyphs,
    load_int_list,
    load_object,
    text_value,
)
from casiowin_zh.native import (
    NATIVE_HEADER,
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
    glyphs = load_glyphs(locale / "glyphs.json")
    translations = load_object(locale / "messages.json")
    layout_file = locale / "messages-portable.json"
    layouts = load_object(layout_file) if layout_file.exists() else {}
    if set(layouts) - {str(i) for i in ids}:
        raise ValueError("Unknown portable message layout")
    # The gap token must never reinterpret an untouched stock resource entry.
    token = CONTEXT_GAP_CODE.to_bytes(2, "big")
    if any(entry is not None and token in entry for entry in entries):
        raise ValueError("Reserved localized spacing token collides with native resource")
    entries[0] = b"Chinese-Z10\0"
    widths: dict[int, int] = {}
    for index in ids:
        old = entries[index]
        if old is None or not all(32 <= c <= 126 for c in old[:-1]):
            raise ValueError(f"Unsupported message {index}")
        text = portable_message_text(index, old, translations, layouts)
        cells = {645: 20, 810: 21}.get(index, min(len(old) - 1, 21))
        if context_text_width(text, True) > cells * 6:
            raise ValueError(f"Message {index} exceeds native field")
        entries[index] = encode_text(text, glyphs, mixed_spacing=True)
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
