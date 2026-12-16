# SPDX-License-Identifier: GPL-3.0-only
"""Source locale validation and native table compilation."""

import csv
import json
import re
import struct
from dataclasses import dataclass, replace
from itertools import pairwise
from pathlib import Path
from typing import cast

DATA = Path(__file__).resolve().parent / "data"
LOCALE = DATA / "locale" / "zh-CN"
TARGET = DATA / "targets" / "roadstar-02050201.json"

# Reserved, non-glyph native token in generated localized display text.
CONTEXT_GAP_CODE = 0xE5BA
CONTEXT_GAP_WIDTH = 2


@dataclass(frozen=True)
class Glyph:
    code: int | None
    scope: str
    rows: bytes


@dataclass(frozen=True)
class MenuEntry:
    index: int
    source: str
    translation: str


DURATION_CALLER = 0x800CEEBC
DURATION_UNITS = ("天", "时", "分", "秒")
# A native row is right-aligned in exactly 21 six-pixel cells. The
# duration layout needs three extra pixels per Chinese unit, supplied by
# the original leading padding rather than by truncating a number.
DURATION_PATTERN = re.compile(
    rb"( +)\[(?:\x01{1,5}d)?\x01{1,2}h\x01{2}m\x01{2}(?:\.\x01{1,6})?s\]\x00"
)


@dataclass(frozen=True)
class ContextRule:
    caller: int
    x: int
    bound: int
    start: int
    end: int
    pattern: bytes
    translation: str
    secondary_start: int
    secondary_end: int
    secondary_translation: str
    # A native port may bind a reviewed date rule to a different verified caller.
    # Catalog inputs retain the original caller and cannot set this provenance.
    date_origin: int = 0
    # Verified relocated E-CON caller for numeric-unit and duration layouts.
    econ_origin: int = 0
    # Portable-only centering of the original padded dialog text field.
    centered: bool = False
    # Preserve the native trailing blank cell for explicitly right-aligned rows.
    right_aligned: bool = False

    @property
    def mixed_spacing(self) -> bool:
        """Derived inventory predicate, never a per-field rendering switch."""
        return any(
            context_text_width(t, True) != text_width(t)
            for t in (self.translation, self.secondary_translation)
        )

    @property
    def date_layout(self) -> bool:
        """Recognize only the audited, complete financial date display rows."""
        prefixes = {
            0x800B540E: (b"d1 =", b"d2 ="),
            0x8019D378: (b"d1 =", b"d2 ="),
            0x800B5F38: (b"d+D=", b"d-D="),
        }
        weekdays = (b"MON", b"TUE", b"WED", b"THU", b"FRI", b"SAT", b"SUN")
        return (
            (self.x, self.bound, self.start, self.end) == (0, 21, 16, 19)
            and not self.secondary_translation
            and any(
                self.pattern == prefix + b"\x01\x01M\x01\x01D\x01\x01\x01\x01Y(" + weekday + b")\0"
                and self.translation == "周" + han
                for prefix in prefixes.get(self.date_origin or self.caller, ())
                for weekday, han in zip(weekdays, "一二三四五六日", strict=True)
            )
        )

    @property
    def numeric_unit_gap(self) -> bool:
        """Reserve two pixels before audited E-CON3 numeric unit fields."""
        return (
            (self.econ_origin or self.caller) in (0x800CEEB0, 0x800CEEBC)
            and self.x == 0
            and self.bound == 21
            and self.pattern.startswith((b" Interval  :", b" Timer    :", b" Warm-up  :"))
            and self.secondary_translation in ("秒", "分钟", "微秒")
            and 2 + text_width(self.secondary_translation)
            <= (self.secondary_end - self.secondary_start) * 6
        )

    @property
    def duration_layout(self) -> bool:
        """Only the exact padded native sampling duration grammar."""
        match = DURATION_PATTERN.fullmatch(self.pattern)
        units = 4 if b"d" in self.pattern else 3
        return (
            (self.econ_origin or self.caller) == DURATION_CALLER
            and self.x == 0
            and self.bound == self.end == 21
            and match is not None
            and len(self.pattern) == 22
            and self.start == len(match[1])
            and self.start * 6 >= units * 3
            and self.translation == "".join(DURATION_UNITS[-units:])
            and not self.secondary_translation
        )


