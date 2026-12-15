# SPDX-License-Identifier: GPL-3.0-only
"""Bulk, read-only localization audit on private USB-staged portable ROMs.

Replay stock and Chinese on the same deduplicated route corpus. The opt-in
Emu98 Grid observer records source text and the actual row after each native
call returns. A word is a review candidate only if those pixels survive in
both final LCD frames. It is not a translation-completeness measurement.
"""

import argparse
import json
import os
import re
import subprocess
from collections import Counter
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import TypedDict

from casiowin_zh.audit import context_matches, text_preview
from casiowin_zh.build import OS_END, OS_START
from casiowin_zh.catalog import LOCALE, load_context, load_portable_glyphs, object_dict
from casiowin_zh.native import sha256
from casiowin_zh.portable_context import build_context_experiment
from casiowin_zh.portable_grid_mini import discover_grid_mini, discover_sh3_grid_mini
from casiowin_zh.portable_mini import build_mini_experiment, discover_layout
from casiowin_zh.porting import build_menu_only
from casiowin_zh.renderer import BASE
from coverage_navigation import coverage_navigation
from deep_navigation import deep_navigation
from econ_navigation import econ_navigation
from emu98_integration import pixels, require
from extended_navigation import extended_navigation
from feedback_navigation import feedback_navigation
from portable_layout_audit import Field, field_raster, field_survives, layout_report
from portable_modern_survey_integration import ROUTES as MODERN_ROUTES
from portable_secondary_ui_audit import mini_report, softkey_report
from setup_integration import application_navigation, catalog_navigation
from sh3_emu98_language_integration import MODELS, press

# The older corpus starts at the last icon on the four-column main menu.
# Direct application selection is equivalent on the reviewed first/second
# generation layouts and eliminates redundant cursor movement.
ARROWS = {
    ("UP",) * (3 - row) + ("LEFT",) * (3 - col): key
    for row, line in enumerate(("1234", "5678", "9ABC", "DEFG"))
    for col, key in enumerate(line)
}
WORD = re.compile(rb"[A-Za-z][A-Za-z0-9_-]*")
RETAINED = frozenset(
    [
        "ans",
        "casio",
        "vernier",
        "cma",
        "ea-100",
        "ea-200",
        "ea100",
        "ea200",
        "list1",
        "list2",
        "list3",
        "list4",
        "list5",
        "list6",
        "list7",
        "list8",
        "list9",
        "mat",
        "vct",
        "sin",
        "cos",
        "tan",
        "log",
        "exp",
        "gcd",
        "lcm",
        "int",
        "frac",
        "abs",
        "run-mat",
        "run",
        "norm",
        "eng",
        "fix",
        "sci",
        "rad",
        "deg",
        "gra",
        "fft",
        "usb",
        "sd",
        "rom",
        "ram",
        "g1a",
        "g1l",
        "g1n",
        "anova",
        "statgraph1",
        "statgraph2",
        "statgraph3",
        "npv",
        "irr",
        "pmt",
        "ppy",
        "cpy",
        "bond",
        "cost",
        "sell",
        "fmin",
        "fmax",
        "xmin",
        "xmax",
        "ymin",
        "ymax",
        "xscale",
        "yscale",
        "tmin",
        "tmax",
        "tptch",
        "trc",
        "ycal",
        "xcal",
        "ncr",
        "npr",
        "ranint",
        "ransamp",
        "randnorm",
        "randlist",
        "ranlist",
        "ran",
        "tbl",
        "var",
        "exe",
        "exit",
        "ac/on",
    ]
)


def direct_route(route: tuple[str, ...]) -> tuple[str, ...]:
    if "EXE" in route:
        n = route.index("EXE")
        if route[:n] in ARROWS:
            return (ARROWS[route[:n]], *route[n + 1 :])
    return route


