# SPDX-License-Identifier: GPL-3.0-only
"""Batch Grid layout checks against actual final native LCD evidence.

Only mapped, caller-scoped rules are considered. A paired trace must
survive in both final screens before checking a rendered field. Unpaired
and overwritten rows are counted, never reported as passed. Native ASCII
rasters, special date/duration layouts and non-Grid text are not guessed.
"""

from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Protocol

from casiowin_zh.audit import context_matches, text_preview
from casiowin_zh.catalog import (
    CONTEXT_GAP_WIDTH,
    ContextRule,
    Glyph,
    context_leading_padding,
    context_text_width,
    mixed_script_boundary,
    native_centered_dialog,
)
from emu98_integration import pixels


class NativeRow(Protocol):
    @property
    def caller(self) -> int: ...
    @property
    def x(self) -> int: ...
    @property
    def y(self) -> int: ...
    @property
    def mode(self) -> int: ...
    @property
    def bound(self) -> int: ...
    @property
    def source(self) -> bytes: ...
    @property
    def rendered(self) -> bytes: ...


@dataclass(frozen=True)
class Field:
    start: int  # pixels, not Grid cells
    end: int
    text: str
    padding: int


def fields(rule: ContextRule) -> tuple[Field, ...]:
    result = [
        Field(
            rule.start * 6,
            rule.end * 6,
            rule.translation,
            context_leading_padding(rule, mixed_spacing=True),
        )
    ]
    if rule.secondary_translation:
        result.append(
            Field(
                rule.secondary_start * 6,
                rule.secondary_end * 6,
                rule.secondary_translation,
                2 if rule.numeric_unit_gap else 0,
            )
        )
    return tuple(result)


def geometry_issues(rule: ContextRule) -> tuple[str, ...]:
    """Check the actual mixed-script allocation, not only character counts."""
    regions = fields(rule)
    issues = []
    for f in regions:
        if not 0 <= f.start < f.end <= 126:
            issues.append("outside-display")
        if f.padding + context_text_width(f.text, True) > f.end - f.start:
            issues.append("overflow")
        if f.start < rule.x * 6 or (rule.bound and f.end > rule.bound * 6):
            issues.append("outside-native-bound")
    if len(regions) == 2 and max(f.start for f in regions) < min(f.end for f in regions):
        issues.append("overlap")
    return tuple(sorted(set(issues)))


def row_key(row: NativeRow) -> tuple[int, int, int, int, int, bytes]:
    return row.caller, row.x, row.y, row.mode, row.bound, row.source


def field_survives(row: NativeRow, frame: bytes, f: Field) -> bool:
    width = f.end - f.start
    return pixels(row.rendered, f.start, 0, width, 8) == pixels(frame, f.start, row.y * 8, width, 8)


def field_raster(
    frame: bytes, y: int, f: Field, glyphs: dict[str, Glyph], *, inverse: bool
) -> tuple[Counter[str], int]:
    """Check all Han glyphs, explicit blanks, two-pixel joins and cleared tail.

    Original six-pixel ASCII glyphs are left to native rendering. Seven
    rows exclude the native eighth scanline used for cursor/underline.
    """
    issues: Counter[str] = Counter()
    checked = 0
    x = f.start
    background = int(inverse)

    def blank(width: int, kind: str) -> None:
        nonlocal x, checked
        if width <= 0:
            return
        if x + width > f.end:
            issues["clipping"] += 1
            x += width
            return
        expected = (background,) * (width * 7)
        if pixels(frame, x, y, width, 7) != expected:
            issues[kind] += 1
        checked += width * 7
        x += width

    blank(f.padding, "leading-padding")
    previous = ""
    for ch in f.text:
        if previous and mixed_script_boundary(previous, ch):
            blank(CONTEXT_GAP_WIDTH, "mixed-spacing")
        if ch == " ":
            blank(6, "word-spacing")
        elif ord(ch) < 128:
            x += 6
        else:
            if x + 8 > f.end:
                issues["clipping"] += 1
            else:
                expected = tuple(
                    int(bool(row & (128 >> bit)) ^ inverse)
                    for row in glyphs[ch].rows[:7]
                    for bit in range(8)
                )
                if pixels(frame, x, y, 8, 7) != expected:
                    issues["glyph-position-or-clipping"] += 1
                checked += 56
            x += 8
        previous = ch
    if x > f.end:
        issues["clipping"] += 1
    else:
        blank(f.end - x, "trailing-residue")
    return issues, checked


def centered_ink_offset(frame: bytes, y: int, *, inverse: bool) -> float | None:
    """Ink bounding box relative to the 102-pixel original dialog interior."""
    ink = pixels(frame, 12, y, 102, 7)
    columns = [x for x in range(102) if any(ink[r * 102 + x] != inverse for r in range(7))]
    if not columns:
        return None
    return (columns[0] + columns[-1] - 101) / 2


