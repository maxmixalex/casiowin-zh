# SPDX-License-Identifier: GPL-3.0-only
"""Cross-version native UI survey on initialized, USB-staged 02.04–02.11 ROM copies.

This covers application entry and selected workflows, not complete application
coverage, strict MMIO qualification or physical installation.
"""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from casiowin_zh.build import OS_END, OS_START
from casiowin_zh.catalog import object_dict
from casiowin_zh.native import sha256
from casiowin_zh.portable_mini import build_mini_experiment
from casiowin_zh.porting import build_menu_only
from emu98_integration import keys, pixels, replay, require
from portable_legacy_misc_integration import MODERN_ROUTES
from portable_shared_alias_integration import ROUTES as APP_ROUTES

APP_NAMES = (
    "run",
    "stat",
    "eact",
    "sheet",
    "graph",
    "dyna",
    "table",
    "recur",
    "conics",
    "equa",
    "prgm",
    "tvm",
    "econ",
    "link",
    "memory",
    "system",
)
ROUTES = {
    "main-menu": (),
    "main-menu-first": ("1", "MENU"),
    **{f"app-{name}": (key,) for name, key in zip(APP_NAMES, "123456789ABCDEFG", strict=True)},
    **{
        f"other-{name}": route
        for name, route in APP_ROUTES.items()
        if name not in ("program", "link", "memory", "recur", "graph", "table")
    },
    **{
        name: MODERN_ROUTES[name]
        for name in (
            "system-reset",
            "system-reset-next",
            "system-contrast",
            "system-power",
            "modern-matrix-list",
            "modern-matrix-delete",
            "modern-matrix-delete-all",
            "modern-matrix-dim",
            "modern-matrix-create",
            "modern-matrix-value",
            "modern-matrix-reopen",
            "modern-matrix-cancel",
            "modern-matrix-deleted",
            "conic-focus",
            "conic-radius",
            "dynamic-error",
            "run-math",
            "run-syntax",
            "run-setup",
            "econ-advanced",
            "econ-channel",
            "econ-sample-normal",
            "econ-sample-fast",
            "econ-sample-extended",
            "econ-trigger-countdown",
            "econ-graph-setup",
        )
    },
    **{f"stat-graph-{i}": ("2", "F1", "F6", f"F{i}") for i in range(1, 4)},
    **{f"stat-mark-{i}": ("2", "F1", "F6", f"F{i}", *("DOWN",) * 5) for i in range(1, 4)},
}

# Reviewed native 02.05 reference frames; identical titles and marker rows
# are expected on the other fixtures, with the global two-pixel mixed-script
# spacing rule. These are not admission digests.
STAT_GOLDENS = {
    "other-stat": "0f7c5a34e321e28d39751dd32348484331da07862ca8898a70661e5eaf4ece23",
    "stat-graph-1": "0f7c5a34e321e28d39751dd32348484331da07862ca8898a70661e5eaf4ece23",
    "stat-graph-2": "fe3c830c81d757f76e8add6de0057bdf10faae0956439ad545158d8e4ee5a013",
    "stat-graph-3": "911a25d9a51e4f3b4a052e19b69c61c0b16068306d7c68bcccf7b815eca9c684",
    "stat-mark-1": "f6522221d719d25366c889c2b1c04637e9c8b51385f6cff41a26b3346bb861fa",
    "stat-mark-2": "9c12e82921343c175fe73dba036cc47115b6e360a1366b2f60bec6367d6a29c0",
    "stat-mark-3": "c7c333a31b1bf84ba52f19e9b26deb67e87a3c771af6421c85d4ebccc3cc87dc",
}


MENU_GOLDENS = {
    "main-menu": {
        "76d90ad289a3c5a4f8d7d3c587fb5d267ceb2ceceb602764aa00d1cb5517c9b7": "c59e16dd844663c42fba52ccc60d71ecb79effcc9c3e9c90c718c1c80d159603",
        "0edcce6fef9f56817154397fa7844cef6bdc4694ae0f7f3731b04f43813c4d25": "3c6d8c3b3bb9cbffae8134f84db67337e879a0ae45be0fb7e397e5260df41297",
    },
    "main-menu-first": {
        "e93b627753fc1104e20cf63d43ed00fb29cc27c63456db6f7e16e6d4d6aef665": "cd6650281192da10c573bd3f4049bcabc43f395cd8f79da3f6575deec3986f64",
        "6f2ff20f393a3e2914a94b433a64e56b7f1e9ac7c397c959a45038b35dad2c77": "90e0ab7d45b8ff05e40d5de2a5baaee9bae074aac65275184baf31eefc1361a5",
    },
}


def normalize_run_cursor(frame: bytes) -> bytes:
    """Normalize only the two observed RUN-MAT empty-expression cursor phases."""
    column = [frame[16 * row] for row in range(8)]
    require(
        column in ([252, 196, 196, 196, 196, 196, 252, 0], [124, 68, 68, 68, 68, 68, 124, 0]),
        "Unexpected RUN-MAT cursor bitmap",
    )
    result = bytearray(frame)
    for row in range(7):
        result[16 * row] &= 0x7F
    return bytes(result)


