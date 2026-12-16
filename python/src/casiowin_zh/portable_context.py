# SPDX-License-Identifier: GPL-3.0-only
"""Compose the main-menu and context port in a disposable SuperH ROM copy.

Unmatched or ambiguous caller groups remain native. No OS fingerprint or
reference ROM is required when a source-catalog anchor file is available.
This is a virtual experiment; erased bytes are not a hardware cave audit.
"""

import struct
from collections import Counter
from dataclasses import dataclass, replace
from itertools import pairwise
from pathlib import Path

from casiowin_zh.assembler import Assembler
from casiowin_zh.build import CHECKSUM, OS_START
from casiowin_zh.catalog import (
    CONTEXT_GROUP,
    CONTEXT_POOL_LIMIT,
    DATA,
    DURATION_UNITS,
    LOCALE,
    ContextRule,
    PixelLabel,
    compile_context,
    compile_pixel_labels,
    encode_text,
    load_context,
    load_pixel_labels,
    load_portable_glyphs,
    portable_context_label,
)
from casiowin_zh.context_sites import (
    ContextAnchor,
    SharedAlias,
    bind_index,
    index_windows,
    load_anchors,
    load_shared_aliases,
)
from casiowin_zh.native import HEADER_SIZE
from casiowin_zh.portable_dialogs import bind_dialogs, bind_linear_calls
from casiowin_zh.portable_menu import build_menu_experiment, menu_candidate_base
from casiowin_zh.portable_pixel import SITES as PIXEL_SITES
from casiowin_zh.portable_pixel import legacy_pixel_labels, select_pixel_labels
from casiowin_zh.portable_renderer import RenderExperiment, grid_jump, native_layout
from casiowin_zh.relocation import allocate_erased
from casiowin_zh.renderer import BASE, context_code, date_code, pixel_label_code, pixel_painter
from casiowin_zh.sh3_audit_rows import bind_audit_rows
from casiowin_zh.sh3_context import (
    ERROR_BUFFER,
    ContextGuard,
    bind_econ_sensor_context,
    bind_fixed_context,
    bind_setup_context,
    bind_stat_context,
    combine_econ_context,
    compile_context_guards,
    discover_error_rows,
    pointer_guard,
)
from casiowin_zh.sh3_finance import bind_finance_context
from casiowin_zh.sh3_link import bind_link_context, bind_memory_context
from casiowin_zh.sh3_math import bind_math_context
from casiowin_zh.sh3_program import bind_program_context


@dataclass(frozen=True)
class ContextExperiment:
    render: RenderExperiment
    mapped_groups: int
    mapped_rules: int
    total_groups: int
    total_rules: int
    context_base: int
    context_bytes: int
    missing: tuple[int, ...]
    pixel_labels: int = 0
    legacy_rules: int = 0
    fixed_sites: int = 0
    fixed_rules: int = 0
    setup_sites: int = 0
    setup_rules: int = 0
    econ_sites: int = 0
    econ_rules: int = 0
    error_sites: int = 0
    error_rules: int = 0
    stat_sites: int = 0
    stat_rules: int = 0
    link_sites: int = 0
    link_rules: int = 0
    memory_sites: int = 0
    memory_rules: int = 0
    finance_sites: int = 0
    finance_rules: int = 0
    program_sites: int = 0
    program_rules: int = 0
    math_sites: int = 0
    math_rules: int = 0
    compat_rules: int = 0
    # Host-side audit metadata; never serialized into the ROM.
    bound_rules: tuple[ContextRule, ...] = ()


def audit_bound_rule(rule: ContextRule, caller: int) -> ContextRule:
    """Preserve compiled layout semantics in host-only relocated metadata."""
    return replace(
        rule,
        caller=caller,
        date_origin=(rule.date_origin or rule.caller) if rule.date_layout else rule.date_origin,
        econ_origin=(
            (rule.econ_origin or rule.caller)
            if rule.numeric_unit_gap or rule.duration_layout
            else rule.econ_origin
        ),
    )


