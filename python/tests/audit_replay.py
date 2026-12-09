# SPDX-License-Identifier: GPL-3.0-only
"""Batch collect draw events from the existing navigation corpus, without LCD review.

Use an opt-in trace build of Emu98 with an offline installer or prepared snapshots.
The localized image, snapshots, logs and report are private local artifacts.
"""

import argparse
import json
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from casiowin_zh.audit import make_report, parse_trace
from casiowin_zh.build import (
    OS_END,
    OS_START,
    ROM_SIZE,
    build_localization,
    firmware_digest,
    select_target,
)
from casiowin_zh.catalog import load_object, object_dict, text_value
from casiowin_zh.packet import make_packet
from coverage_navigation import coverage_navigation
from deep_navigation import deep_navigation
from econ_navigation import econ_navigation, sensor_scenarios
from emu98_integration import execute, keys, replay, require
from extended_navigation import extended_navigation
from feedback_navigation import feedback_navigation
from setup_integration import (
    application_navigation,
    catalog_navigation,
    language_selection,
    scenarios,
    variable_scenarios,
)


def corpus() -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    for prefix, routes, snapshot in (
        ("catalog", catalog_navigation(), "stats-menu.snap"),
        ("apps", application_navigation(), "main-menu.snap"),
        ("coverage", coverage_navigation(), "main-menu.snap"),
        ("deep", deep_navigation(), "main-menu.snap"),
        ("extended", extended_navigation(), "main-menu.snap"),
        ("feedback", feedback_navigation(), "main-menu.snap"),
        ("econ", econ_navigation(), "main-menu.snap"),
    ):
        for name, navigation in routes.items():
            result[f"{prefix}-{name}"] = [f"snapshot-load {snapshot}", *keys(*navigation)]
    for prefix, groups in (
        ("scenario", scenarios()),
        ("sensor", sensor_scenarios()),
        ("variable", variable_scenarios()),
    ):
        for i, commands in enumerate(groups):
            result[f"{prefix}-{i:03}"] = [c for c in commands if not c.startswith("shot ")]
    return result


def collect(emu: Path, image: Path, work: Path, name: str, commands: list[str]) -> Path:
    result = subprocess.run(
        [str(emu), str(image), "--nor-timed", "--replay", "-"],
        cwd=work,
        input="\n".join([*commands, "status"]) + "\n",
        text=True,
        capture_output=True,
        timeout=180,
        check=False,
    )
    require(result.returncode == 0, f"Replay failed: {name}")
    count = 0
    for line in result.stdout.splitlines():
        if not line.startswith("{"):
            continue
        status = object_dict(json.loads(line))
        if "illegal" not in status:
            continue
        require(status["illegal"] == 0, f"Illegal instruction: {name}")
        nor = object_dict(status["nor"])
        require(nor["rejected_commands"] == 0 and nor["busy"] is False, f"Unexpected NOR: {name}")
        count += 1
    require(count > 0, f"No status: {name}")
    path = work / f"{name}.trace"
    path.write_text(result.stderr, encoding="utf-8")
    return path


def prepare(emu: Path, installer: Path, rom_path: Path, rom: bytes, work: Path) -> Path:
    """Stage a fresh disposable image and snapshots without running LCD regressions."""
    built = build_localization(rom)
    (work / "ZH_CN.G1L").write_bytes(built.language)
    (work / "ZH_MENU.G1N").write_bytes(built.menu)
    (work / "ZH_PATCH.BIN").write_bytes(make_packet(rom, built))
    replay(
        emu,
        rom_path,
        work,
        ["flash-save staged.bin", "status"],
        ["--import", "ZH_CN.G1L", "--import", "ZH_MENU.G1N"],
    )
    staged = work / "staged.bin"
    staged_bytes = staged.read_bytes()
    require(staged_bytes[:OS_END] == rom[:OS_END], "Staging modified firmware")
    execute([str(installer), "apply", str(staged), str(work), "localized"], work)
    image = work / "localized" / "flash.bin"
    require(image.read_bytes()[OS_END:] == staged_bytes[OS_END:], "Storage modified")
    replay(
        emu,
        image,
        work,
        [
            *language_selection(),
            "snapshot-save main-menu.snap",
            *keys("UP", "UP", "UP", "LEFT", "LEFT", "EXE"),
            "snapshot-save stats-menu.snap",
            "status",
        ],
    )
    return image


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98-trace", type=Path, required=True)
    parser.add_argument("--rom", type=Path, required=True, help="Original stock image")
    parser.add_argument("--image", type=Path, help="Existing disposable localized flash image")
    parser.add_argument("--snapshots", type=Path, help="Matching main/stats snapshot directory")
    parser.add_argument("--installer", type=Path, help="Offline installer to prepare a fresh image")
    parser.add_argument("--out", type=Path, required=True, help="New private output directory")
    parser.add_argument("--filter", default=".", help="Regex over route names")
    parser.add_argument("--workers", type=int, default=4, choices=range(1, 9))
    args = parser.parse_args()
    if args.installer is None and (args.image is None or args.snapshots is None):
        parser.error("Provide --installer, or both --image and --snapshots")
    if args.installer is not None and (args.image is not None or args.snapshots is not None):
        parser.error("Choose fresh staging or existing snapshots, not both")
    rom = args.rom.read_bytes()
    target = select_target(rom)
    profile = load_object(target.profile)
    work = args.out.resolve()
    work.mkdir(parents=True, exist_ok=False)
    emu = args.emu98_trace.resolve()
    if args.installer is not None:
        image = prepare(emu, args.installer.resolve(), args.rom.resolve(), rom, work)
    else:
        image = args.image.resolve()
        for snapshot in ("main-menu.snap", "stats-menu.snap"):
            shutil.copyfile(args.snapshots / snapshot, work / snapshot)
    data = image.read_bytes()
    require(
        len(data) == ROM_SIZE
        and data[:OS_START] == rom[:OS_START]
        and firmware_digest(data[:OS_END]) == text_value(profile["patched_firmware_sha256"]),
        "Localized firmware does not match this catalog",
    )
    routes = {name: cmds for name, cmds in corpus().items() if re.search(args.filter, name)}
    require(bool(routes), "No routes matched")
    (work / "routes.json").write_text(json.dumps(routes, indent=2) + "\n", encoding="utf-8")
    traces = []
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [
            pool.submit(collect, emu, image, work, name, cmds) for name, cmds in routes.items()
        ]
        for i, future in enumerate(as_completed(futures), 1):
            traces.append(future.result())
            if i % 50 == 0 or i == len(routes):
                print(f"Collected {i}/{len(routes)} routes", flush=True)
    require(
        any(
            parse_trace(line) is not None
            for path in traces
            for line in path.read_text().splitlines()
        ),
        "No native draw events: use the audit trace build",
    )
    report = make_report(rom, sorted(traces))
    (work / "audit.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(report["summary"], indent=2), flush=True)


if __name__ == "__main__":
    main()
