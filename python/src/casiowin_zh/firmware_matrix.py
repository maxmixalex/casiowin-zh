# SPDX-License-Identifier: GPL-3.0-only
"""Inventory local first-/second-generation fx-9860G firmware, without admitting a writer.

The displayed version, resource format, startup family and build stamp are
separate evidence. OS digests are only used for deduplication/reporting.
"""

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from casiowin_zh.architecture import startup_family
from casiowin_zh.build import CHECKSUM, OS_END, OS_START, ROM_SIZE
from casiowin_zh.catalog import TARGET, load_int_list, load_menus, load_object
from casiowin_zh.native import Entries, Kind, sha256
from casiowin_zh.portable_context import build_context_experiment
from casiowin_zh.portable_grid_mini import build_grid_mini_experiment
from casiowin_zh.portable_menu import inspect_icon_loop
from casiowin_zh.portable_messages import compile_messages
from casiowin_zh.portable_mini import build_mini_experiment
from casiowin_zh.portable_raw_menu import build_native_experiment, build_raw_menu_experiment
from casiowin_zh.portable_renderer import discover_abi
from casiowin_zh.porting import build_menu_only, discover_tables, english_table

# Historical version families to track even when a sample is missing. The
# inventory accepts any 02.xx header; eligibility needs actual OS evidence.
FAMILIES = tuple(f"02.{i:02d}" for i in range(12))


def os_window(data: bytes) -> tuple[bytes, str]:
    """Accept only known 4 MiB-layout representations; never invent storage."""
    if len(data) == OS_END - OS_START:
        rom, representation = bytes(OS_START) + data, "os-only"
    elif len(data) == OS_END:
        rom, representation = data, "boot-os-prefix"
    elif len(data) in (ROM_SIZE, 0x270000):
        rom = data[:OS_END]
        representation = "full-rom" if len(data) == ROM_SIZE else "updater-payload"
    else:
        raise ValueError("Unsupported image size/layout (not a 4 MiB-layout OS)")
    if rom[OS_START : OS_START + 8] != b"CASIOWIN":
        raise ValueError("Missing CASIOWIN header")
    if sum(rom[OS_START:CHECKSUM]) & 0xFFFFFFFF != int.from_bytes(
        rom[CHECKSUM : CHECKSUM + 4], "big"
    ):
        raise ValueError("Original OS checksum mismatch")
    return rom, representation


def source_coverage(reference: Entries, target: Entries, ids: list[int]) -> dict[str, object]:
    """Same-index bytes and unique moved bytes are review evidence, not approval."""
    counts = Counter(entry for entry in target if entry is not None)
    reference_counts = Counter(entry for entry in reference if entry is not None)
    exact: list[int] = []
    moved: list[tuple[int, int]] = []
    missing: list[int] = []
    for index in sorted(set(ids)):
        if not 0 < index < len(reference):
            raise ValueError("Invalid reference catalog ID")
        entry = reference[index]
        if entry is None:
            raise ValueError("Invalid reference catalog ID")
        if index < len(target) and target[index] == entry:
            exact.append(index)
        elif counts[entry] == 1 and reference_counts[entry] == 1:
            moved.append((index, target.index(entry)))
        else:
            missing.append(index)
    return {"same_index": len(exact), "unique_moved": moved, "unresolved": missing}