def aligned(n: int) -> int:
    return (n + 3) & ~3


def remap_directory(directory: bytes, callers: dict[int, int]) -> bytes:
    """Remap only caller keys; preserve audited rule order and special flags."""
    if len(set(callers.values())) != len(callers):
        raise ValueError("Conflicting destination callers")
    rows = []
    for caller, begin, end in CONTEXT_GROUP.iter_unpack(directory):
        if caller:
            if caller not in callers or begin >= end:
                raise ValueError("Unmapped or invalid context group")
            rows.append((callers[caller], begin, end))
        elif begin or end:
            raise ValueError("Malformed context terminator")
    return b"".join(CONTEXT_GROUP.pack(*row) for row in sorted(rows)) + bytes(CONTEXT_GROUP.size)


def merge_legacy_rules(
    selected: list[ContextRule],
    callers: dict[int, int],
    legacy: list[ContextRule],
    legacy_callers: dict[int, int],
) -> tuple[list[ContextRule], dict[int, int], int]:
    """Keep audited modern groups and bind old-only rows without ambiguous aliases.

    Old source identifiers are a separate namespace. Refuse conflicting keys or
    targets, rather than overriding an existing independently bound group.
    """
    combined = dict(callers)
    occupied = set(callers.values())
    target_counts = Counter(legacy_callers.values())
    sources = {rule.caller for rule in legacy}
    admitted: set[int] = set()
    for source, target in legacy_callers.items():
        if (
            source in sources
            and source not in combined
            and target not in occupied
            and target_counts[target] == 1
        ):
            combined[source] = target
            occupied.add(target)
            admitted.add(source)
    rows = [rule for rule in legacy if rule.caller in admitted]
    return [*selected, *rows], combined, len(rows)


def merge_shared_aliases(
    selected: list[ContextRule],
    callers: dict[int, int],
    source: list[ContextRule],
    aliases: list[SharedAlias],
    matches: dict[int, int],
) -> tuple[list[ContextRule], dict[int, int], int]:
    """Reuse exact source rules at independently matched native calls.

    An alias may extend an already bound group (e.g. STAT and SSHT share
    a renderer). Never replace an existing conflicting rule. Synthetic
    keys live only in the compiler directory, not in native code.
    """
    rows = list(selected)
    combined = dict(callers)
    targets = {target: key for key, target in combined.items()}
    if len(targets) != len(combined):
        raise ValueError("Conflicting existing context callers")
    existing = {(r.caller, r.x, r.bound, r.pattern): r for r in rows}
    count = 0
    for alias in aliases:
        target = matches.get(alias.anchor.caller)
        if target is None:
            continue
        candidates = [
            r for r in source if r.caller == alias.source and r.pattern.startswith(alias.prefix)
        ]
        # A reviewed ordinary-row alias can share a generic renderer without
        # enabling the source caller's special numeric/date layout contracts.
        if sum((alias.allow_date, alias.ordinary_only, alias.allow_econ)) > 1:
            raise ValueError("Conflicting shared alias layout modes")
        if alias.ordinary_only:
            candidates = [
                r
                for r in candidates
                if not (r.date_layout or r.duration_layout or r.numeric_unit_gap)
            ]
        if (
            not candidates
            or any(r.duration_layout or r.numeric_unit_gap for r in candidates) != alias.allow_econ
            or any(r.date_layout for r in candidates) != alias.allow_date
        ):
            raise ValueError("Unknown or special-layout shared alias source")
        key = targets.get(target)
        if key is None:
            key = 0x90000000 + target - BASE
            if key in combined:
                raise ValueError("Conflicting shared alias directory key")
            combined[key] = target
            targets[target] = key
        for candidate in candidates:
            # Preserve the reviewed source identity for the complete date grammar;
            # a relocated caller alone must not enable the special renderer.
            row = replace(
                candidate,
                caller=key,
                date_origin=candidate.caller if candidate.date_layout else 0,
                econ_origin=(
                    candidate.caller
                    if candidate.duration_layout or candidate.numeric_unit_gap
                    else 0
                ),
            )
            identity = (key, row.x, row.bound, row.pattern)
            old = existing.get(identity)
            if old is not None:
                if old != row:
                    raise ValueError("Conflicting shared alias translation")
                continue
            rows.append(row)
            existing[identity] = row
            count += 1
    return rows, combined, count


