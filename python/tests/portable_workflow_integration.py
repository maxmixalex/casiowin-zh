# SPDX-License-Identifier: GPL-3.0-only
"""Dedicated stock/English/Chinese/restored-English application replays.

Use only fresh virtual storage created by stage_pair. A route can save a file
on its private snapshot. No route is allowed to modify the starting pair.
"""

import argparse
import json
from pathlib import Path

from casiowin_zh.bitmap import menu_icon
from casiowin_zh.catalog import (
    LOCALE,
    load_glyphs,
    load_portable_glyphs,
    load_raw_menus,
    object_dict,
)
from casiowin_zh.native import sha256, unpack_resource
from casiowin_zh.portable_raw_menu import load_sources, resolve_sources
from casiowin_zh.porting import build_menu_only, discover_tables, english_table
from emu98_integration import replay, require
from portable_layout_audit import Field, field_raster
from portable_matrix_integration import (
    APPS,
    ENTRY_GOLDENS,
    STATES,
    check_entry,
    select,
    stage_pair,
    verified_pair,
)
from portable_secondary_ui_audit import menu_raster, softkey_raster
from portable_sh4a_archive_integration import MODEL
from sh3_emu98_language_integration import MODELS, press

# Commands are incremental within each application. Separate entry snapshots
# for the second EQUA and DYNA cases isolate them from earlier expressions.
# @ samples the guest after another 120 million model cycles without a key.
ROUTES = {
    "run": ("1", "2 + 3 EXE", "1 / 0 EXE", "EXIT", "AC/ON", "7 - 3 EXE"),
    "stat": ("2", "1 EXE 2 EXE 3 EXE", "F2", "F1", "DOWN DOWN", "EXIT"),
    "eact": ("3", "F2", "1 EXE", "F3 2 + 3 EXE", "F1", "F1", "EXIT", "F1"),
    "sheet": ("4", "1 EXE 2 EXE UP UP", "F2", "F2", "RIGHT F1", "EXIT"),
    "graph": ("5", "F3 F3", "F3 F1", "XTT EXE", "F6", "SHIFT F5", "F1"),
    "dyna": ("6", "F3 F3", "F3 F1", "A XTT EXE", "F4", "F2", "DOWN"),
    "table": ("7", "F5", "DOWN", "DOWN", "EXIT XTT EXE", "F6"),
    "recur": ("8", "F3 F1", "F4 + 2 EXE", "F5", "EXIT F6"),
    "conics": ("9", "EXE", "1 EXE", "F6", "F5", "F1"),
    "equa": ("A", "F2", "F1", "1 EXE NEG 3 EXE 2 EXE", "F1"),
    "prgm": ("B", "F3", "1 EXE", "2 + 3 EXIT", "F4", "F6", "F1"),
    "tvm": ("C", "F2", "1 2 EXE 5 EXE 1 0 0 0 EXE 0 EXE", "F5", "EXIT F3"),
    "econ": ("D", "F1", "F2 EXE", "F1", "DOWN EXE", "DOWN EXE"),
    "link": ("E", "F4", "F2", "F5 F2", "F6 F2", "F6 F1", "F5 F1 F4 F1"),
    "memory": ("F", "F1", "EXIT F2", "F3", "EXIT EXIT", "F4", "EXIT"),
    "system": ("G", "F2", "F2", "EXIT F2", "F1", "EXIT", "F4", "DOWN DOWN DOWN DOWN", "EXIT"),
    "solver": ("A F3 XTT * XTT + 1 EXE F6", "@", "EXIT"),
    "motion": ("6 A XTT EXE F4 F6", "@"),
    "lang": ("G F3", "F6", "EXIT", "EXIT MENU"),
    "menu": ("UP UP UP LEFT LEFT LEFT", "RIGHT RIGHT RIGHT", "DOWN DOWN DOWN"),
    "setup": (
        "1 SHIFT MENU",
        "DOWN DOWN DOWN DOWN DOWN DOWN DOWN DOWN DOWN DOWN DOWN DOWN",
        "F1",
        "EXIT",
        "F1 3 EXE",
        "EXIT 1 / 3 EXE",
    ),
    "help": ("D", "F6", "DOWN", "DOWN", "UP UP", "EXIT"),
    "solved": ("A F3 XTT - 2 EXE F6",),
    "linear": ("1 SHIFT MENU F2 EXIT MENU A F3 XTT * XTT + 1 EXE",),
    "compare": ("1 SHIFT MENU F2 EXIT MENU A F3 XTT - 2 EXE F6",),
}

