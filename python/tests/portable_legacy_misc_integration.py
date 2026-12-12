# SPDX-License-Identifier: GPL-3.0-only
"""Native 02.02 eACT, CONICS, DYNA and SYSTEM regression on a disposable ROM."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from casiowin_zh.build import OS_END, OS_START
from casiowin_zh.catalog import object_dict
from casiowin_zh.native import sha256
from casiowin_zh.portable_mini import build_mini_experiment
from casiowin_zh.porting import build_menu_only
from emu98_integration import keys, replay, require
from portable_legacy_finance_integration import pixels

EDIT = ("3", "F1", "F2", "1", "EXE")
ROUTES = {
    "eact-list": ("3",),
    "eact-data": ("3", "F1"),
    "eact-road": ("3", "DOWN", "F1"),
    "eact-delete": (*EDIT, "F6", "F2"),
    "eact-cancel": (*EDIT, "F6", "F2", "F6"),
    "eact-capacity": (*EDIT, "2", "+", "3", "EXE", "F1", "F4"),
    "eact-save": (*EDIT, "2", "+", "3", "EXIT", "F1"),
    "conic-focus": ("9", "EXE", "1", "EXE", "F6", "F5", "F1"),
    "conic-vertex": ("9", "EXE", "1", "EXE", "F6", "F5", "F4"),
    "conic-radius": (
        "9",
        *("DOWN",) * 4,
        "EXE",
        "0",
        "EXE",
        "0",
        "EXE",
        "2",
        "EXE",
        "F6",
        "F5",
        "F5",
        "F2",
    ),
    "dynamic-list": ("6",),
    "dynamic-parametric": ("6", "F3", "F3"),
    "dynamic-setup": ("6", "SHIFT", "MENU"),
    "dynamic-error": ("6", "F4"),
    "system-main": ("G",),
    "system-contrast": ("G", "F1"),
    "system-power": ("G", "F2"),
    "system-reset-next": ("G", "F5", "F6"),
}


# Reviewed Chinese frames for the initialized 2011.0801.1932 fixture.
GOLDENS = {
    "conic-focus": "e09dcee511e71fbfd2650ea324ebbd45581a774ebcbd0e441089c84cb05704eb",
    "conic-radius": "c202abd2281c3d7202671559dcbf94ae44a41a54b8c9b83387aa88fabd4cc997",
    "conic-vertex": "90c77c49f084aee7288ecd38cd1e07ff20c296830807354d111e02440a6afe51",
    "dynamic-error": "9ce94505bc2698bdfe8415decb4fe1c9aa9fe9ce6ac4f04df6e955ad58354eaa",
    "dynamic-list": "7dbb8f73e7b20dba69853b81f2925b38ff38ec22f4722c22b2643c176035d1a5",
    "dynamic-parametric": "2d490c38afe29519b5b42affc1f3abdce01da077194ac620a666b20d506d4999",
    "dynamic-setup": "624a376ab973db7a61ece41cc738baa8eebd3a9f04db3fe532cae9f466271d34",
    "eact-cancel": "ef64d543d6311e96740382e86388bb3b07032622b5f13261b24609d89b17414a",
    "eact-capacity": "2ac205d423da0edb56a343b684ba5fde1192eaa2984e81156ec8d0f1c90afb84",
    "eact-data": "937e24f54435376981656db0c1b54f5513d540dc341d5ba65ef77b6e67174b06",
    "eact-delete": "b327177cac69da0172cbd5923dd68554dcdbfc7e340d4895beebb7b81537dce9",
    "eact-list": "62ceb42c81fabb516fe9fb6dba3a51538e1a1d88bbc78353c45ce4837b33ef39",
    "eact-road": "fccd58e29bbb87a1115549710e13575ad41822bb0c5f41a7c0bafceaeff079bf",
    "eact-save": "7dc5e096f7a5367f436c117ef25babffbeeab8a36fb9b14ca926a30b4ce440e4",
    "system-contrast": "82a4411d53e2e8ed9ddaf74f38272b161d10f665b07fe302936b294f36178294",
    "system-main": "7aab6f240c925fdbf77f0c59ec780a1e2345ad8a801d15b92bd81a8a666489cd",
    "system-power": "06cb13169c28a2d40c8d9636e97306576c5a1afba235dff0c6025eba6987fda3",
    "system-reset-next": "946efb78a5beee73ce4d3ca2195b2a3941a6233f04f44b4e64478185efae4359",
}


def verify(emu: Path, staged: Path, work: Path) -> dict[str, object]:
    original = staged.read_bytes()
    experiment = build_mini_experiment(original)
    result = experiment.render
    require(result.abi.architecture == "sh4a" and result.abi.legacy, "Legacy SH4A required")
    menu, _, _ = build_menu_only(original)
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
    initial = ["usb-enable", "wait 25000000", *keys("MENU", "G", "MENU")]

    def run(tag: str, rom: Path, setup: list[str]) -> set[str]:
        folder = work / tag
        folder.mkdir()
        commands = [*initial, *setup, "snapshot-save start.snap"]
        for name, route in ROUTES.items():
            commands.extend(
                [
                    "snapshot-load start.snap",
                    *keys(*route),
                    f"frame {name}.raw",
                    "status",
                    f"flash-save {name}.bin",
                ]
            )
        statuses = replay(emu, rom, folder, commands, ["--model", "gii-sh4a-experimental"])
        require(all(s["exceptions"] == 0 for s in statuses), f"CPU exception: {tag}")
        for name in ROUTES:
            require(
                (folder / f"{name}.bin").read_bytes()[:OS_END] == rom.read_bytes()[:OS_END],
                f"Boot/OS changed: {tag}/{name}",
            )
        return {addr for s in statuses for addr in object_dict(s["unknown_mmio"])}

    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {
            tag: pool.submit(run, tag, rom, setup)
            for tag, rom, setup in (
                ("stock", staged, []),
                ("en", localized, []),
                ("zh", localized, choose),
                ("back", localized, choose + restore),
            )
        }
        mmio = {tag: job.result() for tag, job in futures.items()}
    for tag in ("en", "zh", "back"):
        require(mmio[tag] <= mmio["stock"], f"New unknown MMIO: {tag}")
    frames: dict[str, str] = {}
    checked = 0
    for name in ROUTES:
        stock, en, zh, back = (
            (work / tag / f"{name}.raw").read_bytes() for tag in ("stock", "en", "zh", "back")
        )
        require(stock == en == back, f"English fallback differs: {name}")
        require(sha256(zh) == GOLDENS[name], f"Chinese LCD differs: {name}")
        expected_storage = (work / "stock" / f"{name}.bin").read_bytes()[OS_END:]
        for tag in ("en", "zh", "back"):
            require(
                (work / tag / f"{name}.bin").read_bytes()[OS_END:] == expected_storage,
                f"Storage differs: {name}/{tag}",
            )
        if name.startswith("conic-"):
            # Preserve displayed coordinates, radius, equations and graph. The
            # graph analysis label is the only translated region (bottom right).
            require(
                pixels(stock, 0, 0, 128, 48) == pixels(zh, 0, 0, 128, 48),
                f"Graph geometry differs: {name}",
            )
            require(
                pixels(stock, 0, 48, 104, 9) == pixels(zh, 0, 48, 104, 9),
                f"Graph analysis body differs: {name}",
            )
            require(
                pixels(stock, 0, 57, 128, 7) == pixels(zh, 0, 57, 128, 7),
                f"Numeric result differs: {name}",
            )
            checked += 128 * 55 + 104 * 9
        if name == "system-power":
            require(stock[896:] == zh[896:], "Numeric power menu changed")
            checked += 1024
        frames[name] = sha256(zh)
    require(staged.read_bytes() == original, "Original staged image changed")
    return {
        "pages": len(frames),
        "compat_rules": experiment.compat_context_rules,
        "nontranslation_pixels": checked,
        "storage_identical": True,
        "exact_inverse": True,
        "unknown_mmio": sorted(mmio["stock"]),
        "strict_mmio": False,
        "frames": frames,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--staged", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    if args.out is not None:
        args.out.mkdir()
        report = verify(args.emu98.resolve(), args.staged.resolve(), args.out.resolve())
    else:
        with TemporaryDirectory(prefix="csw-misc-") as directory:
            report = verify(args.emu98.resolve(), args.staged.resolve(), Path(directory))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