@dataclass(frozen=True)
class PixelLabel:
    caller: int
    x: int
    y: int
    source: bytes
    translation: str
    align: str

    @property
    def draw_x(self) -> int:
        if self.align == "right":
            return self.x + 6 * (len(self.source) - 1) - text_width(self.translation)
        return self.x


@dataclass(frozen=True)
class MainMenu:
    header: str
    labels: list[str]
    select: str
    sell: str


def object_dict(value: object) -> dict[str, object]:
    if not isinstance(value, dict) or not all(isinstance(key, str) for key in value):
        raise ValueError("Expected a JSON object with string keys")
    return cast(dict[str, object], value)


def load_object(path: Path) -> dict[str, object]:
    return object_dict(json.loads(path.read_text(encoding="utf-8")))


def load_int_list(value: object) -> list[int]:
    if not isinstance(value, list) or not all(type(item) is int for item in value):
        raise ValueError("Expected an integer list")
    return cast(list[int], value)


def text_value(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("Expected a string")
    return value


def read_tsv(path: Path, fields: list[str]) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream, delimiter="\t")
        if reader.fieldnames != fields:
            raise ValueError(f"Invalid catalog header: {path.name}")
        result = []
        for row in reader:
            if set(row) != set(fields) or any(not isinstance(v, str) for v in row.values()):
                raise ValueError(f"Invalid catalog row: {path.name}")
            result.append(row)
        return result


def load_glyphs(
    path: Path = LOCALE / "glyphs.json", *, supplement: Path | None = None
) -> dict[str, Glyph]:
    glyphs: dict[str, Glyph] = {}
    codes: set[int] = set()
    source = load_object(path)
    if supplement is not None:
        extra = load_object(supplement)
        if source.keys() & extra.keys():
            raise ValueError("Supplement redefines an existing glyph")
        source.update(extra)
    for char, value in source.items():
        rec = object_dict(value)
        code = rec["code"]
        scope = text_value(rec["scope"])
        rows = bytes.fromhex(text_value(rec["rows"]))
        if len(char) != 1 or ord(char) < 128 or scope not in {"message", "context", "menu", "help"}:
            raise ValueError(f"Invalid glyph {char!r}")
        if len(rows) != 8 or rows[-1] or any(r & 1 for r in rows) or not any(rows):
            raise ValueError(f"Invalid native bitmap for {char!r}")
        if scope == "menu":
            if code is not None:
                raise ValueError("Menu-only glyph must not have a text code")
        elif (
            type(code) is not int
            or not 0xE521 <= code <= 0xE7FE
            or code in codes
            or code == CONTEXT_GAP_CODE
        ):
            raise ValueError(f"Invalid or duplicate text code for {char!r}")
        if isinstance(code, int):
            codes.add(code)
        glyphs[char] = Glyph(code, scope, rows)
    return glyphs


# Extra native message labels reuse reviewed context/help bitmaps. Only these
# existing glyphs may be promoted for portable G1L resources. The message
# compiler independently checks every original entry for a code collision.
PORTABLE_MESSAGE_PROMOTIONS = frozenset(
    "上串产他令余作例修停其册功助右启告命品容密左帮录快户打拟操改教束果查格检模次此法注活满盖知矩码确示空窗符等算结继续编能融行表覆警计试请转载辑输过逻释量金闭阅阵"
)
# Reuse these original menu-only bitmaps in portable native messages.
PORTABLE_MENU_MESSAGE_CODES = {
    "余": 0xE5BC,
    "启": 0xE5BE,
    "容": 0xE5C1,
    "释": 0xE5C6,
}