def corpus(*, include_econ: bool = True) -> dict[str, tuple[str, ...]]:
    all_routes: dict[str, tuple[str, ...]] = {
        f"modern-{name}": route for name, route in MODERN_ROUTES.items()
    }
    # Native System version-list fields use a different width from the
    # ordinary full-width message headings. Retain their real scroll states.
    all_routes["system-version-display"] = ("G", "F4")
    all_routes["system-version-name"] = ("G", "F4", "F1")
    for step in (1, 4, 5, 8, 12, 16):
        all_routes[f"system-version-scroll-{step}"] = ("G", "F4", *("DOWN",) * step)
    # Exercise the native power-setting values both while selected and after
    # moving the cursor away. The classic no-backlight OS keeps its native
    # menu behavior when the extra rows are absent.
    power = ("G", "F2")
    for key in ("F1", "F2"):
        all_routes[f"system-power-{key.lower()}"] = (*power, key)
    for depth in (1, 2):
        for key in ("F1", "F2", "F3", "F4"):
            all_routes[f"system-power-down{depth}-{key.lower()}"] = (
                *power,
                *("DOWN",) * depth,
                key,
            )
    all_routes.update(
        {
            "system-power-60-unselected": (*power, "F2", "DOWN"),
            "system-power-any-unselected": (*power, "DOWN", "F2", "UP"),
            "system-power-10sec-unselected": (*power, "DOWN", "DOWN", "F1", "UP"),
            "system-power-30sec-unselected": (*power, "DOWN", "DOWN", "F2", "UP"),
            "system-power-always-unselected": (*power, "DOWN", "DOWN", "F3", "UP"),
        }
    )
    # Cover both list edges and the normal/selected eActivity strip labels.
    for step in (0, 4, 8, 12, 16, 20, 24):
        all_routes[f"eact-strip-scroll-{step}"] = (
            "3",
            "F1",
            "F2",
            "1",
            "EXE",
            "F2",
            *("DOWN",) * step,
        )
    # Exercise document operations and the opened strip, not only the
    # type chooser. Each starts with the same disposable blank document.
    eact = ("3", "F1", "F2", "1", "EXE")
    graph_strip = (*eact, "F2", "DOWN", "DOWN", "EXE")
    all_routes.update(
        {
            "eact-file-menu": (*eact, "F1"),
            "eact-file-save": (*eact, "F1", "F1"),
            "eact-file-saveas": (*eact, "F1", "F2"),
            "eact-file-saveas-name": (*eact, "F1", "F2", "2"),
            "eact-file-optimize": (*eact, "F1", "F3"),
            "eact-exit-modified": (*eact, "2", "EXE", "EXIT"),
            "eact-exit-modified-cancel": (*eact, "2", "EXE", "EXIT", "AC/ON"),
            "eact-strip-graph-open": (*graph_strip, "EXE"),
            "eact-strip-graph-input": (*graph_strip, "EXE", "XTT", "EXE"),
            "eact-strip-graph-quit": (*graph_strip, "EXE", "XTT", "EXE", "SHIFT", "EXIT"),
            "eact-strip-delete": (*graph_strip, "F6", "F2"),
            "eact-strip-vector-open": (*eact, "F2", *("DOWN",) * 12, "EXE", "EXE"),
        }
    )
    # Actual normal program termination, rather than only editor/list views.
    program = ("B", "F3", "1", "EXE")
    all_routes.update(
        {
            "program-empty-execute": (*program, "EXIT", "F1"),
            "program-empty-execute-repeat": (*program, "EXIT", "F1", "EXE"),
            "program-expression-execute": (*program, "2", "+", "3", "EXIT", "F1"),
        }
    )
    # Use populated cells to exercise editing, GRAB and paste states.
    filled_sheet = ("4", "1", "EXE", "2", "EXE", "UP", "UP")
    all_routes.update(
        {
            "sheet-filled-edit": (*filled_sheet, "F2", "F3"),
            "sheet-filled-grab": (*filled_sheet, "F2", "F3", "F1"),
            "sheet-filled-insert": (*filled_sheet, "F4"),
            "sheet-filled-delete": (*filled_sheet, "F3"),
            "sheet-filled-copy": (*filled_sheet, "F2", "F2"),
            "sheet-filled-paste": (*filled_sheet, "F2", "F2", "RIGHT", "F1"),
        }
    )
    all_routes["sheet-move-down"] = ("4", "SHIFT", "MENU", "DOWN", "DOWN", "F1")
    all_routes["sheet-move-right"] = ("4", "SHIFT", "MENU", "DOWN", "DOWN", "F2")
    for group, routes in (
        ("apps", application_navigation()),
        ("coverage", coverage_navigation()),
        ("deep", deep_navigation()),
        ("extended", extended_navigation()),
        ("feedback", feedback_navigation()),
        ("econ", econ_navigation() if include_econ else {}),
    ):
        all_routes.update(
            {f"{group}-{name}": direct_route(route) for name, route in routes.items()}
        )
    all_routes.update(
        {f"stat-{name}": ("2", *route) for name, route in catalog_navigation().items()}
    )
    # Existing stateful regressions provide additional deep paths without
    # blind keypress enumeration or guessed application states.
    from portable_stat_inference_integration import ROUTES as INFERENCE
    from portable_stat_inference_integration import STATES
    from sh3_emu98_math_integration import SCENARIOS
    from sh3_emu98_misc_integration import MATH

    path: tuple[str, ...]
    for name, steps in SCENARIOS.items():
        path = ()
        for page, keys in steps:
            path += keys[1:] if not path and keys[:1] == ("MENU",) else keys
            all_routes[f"math-{name}-{page}"] = path
    all_routes.update({f"misc-{name}": route for name, route in MATH.items()})
    for name, inference_route in INFERENCE.items():
        path = (*inference_route[1:], *("DOWN",) * 6)
        for state, state_keys, _, _, _ in STATES:
            path += state_keys
            all_routes[f"inference-{name}-{state}"] = path
    if include_econ:
        from sh3_emu98_econ_dialog_integration import ROUTES as DIALOGS
        from sh3_emu98_econ_form_integration import ROUTES as FORMS
        from sh3_emu98_econ_sensor_integration import ROUTES as SENSORS
        from sh3_emu98_econ_storage_integration import ROUTES as STORAGE

        for group, paths in (
            ("sensors", SENSORS),
            ("forms", FORMS),
            ("storage", STORAGE),
            ("dialogs", DIALOGS),
        ):
            all_routes.update({f"econ-{group}-{name}": route for name, route in paths.items()})
    seen: set[tuple[str, ...]] = set()
    result: dict[str, tuple[str, ...]] = {}
    for name, route in all_routes.items():
        if route not in seen:
            seen.add(route)
            result[name] = route
    return result