def verify_frames(work: Path, initial_message_index: int = 0) -> tuple[dict[str, str], int]:
    """Check all native LCD frames and matrix storage from a completed replay."""
    checked = 0
    frames: dict[str, str] = {}
    for name in ROUTES:
        stock, en, zh, back = (
            (work / tag / f"{name}.raw").read_bytes() for tag in ("stock", "en", "zh", "back")
        )
        if name == "app-run" and initial_message_index:
            require(
                normalize_run_cursor(stock)
                == normalize_run_cursor(en)
                == normalize_run_cursor(back),
                f"English fallback differs: {name}",
            )
        else:
            require(stock == en == back, f"English fallback differs: {name}")
        if name in MENU_GOLDENS:
            require(
                sha256(zh) == MENU_GOLDENS[name].get(sha256(stock)), f"Main menu differs: {name}"
            )
        if name in STAT_GOLDENS:
            require(sha256(zh) == STAT_GOLDENS[name], f"STAT frame differs: {name}")
            # List names, sample frequency, marker and its selected row are untouched.
            require(
                pixels(stock, 72, 16, 56, 32) == pixels(zh, 72, 16, 56, 32),
                f"STAT values differ: {name}",
            )
            checked += 56 * 32
        if name in ("system-reset", "system-reset-next"):
            require(
                pixels(stock, 0, 0, 30, 8) == pixels(zh, 0, 0, 30, 8), "Left reset ornament changed"
            )
            require(
                pixels(stock, 96, 0, 30, 8) == pixels(zh, 94, 0, 30, 8),
                "Right reset ornament changed",
            )
            checked += 480
        if name == "system-power":
            require(stock[896:] == zh[896:], "Numeric power softkeys changed")
            checked += 1024
        if name in (
            "modern-matrix-create",
            "modern-matrix-value",
            "modern-matrix-reopen",
            "modern-matrix-cancel",
        ):
            require(stock[:896] == zh[:896], f"Matrix content changed: {name}")
            checked += 7168
        if name.startswith("modern-matrix-"):
            storage = (work / "stock" / f"{name}.bin").read_bytes()[OS_END:]
            for tag in ("en", "zh", "back"):
                require(
                    (work / tag / f"{name}.bin").read_bytes()[OS_END:] == storage,
                    f"Matrix storage differs: {name}/{tag}",
                )
        frames[name] = sha256(zh)
    return frames, checked


def verify(
    emu: Path, staged: Path, work: Path, initial_message_index: int = 0
) -> dict[str, object]:
    original = staged.read_bytes()
    experiment = build_mini_experiment(original)
    result = experiment.render
    require(result.abi.architecture == "sh4a" and not result.abi.legacy, "Modern SH4A expected")
    menu = build_menu_only(original)[0]
    require(original[OS_END:].count(result.language) == 1, "Missing staged G1L")
    require(original[OS_END:].count(menu) == 1, "Missing staged G1N")
    require(result.image[:OS_START] == original[:OS_START], "Bootcode changed")
    require(result.image[OS_END:] == original[OS_END:], "Storage changed")
    inverse = bytearray(result.image)
    for offset, before, after in result.ranges:
        require(inverse[offset : offset + len(after)] == after, "Reverse source differs")
        inverse[offset : offset + len(before)] = before
    require(bytes(inverse) == original, "Exact inverse failed")
    localized = work / "localized.bin"
    localized.write_bytes(result.image)
    # EXIT also leaves the stock Graph 75 reference's factory self-check.
    initial = ["usb-enable", "wait 25000000", *keys("EXIT", "MENU", "G", "MENU")]
    # Regional builds may start in French or another built-in language.
    # Normalize to English using the original selector, not RAM edits.
    require(0 <= initial_message_index <= 4, "Unknown initial message language index")
    if initial_message_index:
        initial.extend(
            keys("G", "F3", *("UP",) * initial_message_index, "F1", "EXIT", "EXIT", "MENU")
        )
    choose = keys(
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

    def run(tag: str, rom: Path, setup: list[str]) -> set[str]:
        folder = work / tag
        folder.mkdir()
        commands = [*initial, *setup, "snapshot-save start.snap"]
        for name, route in ROUTES.items():
            commands.extend(
                ["snapshot-load start.snap", *keys(*route), f"frame {name}.raw", "status"]
            )
            if name.startswith("modern-matrix-"):
                commands.append(f"flash-save {name}.bin")
        statuses = replay(emu, rom, folder, commands, ["--model", "gii-sh4a-experimental"])
        require(all(s["exceptions"] == 0 for s in statuses), f"CPU exception: {tag}")
        for path in folder.glob("*.bin"):
            require(
                path.read_bytes()[:OS_END] == rom.read_bytes()[:OS_END],
                f"Boot/OS changed: {tag}/{path.name}",
            )
        return {addr for s in statuses for addr in object_dict(s["unknown_mmio"])}

    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs = {
            tag: pool.submit(run, tag, rom, setup)
            for tag, rom, setup in (
                ("stock", staged, []),
                ("en", localized, []),
                ("zh", localized, choose),
                ("back", localized, choose + restore),
            )
        }
        mmio = {tag: job.result() for tag, job in jobs.items()}
    for tag in ("en", "zh", "back"):
        require(mmio[tag] <= mmio["stock"], f"New unknown MMIO: {tag}")
    frames, checked = verify_frames(work, initial_message_index)
    require(staged.read_bytes() == original, "Staged input changed")
    return {
        "pages": len(frames),
        "stat_goldens": len(STAT_GOLDENS),
        "nontranslation_pixels": checked,
        "exact_inverse": True,
        "matrix_storage_identical": True,
        "unknown_mmio": sorted(mmio["stock"]),
        "strict_mmio": False,
        "frames": frames,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--staged", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--initial-message-index",
        type=int,
        choices=range(5),
        default=0,
        help="Observed stock language index (English=0, French=3)",
    )
    args = parser.parse_args()
    args.out.mkdir()
    print(
        json.dumps(
            verify(
                args.emu98.resolve(),
                args.staged.resolve(),
                args.out.resolve(),
                args.initial_message_index,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