EXTRA = {"solver": "equa", "motion": "dyna", "solved": "equa", "linear": "equa", "compare": "equa"}
PAGES = tuple(f"{app}-{step}" for app, steps in ROUTES.items() for step in range(len(steps)))
# Plots, program results and the moving graph have no localizable text.
UNCHANGED = frozenset({"graph-4", "conics-3", "prgm-6", "motion-1"})

# Exact SHA-256 of the native, language-independent LCD area [start, stop).
# Includes 7-3 after divide by zero, mean 2 / sum 6, saved 2+3, pasted A1,
# y=x, n+2, a parabola, roots 2 and 1, PRGM 5, FV/PV, and the animated line.
RESULTS = {
    "run-5": (
        0,
        640,
        (
            "22e8919a19fdd78d7d35419abca3c92ae3a7991b30fe7a89b3d488db94415ad5",
            "adf48ab5b45ee842c3d0f8167326f3a08ec5cb22cd2068f26398c59467bc6a05",
            "bd20b66dbdf0f91c40ea9ad5a6693aa26e7c99493f336954432d28a147c040db",
        ),
    ),
    "stat-3": (112, 896, ("7490c13b22c5e836872487ff8ba523998acfd3d34bdf7a3c95bc78380c78dfce",)),
    "eact-7": (0, 896, ("12dbdcf539c9d25c11b2ef4dcd9f05b34f6eddbf323f92611c98eb4ebf225bc6",)),
    "sheet-4": (0, 896, ("77a0033d3601f295a9515d84af035b39e43e39027b10b0cd29aa5a0076a187ef",)),
    "graph-4": (0, 1024, ("447758edcaadda5edb51ca2796c09e03565a7bffa8919fb9c8dd6d6a8536c936",)),
    "table-5": (0, 896, ("a84077c268ed26f2a3083f3aafb3013dd4989d937d8f8c037e8ab165c7ddeda9",)),
    "recur-4": (0, 896, ("e905c26f8126830d761cec201104564f86665ed53fbb785049511a06588e8bc0",)),
    "conics-3": (0, 1024, ("1bdf8169560eda0d100434dc1da91af16524be0b294d310b151e0d40404276a5",)),
    "equa-4": (
        0,
        896,
        (
            "9e42c87366c266575c9062dbb95acc0b6d9d2230328612a9c7bf2b38e252e2d9",
            "b3978a910f8a52b4c5ae5cad0da402b2ff1e3a90231e588fc4046ae3b1ebb969",
        ),
    ),
    "prgm-6": (0, 1024, ("c8dd5ebfce62464a041fd8ed24162d23e0cc6cc5d1a7e24d9dcefa39afe8eb0a",)),
    "tvm-3": (128, 896, ("15afdc565bb7b9cfecfed0804e8ab5fcbb51053203293339b93638d20d4d157e",)),
    "tvm-4": (128, 896, ("ddd78966f1ad76fd90e71387ab4c5759ddaf323a5c5374b1447fa23a6b8f6b1c",)),
    "motion-1": (0, 1024, ("e5640f2a6de8e2553ad4eae52679c5e80c54a5fac74bb66f5cf1c3d8a5b73944",)),
    "setup-5": (
        0,
        896,
        (
            "1be799f9bdabaaa5e12c6225f3ea5ae9e151fb19ea43994a265635add00cbb1a",
            "2f3e54d9a63891cc93b39b09db6c423a081e81e4ffa7f6ce24dcfa4cd3b1c087",
            "57b4866031bb92d0f74834e19b22c4a57116056ebb305c60f07c8fa63e095adb",
        ),
    ),
}