@dataclass(frozen=True)
class Row:
    caller: int
    x: int
    y: int
    mode: int
    bound: int
    source: bytes
    rendered: bytes
    source_origin: int = 0  # stack displacement or immutable ROM pointer (observer only)

    @classmethod
    def parse(cls, line: str) -> "Row":
        marker, caller, x, y, mode, bound, source, rendered, *origin = line.split()
        if len(origin) > 1:
            raise ValueError("Malformed Grid origin")
        if marker != "UIROW":
            raise ValueError("Not a Grid observation")
        result = cls(
            int(caller, 16),
            int(x, 16),
            int(y, 16),
            int(mode, 16),
            int(bound, 16),
            bytes.fromhex(source),
            bytes.fromhex(rendered),
            int(origin[0], 16) if origin else 0,
        )
        if (
            len(result.rendered) != 128
            or not result.source.endswith(b"\0")
            or not 0 <= result.x < (result.bound or 21) <= 21
            or not 0 <= result.y < 8
            or result.mode not in (0, 1, 10, 11)
        ):
            raise ValueError("Malformed Grid observation")
        return result


def cells(source: bytes) -> bytes:
    """One byte per native Grid cell; never treat a double-byte glyph as Latin."""
    result = bytearray()
    i = 0
    while i < len(source) and source[i]:
        value = source[i]
        if value >= 0xE5:
            i += 2
            result.append(32)
        else:
            i += 1
            result.append(value if 32 <= value <= 126 else 32)
    return bytes(result)


