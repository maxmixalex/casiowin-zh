# SPDX-License-Identifier: GPL-3.0-only
"""Compile editable localization catalogs for the verified Roadstar target."""

import json
import struct
from dataclasses import dataclass
from pathlib import Path

from casiowin_zh.bitmap import main_menu, menu_icon
from casiowin_zh.catalog import (
    CONTEXT_GROUP_LIMIT,
    CONTEXT_POOL_LIMIT,
    CONTEXT_RECORD,
    CONTEXT_RECORD_LIMIT,
    DATA,
    DURATION_UNITS,
    GLYPH_EXTENSION_LIMIT,
    LOCALE,
    TARGET,
    Glyph,
    compile_context,
    compile_glyphs,
    compile_pixel_labels,
    context_text_width,
    encode_text,
    load_context,
    load_glyphs,
    load_int_list,
    load_main_menu,
    load_menus,
    load_object,
    load_pixel_labels,
    load_raw_menus,
    object_dict,
    text_value,
)
from casiowin_zh.grid_mini import (
    BOUND_LABELS,
    BOUND_PREFIXES,
    GRID_BOUND_CODE,
    GRID_BOUND_LIMIT,
    GRID_MINI,
    GRID_MINI_CODE,
    GRID_MINI_CODE_LIMIT,
    GRID_MINI_SUPPORT,
    GRID_MINI_SUPPORT_LIMIT,
    compile_grid_mini,
    grid_bound_code,
    grid_mini_code,
    grid_mini_support,
)
from casiowin_zh.mini import MINI_CODE, MINI_LABEL_SITES, MINI_LIMIT, MINI_PRINT, compile_mini
from casiowin_zh.native import (
    COUNTS,
    HEADER_SIZE,
    OFFSETS,
    pack_native,
    read_native,
    sha256,
    unpack_resource,
    wrap_resource,
)
from casiowin_zh.renderer import (
    BASE,
    CONTEXT_DIRECTORY,
    CONTEXT_TEXT,
    DATE_CODE,
    GLYPH_EXTENSION,
    MATCHES,
    PIXEL_LABEL_CODE,
    RAW_MENU_CODE,
    context_code,
    date_code,
    grid_wrapper,
    menu_code,
    pixel_label_code,
    pixel_painter,
    raw_menu_code,
    sell_menu_code,
)

ROM_SIZE = 0x400000
OS_START = 0x10000
OS_END = 0x250000
PROTECTED_START = 0x231AA8
CHECKSUM = 0x24FFF8
OS_SHA256 = "21e8993c44dab771fe8eafe57792461f83f70471607e4485806bcb8b63cf91da"
LANG_SHA256 = "c52c595e132bac233e3bbcbbb2b8668cd17061179fa0eb960d1a1e46d91787a9"
MENU_SHA256 = "f618c58a7a0964fc06c947c0f9f856e5df0465769006bd86056b54d7f805f828"
PATCHED_FIRMWARE_SHA256 = "b38b50e827569d51f22c2723ac9615ae72cd3150144be68718323d190883c025"
ALLOWED_SECTORS = frozenset({0x60000, 0x80000, 0x140000, 0x220000, 0x240000})


MANIFEST_SHA256 = "40ffd1b99dd849616fe78be6b3e210c9dadd6ed69c9cbb7ebdf44dae2022a49a"


@dataclass(frozen=True)
class BuildResult:
    language: bytes
    menu: bytes
    manifest: dict[str, object]


DEVICE_ID_OFFSET = 0xFFD0
DEVICE_ID_SIZE = 8


def firmware_digest(data: bytes) -> str:
    """Hash the OS region only; bootcode and device identity are not targets."""
    if len(data) != OS_END:
        raise ValueError("Expected the complete firmware region")
    return sha256(data[OS_START:])


@dataclass(frozen=True)
class FirmwareTarget:
    name: str
    recipe: Path
    profile: Path