# Full seven-scanline glyphs at the actual final LCD location, including
# the lower-right tags. Labels starting at the same x can occupy several rows.
FIELDS = (
    ("lang-0", 0, 0, "消息语言"),
    ("lang-1", 0, 0, "菜单语言"),
    ("setup-2", 12, 16, "选择位数"),
    ("setup-2", 36, 32, "小数位"),
    ("stat-3", 0, 0, "单变量统计"),
    ("eact-1", 0, 0, "活动名称"),
    ("graph-1", 78, 0, "参数"),
    ("graph-6", 112, 50, "求根"),
    ("dyna-4", 0, 8, "动态变量"),
    ("dyna-5", 0, 8, "动态设置"),
    ("table-1", 0, 0, "数表设置"),
    ("recur-3", 0, 0, "数表设置"),
    ("conics-5", 112, 50, "焦点"),
    ("equa-1", 0, 0, "多项式"),
    ("prgm-4", 12, 8, "删除程序"),
    ("tvm-3", 0, 0, "复利"),
    ("tvm-4", 0, 0, "复利"),
    ("econ-3", 48, 8, "传感器"),
    ("econ-4", 12, 8, "温度"),
    ("econ-5", 0, 48, "量程"),
    ("link-1", 0, 0, "选择线缆类型"),
    ("memory-3", 0, 0, "查找"),
    ("memory-5", 0, 0, "备份"),
    ("system-6", 0, 8, "操作系统"),
    ("solver-1", 12, 8, "无法求解"),
    ("solver-1", 12, 16, "更改初始值"),
    ("solver-1", 12, 24, "或上下限"),
    ("solver-1", 12, 32, "请重试"),
    ("motion-0", 12, 16, "请稍候"),
)


def check_fields(chinese: dict[str, bytes], arch: str) -> int:
    glyphs = load_portable_glyphs(LOCALE, arch)
    value_x = 84 if arch == "sh3" else 80
    # First generation linear input has a single MAT softkey. GII uses
    # the natural-display Print path by default and Grid in Linear mode.
    natural = sha256(chinese["run-0"][-128:]) == ENTRY_GOLDENS["run"][0]
    solver_fields: list[tuple[str, int, int, str]] = []
    for bounds, result, pixel in (
        ("solver-2", "solved-0", natural),
        ("linear-0", "compare-0", False),
    ):
        solver_fields.extend(
            (
                (bounds, 4 if pixel else 0, 0, "式"),
                (bounds, 20 if pixel else 6, 16, "下限"),
                (bounds, 20 if pixel else 6, 24, "上限"),
                (result, 4 if pixel else 0, 0, "式"),
                (result, 2 if pixel else 0, 16, "左式"),
                (result, 2 if pixel else 0, 24, "右式"),
            )
        )
    count = 0
    for name, x, y, label in (
        *solver_fields,
        *FIELDS,
        ("run-2", 12 if arch == "sh3" else 18, 16, "数学错误"),
        ("link-2", value_x, 16, "三针"),
        ("link-3", value_x, 24, "关"),
        ("link-4", value_x, 32, "屏幕"),
    ):
        field = Field(x, x + 8 * len(label), label, 0)
        errors, checked = field_raster(chinese[name], y, field, glyphs, inverse=False)
        require(not errors, f"Missing or damaged {name} / {label}: {errors}")
        count += checked
    return count


def commands(tag: str, *, factory: bool, sh3: bool, french: bool, slim: bool = False) -> list[str]:
    seq = [*([] if sh3 else ["usb-enable"]), "wait 25000000"]
    if factory:
        seq.extend(press("EXIT"))
    selection = select(tag)
    if french:
        # Select the first language from the fourth native row before
        # following the same stock -> Chinese -> English path as other OSes.
        menu = select("stock")
        require(selection[: len(menu)] == menu, "Expected the common native menu path")
        seq.extend([*menu, *press("G", "F3", "UP", "UP", "UP", "F1", "EXIT", "EXIT", "MENU")])
        selection = selection[len(menu) :]
    seq.extend([*selection, "frame start.raw", "snapshot-save start.snap"])
    for route, steps in ROUTES.items():
        seq.append("snapshot-load start.snap")
        for i, step in enumerate(steps):
            if slim and route == "setup" and i == 1:
                # Slim has one extra SET UP row before Display.
                step += " DOWN"
            operation = ["wait 120000000"] if step == "@" else press(*step.split())
            seq.extend([*operation, f"frame {route}-{i}.raw", "status"])
    return seq