def layout_report(
    rules: Iterable[ContextRule],
    glyphs: dict[str, Glyph],
    pages: Iterable[tuple[str, bytes, bytes, Iterable[NativeRow], Iterable[NativeRow]]],
) -> dict[str, object]:
    """Review queue; no automatic pass for unsupported or occluded fields."""
    message_codes = {
        glyph.code.to_bytes(2, "big")
        for glyph in glyphs.values()
        if glyph.scope == "message" and glyph.code is not None
    }
    by_caller: dict[int, list[ContextRule]] = defaultdict(list)
    static = []
    counts: Counter[str] = Counter()
    for rule in rules:
        by_caller[rule.caller].append(rule)
        counts["bound_rules"] += 1
        counts["centered_rules"] += int(rule.centered)
        counts["right_aligned_rules"] += int(rule.right_aligned)
        if rule.date_layout or rule.duration_layout:
            counts["special_rules"] += 1
            continue
        if errors := geometry_issues(rule):
            static.append(
                {
                    "caller": f"{rule.caller:08x}",
                    "source": text_preview(rule.pattern),
                    "translation": rule.translation,
                    "issues": errors,
                }
            )
    grouped: dict[tuple[int, bytes, str, str], dict[str, object]] = {}
    routes: dict[tuple[int, bytes, str, str], set[str]] = defaultdict(set)

    def flag(row: NativeRow, name: str, rule: ContextRule, kind: str, detail: object) -> None:
        key = row.caller, row.source, rule.translation, kind
        routes[key].add(name)
        grouped.setdefault(
            key,
            {
                "caller": f"{row.caller:08x}",
                "source_hex": row.source.hex(),
                "source": text_preview(row.source),
                "translation": rule.translation,
                "issue": kind,
                "example": name,
                "y": row.y * 8,
                "detail": detail,
            },
        )
        counts["review_hits"] += 1

    for name, stock, zh, stock_rows, zh_rows in pages:
        counts["pages"] += 1
        paired: dict[tuple[int, int, int, int, int, bytes], list[NativeRow]] = defaultdict(list)
        encoded_rows: dict[tuple[int, int, int, int, int], list[NativeRow]] = defaultdict(list)
        for row in zh_rows:
            paired[row_key(row)].append(row)
            if row.source[:2] in message_codes:
                encoded_rows[row_key(row)[:5]].append(row)
        seen: set[tuple[int, int, int, int, int, bytes]] = set()
        for row in stock_rows:
            key = row_key(row)
            # Duplicate redraws often occur; do not let a transient version
            # suppress a later final-visible version of the same row.
            if key in seen:
                continue
            matching = [
                r
                for r in by_caller.get(row.caller, ())
                if r.x == row.x and r.bound == row.bound and context_matches(r.pattern, row.source)
            ]
            if not matching:
                continue
            rule = matching[0]
            if rule.date_layout or rule.duration_layout:
                counts["special_rows_skipped"] += 1
                continue
            regions = fields(rule)
            if geometry_issues(rule) or not all(field_survives(row, stock, f) for f in regions):
                counts["stock_occluded_or_invalid"] += 1
                continue
            if not any(all(field_survives(z, zh, f) for f in regions) for z in paired.get(key, ())):
                counts["unpaired_or_occluded"] += 1
                # A G1L prefix copied to a native scratch buffer can lose its
                # glyphs AND change the source bytes used for normal pairing.
                # Flag only a visible replacement at the exact same site.
                # It never counts as a paired field or a successful match.
                first = regions[0]
                x = first.start + first.padding
                if (
                    first.text
                    and first.text[0] in glyphs
                    and x + 8 <= first.end
                    and len(set(pixels(stock, x, row.y * 8, 8, 7))) > 1
                    and len(set(pixels(zh, x, row.y * 8, 8, 7))) == 1
                    and any(
                        z.source != row.source and field_survives(z, zh, first)
                        for z in encoded_rows.get(key[:5], ())
                    )
                ):
                    flag(row, name, rule, "blank-message-prefix", {"x": x})
                    seen.add(key)
                continue
            seen.add(key)
            if all(
                pixels(stock, f.start, row.y * 8, f.end - f.start, 8)
                == pixels(zh, f.start, row.y * 8, f.end - f.start, 8)
                for f in regions
            ):
                counts["unchanged_rows"] += 1
                continue
            counts["paired_changed_rows"] += 1
            for f in regions:
                issues, checked = field_raster(zh, row.y * 8, f, glyphs, inverse=bool(row.mode & 8))
                counts["fields_checked"] += 1
                counts["pixels_checked"] += checked
                if not issues:
                    counts["fields_passed"] += 1
                if rule.right_aligned:
                    counts["right_aligned_fields_checked"] += 1
                    counts["right_aligned_fields_passed"] += int(not issues)
                for kind, hits in issues.items():
                    flag(row, name, rule, kind, {"field": [f.start, f.end], "hits": hits})
            if rule.centered and native_centered_dialog(row.source, row.x, row.bound):
                counts["centered_rows_checked"] += 1
                delta = centered_ink_offset(zh, row.y * 8, inverse=bool(row.mode & 8))
                if delta is None or abs(delta) > 2:
                    flag(row, name, rule, "off-center", {"ink_center_offset_px": delta})
                elif not geometry_issues(rule):
                    counts["centered_rows_passed"] += 1
                # Compare both edges of the original dialog, not the
                # translated interior and unrelated localized background.
                counts["border_pixels_checked"] += 8 * 8
                if any(
                    pixels(stock, x, row.y * 8, w, 8) != pixels(zh, x, row.y * 8, w, 8)
                    for x, w in ((9, 3), (114, 5))
                ):
                    flag(row, name, rule, "dialog-border-review", {})
    return {
        "counts": dict(counts),
        "static_candidates": static,
        "layout_candidates": [
            {**item, "routes": sorted(routes[key])} for key, item in sorted(grouped.items())
        ],
    }