TARGETS = {
    OS_SHA256: FirmwareTarget(
        "roadstar-02050201", TARGET, DATA / "targets" / "roadstar-installer.json"
    ),
    "918360b026a1a05f71bbecd7ad782d1125bd68a6552cd5e78c9643ea6c8feb7b": FirmwareTarget(
        "casio-02050201",
        DATA / "targets" / "casio-02050201.json",
        DATA / "targets" / "casio-02050201-installer.json",
    ),
}


def select_target(rom: bytes) -> FirmwareTarget:
    if len(rom) != ROM_SIZE:
        raise ValueError("A complete 4 MiB SH4A ROM is required")
    target = TARGETS.get(firmware_digest(rom[:OS_END]))
    if target is None:
        raise ValueError("Unsupported CASIOWIN OS fingerprint")
    return target


def require_rom(rom: bytes) -> None:
    select_target(rom)


def checked_digest(data: bytes, expected: str, name: str) -> None:
    if sha256(data) != expected:
        raise ValueError(f"Unexpected {name} SHA-256")


def build_menu(rom: bytes, locale: Path, glyphs: dict[str, Glyph]) -> bytes:
    entries, _ = read_native(rom, OFFSETS["menu"], "menu", COUNTS["menu"])
    entries[0] = b"Chinese\0"
    for item in load_menus(locale / "menus.tsv"):
        old = entries[item.index]
        if old is None:
            raise ValueError(f"Missing native menu entry {item.index}")
        entries[item.index] = menu_icon(old, item.translation, glyphs)
    result = wrap_resource(pack_native(entries, "menu"))
    if unpack_resource(result, "menu") != entries:
        raise ValueError("Menu round-trip mismatch")
    return result


def build_language(
    rom: bytes,
    active_ids: list[int],
    translations: dict[str, object],
    glyphs: dict[str, Glyph],
    *,
    mixed_spacing: bool = False,
    language_name: bytes = b"Chinese-Z10\0",
) -> tuple[bytes, bytes, int]:
    entries, _ = read_native(rom, OFFSETS["message"], "message", COUNTS["message"])
    entries[0] = language_name
    widths: dict[int, int] = {}
    if not active_ids or len(set(active_ids)) != len(active_ids):
        raise ValueError("Invalid active message inventory")
    for index in active_ids:
        if not 0 < index < len(entries):
            raise ValueError(f"Invalid active message ID {index}")
        old = entries[index]
        if old is None or not all(32 <= c <= 126 for c in old[:-1]):
            raise ValueError(f"Unsupported native message {index}")
        text = text_value(translations.get(str(index)))
        cells = {645: 20, 810: 21}.get(index, min(len(old) - 1, 21))
        if context_text_width(text, mixed_spacing) > cells * 6:
            raise ValueError(f"Message {index} is too wide for its native field")
        entries[index] = encode_text(text, glyphs, mixed_spacing=mixed_spacing)
        widths[index] = cells
    table = pack_native(entries, "message")
    matches = b"".join(
        struct.pack(">HBB", struct.unpack_from(">H", table, 14 + 2 * i)[0], widths[i], 0)
        for i in active_ids
    )
    result = wrap_resource(table)
    if unpack_resource(result, "message") != entries:
        raise ValueError("Language round-trip mismatch")
    return result, matches, len(table)


# Physical address slots are intentionally fixed for this target. Catalog text
# can vary, but generated code and data must never overlap adjacent slots.
SLOTS = {
    0x6BD64: 12,
    0x6BE5A: 10,
    0x225000: 0x100,
    0x225100: 0x100,
    0x225200: 112,
    0x225300: 256,
    0x225400: 1088,
    0x14C04C: 4,
    0x14BF30: 12,
    PIXEL_LABEL_CODE: 0x420,
    GRID_BOUND_CODE: GRID_BOUND_LIMIT,
    0x14BE42: 10,
    CONTEXT_DIRECTORY: CONTEXT_GROUP_LIMIT,
    0x227000: 0x400,
    0x227400: CONTEXT_RECORD_LIMIT,
    0x87752: 10,
    RAW_MENU_CODE: 0x500,
    0x22B000: CONTEXT_POOL_LIMIT,
    GRID_MINI: 12,
    GRID_MINI_CODE: GRID_MINI_CODE_LIMIT,
    GRID_MINI_SUPPORT: GRID_MINI_SUPPORT_LIMIT,
    MINI_PRINT: 12,
    MINI_CODE: MINI_LIMIT,
    0x223000: 0x200,
    DATE_CODE: 0x200,
    0x223400: 0x1000,
    0x224400: 0x200,
    MATCHES: 0xFC,
    0x224900: 2,
    GLYPH_EXTENSION: GLYPH_EXTENSION_LIMIT,
    0x880FC: 4,
    0x225900: 0x100,
    0x225A00: 48,
    CHECKSUM: 4,
}


