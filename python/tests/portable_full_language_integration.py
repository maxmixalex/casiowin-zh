# SPDX-License-Identifier: GPL-3.0-only
"""Verify both original language selectors and native soft-key semantics on 02.02.

Use an initialized, disposable full ROM staged with the current G1L and G1N
through guest USB. This is permissive-MMIO evidence, not hardware admission.
"""

import argparse
import json
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from casiowin_zh.build import OS_END, OS_START
from casiowin_zh.catalog import object_dict
from casiowin_zh.native import Entries, sha256, unpack_resource
from casiowin_zh.portable_mini import build_mini_experiment
from casiowin_zh.porting import build_menu_only, discover_tables, english_table
from emu98_integration import keys, replay, require
from portable_legacy_finance_integration import RESULT_GOLDENS, pixels
from portable_legacy_finance_integration import ROUTES as FINANCE_ROUTES
from portable_legacy_finance_integration import pages as finance_pages
from portable_shared_alias_integration import ROUTES as APP_ROUTES
from portable_shared_alias_integration import normalize_cursor as program_cursor
from portable_shared_alias_integration import pages as app_pages
from sh3_emu98_finance_results_integration import ROUTES as RESULT_ROUTES

EXTRA = tuple(
    name
    for routes in RESULT_ROUTES.values()
    for name, _ in routes
    if name not in RESULT_GOLDENS and not name.startswith("edit-")
)
ACTIONS = {
    "cash-npv": (("cash-graph", "F6"), ("cash-repeat", "F1")),
    "depreciation-sl": (("depreciation-table", "F6"),),
    "bond-prc": (("bond-details", "F5"),),
}
ACTION_GOLDENS = {
    "action-cash-graph": "26760b4ff939c4e990e0c273bf6981607a9806338d2fdca6277e481d1bc48b8a",
    "action-cash-repeat": "6bb922a6034180106a31ec48aaef620d1a44f86b20fdc7e028db8079d92f4596",
    "action-depreciation-table": "9bc58c6de63cdeacdef0eda52ea7aa840a95f2cd712b4118c033bbea8670b49b",
    "action-bond-details": "a5d73617463dfb5c90186417e0d96c5bdee9aec8c7c7c3c18af6cc077fce2441",
}
PAGES = (
    *(f"finance-{name}" for name in (*FINANCE_ROUTES, *RESULT_GOLDENS)),
    *(f"apps-{name}" for name in APP_ROUTES),
    *(f"extra-{name}" for name in EXTRA),
    *ACTION_GOLDENS,
)


def pages(tag: str) -> list[str]:
    commands = [*finance_pages(f"{tag}-finance"), *app_pages(f"{tag}-apps")]
    for routes in RESULT_ROUTES.values():
        commands.append(f"snapshot-load {tag}-finance.snap")
        for i, (name, route) in enumerate(routes):
            commands.extend(keys(*(route[1:] if i == 0 else route)))
            if name in EXTRA:
                commands.extend([f"frame {tag}-extra-{name}.raw", "status"])
            if name in ACTIONS:
                snap = f"{tag}-{name}-action.snap"
                commands.append(f"snapshot-save {snap}")
                for action, key in ACTIONS[name]:
                    commands.extend(
                        [
                            *keys(key),
                            f"frame {tag}-action-{action}.raw",
                            "status",
                            f"snapshot-load {snap}",
                        ]
                    )
    return [*commands, f"snapshot-load {tag}-finance.snap"]