def inspect_firmware(
    data: bytes,
    reference: bytes | None = None,
    *,
    compile_virtual: bool = False,
    compile_mini: bool = False,
    compile_native: bool = False,
    compile_context: bool = False,
) -> dict[str, object]:
    rom, representation = os_window(data)
    header = rom[OS_START + 0x20 : OS_START + 0x2A]
    if not re.fullmatch(rb"02\.\d\d\.\d{4}", header):
        raise ValueError("Not an in-scope 02.xx header")
    family = startup_family(rom)
    stamp = rom[0x24FFE0:0x24FFEE]
    model = rom[0x24FEE0:0x24FEE6]
    report: dict[str, object] = {
        "representation": representation,
        "header_version": header.decode("ascii"),
        "startup_family": family,
        "build_stamp": (
            stamp.decode("ascii") if re.fullmatch(rb"\d{4}\.\d{4}\.\d{4}", stamp) else None
        ),
        "model_descriptor_hex": model.hex(),
        "os_sha256": sha256(rom[OS_START:OS_END]),
        "os_checksum_valid": True,
        "installable": False,
        "runtime_tested": False,
        "virtual_build_passed": False,
    }
    # Report a reduced loop during offline intake without treating it as a
    # supported rendering target or guessing missing application identities.
    try:
        _, report["native_sh4a_menu_slots"] = inspect_icon_loop(rom)
    except ValueError:
        report["native_sh4a_menu_slots"] = None
    tables = discover_tables(rom)
    report["tables"] = [t.report() for t in tables]
    if reference is not None:
        ref, _ = os_window(reference)
        rt = discover_tables(ref)
        comparisons: dict[str, object] = {}
        catalogs: tuple[tuple[Kind, list[int]], ...] = (
            ("menu", [item.index for item in load_menus()]),
            ("message", load_int_list(load_object(TARGET)["active_ids"])),
        )
        for kind, ids in catalogs:
            try:
                old = english_table(rt, kind)
                new = english_table(tables, kind)
                comparisons[kind] = source_coverage(old.entries, new.entries, ids)
            except ValueError as exc:
                comparisons[kind] = {"error": str(exc)}
        report["reference_comparison"] = comparisons
    # The same version/header and language resources can occur on SH3 and SH4A.
    # Report ambiguous/unrecognized startup as evidence, never as a build pass.
    if family not in ("observed-sh3", "observed-sh4a"):
        report["blocker"] = "Unrecognized SuperH startup family; requires architecture audit"
        return report
    components: dict[str, object] = {}
    report["components"] = components
    resources_ok = True
    try:
        _, profile, count = build_menu_only(rom)
        components["g1n"] = {"profile": profile, "translated": count}
        report["menu_resource_profile"] = profile
    except ValueError as exc:
        components["g1n"] = {"error": str(exc)}
        resources_ok = False
    try:
        msg = compile_messages(rom)
        components["g1l"] = {"translated": msg.translated_count}
    except ValueError as exc:
        components["g1l"] = {"error": str(exc)}
        resources_ok = False
    try:
        abi = discover_abi(rom)
        components["native_abi"] = {
            "legacy": abi.legacy,
            "grid": abi.grid,
            "architecture": abi.architecture,
        }
    except ValueError as exc:
        components["native_abi"] = {"error": str(exc)}
        resources_ok = False
    if not (compile_virtual or compile_mini or compile_native or compile_context):
        return report
    if not resources_ok:
        components["combined"] = {"error": "A prerequisite component failed"}
        return report
    if representation != "full-rom":
        components["combined"] = {"error": "Full local ROM required for virtual build"}
        return report
    try:
        details: dict[str, object]
        if compile_native:
            native = build_native_experiment(data)
            result = native.render
            details = {"stage": "native-body-menu-raw", "raw_menu": native.translated}
        elif compile_context:
            ctx = build_context_experiment(data)
            raw = build_raw_menu_experiment(data, context=ctx)
            result = raw.render
            details = {
                "stage": "native-body-menu-raw-context",
                "context_rules": ctx.mapped_rules,
                "context_total": ctx.total_rules,
                "legacy_context_rules": ctx.legacy_rules,
                "compat_context_rules": ctx.compat_rules,
                "fixed_context_sites": ctx.fixed_sites,
                "fixed_context_coordinate_rules": ctx.fixed_rules,
                "setup_context_sites": ctx.setup_sites,
                "setup_context_rules": ctx.setup_rules,
                "econ_context_sites": ctx.econ_sites,
                "econ_context_rules": ctx.econ_rules,
                "error_context_sites": ctx.error_sites,
                "error_context_rules": ctx.error_rules,
                "stat_context_sites": ctx.stat_sites,
                "stat_context_rules": ctx.stat_rules,
                "link_context_sites": ctx.link_sites,
                "link_context_rules": ctx.link_rules,
                "memory_context_sites": ctx.memory_sites,
                "memory_context_rules": ctx.memory_rules,
                "finance_context_sites": ctx.finance_sites,
                "finance_context_rules": ctx.finance_rules,
                "program_context_sites": ctx.program_sites,
                "program_context_rules": ctx.program_rules,
                "math_context_sites": ctx.math_sites,
                "math_context_rules": ctx.math_rules,
                "bound_context_rules": (
                    ctx.mapped_rules
                    + ctx.legacy_rules
                    + ctx.compat_rules
                    + ctx.fixed_rules
                    + ctx.setup_rules
                    + ctx.econ_rules
                    + ctx.error_rules
                    + ctx.stat_rules
                    + ctx.link_rules
                    + ctx.memory_rules
                    + ctx.finance_rules
                    + ctx.program_rules
                    + ctx.math_rules
                ),
                "raw_menu": raw.translated,
            }
        elif compile_mini:
            mini = build_mini_experiment(data)
            result = mini.render
            details = {
                "stage": (
                    "native-body-menu-raw-context-grid-mini-help-preview"
                    if result.abi.architecture == "sh3"
                    else "native-body-menu-raw-context-grid-mini-full-mini"
                ),
                "mini_labels_scope": ("fixed-and-preview" if mini.labels else "help-only")
                if result.abi.architecture == "sh3"
                else "catalog",
                "mini_fixed_labels": mini.fixed_mini_labels,
                "mini_preview_sensor_selectors": mini.preview_sensor_selectors,
                "mini_preview_time_units": mini.preview_interval_units,
                "integral_bounds": bool(mini.integral_bound_sites),
                "integral_bound_sites": mini.integral_bound_sites,
                "setup_context_sites": mini.setup_context_sites,
                "setup_context_rules": mini.setup_context_rules,
                "econ_context_sites": mini.econ_context_sites,
                "econ_context_rules": mini.econ_context_rules,
                "error_context_sites": mini.error_context_sites,
                "error_context_rules": mini.error_context_rules,
                "stat_context_sites": mini.stat_context_sites,
                "stat_context_rules": mini.stat_context_rules,
                "link_context_sites": mini.link_context_sites,
                "link_context_rules": mini.link_context_rules,
                "memory_context_sites": mini.memory_context_sites,
                "memory_context_rules": mini.memory_context_rules,
                "finance_context_sites": mini.finance_context_sites,
                "finance_context_rules": mini.finance_context_rules,
                "program_context_sites": mini.program_context_sites,
                "program_context_rules": mini.program_context_rules,
                "math_context_sites": mini.math_context_sites,
                "math_context_rules": mini.math_context_rules,
                "fixed_context_sites": mini.fixed_context_sites,
                "fixed_context_coordinate_rules": mini.fixed_context_rules,
                "context_rules": mini.shared_context_rules,
                "context_total": mini.context_catalog_rules,
                "bound_context_rules": (
                    mini.shared_context_rules
                    + mini.legacy_context_rules
                    + mini.compat_context_rules
                    + mini.fixed_context_rules
                    + mini.setup_context_rules
                    + mini.econ_context_rules
                    + mini.error_context_rules
                    + mini.stat_context_rules
                    + mini.link_context_rules
                    + mini.memory_context_rules
                    + mini.finance_context_rules
                    + mini.program_context_rules
                    + mini.math_context_rules
                ),
                "grid_mini": mini.grid_mini_labels,
                "raw_menu": mini.raw_menu_labels,
                "mini_labels": mini.labels,
                "detached_mini_index_bytes": mini.detached_index_bytes,
                "help_documents": mini.documents,
                "help_lines": mini.lines,
                "auxiliary_glyphs": mini.glyphs,
                "legacy_documents": mini.legacy_documents,
                "pixel_labels": mini.pixel_labels,
                "legacy_context_rules": mini.legacy_context_rules,
                "compat_context_rules": mini.compat_context_rules,
            }
        else:
            grid = build_grid_mini_experiment(data)
            raw = build_raw_menu_experiment(data, context=grid.context)
            result = raw.render
            details = {
                "context_rules": grid.context.mapped_rules,
                "context_total": grid.context.total_rules,
                "raw_menu": raw.translated,
                "stage": "native-body-menu-raw-context-grid-mini",
                "fixed_context_sites": grid.context.fixed_sites,
                "fixed_context_coordinate_rules": grid.context.fixed_rules,
                "setup_context_sites": grid.context.setup_sites,
                "setup_context_rules": grid.context.setup_rules,
                "econ_context_sites": grid.context.econ_sites,
                "econ_context_rules": grid.context.econ_rules,
                "error_context_sites": grid.context.error_sites,
                "error_context_rules": grid.context.error_rules,
                "stat_context_sites": grid.context.stat_sites,
                "stat_context_rules": grid.context.stat_rules,
                "link_context_sites": grid.context.link_sites,
                "link_context_rules": grid.context.link_rules,
                "memory_context_sites": grid.context.memory_sites,
                "memory_context_rules": grid.context.memory_rules,
                "finance_context_sites": grid.context.finance_sites,
                "finance_context_rules": grid.context.finance_rules,
                "program_context_sites": grid.context.program_sites,
                "program_context_rules": grid.context.program_rules,
                "math_context_sites": grid.context.math_sites,
                "math_context_rules": grid.context.math_rules,
                "bound_context_rules": (
                    grid.context.mapped_rules
                    + grid.context.legacy_rules
                    + grid.context.compat_rules
                    + grid.context.fixed_rules
                    + grid.context.setup_rules
                    + grid.context.econ_rules
                    + grid.context.error_rules
                    + grid.context.stat_rules
                    + grid.context.link_rules
                    + grid.context.memory_rules
                    + grid.context.finance_rules
                    + grid.context.program_rules
                    + grid.context.math_rules
                ),
                "grid_mini": grid.labels,
                "integral_bounds": grid.bounds,
                "integral_bound_sites": grid.bound_sites,
                "pixel_labels": grid.context.pixel_labels,
                "legacy_context_rules": grid.context.legacy_rules,
                "compat_context_rules": grid.context.compat_rules,
            }
        if result.image[:OS_START] != data[:OS_START] or result.image[OS_END:] != data[OS_END:]:
            raise ValueError("Virtual build modified data outside OS")
        restored = bytearray(result.image)
        for offset, before, after in result.ranges:
            if restored[offset : offset + len(after)] != after:
                raise ValueError("Reverse source mismatch")
            restored[offset : offset + len(before)] = before
        if bytes(restored) != data:
            raise ValueError("Reverse image mismatch")
        report["virtual_build_passed"] = True
        components["combined"] = {
            "reversible": True,
            **details,
        }
    except ValueError as exc:
        components["combined"] = {"error": str(exc)}
    return report