def load_portable_glyphs(locale: Path, architecture: str) -> dict[str, Glyph]:
    """Load the portable renderer banks without changing fixed-production glyphs."""
    glyphs = load_glyphs(locale / "glyphs.json", supplement=locale / "glyphs-sh3.json")
    extra = load_glyphs(locale / "glyphs-portable-message.json")
    existing_codes = {glyph.code for glyph in glyphs.values() if glyph.code is not None}
    if glyphs.keys() & extra.keys() or any(
        glyph.code in existing_codes for glyph in extra.values()
    ):
        raise ValueError("Portable message supplement collides with existing glyphs")
    glyphs.update(extra)
    for char, code in PORTABLE_MENU_MESSAGE_CODES.items():
        glyph = glyphs.get(char)
        if glyph is None or glyph.scope != "menu" or glyph.code is not None:
            raise ValueError(f"Invalid portable menu glyph {char!r}")
        if any(item.code == code for item in glyphs.values()):
            raise ValueError(f"Duplicate portable menu glyph code {char!r}")
        glyphs[char] = replace(glyph, code=code, scope="message")
    for char in PORTABLE_MESSAGE_PROMOTIONS:
        glyph = glyphs.get(char)
        if glyph is None or glyph.code is None:
            raise ValueError(f"Missing portable message glyph {char!r}")
        glyphs[char] = replace(glyph, scope="message")
    if architecture == "sh3":
        for char in "清零":
            glyphs[char] = replace(glyphs[char], scope="context")
    return glyphs


# These dedicated native PRGM resources insert BASIC command tokens. Keep
# their original spelling; the surrounding navigation categories can be localized.
PROGRAM_COMMAND_MENU_IDS = frozenset({254, *range(517, 539), *range(541, 546), *range(555, 559)})


def load_menus(path: Path = LOCALE / "menus.tsv") -> list[MenuEntry]:
    entries: list[MenuEntry] = []
    seen: set[int] = set()
    for row in read_tsv(path, ["id", "source", "translation"]):
        index = int(row["id"])
        label = row["translation"]
        if not 0 < index < 1119 or index in seen or not 1 <= len(label) <= 2:
            raise ValueError(f"Invalid menu catalog entry {index}")
        if index in PROGRAM_COMMAND_MENU_IDS:
            raise ValueError(f"BASIC command menu {index} must retain its native label")
        entries.append(MenuEntry(index, row["source"], label))
        seen.add(index)
    return entries


def load_raw_menus(path: Path = LOCALE / "raw-menus.tsv") -> list[MenuEntry]:
    """Labels stored directly in the native E-CON3 bitmap bank, not G1N IDs."""
    allowed = {
        *range(0x1DD02A, 0x1DD0D2 + 1, 24),
        *range(0x1F982F, 0x1F9AB7 + 1, 24),
        0x1F4557,
        0x1F44F7,
        0x1F0DE6,
        0x1F0E2E,
    }
    entries: list[MenuEntry] = []
    seen: set[int] = set()
    for row in read_tsv(path, ["offset", "source", "translation"]):
        offset = int(row["offset"], 16)
        if offset not in allowed or offset in seen or not 1 <= len(row["translation"]) <= 2:
            raise ValueError(f"Invalid raw menu offset {offset:#x}")
        seen.add(offset)
        entries.append(MenuEntry(offset, row["source"], row["translation"]))
    return entries


def load_main_menu(path: Path) -> MainMenu:
    raw = load_object(path)
    labels = raw["labels"]
    if not isinstance(labels, list) or len(labels) != 16:
        raise ValueError("Expected 16 main menu labels")
    return MainMenu(
        text_value(raw["header"]),
        [text_value(label) for label in labels],
        text_value(raw["select"]),
        text_value(raw["sell"]),
    )


