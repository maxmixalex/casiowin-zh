# SPDX-License-Identifier: GPL-3.0-only
"""Native four-language survey on the clean 2011.0801.1921 SH4A archive.

Use the privately staged image from portable_sh4a_archive_integration.py.
This is an opt-in emulator regression, not physical write admission.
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
from portable_legacy_misc_integration import MODERN_ROUTES, sampling_pixels
from portable_shared_alias_integration import ROUTES as SHARED_ROUTES

# This legacy archive opens the matrix manager directly, like the clean
# 02.03 fixture, rather than the previously initialized 02.02 full dump.
ROUTES = {
    **SHARED_ROUTES,
    **{name: route for name, route in MODERN_ROUTES.items() if not name.startswith("eact-")},
    "eact-empty": ("3",),
    "eact-name": ("3", "F2"),
    "menu": (),
    "menu-first": ("1", "MENU"),
    "language": ("G", "F3"),
    "menu-language": ("G", "F3", "F6"),
    "econ-help": ("D", "F6"),
    "econ-sample-help": ("D", "F1", "F2", "DOWN", "EXE", "F5"),
    "econ-sample-help-next": ("D", "F1", "F2", "DOWN", "EXE", "F5", "DOWN"),
}
# Exact aggregate LCD goldens over sorted page names and complete raw
# frames from the reviewed clean archive; not used by the ROM builder.
GOLDENS = {
    "stock": "8ed1b1a6622265798a730da8b756cdb4592f941ee074dc0fe3ab5084bd83fe33",
    "zh": "9a292cba787f3897f48c6372dc63db77e784ee58beb1d0d60ecf29489c7346cf",
}
FIXTURE = "a2bdaf281c1b888b83e68852e1a252c12691b4cc55270ae0a21b267e389090d0"


def verify_frames(work: Path) -> dict[str, object]:
    checked = softkeys = 0
    hashes: dict[str, dict[str, str]] = {"stock": {}, "zh": {}}
    for name in ROUTES:
        stock, en, zh, back = (
            (work / tag / f"{name}.raw").read_bytes() for tag in ("stock", "en", "zh", "back")
        )
        require(all(len(f) == 1024 for f in (stock, en, zh, back)), "Invalid LCD frame")
        require(stock == en == back, f"English fallback differs: {name}")
        require(stock != zh, f"Missing Chinese UI: {name}")
        hashes["stock"][name], hashes["zh"][name] = sha256(stock), sha256(zh)
        softkeys += int(stock[896:] != zh[896:])
        if (name.startswith("econ-sample-") and "help" not in name) or name in (
            "econ-trigger-countdown",
            "econ-timer-selected",
        ):
            checked += sampling_pixels(stock, zh, name)
        if name.startswith("modern-matrix-") or name in ("eact-name", "econ-initialize-confirm"):
            storage = (work / "stock" / f"{name}.bin").read_bytes()[OS_END:]
            for tag in ("en", "zh", "back"):
                require(
                    (work / tag / f"{name}.bin").read_bytes()[OS_END:] == storage,
                    f"Storage differs: {tag}/{name}",
                )
        if name in (
            "modern-matrix-create",
            "modern-matrix-value",
            "modern-matrix-reopen",
            "modern-matrix-cancel",
        ):
            require(stock[:896] == zh[:896], f"Matrix content changed: {name}")
            checked += 7168
    for tag, golden in GOLDENS.items():
        combined = b"".join(
            name.encode("ascii") + b"\0" + (work / tag / f"{name}.raw").read_bytes()
            for name in sorted(ROUTES)
        )
        require(sha256(combined) == golden, f"Complete reviewed LCD survey differs: {tag}")
    require(softkeys == 70, "Unexpected softkey coverage")
    help_before = (work / "zh" / "econ-sample-help.raw").read_bytes()
    help_after = (work / "zh" / "econ-sample-help-next.raw").read_bytes()
    require(
        pixels(help_before, 0, 8, 128, 56) == pixels(help_after, 0, 0, 128, 56),
        "Translated help did not scroll one line",
    )
    checked += 128 * 56
    return {
        "pages": len(ROUTES),
        "frames": 4 * len(ROUTES),
        "softkey_differences": softkeys,
        "semantic_pixels": checked,
        "english_fallback": True,
        "storage_identical": True,
        "help_scroll": True,
        "lcd_sha256": hashes,
    }


def verify(emu: Path, staged: Path, work: Path) -> dict[str, object]:
    original = staged.read_bytes()
    require(sha256(original[OS_START:OS_END]) == FIXTURE, "Expected reviewed archive fixture")
    result = build_mini_experiment(original)
    require(result.render.abi.legacy and result.labels == 52, "Missing legacy Mini expert binding")
    require(original[OS_END:].count(result.render.language) == 1, "Missing staged G1L")
    require(original[OS_END:].count(build_menu_only(original)[0]) == 1, "Missing staged G1N")
    image = result.render.image
    require(image[:OS_START] == original[:OS_START], "Bootcode changed")
    require(image[OS_END:] == original[OS_END:], "Storage changed")
    inverse = bytearray(image)
    for offset, before, after in result.render.ranges:
        require(inverse[offset : offset + len(after)] == after, "Inverse source differs")
        inverse[offset : offset + len(before)] = before
    require(bytes(inverse) == original, "Exact inverse failed")
    localized = work / "localized.bin"
    localized.write_bytes(image)
    initial = ["usb-enable", "wait 25000000", *keys("MENU", "G", "MENU")]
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
            if name.startswith("modern-matrix-") or name in (
                "eact-name",
                "econ-initialize-confirm",
            ):
                commands.append(f"flash-save {name}.bin")
        statuses = replay(emu, rom, folder, commands, ["--model", "gii-sh4a-experimental"])
        require(all(s["exceptions"] == 0 for s in statuses), f"Native CPU exception: {tag}")
        for path in folder.glob("*.bin"):
            require(path.read_bytes()[:OS_END] == rom.read_bytes()[:OS_END], "Boot/OS changed")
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
    require(all(v <= mmio["stock"] for v in mmio.values()), "New unknown MMIO")
    require(staged.read_bytes() == original, "Original staged image modified")
    report = verify_frames(work)
    report.update(exact_inverse=True, unknown_mmio=sorted(mmio["stock"]))
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--staged", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir()
    print(
        json.dumps(
            verify(args.emu98.resolve(), args.staged.resolve(), args.out.resolve()), indent=2
        )
    )


if __name__ == "__main__":
    main()