def summarize(rows: list[dict[str, object]]) -> dict[str, object]:
    """Count OS builds independently of duplicate source files and boot/storage data."""
    builds: dict[str, set[str]] = {version: set() for version in FAMILIES}
    observed: dict[str, set[str]] = {"observed-sh3": set(), "observed-sh4a": set()}
    arch_builds: dict[str, dict[str, set[str]]] = {
        family: {v: set() for v in FAMILIES} for family in observed
    }
    resources: dict[str, set[str]] = {}
    for row in rows:
        family = row.get("startup_family")
        if not isinstance(family, str) or family not in observed:
            continue
        digest, header = row.get("os_sha256"), row.get("header_version")
        if not isinstance(digest, str) or not isinstance(header, str):
            continue
        observed[family].add(digest)
        profile = row.get("menu_resource_profile")
        if isinstance(profile, str):
            resources.setdefault(profile, set()).add(digest)
        if re.fullmatch(r"02\.\d\d\.\d{4}", header):
            version = header[:5]
            builds.setdefault(version, set()).add(digest)
            for versions in arch_builds.values():
                versions.setdefault(version, set())
            arch_builds[family][version].add(digest)
    # Do not infer the actual build version from an altered header or resource
    # version. In particular the owned 2.05-family sample has a 2.02 header.
    return {
        "schema": "casiowin-firmware-matrix/2",
        "known_families": FAMILIES,
        "scope": {
            "generation": [1, 2],
            "series": "fx-9860G and regional equivalents",
            "architectures": ["sh3", "sh4a"],
            "version_pattern": "02.xx",
            "requires_addin_and_pc_transfer": True,
            "version_or_model_allowlist": False,
            "sample_eligibility_inferred_from_header": False,
        },
        "distinct_sh4a_os_windows": len(observed["observed-sh4a"]),
        "distinct_sh3_os_windows": len(observed["observed-sh3"]),
        "architecture_header_counts": {
            family: {v: len(ids) for v, ids in sorted(versions.items())}
            for family, versions in arch_builds.items()
        },
        "header_family_counts": {key: len(value) for key, value in sorted(builds.items())},
        "unobserved_headers": [key for key, value in builds.items() if not value],
        "menu_resource_profile_counts": {
            key: len(value) for key, value in sorted(resources.items())
        },
        "samples": rows,
        "release_qualified": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", type=Path, nargs="+")
    parser.add_argument("--reference", type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--compile-virtual", action="store_true")
    modes.add_argument("--compile-mini", action="store_true")
    modes.add_argument("--compile-native", action="store_true")
    modes.add_argument("--compile-context", action="store_true")
    args = parser.parse_args()
    reference = args.reference.read_bytes() if args.reference else None
    rows = []
    for path in args.images:
        try:
            row = inspect_firmware(
                path.read_bytes(),
                reference,
                compile_virtual=args.compile_virtual,
                compile_mini=args.compile_mini,
                compile_native=args.compile_native,
                compile_context=args.compile_context,
            )
        except (OSError, ValueError) as exc:
            row = {"error": str(exc)}
        rows.append({"input": str(path), **row})
    print(json.dumps(summarize(rows), indent=2, ensure_ascii=False))
    return int(
        any("error" in row for row in rows)
        or (
            (
                args.compile_virtual
                or args.compile_mini
                or args.compile_native
                or args.compile_context
            )
            and any(not row.get("virtual_build_passed") for row in rows)
        )
    )


if __name__ == "__main__":
    raise SystemExit(main())