def load_context(path: Path = LOCALE / "context.tsv") -> list[ContextRule]:
    fields = [
        "caller",
        "x",
        "bound",
        "start",
        "end",
        "pattern_hex",
        "translation",
        "secondary_start",
        "secondary_end",
        "secondary_translation",
    ]
    rules: list[ContextRule] = []
    for row in read_tsv(path, fields):
        rule = ContextRule(
            int(row["caller"], 16),
            int(row["x"]),
            int(row["bound"]),
            int(row["start"]),
            int(row["end"]),
            bytes.fromhex(row["pattern_hex"]),
            row["translation"],
            int(row["secondary_start"]),
            int(row["secondary_end"]),
            row["secondary_translation"],
        )
        if not 0x80010000 <= rule.caller < 0x80250000:
            raise ValueError("Context caller outside target OS")
        if not all(
            0 <= v <= 255
            for v in (
                rule.x,
                rule.bound,
                rule.start,
                rule.end,
                rule.secondary_start,
                rule.secondary_end,
            )
        ):
            raise ValueError("Invalid context coordinates")
        if not rule.pattern or rule.pattern[-1] not in (0, 2):
            raise ValueError("Invalid match pattern terminator")
        if not rule.start < rule.end <= 21 or (
            rule.secondary_translation and not rule.secondary_start < rule.secondary_end
        ):
            raise ValueError("Invalid context field")
        if (
            text_width(rule.translation) > (rule.end - rule.start) * 6
            or text_width(rule.secondary_translation)
            > (rule.secondary_end - rule.secondary_start) * 6
        ):
            raise ValueError("Context translation exceeds its native field")
        if not rule.secondary_translation and (rule.secondary_start or rule.secondary_end):
            raise ValueError("Unexpected secondary field coordinates")
        rules.append(rule)
    return rules


def native_dialog_margins(pattern: bytes, x: int, bound: int) -> tuple[int, int] | None:
    """Recognize exact ASCII rows within the native 17-cell dialog interior."""
    if (
        x != 0
        or bound != 0
        or len(pattern) != 22
        or not pattern.startswith(b"\xf9\xc9\xf9\xc9")
        or pattern[-1] != 0
    ):
        return None
    body = pattern[4:-1]
    if not all(32 <= ch <= 126 for ch in body) or not body.strip():
        return None
    return len(body) - len(body.lstrip(b" ")), len(body) - len(body.rstrip(b" "))


def native_centered_dialog(pattern: bytes, x: int, bound: int) -> bool:
    """The original text has explicit, approximately symmetric blank margins."""
    margins = native_dialog_margins(pattern, x, bound)
    # A list member or sentence fragment can coincidentally have symmetric
    # whitespace. These native groups share the surrounding row alignment;
    # do not center a single member in isolation.
    grouped = {
        b"Storage Memory",
        b"Storage Memories",
        b"Initialize All",
        b"DataTrans:[F1]",
        b"ScreenCapt:[F2]",
        b"Projector:[F3]",
        b"ScreenRecv:[F4]",
        b"Complex Number",
        b"In Matrix or",
    }
    return (
        margins is not None
        and min(margins) >= 1
        and abs(margins[0] - margins[1]) <= 1
        and pattern[4:-1].strip() not in grouped
    )


def native_right_dialog(pattern: bytes, x: int, bound: int) -> int | None:
    """Return the original trailing cells for a clearly indented right-aligned row."""
    margins = native_dialog_margins(pattern, x, bound)
    if margins is None or margins[0] < 3 or margins[1] > 1:
        return None
    return margins[1]


ERROR_TEXT = {
    row["source"].encode("ascii"): row["translation"]
    for row in read_tsv(LOCALE / "dialogs.tsv", ["source", "translation"])
}
FIELD_ORIGINS = {
    (bytes.fromhex(row["pattern_hex"]), int(row["bound"]), int(row["start"]), int(row["end"])): int(
        row["origin"]
    )
    for row in read_tsv(
        DATA / "targets" / "field-origins.tsv", ["pattern_hex", "bound", "start", "end", "origin"]
    )
}