def visible_words(row: Row, stock: bytes, chinese: bytes) -> list[tuple[str, int, int]]:
    """Return word spans whose exact rendered pixels remain in both final screens."""
    if len(stock) != 1024 or len(chinese) != 1024:
        raise ValueError("Expected complete 128x64 LCD")
    words = []
    for match in WORD.finditer(cells(row.source)[: (row.bound or 21) - row.x]):
        word = match.group().decode("ascii")
        if len(re.findall(r"[A-Za-z]", word)) < 2:
            continue
        start, end = row.x + match.start(), row.x + match.end()
        x, width = start * 6, (end - start) * 6
        rendered = pixels(row.rendered, x, 0, width, 8)
        # Uniform fill is not a rendered word. The first comparison excludes
        # overwritten/transient draws. The second is exact, not OCR.
        if len(set(rendered)) > 1 and rendered == pixels(stock, x, row.y * 8, width, 8) == pixels(
            chinese, x, row.y * 8, width, 8
        ):
            words.append((word, start, end))
    return words


def observations(path: Path) -> dict[str, list[Row]]:
    result = {}
    pending: set[Row] = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("UIROW "):
            pending.add(Row.parse(line))
        elif line.startswith("UIPAGE "):
            result[Path(line.split(maxsplit=1)[1]).stem] = sorted(
                pending, key=lambda r: (r.y, r.x, r.caller, r.source, r.rendered, r.source_origin)
            )
            pending.clear()
    return result


class Candidate(TypedDict):
    caller: str
    source_hex: str
    source: str
    word: str
    catalog_candidates: list[str]
    category: str
    routes: list[str]
    positions: list[list[int]]


def report(work: Path, routes: dict[str, tuple[str, ...]]) -> dict[str, object]:
    by_page = observations(work / "stock" / "grid.trace")
    source_rules = load_context(LOCALE / "context.tsv") + load_context(
        LOCALE / "context-portable.tsv"
    )
    grouped: dict[tuple[int, bytes, str], Candidate] = {}
    pages = set()
    hits = 0
    unique_frames = set()
    for name in routes:
        stock, zh = ((work / tag / f"{name}.raw").read_bytes() for tag in ("stock", "zh"))
        unique_frames.add(sha256(stock))
        for row in by_page.get(name, ()):
            for word, start, end in visible_words(row, stock, zh):
                key = (row.caller, row.source, word)
                item = grouped.get(key)
                if item is None:
                    # Context catalogue reuse is a review hint, not proof
                    # that a new caller is safe or that an enum is translatable.
                    candidates = sorted(
                        {
                            rule.translation
                            for rule in source_rules
                            if rule.x == row.x
                            and rule.bound == row.bound
                            and context_matches(rule.pattern, row.source)
                            and rule.start <= start < end <= rule.end
                        }
                    )
                    retained = (
                        word.lower() in RETAINED
                        or re.fullmatch(r"(?i)list\d+", word) is not None
                        or (
                            len(word) == 2
                            and not candidates
                            and word.lower() not in {"no", "on", "ok"}
                        )
                    )
                    item = {
                        "caller": f"{row.caller:08x}",
                        "source_hex": row.source.hex(),
                        "source": text_preview(row.source),
                        "word": word,
                        "catalog_candidates": candidates,
                        "category": "token-review"
                        if retained
                        else "catalog-reuse"
                        if candidates
                        else "untranslated-review",
                        "routes": [],
                        "positions": [],
                    }
                    grouped[key] = item
                if name not in item["routes"]:
                    item["routes"].append(name)
                    pages.add(name)
                    hits += 1
                position = [start, row.y, end, row.mode]
                if position not in item["positions"]:
                    item["positions"].append(position)
    categories = Counter(item["category"] for item in grouped.values())
    fields = {
        (item["caller"], item["source_hex"])
        for item in grouped.values()
        if item["category"] != "token-review"
    }
    reuse_fields = {
        (item["caller"], item["source_hex"])
        for item in grouped.values()
        if item["category"] == "catalog-reuse"
    }

    def rank(row: Candidate) -> tuple[bool, bool, int, str]:
        return (
            row["category"] != "catalog-reuse",
            row["category"] == "token-review",
            -len(row["routes"]),
            row["source"],
        )

    candidates_out = sorted(grouped.values(), key=rank)
    return {
        "routes": len(routes),
        "distinct_stock_frames": len(unique_frames),
        "routes_with_grid_observations": sum(bool(by_page.get(name)) for name in routes),
        "native_grid_observations": sum(len(by_page.get(name, ())) for name in routes),
        "pages_with_candidates": len(pages),
        "word_route_hits": hits,
        "unique_source_caller_word_candidates": len(grouped),
        "review_source_caller_pairs": len(fields),
        "catalog_reuse_source_caller_pairs": len(reuse_fields),
        "categories": dict(categories),
        "candidates": candidates_out,
    }


