# SPDX-License-Identifier: GPL-3.0-only
"""Opt-in context renderer regression on a local, disposable SH4A ROM copy."""

import argparse
import json
import tempfile
from pathlib import Path

from casiowin_zh.build import OS_END
from casiowin_zh.catalog import object_dict
from casiowin_zh.native import sha256
from casiowin_zh.portable_context import build_context_experiment
from emu98_integration import execute, keys, replay, require
from portable_renderer_integration import MODEL
from setup_integration import application_navigation

REQUIRED = ("dynamic-setup", "table-var", "sheet-setup", "stat-setup", "finance-setup", "run-setup")


def routes() -> dict[str, tuple[str, ...]]:
    nav = application_navigation()
    result = {
        name: tuple(nav[name])
        for name in (
            "dynamic-setup",
            "table-var",
            "sheet-setup",
            "stat-setup",
            "memory-backup",
            "solver-input",
            "solver-bounds",
            "math-error",
            "syntax-error",
            "conic-main",
        )
    }
    result["finance-setup"] = ("UP", "EXE", "F2", "SHIFT", "MENU")
    result["run-setup"] = ("UP", "UP", "UP", "LEFT", "LEFT", "LEFT", "EXE", "SHIFT", "MENU")
    result["math"] = ("UP", "UP", "UP", "LEFT", "LEFT", "LEFT", "EXE", "2", "+", "3", "EXE")
    return result


def verify(emu: Path, stage: Path, rom: Path, work: Path, factory: bool) -> None:
    original = rom.read_bytes()
    experiment = build_context_experiment(original)
    resource = work / "ZH_CN.G1L"
    resource.write_bytes(experiment.render.language)
    staged = work / "staged.bin"
    execute([str(stage), str(rom), str(resource), str(staged), str(int(factory))], work)
    data = staged.read_bytes()
    require(data[:OS_END] == original[:OS_END], "Import changed firmware")
    require(data[OS_END:].count(experiment.render.language) == 1, "Missing native resource")
    localized = work / "localized.bin"
    localized.write_bytes(experiment.render.image[:OS_END] + data[OS_END:])
    boot = ["wait 30000000", *(keys("EXIT") if factory else [])]
    system = keys(*(["DOWN"] * 3), *(["RIGHT"] * 3), "EXE")
    en = system + keys("MENU")
    zh = system + keys("F3", *(["DOWN"] * 5), "F1", "EXIT", "EXIT", "MENU")
    cases = routes()
    for lang, image, setup in (("stock", staged, en), ("en", localized, en), ("zh", localized, zh)):
        snapshot, final = f"{lang}.snap", f"{lang}-final.bin"
        commands = [*boot, *setup, "status", f"snapshot-save {snapshot}"]
        for name, route in cases.items():
            commands += [
                f"snapshot-load {snapshot}",
                *keys(*route),
                f"shot {lang}-{name}.pbm",
                "status",
            ]
        commands += [f"snapshot-load {snapshot}", f"flash-save {final}", "status"]
        statuses = replay(emu, image, work, commands, MODEL)
        require(len(statuses) >= len(cases) + 2, "Missing status")
        initial = object_dict(statuses[0]["nor"])
        for status in statuses:
            nor = object_dict(status["nor"])
            require(status["exceptions"] == status["illegal"] == 0, "CPU fault")
            require(
                all(nor[k] == initial[k] for k in ("program_words", "sector_erases")),
                "NOR activity",
            )
        require((work / final).read_bytes() == image.read_bytes(), "Replay changed flash")
    results = {}
    for name in cases:
        stock, en_frame, zh_frame = [
            (work / f"{lang}-{name}.pbm").read_bytes() for lang in ("stock", "en", "zh")
        ]
        require(stock == en_frame, f"English fallback differs: {name}")
        if name in REQUIRED:
            require(en_frame != zh_frame, f"Missing expected localized screen: {name}")
        results[name] = {"changed": en_frame != zh_frame, "sha256": sha256(zh_frame)}
    restored = bytearray(experiment.render.image)
    for offset, before, after in experiment.render.ranges:
        require(restored[offset : offset + len(after)] == after, "Reverse source differs")
        restored[offset : offset + len(before)] = before
    require(bytes(restored) == original and rom.read_bytes() == original, "Reverse differs")
    print(
        json.dumps(
            {
                "mapped_groups": experiment.mapped_groups,
                "mapped_rules": experiment.mapped_rules,
                "context_bytes": experiment.context_bytes,
                "screens": results,
            },
            indent=2,
        )
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--factory-exit", action="store_true")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    emu, stage, rom = (p.resolve() for p in (args.emu98, args.stage, args.rom))
    if args.out is not None:
        args.out.mkdir()
        verify(emu, stage, rom, args.out.resolve(), args.factory_exit)
    else:
        with tempfile.TemporaryDirectory(prefix="csw-portable-context-") as directory:
            verify(emu, stage, rom, Path(directory), args.factory_exit)


if __name__ == "__main__":
    main()