def check_status(states: dict[str, list[dict[str, object]]], arch: str) -> None:
    baseline: set[str] = set()
    for tag in STATES:
        # The pinned CLI emits its final status once more on normal exit.
        # Check the duplicate too, without counting it as another LCD capture.
        rows = states[tag]
        require(
            len(rows) == len(PAGES) + 1 and rows[-1] == rows[-2],
            f"Missing or inconsistent guest status: {tag}",
        )
        for name, row in zip(PAGES, rows[:-1], strict=True):
            nor = object_dict(row["nor"])
            require(row["illegal"] == row["exceptions"] == 0, f"CPU fault: {tag}/{name}")
            require(
                nor["rejected_commands"] == 0 and nor["busy"] is False, f"NOR fault: {tag}/{name}"
            )
            require(row["lcd_display_enabled"] is True, f"LCD off: {tag}/{name}")
            unknown = set(object_dict(row["unknown_mmio"]))
            if tag == "stock" and arch == "sh4a":
                baseline.update(unknown)
            require(unknown <= baseline, f"Unexpected MMIO: {tag}/{name} {unknown - baseline}")


def check_pair(name: str, stock: bytes, en: bytes, zh: bytes, back: bytes) -> None:
    require(len(stock) == len(zh) == 1024, f"Truncated LCD: {name}")
    require(stock == en == back, f"English fallback differs: {name}")
    require((stock == zh) == (name in UNCHANGED), f"Unexpected translation region: {name}")
    if name in ("solved-0", "compare-0", "solver-2", "linear-0"):
        # English label extents are 18, 24 and 42 px. Compare everything
        # outside them, including the signs, exponents, answer and cursor.
        solved = name in ("solved-0", "compare-0")
        if solved:
            require(
                sha256(stock[128:896])
                == "d3102242c6ba6c50d7c9ccab369981b50370fcda8f94a3f9182b81642fd1ac32",
                "Unexpected X=2 solution",
            )
        for line in range(56):
            width = 18 if line < 8 else (24 if solved else 42) if 16 <= line < 32 else 0
            start = line * 16
            a, b = (int.from_bytes(data[start : start + 16], "big") for data in (stock, zh))
            require(
                (a ^ b) & ((1 << (128 - width)) - 1) == 0,
                f"Solver number changed: {name}, y={line}",
            )
    if name in RESULTS:
        first, last, accepted = RESULTS[name]
        body = stock[first:last]
        require(body == zh[first:last], f"Changed result: {name}")
        require(sha256(body) in accepted, f"Unexpected native result: {name}")