def version_message_report(
    work: Path, routes: dict[str, tuple[str, ...]], architecture: str
) -> dict[str, object]:
    """Check reviewed direct G1L headings in their actual native UI fields."""
    selected = {name for name in routes if name.startswith("system-version-")}
    if not selected:
        return {"fields_checked": 0, "fields_passed": 0, "review": []}
    glyphs = load_portable_glyphs(LOCALE, architecture)
    messages = {
        b"OS                   \0": "操作系统",
        b"Message              \0": "消息",
        b"Menu                 \0": "菜单",
        b"User Name            \0": "用户名",
    }
    counts = 0
    passed = 0
    review: list[dict[str, object]] = []
    stock_rows = observations(work / "stock" / "grid.trace")
    for name in sorted(selected):
        stock = (work / "stock" / f"{name}.raw").read_bytes()
        zh = (work / "zh" / f"{name}.raw").read_bytes()
        seen: set[tuple[int, bytes]] = set()
        for row in stock_rows.get(name, ()):
            text = messages.get(row.source)
            if text is None or row.x != 0 or row.bound not in (0, 20, 21):
                continue
            key = (row.y, row.source)
            field = Field(0, (row.bound or 20) * 6, text, 0)
            if key in seen or not field_survives(row, stock, field):
                continue
            seen.add(key)
            issues, _ = field_raster(zh, row.y * 8, field, glyphs, inverse=bool(row.mode & 8))
            counts += 1
            passed += int(not issues)
            if issues:
                review.append({"route": name, "translation": text, "issues": dict(issues)})
    return {"fields_checked": counts, "fields_passed": passed, "review": review}


def replay_batches(
    routes: dict[str, tuple[str, ...]], setup: list[str], batch_size: int
) -> Iterator[tuple[int, list[str]]]:
    """Load one stock menu state before each route, even across CLI restarts."""
    require(batch_size > 0, "Invalid route batch size")
    items = list(routes.items())
    for start in range(0, len(items), batch_size):
        batch = items[start : start + batch_size]
        commands = [] if start else [*setup, "snapshot-save start.snap"]
        for name, route in batch:
            commands.extend(["snapshot-load start.snap", *press(*route), f"frame {name}.raw"])
            if name == "eact-file-optimize":
                # Preserve the progress frame, then let the stock OS finish
                # writing before we inspect NOR. A separate frame delimits
                # the trailing trace so it cannot be attributed to the next page.
                commands.extend(["wait 500000000", "frame optimize-settled.raw"])
            commands.append("status")
        yield len(batch), commands