def normalize(frame: bytes, name: str) -> bytes:
    require(len(frame) == 1024, "Invalid LCD frame")
    if name == "apps-program-new":
        return program_cursor(frame, "program-new")
    # Only the exact observed two-state 2 x 7 input cursors are removed.
    x = {"finance-month": 108, "finance-day": 108, "finance-year": 78}.get(name)
    if x is None:
        return frame
    mask = 0xC0 >> (x % 8)
    indices = [y * 16 + x // 8 for y in range(32, 39)]
    require(
        all(frame[i] & mask == 0 for i in indices) or all(frame[i] & mask == mask for i in indices),
        f"Unexpected input cursor: {name}",
    )
    result = bytearray(frame)
    for i in indices:
        result[i] &= 0xFF ^ mask
    return bytes(result)


def icon_pixels(icon: bytes) -> tuple[int, ...]:
    require(len(icon) == 24, "Invalid native menu bitmap")
    return tuple((icon[y * 3 + x // 8] >> (7 - x % 8)) & 1 for y in range(8) for x in range(19))


def menu_pairs(stock: Entries, localized: Entries) -> dict[tuple[int, ...], set[tuple[int, ...]]]:
    result: dict[tuple[int, ...], set[tuple[int, ...]]] = defaultdict(set)
    for old, new in zip(stock, localized, strict=True):
        if old is not None and new is not None and len(old) == len(new) == 24:
            result[icon_pixels(old)].add(icon_pixels(new))
    return dict(result)


def verify_menu(
    body: bytes, full: bytes, pairs: dict[tuple[int, ...], set[tuple[int, ...]]], name: str
) -> tuple[int, int, int]:
    require(body[:896] == full[:896], f"Menu selection changed body: {name}")
    translated = retained = unclassified = 0
    used: set[int] = set()
    for slot in range(6):
        x = 2 + 21 * slot
        used.update(range(x, x + 19))
        old, new = (pixels(frame, x, 56, 19, 8) for frame in (body, full))
        if not any(old):
            require(old == new, f"Blank menu slot changed: {name}/F{slot + 1}")
            continue
        candidates = pairs.get(old)
        if not candidates:
            require(old == new, f"Unclassified bitmap changed: {name}/F{slot + 1}")
            unclassified += 1
            continue
        require(
            len(candidates) == 1 and new in candidates, f"Wrong menu bitmap: {name}/F{slot + 1}"
        )
        if old != new:
            translated += 1
        else:
            retained += 1
    for x in set(range(128)) - used:
        require(pixels(body, x, 56, 1, 8) == pixels(full, x, 56, 1, 8), f"Menu gap changed: {name}")
    return translated, retained, unclassified


def verify(emu: Path, staged: Path, work: Path) -> dict[str, object]:
    original = staged.read_bytes()
    result = build_mini_experiment(original).render
    require(result.abi.architecture == "sh4a" and result.abi.legacy, "Expected legacy SH4A")
    menu, _, count = build_menu_only(original)
    table = english_table(discover_tables(original), "menu")
    entries = unpack_resource(menu, "menu", count=len(table.entries), identity=table.identity)
    require(original[OS_END:].count(result.language) == 1, "Missing staged G1L")
    require(original[OS_END:].count(menu) == 1, "Missing current staged G1N")
    require(result.image[:OS_START] == original[:OS_START], "Bootcode changed")
    require(result.image[OS_END:] == original[OS_END:], "Storage changed")
    inverse = bytearray(result.image)
    for offset, before, after in result.ranges:
        require(inverse[offset : offset + len(after)] == after, "Inverse source mismatch")
        inverse[offset : offset + len(before)] = before
    require(bytes(inverse) == original, "Exact inverse failed")
    (work / "localized.bin").write_bytes(result.image)
    extra = ["--model", "gii-sh4a-experimental"]
    initial = ["usb-enable", "wait 25000000", *keys("MENU", "G", "MENU")]
    choose_body = keys("MENU", "G", "F3", *("DOWN",) * 5, "F1", "EXIT", "EXIT", "MENU")
    choose_menu = keys("MENU", "G", "F3", "F6", "DOWN", "F1", "EXIT", "EXIT", "MENU")
    restore = keys(
        "MENU",
        "G",
        "F3",
        "F6",
        "UP",
        "F1",
        "EXIT",
        "F6",
        *("UP",) * 5,
        "F1",
        "EXIT",
        "EXIT",
        "MENU",
    )
    stock = replay(
        emu, staged, work, [*initial, *pages("stock"), "flash-save stock-final.bin"], extra
    )
    localized = replay(
        emu,
        work / "localized.bin",
        work,
        [
            *initial,
            *pages("en"),
            *choose_body,
            *pages("body"),
            *choose_menu,
            *pages("full"),
            *restore,
            *pages("back"),
            "flash-save localized-final.bin",
        ],
        extra,
    )
    require(all(s["exceptions"] == 0 for s in (*stock, *localized)), "Native CPU exception")
    stock_mmio = {addr for s in stock for addr in object_dict(s["unknown_mmio"])}
    port_mmio = {addr for s in localized for addr in object_dict(s["unknown_mmio"])}
    require(port_mmio <= stock_mmio, f"New unknown MMIO: {port_mmio - stock_mmio}")
    pairs = menu_pairs(table.entries, entries)
    translated = retained = unclassified = 0
    full_hashes = {}
    for name in PAGES:
        a, b, c, d, e = [
            normalize((work / f"{tag}-{name}.raw").read_bytes(), name)
            for tag in ("stock", "en", "body", "full", "back")
        ]
        require(a == b == e, f"English fallback differs: {name}")
        t, r, u = verify_menu(c, d, pairs, name)
        translated += t
        retained += r
        unclassified += u
        full_hashes[name] = sha256(d)
        if name in ACTION_GOLDENS:
            require(full_hashes[name] == ACTION_GOLDENS[name], f"Native key action differs: {name}")
    # Explicit semantic checks for the user-facing labels: exact stock and
    # Chinese bitmaps, at the original physical Fn positions, not merely a
    # changed screenshot. The same IDs are exercised by the action routes.
    expected = {
        "finance-cash-npv": {0: 698, 5: 785},
        "finance-depreciation-sl": {0: 698, 5: 136},
        "extra-bond-prc": {0: 698, 4: 1054, 5: 785},
        "extra-bond-yld": {0: 698, 4: 1054, 5: 785},
    }
    for name, slots in expected.items():
        for slot, index in slots.items():
            old, new = table.entries[index], entries[index]
            require(
                old is not None and new is not None and old != new, f"Untranslated menu ID {index}"
            )
            assert old is not None and new is not None
            for tag, icon in (("stock", old), ("full", new)):
                frame = (work / f"{tag}-{name}.raw").read_bytes()
                require(
                    pixels(frame, 2 + slot * 21, 56, 19, 8) == icon_pixels(icon),
                    f"Wrong label {name}/{index}",
                )
    require((work / "stock-final.bin").read_bytes() == original, "Stock replay wrote flash")
    require(
        (work / "localized-final.bin").read_bytes() == result.image, "Localized replay wrote flash"
    )
    require(staged.read_bytes() == original, "Original image changed")
    return {
        "pages": len(PAGES),
        "language_states": 5,
        "translated_menu_entries": count,
        "translated_visible_slots": translated,
        "retained_visible_slots": retained,
        "unclassified_visible_slots": unclassified,
        "native_key_actions": len(ACTION_GOLDENS),
        "english_fallback": True,
        "flash_unchanged": True,
        "exact_inverse": True,
        "additional_unknown_mmio": sorted(port_mmio - stock_mmio),
        "strict_mmio": False,
        "full_chinese_frames": full_hashes,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--staged", type=Path, required=True)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="csw-full-language-") as directory:
        print(json.dumps(verify(args.emu98.resolve(), args.staged.resolve(), Path(directory))))


if __name__ == "__main__":
    main()