# Most bottom rows can be rebuilt from the original LCD and icon catalogs.
# These twelve pages draw a menu, help text or plot annotations into that
# space, or occlude part of the channel keys with a dialog. Check both entire
# rows as a pair, including all unoccluded pixels. Reviewed on first generation
# SH3 and SH4A E-CON3 variants with and without CMA.
OVERLAYS = {
    "graph-6": ("8e44756ff0a8ea0c9a89bd5109e5cc1a2955c0468350dcee9cc0e8ef75cf5bbc",),
    "conics-5": ("6c27d13b547eeb71ccf83c0fcda50e6f20c452d440feb62b401a64ceab66964b",),
    "econ-3": (
        "52c3f92dec3e5cb8a9480cafb865d1b51062b088a1c73a4803cf9a4b3118ccb7",
        "b45e888866005e2b24fbe1a406d1e8111db5dbe809d5280ad8c6d3e56f828f85",
    ),
    "econ-4": (
        "52c3f92dec3e5cb8a9480cafb865d1b51062b088a1c73a4803cf9a4b3118ccb7",
        "b45e888866005e2b24fbe1a406d1e8111db5dbe809d5280ad8c6d3e56f828f85",
    ),
    "lang-3": (
        "0bf899ec4da754e3641c24ddbb9e87691eff2158bfaff8036fc606f6f7933d0f",
        "c9bc5f1741da33b1b3aee58d81e9aa5d3924001e113c908952efaf43be15ffed",
    ),
    "menu-0": ("dcffff0fbf99f51b1aa8ea946b1390d7a14f1f1eb5a4c844e9fd1ea8fd1eb36e",),
    "menu-1": ("dcffff0fbf99f51b1aa8ea946b1390d7a14f1f1eb5a4c844e9fd1ea8fd1eb36e",),
    "menu-2": (
        "0bf899ec4da754e3641c24ddbb9e87691eff2158bfaff8036fc606f6f7933d0f",
        "c9bc5f1741da33b1b3aee58d81e9aa5d3924001e113c908952efaf43be15ffed",
    ),
    "help-1": (
        "6cdbce34d52154f058053ed313b5578ea2ab1bb89d4b745c67332ae2d8a12b1a",
        "b6e27d5b139d691a9c0794706f1cc0e6c1749de6225e281fc5eeaa8cc48fbdd0",
    ),
    "help-2": (
        "14130c7eeb3b8dd368396e2a66532070e2fe81e7c288a003a6976c25fc8c8e30",
        "fdab45b5a2d30587e9e86d00f0a39789fc35aab9d70bdc2b8506596bc1b09489",
    ),
    "help-3": (
        "393d8db61e3b8ca6925a1657eef739df21f913c40cda9955e6fab11fa507fc8c",
        "62dd199f898036c4f652790d75444bb5853ffde5a83ce74f64ef92728c0a2d0d",
    ),
    "help-4": (
        "6cdbce34d52154f058053ed313b5578ea2ab1bb89d4b745c67332ae2d8a12b1a",
        "b6e27d5b139d691a9c0794706f1cc0e6c1749de6225e281fc5eeaa8cc48fbdd0",
    ),
}


def key_bitmaps(
    rom: bytes, cold_menu: bytes
) -> tuple[dict[tuple[int, ...], set[tuple[int, ...]]], set[tuple[int, ...]]]:
    """Map the 19 visible columns of every original key to possible translations."""
    table = english_table(discover_tables(rom), "menu")
    menu = build_menu_only(rom)[0]
    require(menu == cold_menu, "Wrong cold G1N")
    translated = unpack_resource(menu, "menu", count=len(table.entries), identity=table.identity)
    options: dict[tuple[int, ...], set[tuple[int, ...]]] = {}
    for source, target in zip(table.entries, translated, strict=True):
        if source is not None and len(source) == 24:
            if target is None:
                raise RuntimeError("Missing translated key")
            options.setdefault(menu_raster(source), set()).add(menu_raster(target))
    native = set(options)
    positions = resolve_sources(rom, load_sources())
    glyphs = load_glyphs(LOCALE / "glyphs.json")
    for item in load_raw_menus():
        pos = positions[item.index]
        icon = rom[pos : pos + 24]
        options.setdefault(menu_raster(icon), set()).add(
            menu_raster(menu_icon(icon, item.translation, glyphs))
        )
    return options, native


def check_footer(
    name: str,
    stock: bytes,
    zh: bytes,
    keys: dict[tuple[int, ...], set[tuple[int, ...]]],
    native: set[tuple[int, ...]],
) -> tuple[int, int]:
    if name in OVERLAYS:
        require(sha256(stock[-128:] + zh[-128:]) in OVERLAYS[name], f"LCD overlay: {name}")
        return 0, 0
    expected = [int.from_bytes(stock[i : i + 16], "big") for i in range(896, 1024, 16)]
    g1n = raw = 0
    for slot in range(6):
        src = softkey_raster(stock, slot)
        if not any(src) or src not in keys:
            continue
        require(len(keys[src]) == 1, f"Ambiguous softkey: {name} F{slot + 1}")
        target = next(iter(keys[src]))
        shift = 128 - 19 - (2 + slot * 21)
        for y, (a, b) in enumerate(zip(src, target, strict=True)):
            expected[y] ^= (a ^ b) << shift
        if src in native:
            g1n += 1
        else:
            raw += 1
    # Includes inter-key spaces, symbols, graph pixels and previously empty slots.
    require(
        b"".join(row.to_bytes(16, "big") for row in expected) == zh[-128:], f"Softkey row: {name}"
    )
    return g1n, raw