def collect(
    emu: Path,
    staged: Path,
    model: str,
    work: Path,
    routes: dict[str, tuple[str, ...]],
    *,
    factory: bool = False,
    verify_english: bool = False,
    initial_message_up: int = 0,
    batch_size: int = 64,
) -> dict[str, object]:
    require(batch_size > 0, "Invalid route batch size")
    require(0 <= initial_message_up <= 5, "Invalid initial language navigation")
    original = staged.read_bytes()
    built = build_mini_experiment(original).render
    abi = built.abi
    sh3 = abi.architecture == "sh3"
    mini, _ = discover_layout(original)
    grid_mini = (
        discover_sh3_grid_mini(original, abi)[0]
        if sh3
        else discover_grid_mini(original, abi.legacy)
    )
    require(sh3 == (model in MODELS), "Incorrect CPU model")
    require(original[OS_END:].count(built.language) == 1, "Missing native G1L")
    require(original[OS_END:].count(build_menu_only(original)[0]) == 1, "Missing native G1N")
    require(
        built.image[:OS_START] == original[:OS_START] and built.image[OS_END:] == original[OS_END:],
        "Boot or storage changed",
    )
    localized = work / "localized.bin"
    localized.write_bytes(built.image)
    if sh3:
        initial = ["wait 25000000", *press("MENU", "G", "MENU")]
        choose = press(
            "G", "F3", *("DOWN",) * 5, "F1", "EXIT", "F6", "DOWN", "F1", "EXIT", "EXIT", "MENU"
        )
    else:
        initial = [
            "usb-enable",
            "wait 25000000",
            *press(*(("EXIT",) if factory else ()), "MENU", "G", "MENU"),
        ]
        choose = press(
            "MENU",
            "G",
            "F3",
            *("DOWN",) * 5,
            "F1",
            "EXIT",
            "EXIT",
            "MENU",
            "G",
            "F3",
            "F6",
            "DOWN",
            "F1",
            "EXIT",
            "EXIT",
            "MENU",
        )

    # Some regional factory images start in French, not English. Use the
    # independently observed original menu path for all four states before
    # selecting Chinese; never count a different stock language as Chinese.
    if initial_message_up:
        initial += press("G", "F3", *("UP",) * initial_message_up, "F1", "EXIT", "EXIT", "MENU")

    restore = press(
        "G", "F3", "F6", "UP", "F1", "EXIT", "F6", *("UP",) * 5, "F1", "EXIT", "EXIT", "MENU"
    )

    # Every route starts at the same original menu state. Each disposable
    # snapshot is reloaded; no route can mutate a later route's user data.
    def run(tag: str, rom: Path, setup: list[str]) -> set[str]:
        folder = work / tag
        folder.mkdir()
        env = dict(os.environ)
        if tag in ("stock", "zh"):
            env["EMU98_UI_AUDIT"] = (
                f"{BASE + abi.grid:x} {abi.cursor:x} {abi.vram:x} {BASE + mini.entry:x} {BASE + grid_mini:x}"
            )
        else:
            env.pop("EMU98_UI_AUDIT", None)
        # Limit the wall-time and trace size of each CLI invocation. Every
        # route reloads the same guest snapshot, including the first route
        # after a process boundary. Keep all batch statuses in the MMIO union.
        unknown: set[str] = set()
        for count, commands in replay_batches(routes, [*initial, *setup], batch_size):
            result = subprocess.run(
                [
                    str(emu),
                    str(rom),
                    "--nor-timed",
                    *(["--strict-mmio"] if sh3 else []),
                    "--model",
                    model,
                    "--replay",
                    "-",
                ],
                cwd=folder,
                input="\n".join(commands) + "\n",
                text=True,
                capture_output=True,
                check=False,
                env=env,
                timeout=1800,
            )
            with (folder / "grid.trace").open("a", encoding="utf-8") as trace:
                trace.write(result.stderr)
            require(result.returncode == 0, f"{tag} replay failed: {result.stderr[-1000:]}")
            statuses = [
                object_dict(json.loads(line))
                for line in result.stdout.splitlines()
                if line.startswith("{")
            ]
            statuses = [s for s in statuses if "illegal" in s]
            require(len(statuses) >= count, f"Missing checkpoints: {tag}")
            require(
                all(s["illegal"] == s["exceptions"] == 0 for s in statuses),
                f"Native CPU fault: {tag}",
            )
            require(
                all(
                    object_dict(s["nor"])["rejected_commands"] == 0
                    and object_dict(s["nor"])["busy"] is False
                    for s in statuses
                ),
                f"Unexpected NOR state: {tag}",
            )
            unknown.update(addr for s in statuses for addr in object_dict(s["unknown_mmio"]))
        return unknown

    states = [("stock", staged, []), ("zh", localized, choose)]
    if verify_english:
        states += [("en", localized, []), ("back", localized, choose + restore)]
    with ThreadPoolExecutor(max_workers=len(states)) as pool:
        jobs = {tag: pool.submit(run, tag, rom, setup) for tag, rom, setup in states}
        unknown = {tag: job.result() for tag, job in jobs.items()}
    stock_unknown = unknown["stock"]
    require(all(v <= stock_unknown for v in unknown.values()), "New unknown MMIO")
    if verify_english:
        for name in routes:
            stock = (work / "stock" / f"{name}.raw").read_bytes()
            require(
                all((work / tag / f"{name}.raw").read_bytes() == stock for tag in ("en", "back")),
                f"English fallback differs: {name}",
            )
    require(staged.read_bytes() == original, "Original fixture modified")
    require(
        any(observations(work / "stock" / "grid.trace").values()),
        "No Grid events: use the opt-in UI audit build",
    )
    result = report(work, routes)
    stock_rows = observations(work / "stock" / "grid.trace")
    zh_rows = observations(work / "zh" / "grid.trace")
    result["layout"] = layout_report(
        build_context_experiment(original).bound_rules,
        load_portable_glyphs(LOCALE, abi.architecture),
        (
            (
                name,
                (work / "stock" / f"{name}.raw").read_bytes(),
                (work / "zh" / f"{name}.raw").read_bytes(),
                stock_rows.get(name, []),
                zh_rows.get(name, []),
            )
            for name in routes
        ),
    )
    result["version_messages"] = version_message_report(work, routes, abi.architecture)
    result["mini"] = mini_report(work, routes)
    result["softkeys"] = softkey_report(original, work, routes)
    result.update(
        model=model,
        unknown_mmio=sorted(stock_unknown),
        original_unchanged=True,
        states=len(states),
        english_fallback=verify_english,
    )
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True, help="Opt-in UI-audit build")
    parser.add_argument("--staged", type=Path, required=True)
    parser.add_argument("--model", choices=(*MODELS, "gii-sh4a-experimental"), required=True)
    parser.add_argument("--factory", action="store_true")
    parser.add_argument("--verify-english", action="store_true")
    parser.add_argument(
        "--initial-message-up",
        type=int,
        default=0,
        help="Observed UP steps from the factory message language to English",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=64,
        help="Routes per CLI process sharing the same menu snapshot",
    )
    parser.add_argument("--no-econ", action="store_true")
    parser.add_argument("--filter", default=".")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    routes = {
        name: route
        for name, route in corpus(include_econ=not args.no_econ).items()
        if re.search(args.filter, name)
    }
    require(bool(routes), "No matching routes")
    args.out.mkdir()
    (args.out / "routes.json").write_text(json.dumps(routes, indent=2) + "\n", encoding="utf-8")
    result = collect(
        args.emu98.resolve(),
        args.staged.resolve(),
        args.model,
        args.out.resolve(),
        routes,
        factory=args.factory,
        verify_english=args.verify_english,
        initial_message_up=args.initial_message_up,
        batch_size=args.batch_size,
    )
    (args.out / "audit.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                k: v
                for k, v in result.items()
                if k not in ("candidates", "layout", "mini", "softkeys")
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