def build_context_experiment(
    rom: bytes, locale: Path = LOCALE, *, anchors: list[ContextAnchor] | None = None
) -> ContextExperiment:
    result = build_menu_experiment(rom, locale)
    source = [portable_context_label(rule) for rule in load_context(locale / "context.tsv")]
    fixed = result.abi.architecture == "sh3"
    # Keep the fixed production context catalog byte-identical. Portable
    # additions extend only the independently bound shared SH4A callers.
    portable_catalog = locale / "context-portable.tsv"
    if not fixed and portable_catalog.exists():
        source.extend(load_context(portable_catalog))
    fixed_table = b""
    fixed_count = 0
    fixed_rule_count = 0
    setup_count = 0
    setup_rule_count = 0
    econ_count = 0
    econ_rule_count = 0
    error_count = 0
    error_rule_count = 0
    stat_count = 0
    stat_rule_count = 0
    link_count = 0
    link_rule_count = 0
    memory_count = 0
    memory_rule_count = 0
    finance_count = 0
    finance_rule_count = 0
    program_count = 0
    program_rule_count = 0
    math_count = 0
    math_rule_count = 0
    compat_count = 0
    pixel_rules: list[PixelLabel]
    groups = {rule.caller for rule in source}
    if fixed:
        if anchors is not None:
            raise ValueError("SH3 fixed context does not accept SH4A caller anchors")
        selected, bindings = bind_fixed_context(rom, result.abi, locale)
        callers = {caller: caller for caller in bindings}
        fixed_count = len(bindings)
        fixed_rule_count = len(selected)
        setup_rules, setup_guards = bind_setup_context(rom, result.abi, locale)
        setup_count = len({rule.caller for rule in setup_rules})
        setup_rule_count = len(setup_rules)
        if set(callers) & {rule.caller for rule in setup_rules}:
            raise ValueError("Overlapping SH3 SET UP and fixed call sites")
        selected.extend(setup_rules)
        callers.update({rule.caller: rule.caller for rule in setup_rules})
        guards = [ContextGuard(caller, site.source) for caller, site in sorted(bindings.items())]
        guards.extend(setup_guards)
        econ_rules, econ_guards = combine_econ_context(rom, result.abi, locale)
        sensor_rules, sensor_guards = bind_econ_sensor_context(rom, result.abi, locale)
        econ_rules.extend(sensor_rules)
        econ_guards.extend(sensor_guards)
        econ_count = len({rule.caller for rule in econ_rules})
        econ_rule_count = len(econ_rules)
        if set(callers) & {rule.caller for rule in econ_rules}:
            raise ValueError("Overlapping SH3 E-CON call sites")
        selected.extend(econ_rules)
        callers.update({rule.caller: rule.caller for rule in econ_rules})
        guards.extend(econ_guards)
        error_rows = discover_error_rows(rom, result.abi)
        error_callers = {row.rule.caller for row in error_rows}
        if set(callers) & error_callers:
            raise ValueError("Overlapping SH3 error dialog call sites")
        error_count = len(error_callers)
        error_rule_count = len(error_rows)
        selected.extend(row.rule for row in error_rows)
        callers.update({caller: caller for caller in error_callers})
        guards.extend(ContextGuard(caller, ERROR_BUFFER) for caller in sorted(error_callers))
        stat_rules, stat_guards = bind_stat_context(rom, result.abi, locale)
        stat_callers = {rule.caller for rule in stat_rules}
        if set(callers) & stat_callers:
            raise ValueError("Overlapping SH3 STAT call sites")
        stat_count = len(stat_callers)
        stat_rule_count = len(stat_rules)
        selected.extend(stat_rules)
        callers.update({caller: caller for caller in stat_callers})
        guards.extend(stat_guards)
        link_rules, link_guards = bind_link_context(rom, result.abi, locale)
        link_callers = {rule.caller for rule in link_rules}
        if set(callers) & link_callers:
            raise ValueError("Overlapping SH3 LINK call sites")
        link_count = len(link_callers)
        link_rule_count = len(link_rules)
        selected.extend(link_rules)
        callers.update({caller: caller for caller in link_callers})
        guards.extend(link_guards)
        memory_rules, memory_guards = bind_memory_context(rom, result.abi, locale)
        memory_callers = {rule.caller for rule in memory_rules}
        if set(callers) & memory_callers:
            raise ValueError("Overlapping SH3 MEMORY call sites")
        memory_count = len(memory_callers)
        memory_rule_count = len(memory_rules)
        selected.extend(memory_rules)
        callers.update({caller: caller for caller in memory_callers})
        guards.extend(memory_guards)
        finance_rules, finance_guards = bind_finance_context(rom, result.abi, locale)
        finance_callers = {rule.caller for rule in finance_rules}
        if set(callers) & finance_callers:
            raise ValueError("Overlapping SH3 FINANCE call sites")
        finance_count = len(finance_callers)
        finance_rule_count = len(finance_rules)
        selected.extend(finance_rules)
        callers.update({caller: caller for caller in finance_callers})
        guards.extend(finance_guards)
        program_rules, program_guards = bind_program_context(rom, result.abi, locale)
        program_callers = {rule.caller for rule in program_rules}
        if set(callers) & program_callers:
            raise ValueError("Overlapping SH3 PRGM call sites")
        program_count = len(program_callers)
        program_rule_count = len(program_rules)
        selected.extend(program_rules)
        callers.update({caller: caller for caller in program_callers})
        guards.extend(program_guards)
        math_rules, math_guards = bind_math_context(rom, result.abi, locale)
        math_callers = {rule.caller for rule in math_rules}
        if set(callers) & math_callers:
            raise ValueError("Overlapping SH3 math application call sites")
        math_count = len(math_callers)
        math_rule_count = len(math_rules)
        selected.extend(math_rules)
        callers.update({caller: caller for caller in math_callers})
        guards.extend(math_guards)
        audit_rules, audit_guards = bind_audit_rows(rom, result.abi, locale)
        audit_callers = {rule.caller for rule in audit_rules}
        if set(callers) & audit_callers:
            raise ValueError("Overlapping SH3 audit message rows")
        selected.extend(audit_rules)
        callers.update({caller: caller for caller in audit_callers})
        guards.extend(audit_guards)
        fixed_count += len(audit_callers)
        fixed_rule_count += len(audit_rules)
        fixed_table = compile_context_guards(guards)
        pixel_rules = []
        legacy_count = 0
    else:
        context_anchors = load_anchors() if anchors is None else anchors
        pixel_anchors = [] if result.abi.legacy else load_anchors(PIXEL_SITES)
        legacy_anchors = (
            load_anchors(DATA / "targets" / "legacy-context-sites.tsv")
            if result.abi.legacy and anchors is None
            else []
        )
        aliases = load_shared_aliases() if anchors is None else []
        all_anchors = [
            *context_anchors,
            *pixel_anchors,
            *legacy_anchors,
            *(a.anchor for a in aliases),
        ]
        index = index_windows(rom, {a.window for a in all_anchors})
        callers = bind_index(index, [*context_anchors, *pixel_anchors])
        pixel_rules = select_pixel_labels(
            rom, result.abi, load_pixel_labels(locale / "pixel-labels.tsv"), callers
        )
        selected = [rule for rule in source if rule.caller in callers]
        legacy_count = 0
        if legacy_anchors:
            legacy = load_context(locale / "context-legacy.tsv")
            legacy_callers = bind_index(index, legacy_anchors)
            selected, callers, legacy_count = merge_legacy_rules(
                selected, callers, legacy, legacy_callers
            )
        selected, callers, compat_count = merge_shared_aliases(
            selected, callers, source, aliases, bind_index(index, [a.anchor for a in aliases])
        )
        if anchors is None:
            dialogs = bind_dialogs(rom, result.abi) + bind_linear_calls(rom, result.abi, locale)
            sites = {row.caller for row in dialogs}
            if sites.intersection(callers) or sites.intersection(callers.values()):
                raise ValueError("Conflicting native dialog call sites")
            selected.extend(dialogs)
            callers.update({site: site for site in sites})
    if not selected:
        raise ValueError("No uniquely matched context rules")
    if result.abi.legacy and anchors is None:
        pixel_rules = legacy_pixel_labels(
            rom, result.abi, load_pixel_labels(locale / "pixel-labels.tsv")
        )
    glyphs = load_portable_glyphs(locale, result.abi.architecture)
    selected = [portable_context_label(rule) for rule in selected]
    records, pool, directory = compile_context(selected, glyphs, mixed_spacing=True)
    directory = remap_directory(directory, callers)
    # Preserve the exact 2.05 date/duration rendering logic. Text is still
    # pointer-scoped and no number or original buffer is modified.
    labels: list[int] = []
    for text in ("年", "月", "日(", ")", *DURATION_UNITS):
        encoded = encode_text(text, glyphs, context=True)
        offset = pool.find(encoded, 1)
        if offset < 0:
            offset = len(pool)
            pool += encoded
        labels.append(offset)
    pixel_text_at = len(pool)
    if pixel_rules:
        _, pixel_pool = compile_pixel_labels(pixel_rules, glyphs, 0, mixed_spacing=True)
        pool += pixel_pool
    if len(pool) > CONTEXT_POOL_LIMIT:
        raise ValueError("Portable context text exceeds audited pool bounds")
    pixel_at = 0x780 if fixed else 0x600
    directory_at = pixel_at + (0x420 if pixel_rules else 0)
    sources_at = aligned(directory_at + len(directory))
    records_at = aligned(sources_at + len(fixed_table))
    text_at = aligned(records_at + len(records))
    size = aligned(text_at + len(pool))
    allocation = size + (0x800 if fixed else 0)  # reserve contiguous SH3 grid-mini growth
    if allocation > 0x10000:
        raise ValueError("Portable context payload exceeds one virtual sector")
    start = menu_candidate_base(rom, result.base) + 0x1000
    base = allocate_erased(rom, allocation, start, 0x240000)
    if base + allocation > (base & ~0xFFFF) + 0x10000:
        base = allocate_erased(rom, allocation, (base + 0xFFFF) & ~0xFFFF, 0x240000)
    if base + allocation > (base & ~0xFFFF) + 0x10000:
        raise ValueError("No contiguous virtual context sector candidate")
    length = len(result.language) - HEADER_SIZE
    count = struct.unpack_from(">H", result.language, HEADER_SIZE + 12)[0] + 1
    layout = replace(
        native_layout(rom, result.abi, 14 + 2 * count, result.base, result.language),
        context_code=base,
        date_code=base + 0x400,
        context_directory=base + directory_at,
        context_records=base + records_at,
        context_text=base + text_at,
    )
    addresses = [BASE + layout.context_text + i for i in labels]
    code = context_code(
        length,
        (addresses[4], addresses[5], addresses[6], addresses[7]),
        layout=layout,
        field_offsets=True,
    )
    date = date_code((addresses[0], addresses[1], addresses[2], addresses[3]), layout=layout)
    painter = pixel_painter(length, len(pool), layout=layout, mixed_spacing=True)
    if len(code) > 0x400 or len(date) > 0x200 or len(painter) > 0x400:
        raise ValueError("Portable renderer exceeds reserved code slots")
    patches = {
        layout.grid: grid_jump(result.abi, layout.context_code),
        layout.code: painter,
        layout.context_code: code,
        layout.date_code: date,
        layout.context_directory: directory,
        layout.context_records: records,
        layout.context_text: pool,
    }
    if fixed:
        guard = pointer_guard(base + 0x600, base + sources_at, base, layout.wrapper)
        if len(guard) > 0x180:
            raise ValueError("Fixed context guard exceeds reservation")
        patches[layout.grid] = grid_jump(result.abi, base + 0x600)
        patches[base + 0x600] = guard
        patches[base + sources_at] = fixed_table
    if pixel_rules:
        pixel_table, linked_pool = compile_pixel_labels(
            pixel_rules, glyphs, BASE + layout.context_text + pixel_text_at, mixed_spacing=True
        )
        if linked_pool != pool[pixel_text_at:]:
            raise ValueError("Pixel label text changed during relocation")
        pixel_base = base + pixel_at
        print_offset = layout.print_entry - BASE
        jump = Assembler(layout.print_entry)
        jump.lit(0, BASE + pixel_base)
        jump.op(0x402B)
        jump.op(0x0009)
        hook = jump.finish()
        if len(hook) > 12:
            raise ValueError("Pixel label jump exceeds audited Print prologue")
        pixel_payload = pixel_label_code(
            length,
            tuple(sorted({rule.caller for rule in pixel_rules})),
            pixel_table,
            layout=layout,
            code_offset=pixel_base,
            table_offset=pixel_base + 0x200,
        )
        if len(pixel_payload) > 0x420:
            raise ValueError("Pixel label payload exceeds its virtual reservation")
        patches[print_offset] = hook
        patches[pixel_base] = pixel_payload
    image = bytearray(result.image)
    ranges = []
    for offset, before, after in result.ranges:
        if offset in (layout.grid, layout.code, CHECKSUM):
            if image[offset : offset + len(after)] != after:
                raise ValueError("Original virtual component changed")
            image[offset : offset + len(before)] = before
        else:
            ranges.append((offset, before, after))
    for offset, after in sorted(patches.items()):
        if offset >= base and offset + len(after) > base + size:
            raise ValueError("Context payload exceeds virtual reservation")
        before = rom[offset : offset + len(after)]
        if image[offset : offset + len(after)] != before or (
            offset >= base and any(b != 255 for b in before)
        ):
            raise ValueError("Context overlaps existing patch or data")
        image[offset : offset + len(after)] = after
        ranges.append((offset, before, after))
    checksum = struct.pack(">I", sum(image[OS_START:CHECKSUM]) & 0xFFFFFFFF)
    image[CHECKSUM : CHECKSUM + 4] = checksum
    ranges.append((CHECKSUM, rom[CHECKSUM : CHECKSUM + 4], checksum))
    ranges.sort()
    if any(a + len(x) > b for (a, _, x), (b, _, _) in pairwise(ranges)):
        raise ValueError("Overlapping final patch ranges")
    render = replace(result, image=bytes(image), ranges=tuple(ranges))
    matched = set() if fixed else {rule.caller for rule in selected} & groups
    return ContextExperiment(
        render,
        len(matched),
        0 if fixed else len(selected) - legacy_count - compat_count,
        len(groups),
        len(source),
        base,
        size,
        tuple(sorted(groups - matched)),
        len(pixel_rules),
        legacy_count,
        fixed_count,
        fixed_rule_count,
        setup_count,
        setup_rule_count,
        econ_count,
        econ_rule_count,
        error_count,
        error_rule_count,
        stat_count,
        stat_rule_count,
        link_count,
        link_rule_count,
        memory_count,
        memory_rule_count,
        finance_count,
        finance_rule_count,
        program_count,
        program_rule_count,
        math_count,
        math_rule_count,
        compat_count,
        tuple(audit_bound_rule(rule, callers[rule.caller]) for rule in selected),
    )