def checked_overlay(
    rom: bytes, recipe: dict[str, object], patches: dict[int, bytes]
) -> tuple[list[dict[str, object]], str]:
    ranges = recipe["ranges"]
    if not isinstance(ranges, list) or len(ranges) != len(SLOTS):
        raise ValueError("Invalid target range inventory")
    image = bytearray(rom)
    seen: set[int] = set()
    manifest_ranges: list[dict[str, object]] = []
    for value in ranges:
        row = object_dict(value)
        offset, length = row["offset"], row["length"]
        if (
            type(offset) is not int
            or type(length) is not int
            or offset not in SLOTS
            or offset in seen
        ):
            raise ValueError("Invalid target range")
        if not 0 < length <= SLOTS[offset]:
            raise ValueError("Invalid target range length")
        checked_digest(
            rom[offset : offset + length], text_value(row["before_sha256"]), "overlay source"
        )
        if offset == CHECKSUM:
            updated = struct.pack(">I", sum(image[OS_START:CHECKSUM]) & 0xFFFFFFFF)
        else:
            updated = patches[offset]
        end = offset + len(updated)
        if not 0 < len(updated) <= SLOTS[offset] or not OS_START <= offset < end <= OS_END:
            raise ValueError(f"Generated data exceeds its slot at {offset:#x}")
        if end > PROTECTED_START and offset != CHECKSUM:
            raise ValueError("Overlay attempts to modify protected OS data")
        if offset >= 0x223000 and offset != CHECKSUM and rom[offset:end] != b"\xff" * len(updated):
            raise ValueError("Generated data overlaps nonblank stock OS data")
        image[offset:end] = updated
        manifest_ranges.append(
            {
                "offset": offset,
                "length": len(updated),
                "before_sha256": sha256(rom[offset:end]),
                "after_hex": updated.hex(),
            }
        )
        seen.add(offset)
    if seen != set(SLOTS) or len(patches) != len(SLOTS) - 1:
        raise ValueError("Incomplete overlay")
    changed = {
        i for i in range(0, ROM_SIZE, 0x10000) if image[i : i + 0x10000] != rom[i : i + 0x10000]
    }
    if changed != ALLOWED_SECTORS:
        raise ValueError("Unexpected set of changed OS sectors")
    if struct.unpack_from(">I", image, CHECKSUM)[0] != sum(image[OS_START:CHECKSUM]) & 0xFFFFFFFF:
        raise ValueError("OS checksum mismatch")
    return manifest_ranges, firmware_digest(bytes(image[:OS_END]))