def portable_context_label(rule: ContextRule) -> ContextRule:
    """Normalize reviewed portable labels without changing the fixed catalogue."""
    if rule.pattern == b"\xf9\xc9\xf9\xc9Dimension m\xa9n    \0" and rule.translation == "矩阵维数":
        return replace(rule, translation="维数")
    # Whole dialog rows own the 17-cell interior. Keep function-key lists,
    # dynamic suffixes and secondary fields anchored to their native columns.
    margins = native_dialog_margins(rule.pattern, rule.x, rule.bound)
    if (
        margins is not None
        and 2 <= rule.start <= 2 + margins[0]
        and (
            rule.start <= 3
            or native_centered_dialog(rule.pattern, rule.x, rule.bound)
            or rule.pattern[4:-1].strip()
            in (b"Store In", b"Recall From", b"Graph Memory", b"V-Win Memory", b"Picture Memory")
        )
        and b":[F" not in rule.pattern
        and rule.end == 19
        and not rule.secondary_translation
        and bool(rule.translation.strip())
        and context_text_width(rule.translation.strip(), True) <= 102
    ):
        return replace(
            rule, start=2, translation=rule.translation.strip(), centered=True, right_aligned=False
        )
    # A strongly indented continuation line is right-aligned in stock.
    # Never move the left edge of a partial field (e.g. a Bytes suffix).
    right = native_right_dialog(rule.pattern, rule.x, rule.bound)
    margins = native_dialog_margins(rule.pattern, rule.x, rule.bound)
    if (
        right is not None
        and margins is not None
        and 2 <= rule.start <= 2 + margins[0]
        and rule.end == 19
        and not rule.secondary_translation
        and bool(rule.translation.strip())
        and context_text_width(rule.translation.strip(), True) <= (19 - rule.start - right) * 6
    ):
        return replace(rule, translation=rule.translation.strip(), right_aligned=True)
    return rule


def load_pixel_labels(path: Path = LOCALE / "pixel-labels.tsv") -> list[PixelLabel]:
    """Exact native pixel-print call sites, never formula or user text substitutions."""
    rules: list[PixelLabel] = []
    seen: set[tuple[int, int, int, bytes]] = set()
    for row in read_tsv(path, ["caller", "x", "y", "source_hex", "translation", "align"]):
        rule = PixelLabel(
            int(row["caller"], 16),
            int(row["x"]),
            int(row["y"]),
            bytes.fromhex(row["source_hex"]),
            row["translation"],
            row["align"],
        )
        key = (rule.caller, rule.x, rule.y, rule.source)
        if (
            not 0x80010000 <= rule.caller < 0x80250000
            or not 0 <= rule.x < 128
            or not 0 <= rule.y <= 56
            or not 2 <= len(rule.source) <= 33
            or rule.source[-1] != 0
            or any(not 32 <= value <= 126 for value in rule.source[:-1])
            or not rule.translation
            or rule.align not in {"left", "right"}
            or text_width(rule.translation) > 6 * (len(rule.source) - 1)
            or rule.x + 6 * (len(rule.source) - 1) > 128
            or key in seen
        ):
            raise ValueError("Invalid or duplicate pixel label")
        seen.add(key)
        rules.append(rule)
    if not rules:
        raise ValueError("Missing pixel label catalog")
    return rules


PIXEL_RECORD = struct.Struct(">IBBBxII")


def compile_pixel_labels(
    rules: list[PixelLabel], glyphs: dict[str, Glyph], base: int, *, mixed_spacing: bool = False
) -> tuple[bytes, bytes]:
    """Append exact source and translation strings to the immutable text pool."""
    table = bytearray()
    strings = bytearray()
    cache: dict[bytes, int] = {}

    def intern(value: bytes) -> int:
        if value not in cache:
            cache[value] = base + len(strings)
            strings.extend(value)
        return cache[value]

    for rule in rules:
        width = context_text_width(rule.translation, mixed_spacing)
        if width > 6 * (len(rule.source) - 1):
            raise ValueError(f"Pixel translation exceeds its native field: {rule.translation!r}")
        draw_x = rule.x + 6 * (len(rule.source) - 1) - width if rule.align == "right" else rule.x
        table.extend(
            PIXEL_RECORD.pack(
                rule.caller,
                rule.x,
                rule.y,
                draw_x,
                intern(rule.source),
                intern(
                    encode_text(rule.translation, glyphs, context=True, mixed_spacing=mixed_spacing)
                ),
            )
        )
    table.extend(bytes(PIXEL_RECORD.size))
    return bytes(table), bytes(strings)


def encode_text(
    text: str,
    glyphs: dict[str, Glyph],
    *,
    context: bool = False,
    help_text: bool = False,
    mixed_spacing: bool = False,
) -> bytes:
    encoded = bytearray()
    for i, char in enumerate(text):
        if mixed_spacing and i and mixed_script_boundary(text[i - 1], char):
            encoded.extend(CONTEXT_GAP_CODE.to_bytes(2, "big"))
        if 32 <= ord(char) <= 126:
            encoded.extend(char.encode("ascii"))
            continue
        glyph = glyphs.get(char)
        if (
            glyph is None
            or glyph.code is None
            or (glyph.scope == "context" and not context)
            or (glyph.scope == "help" and not help_text)
        ):
            raise ValueError(f"No eligible text glyph for {char!r}")
        encoded.extend(glyph.code.to_bytes(2, "big"))
    return bytes(encoded) + b"\0"