def check_frames(work: Path, arch: str, rom: bytes, cold_menu: bytes) -> dict[str, object]:
    keys, native = key_bitmaps(rom, cold_menu)
    g1n = raw = 0
    chinese: dict[str, bytes] = {}
    checksums: dict[str, dict[str, str]] = {}
    digest = {tag: bytearray() for tag in STATES}
    for name in PAGES:
        frames = {tag: (work / tag / f"{name}.raw").read_bytes() for tag in STATES}
        check_pair(name, frames["stock"], frames["en"], frames["zh"], frames["back"])
        for tag, frame in frames.items():
            digest[tag].extend(frame)
        native_count, raw_count = check_footer(name, frames["stock"], frames["zh"], keys, native)
        g1n += native_count
        raw += raw_count
        chinese[name] = frames["zh"]
    for app in [*APPS, "menu", "lang", "setup", "help"]:
        if app in APPS:
            check_entry(app, chinese[app + "-0"])
        pages = [page for page in PAGES if EXTRA.get(page.split("-")[0], page.split("-")[0]) == app]
        checksums[app] = {
            tag: sha256(
                b"".join(
                    digest[tag][i * 1024 : (i + 1) * 1024]
                    for i, page in enumerate(PAGES)
                    if page in pages
                )
            )
            for tag in ("stock", "zh")
        }
    for app, page in (("menu", "menu-2"), ("setup", "setup-0"), ("help", "help-1")):
        check_entry(app, chinese[page])
    for page, expected in (
        ("lang-0", "05627f1926bc6c1b45ab2a7847cb9ef3f2cab37e8c49f21354f1f85a13c3cc06"),
        ("lang-1", "c4ee4c8d7f939a3cbd6e72e573beb5d64e56cc28c40838fefe948224fb7d33ba"),
    ):
        require(sha256(chinese[page]) == expected, f"Wrong active language: {page}")
    require(len({chinese[f"menu-{i}"] for i in range(3)}) == 3, "Menu did not navigate")
    require(len({chinese[f"help-{i}"] for i in range(1, 4)}) == 3, "Help did not scroll")
    require(chinese["setup-1"] != chinese["setup-4"], "Fix 3 selection ignored")
    for a, b in (
        ("lang-3", "menu-2"),
        ("setup-1", "setup-3"),
        ("help-1", "help-4"),
        ("help-0", "help-5"),
        ("prgm-3", "prgm-5"),
        ("link-0", "link-6"),
        ("memory-0", "memory-4"),
        ("memory-0", "memory-6"),
        ("system-0", "system-5"),
        ("system-0", "system-8"),
        ("system-1", "system-4"),
        ("system-2", "system-3"),
    ):
        require(chinese[a] == chinese[b], f"Not restored: {a}/{b}")
    require(chinese["system-1"] != chinese["system-2"], "Power setting unchanged")
    return {
        "frames": len(PAGES) * len(STATES),
        "glyph_pixels": check_fields(chinese, arch),
        "footer_rows": len(PAGES),
        "g1n_slots": g1n,
        "raw_slots": raw,
        "overlay_rows": len(OVERLAYS),
        "state_sha256": {tag: sha256(bytes(blob)) for tag, blob in digest.items()},
        "workflows": checksums,
    }