def build_localization(rom: bytes, locale: Path = LOCALE, *, preview: bool = False) -> BuildResult:
    target = select_target(rom)
    recipe = load_object(target.recipe)
    profile = load_object(target.profile)
    glyphs = load_glyphs(locale / "glyphs.json")
    messages = load_object(locale / "messages.json")
    ids = load_int_list(recipe["active_ids"])
    rules = load_context(locale / "context.tsv")
    main = load_main_menu(locale / "main-menu.json")
    language, matches, table_len = build_language(rom, ids, messages, glyphs)
    menu = build_menu(rom, locale, glyphs)
    header, table, icons = main_menu(rom, main, glyphs)
    records, pool, directory = compile_context(rules, glyphs)
    pixel_labels = load_pixel_labels(locale / "pixel-labels.tsv")
    pixel_table, pixel_pool = compile_pixel_labels(
        pixel_labels, glyphs, BASE + CONTEXT_TEXT + len(pool)
    )
    pool += pixel_pool
    grid_table, grid_pool, grid_count = compile_grid_mini(
        glyphs, BASE + CONTEXT_TEXT + len(pool), locale / "grid-mini-labels.tsv"
    )
    pool += grid_pool
    date_addresses: list[int] = []
    for label in ("年", "月", "日(", ")"):
        encoded = encode_text(label, glyphs, context=True)
        offset = pool.find(encoded, 1)
        if offset < 0:
            offset = len(pool)
            pool += encoded
        date_addresses.append(BASE + CONTEXT_TEXT + offset)
    duration_addresses: list[int] = []
    for label in DURATION_UNITS:
        encoded = encode_text(label, glyphs, context=True)
        offset = pool.find(encoded, 1)
        if offset < 0:
            offset = len(pool)
            pool += encoded
        duration_addresses.append(BASE + CONTEXT_TEXT + offset)
    bound_addresses: list[int] = []
    for encoded in (*BOUND_PREFIXES, *(encode_text(t, glyphs, context=True) for t in BOUND_LABELS)):
        offset = pool.find(encoded, 1)
        if offset < 0:
            offset = len(pool)
            pool += encoded
        bound_addresses.append(BASE + CONTEXT_TEXT + offset)
    # The grid-mini table now grows in the existing context allocation, after
    # all text. It is word-aligned and excluded from the painter's text bounds.
    context_text_len = len(pool)
    pool += bytes((-len(pool)) % 4)
    grid_table_address = BASE + CONTEXT_TEXT + len(pool)
    pool += grid_table
    if len(pool) > CONTEXT_POOL_LIMIT:
        raise ValueError("Combined context text and grid-mini table exceeds its allocation")
    (
        mini_code,
        trailer,
        mini_text_start,
        mini_glyph_start,
        mini_glyphs,
        help_documents,
        help_lines,
        detached_index,
    ) = compile_mini(rom, locale / "help-text.json", glyphs, table_len)
    if detached_index:
        raise ValueError("Unexpected detached Mini index in fixed build")
    mini_trailer_start = (table_len + 3) & ~3
    native_entries = unpack_resource(language, "message")
    language = wrap_resource(language[HEADER_SIZE:] + trailer)
    if unpack_resource(language, "message", expected_trailer=trailer) != native_entries:
        raise ValueError("Extended language round-trip mismatch")
    table_len += len(trailer)
    stock_menu, _ = read_native(rom, OFFSETS["menu"], "menu", COUNTS["menu"])
    select = stock_menu[56]
    if select is None:
        raise ValueError("Missing native selection bitmap")
    raw_menus = load_raw_menus(locale / "raw-menus.tsv")
    raw_table = bytearray()
    for entry in raw_menus:
        raw_table.extend(struct.pack(">I", BASE + entry.index))
        raw_table.extend(menu_icon(rom[entry.index : entry.index + 24], entry.translation, glyphs))
    raw_table.extend(bytes(4))
    primary_glyphs, extension_glyphs = compile_glyphs(glyphs)
    patches = {
        0x6BD64: bytes.fromhex("d001402b00090009") + struct.pack(">I", 0x80225000),
        0x6BE5A: bytes.fromhex("d001402b0009") + struct.pack(">I", 0x80225100),
        0x225000: menu_code(table_len, "header"),
        0x225100: menu_code(table_len, "icon"),
        0x225200: header,
        0x225300: table,
        0x225400: icons,
        0x14C04C: struct.pack(">I", 0x80223000),
        0x14BF30: bytes.fromhex("d001402b00090009") + struct.pack(">I", BASE + PIXEL_LABEL_CODE),
        PIXEL_LABEL_CODE: pixel_label_code(
            table_len, tuple(sorted({label.caller for label in pixel_labels})), pixel_table
        ),
        0x14BE42: bytes.fromhex("d001402b0009") + struct.pack(">I", 0x80227000),
        CONTEXT_DIRECTORY: directory,
        0x227000: context_code(
            table_len,
            (
                duration_addresses[0],
                duration_addresses[1],
                duration_addresses[2],
                duration_addresses[3],
            ),
        ),
        0x227400: records,
        0x87752: bytes.fromhex("d201422b0009") + struct.pack(">I", BASE + RAW_MENU_CODE),
        RAW_MENU_CODE: raw_menu_code(table_len, bytes(raw_table)),
        0x22B000: pool,
        GRID_MINI: bytes.fromhex("d001402b00090009") + struct.pack(">I", BASE + GRID_MINI_CODE),
        GRID_MINI_CODE: grid_mini_code(grid_table_address),
        GRID_BOUND_CODE: grid_bound_code(
            (bound_addresses[0], bound_addresses[1]),
            (bound_addresses[2], bound_addresses[3]),
        ),
        GRID_MINI_SUPPORT: grid_mini_support(table_len),
        MINI_PRINT: bytes.fromhex("d001402b00090009") + struct.pack(">I", BASE + MINI_CODE),
        MINI_CODE: mini_code,
        0x223000: pixel_painter(
            table_len, context_text_len, mini_text_start, mini_trailer_start, mini_glyph_start
        ),
        DATE_CODE: date_code(
            (date_addresses[0], date_addresses[1], date_addresses[2], date_addresses[3])
        ),
        0x223400: primary_glyphs,
        GLYPH_EXTENSION: extension_glyphs,
        0x224400: grid_wrapper(table_len, len(ids)),
        MATCHES: matches,
        0x224900: b" \0",
        0x880FC: struct.pack(">I", 0x80225900),
        0x225900: sell_menu_code(),
        0x225A00: menu_icon(select, main.select, glyphs) + menu_icon(select, main.sell, glyphs),
    }
    ranges, firmware_hash = checked_overlay(rom, recipe, patches)
    manifest = dict(recipe)
    manifest.update(
        message_count=len(ids),
        glyph_count=sum(g.code is not None and g.scope != "help" for g in glyphs.values()),
        resource_sha256=sha256(language),
        ranges=ranges,
        fixed_grid_entries=len(ids),
        translation_database_count=len(messages),
        dynamic_rule_count=len(rules),
        context_record_count=len(records) // CONTEXT_RECORD.size - 1,
        dynamic_record_version=8,
        glyph_record_version=3,
        glyph_extension_count=len(extension_glyphs) // 10 - 1,
        context_directory_count=len({rule.caller for rule in rules}),
        pixel_label_count=len(pixel_labels),
        grid_mini_label_count=grid_count,
        scoped_glyph_count=sum(g.scope == "context" for g in glyphs.values()),
        two_field_rules=sum(bool(r.secondary_translation) for r in rules),
        menu_count=len(load_menus(locale / "menus.tsv")),
        raw_menu_count=len(raw_menus),
        mini_label_count=len(MINI_LABEL_SITES),
        mini_trailer_size=len(trailer),
        mini_glyph_count=mini_glyphs,
        # Count the emitted Mini bank, not unused glyphs in the shared catalog.
        help_only_glyph_count=mini_glyphs,
        help_document_count=help_documents,
        help_line_count=help_lines,
        menu_sha256=sha256(menu),
        firmware_sha256=firmware_hash,
    )
    if preview:
        manifest["preview_only"] = True
    else:
        checked_digest(language, text_value(profile["language_sha256"]), "language")
        checked_digest(menu, text_value(profile["menu_sha256"]), "menu")
        if firmware_hash != text_value(profile["patched_firmware_sha256"]):
            raise ValueError(f"Patched firmware digest mismatch: {firmware_hash}")
        checked_digest(
            (json.dumps(manifest, indent=2) + "\n").encode(),
            text_value(profile["manifest_sha256"]),
            "manifest",
        )
    return BuildResult(language, menu, manifest)