def text_width(text: str) -> int:
    return sum(6 if ord(char) < 128 else 8 for char in text)


def mixed_script_boundary(left: str, right: str) -> bool:
    """A Han/Latin-or-digit join, not punctuation or a pre-existing space."""

    def han(ch: str) -> bool:
        return "\u3400" <= ch <= "\u9fff"

    def latin_number(ch: str) -> bool:
        return ch.isascii() and ch.isalnum()

    return (han(left) and latin_number(right)) or (latin_number(left) and han(right))


def context_text_width(text: str, mixed_spacing: bool = False) -> int:
    return text_width(text) + (
        CONTEXT_GAP_WIDTH * sum(mixed_script_boundary(a, b) for a, b in pairwise(text))
        if mixed_spacing
        else 0
    )


def context_leading_padding(rule: ContextRule, *, mixed_spacing: bool = False) -> int:
    """Preserve the reviewed native alignment within a cleared field."""
    if mixed_spacing and rule.x == 0 and not rule.secondary_translation:
        origin = FIELD_ORIGINS.get((rule.pattern, rule.bound, rule.start, rule.end))
        if origin is not None:
            if (
                origin < rule.start * 6
                or origin + context_text_width(rule.translation, True) > rule.end * 6
            ):
                raise ValueError("Field origin overlaps native value")
            return origin - rule.start * 6
    if not (rule.centered or rule.right_aligned):
        return 0
    if not mixed_spacing:
        raise ValueError("Aligned context requires the portable spacing renderer")
    remaining = (rule.end - rule.start) * 6 - context_text_width(rule.translation, mixed_spacing)
    if remaining < 0 or rule.secondary_translation or (rule.centered and rule.right_aligned):
        raise ValueError("Invalid aligned context field")
    if rule.right_aligned:
        right = native_right_dialog(rule.pattern, rule.x, rule.bound)
        if right is None or remaining < right * 6:
            raise ValueError("Invalid right-aligned context field")
        return remaining - right * 6
    # Round half the available width to the nearest two pixels, ties right.
    return (remaining + 2) // 4 * 2