def verify(
    paired: Path, work: Path, *, french: bool = False, emu: Path | None = None
) -> dict[str, object]:
    receipt, before, after = verified_pair(paired)
    arch = str(receipt["arch"])
    sh3 = arch == "sh3"
    args = ["--model", str(receipt["model"]), *(["--strict-mmio"] if sh3 else [])]
    if emu is not None:
        work.mkdir()
    statuses = {}
    for tag in STATES:
        folder = work / tag
        path = folder / "stats.json"
        if emu is not None:
            folder.mkdir()
            image = paired / ("staged.bin" if tag == "stock" else "localized.bin")
            script = commands(
                tag,
                factory=bool(receipt["factory"]),
                sh3=sh3,
                french=french,
                slim=receipt["model"] == "fx-sh3-slim-experimental",
            )
            states = replay(emu, image, folder, script, args)
            path.write_text(json.dumps(states), encoding="utf-8")
            (folder / "start.snap").unlink()
        statuses[tag] = json.loads(path.read_text(encoding="utf-8"))
    check_status(statuses, arch)
    require(
        (paired / "staged.bin").read_bytes() == before
        and (paired / "localized.bin").read_bytes() == after,
        "Input changed",
    )
    return {
        **receipt,
        "french": french,
        **check_frames(work, arch, before, (paired / "ZH_MENU.G1N").read_bytes()),
    }


def digest_json(value: object) -> str:
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode())


def compact_receipt(result: dict[str, object]) -> dict[str, object]:
    """Publish only reproducible OS, application and display data."""
    states = object_dict(result["state_sha256"])
    require(set(states) == set(STATES), "Incomplete state manifest")
    require(
        states["stock"] == states["en"] == states["back"] != states["zh"],
        "Invalid language state digests",
    )
    require(
        result["exact_inverse"] is True and result["native_cold_readback"] is True,
        "Unverified stage",
    )
    require(result["frames"] == len(PAGES) * len(STATES), "Wrong frame count")
    require(
        set(object_dict(result["workflows"])) == {*APPS, "lang", "menu", "setup", "help"},
        "Incomplete workflows",
    )
    return {
        **{
            key: result[key]
            for key in (
                "os_sha256",
                "localized_os_sha256",
                "boot_sha256",
                "arch",
                "model",
                "factory",
                "french",
                "frames",
                "glyph_pixels",
                "footer_rows",
                "g1n_slots",
                "raw_slots",
                "overlay_rows",
                "exact_inverse",
                "native_cold_readback",
            )
        },
        "stock": states["stock"],
        "zh": states["zh"],
        "workflows_sha256": digest_json(result["workflows"]),
        "resources_sha256": digest_json(result["resource_sha256"]),
    }


def check_reference(result: dict[str, object], reference: Path) -> None:
    """Optional whole-screen regression against the published four-state run."""
    ref = json.loads(reference.read_text(encoding="utf-8"))
    require(
        ref["pages"] == list(PAGES) and ref["states"] == list(STATES), "Reference sequence changed"
    )
    require(ref["routes_sha256"] == digest_json(ROUTES), "Reference commands changed")
    expected = [r for r in ref["samples"] if r["os_sha256"] == result["os_sha256"]]
    require(len(expected) == 1, "Missing or ambiguous reference sample")
    for key, value in compact_receipt(result).items():
        require(expected[0].get(key) == value, f"Reference mismatch: {key}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    images = parser.add_mutually_exclusive_group(required=True)
    images.add_argument("--paired", type=Path, help="Existing cold-read local stage_pair directory")
    images.add_argument("--archive", type=Path, help="Stage an archive with blank storage first")
    parser.add_argument("--model", choices=(*MODELS, MODEL[-1]))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--reference", type=Path, help="Require an exact published build and LCD match"
    )
    parser.add_argument("--french", action="store_true", help="Initial message language is French")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--emu98", type=Path)
    source.add_argument("--check-only", action="store_true", help="Recheck a prior private capture")
    args = parser.parse_args()
    work = args.out.resolve()
    if args.archive is not None:
        if not args.emu98 or not args.model:
            parser.error("--archive requires --model and --emu98")
        work.mkdir()
        paired = work / "paired"
        stage_pair(
            args.emu98.resolve(), args.archive.resolve(), paired, args.model, initialized=False
        )
        work = work / "lcd"
    else:
        if args.model:
            parser.error("The model is already recorded in the staged pair")
        paired = args.paired.resolve()
    result = verify(
        paired,
        work,
        french=args.french,
        emu=args.emu98.resolve() if args.emu98 else None,
    )
    if args.reference:
        check_reference(result, args.reference)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