def encode_context_field(
    rule: ContextRule,
    glyphs: dict[str, Glyph],
    *,
    secondary: bool = False,
    mixed_spacing: bool = False,
) -> bytes:
    text = rule.secondary_translation if secondary else rule.translation
    cells = rule.secondary_end - rule.secondary_start if secondary else rule.end - rule.start
    if context_text_width(text, mixed_spacing) > cells * 6:
        raise ValueError(f"Mixed-script translation exceeds its native field: {text!r}")
    padding = 0 if secondary else context_leading_padding(rule, mixed_spacing=mixed_spacing)
    spaces, narrow = divmod(padding, 6)
    return (
        b" " * spaces
        + CONTEXT_GAP_CODE.to_bytes(2, "big") * (narrow // CONTEXT_GAP_WIDTH)
        + encode_text(text, glyphs, context=True, mixed_spacing=mixed_spacing)
    )


CONTEXT_RECORD = struct.Struct(">HHBBBBHBB")
CONTEXT_GROUP = struct.Struct(">IHH")
CONTEXT_GROUP_LIMIT = 0x1000
CONTEXT_RECORD_LIMIT = 0x3700  # reserve the tail for independent native menu bitmaps
CONTEXT_POOL_LIMIT = 0x5000  # ends at 0x230000, within the existing NOR sector
GLYPH_RECORD_SIZE = 10
GLYPH_TABLE_LIMIT = 0x1000
GLYPH_EXTENSION_LIMIT = 0x600
GLYPH_PRIMARY_CAPACITY = GLYPH_TABLE_LIMIT // GLYPH_RECORD_SIZE - 1
GLYPH_EXTENSION_CAPACITY = GLYPH_EXTENSION_LIMIT // GLYPH_RECORD_SIZE - 1


# Pattern-only opcodes. These bytes have no meaning in native source
# patterns; unlike the digit and letter wildcards, a run matches every byte.
PATTERN_SPACE_RUN = 4
PATTERN_PADDING_RUN = 5
PATTERN_SUFFIX = 6


def pack_context_pattern(pattern: bytes) -> bytes:
    """Losslessly encode repeated ASCII spaces and stock F9C9 padding."""
    if not pattern or pattern[-1] not in (0, 2) or 0 in pattern[:-1] or 2 in pattern[:-1]:
        raise ValueError("Invalid context pattern terminator")
    if any(op in pattern for op in (PATTERN_SPACE_RUN, PATTERN_PADDING_RUN, PATTERN_SUFFIX)):
        raise ValueError("Reserved context pattern opcode in source")
    packed = bytearray()
    i = 0
    while i < len(pattern):
        unit = b" " if pattern[i] == 0x20 else b"\xf9\xc9"
        if pattern.startswith(unit, i):
            count = 1
            while count < 255 and pattern.startswith(unit, i + count * len(unit)):
                count += 1
            if count * len(unit) > 2:
                packed.extend((PATTERN_SPACE_RUN if len(unit) == 1 else PATTERN_PADDING_RUN, count))
                i += count * len(unit)
                continue
        packed.append(pattern[i])
        i += 1
    return bytes(packed)


def context_token_offsets(pattern: bytes) -> list[int]:
    """Token boundaries of a run-packed pattern, not its count bytes."""
    offsets = []
    index = 0
    while index < len(pattern):
        offsets.append(index)
        index += 2 if pattern[index] in (PATTERN_SPACE_RUN, PATTERN_PADDING_RUN) else 1
    return offsets


def compile_context_pool(
    patterns: set[bytes], translations: set[bytes]
) -> tuple[bytes, dict[bytes, int], dict[bytes, int]]:
    """Intern text verbatim and share long match-only suffixes.

    A suffix reference is a three-byte terminal instruction containing a
    big-endian offset into an earlier, unlinked pattern. References are never
    nested and can only target token boundaries. Translation strings remain
    contiguous, NUL-terminated native strings and contain no new instructions.
    """
    pool = bytearray(b"\0")
    text_offsets: dict[bytes, int] = {}
    pattern_offsets: dict[bytes, int] = {}
    suffixes: dict[bytes, int] = {}
    for value in sorted(translations, key=lambda item: (-len(item), item)):
        offset = pool.find(value, 1)
        if offset < 0:
            offset = len(pool)
            pool.extend(value)
        text_offsets[value] = offset
    if len(pool) > CONTEXT_POOL_LIMIT:
        raise ValueError("Context text pool exceeds its target allocation")
    for value in sorted(patterns, key=lambda item: (-len(item), item)):
        if value in suffixes:
            pattern_offsets[value] = suffixes[value]
            continue
        offset = len(pool)
        positions = context_token_offsets(value)
        # Only references that reduce size; prefer the longest existing suffix.
        split = next((i for i in positions if len(value) - i > 3 and value[i:] in suffixes), None)
        if split is None:
            pool.extend(value)
            for i in positions:
                suffixes.setdefault(value[i:], offset + i)
        else:
            pool.extend(value[:split])
            pool.append(PATTERN_SUFFIX)
            pool.extend(suffixes[value[split:]].to_bytes(2, "big"))
        if len(pool) > CONTEXT_POOL_LIMIT:
            raise ValueError("Context text pool exceeds its target allocation")
        pattern_offsets[value] = offset
    return bytes(pool), pattern_offsets, text_offsets


def compile_context(
    rules: list[ContextRule], glyphs: dict[str, Glyph], *, mixed_spacing: bool = False
) -> tuple[bytes, bytes, bytes]:
    """Ordered 12-byte records with caller-scoped scans and packed patterns.

    Identical ordered groups (including aligned contiguous subgroups) share
    immutable record storage. Offset zero means no secondary field.
    """

    # In portable single-field records byte 11 is free. Carry the pixel
    # inset there so identical translations share one string at any origin.
    def primary(rule: ContextRule) -> bytes:
        if mixed_spacing and not rule.secondary_translation:
            if context_text_width(rule.translation, True) > (rule.end - rule.start) * 6:
                raise ValueError("Translation exceeds its native field")
            return encode_text(rule.translation, glyphs, context=True, mixed_spacing=True)
        return encode_context_field(rule, glyphs, mixed_spacing=mixed_spacing)

    patterns = {pack_context_pattern(rule.pattern) for rule in rules}
    translations = {primary(rule) for rule in rules}
    translations.update(
        encode_context_field(rule, glyphs, secondary=True, mixed_spacing=mixed_spacing)
        for rule in rules
        if rule.secondary_translation
    )
    pool, pattern_offsets, text_offsets = compile_context_pool(patterns, translations)
    groups: dict[int, list[ContextRule]] = {}
    for rule in rules:
        groups.setdefault(rule.caller, []).append(rule)
    if (len(groups) + 1) * CONTEXT_GROUP.size > CONTEXT_GROUP_LIMIT:
        raise ValueError("Context caller directory exceeds its target allocation")

    chunks: dict[int, bytes] = {}
    for caller, group in groups.items():
        buffer = bytearray()
        for rule in group:
            dst = primary(rule)
            second = 0
            if rule.secondary_translation:
                second = text_offsets[
                    encode_context_field(rule, glyphs, secondary=True, mixed_spacing=mixed_spacing)
                ]
            buffer.extend(
                CONTEXT_RECORD.pack(
                    pattern_offsets[pack_context_pattern(rule.pattern)],
                    text_offsets[dst],
                    rule.x,
                    rule.bound,
                    rule.start
                    | (0x80 if rule.date_layout else 0x40 if rule.duration_layout else 0),
                    rule.end,
                    second,
                    rule.secondary_start | (0x80 if rule.numeric_unit_gap else 0),
                    rule.secondary_end
                    if second or not mixed_spacing
                    else context_leading_padding(rule, mixed_spacing=True),
                )
            )
        chunks[caller] = bytes(buffer)

    # A caller can reuse a complete ordered record sequence, but never an
    # unaligned byte match or a reordered group. Store long sequences first.
    rows = bytearray()
    offsets: dict[bytes, int] = {}
    stride = CONTEXT_RECORD.size
    for chunk in sorted(set(chunks.values()), key=lambda item: (-len(item), item)):
        positions = range(0, len(rows) - len(chunk) + 1, stride)
        begin = next((i for i in positions if rows.startswith(chunk, i)), len(rows))
        if begin == len(rows):
            if len(rows) + len(chunk) + stride > CONTEXT_RECORD_LIMIT:
                raise ValueError("Context rule table exceeds its target allocation")
            rows.extend(chunk)
        offsets[chunk] = begin

    directory = bytearray()
    for caller, chunk in sorted(chunks.items()):
        begin = offsets[chunk]
        directory.extend(CONTEXT_GROUP.pack(caller, begin, begin + len(chunk)))
    directory.extend(bytes(CONTEXT_GROUP.size))
    rows.extend(bytes(CONTEXT_RECORD.size))
    return bytes(rows), bytes(pool), bytes(directory)


def compile_glyphs(glyphs: dict[str, Glyph]) -> tuple[bytes, bytes]:
    """V3: split the existing ten-byte glyph format into two terminated banks."""
    table = bytearray()
    for char in sorted(glyphs):
        glyph = glyphs[char]
        if glyph.code is not None and glyph.scope != "help":
            table.extend(struct.pack(">H", glyph.code))
            table.extend(glyph.rows[:7])
            table.append(int(glyph.scope == "context"))
    split = GLYPH_PRIMARY_CAPACITY * GLYPH_RECORD_SIZE
    primary = bytes(table[:split]) + bytes(GLYPH_RECORD_SIZE)
    extension = bytes(table[split:]) + bytes(GLYPH_RECORD_SIZE)
    if len(extension) > GLYPH_EXTENSION_LIMIT:
        raise ValueError("Glyph table exceeds its target allocation")
    return primary, extension
