# SPDX-License-Identifier: GPL-3.0-only
"""Opt-in native Chinese message QA for one disposable local SH4A 02.xx image."""

import argparse
import tempfile
from pathlib import Path

from casiowin_zh.build import OS_END
from casiowin_zh.native import sha256
from casiowin_zh.portable_renderer import build_experiment
from emu98_integration import execute, keys, replay, require

# Goldens from the visually reviewed common Chinese pages on the tested ROMs.
ZH_GOLDENS = {
    "system": "e46f28e4487678604a8ffbdea85fac6cef3031618f81aed6d09a1ba66fd186f8",
    "reset": "4758a1e0a60ce98e4172ba300a5178d306480d9edd5bdfcec40e09ced5a192ac",
    "lang": "a6d6ec270dcac1a7004cefe12ddf222f50d4344aa7b3cdd8c87ad22f9f8269d6",
}
MODEL = ["--model", "gii-sh4a-q0-research"]


def verify(emu: Path, stage: Path, rom: Path, work: Path, factory: bool) -> None:
    original = rom.read_bytes()
    experiment = build_experiment(original)
    resource = work / "ZH_CN.G1L"
    resource.write_bytes(experiment.language)
    staged = work / "staged.bin"
    execute([str(stage), str(rom), str(resource), str(staged), str(int(factory))], work)
    data = staged.read_bytes()
    require(data[:OS_END] == original[:OS_END], "Import changed firmware")
    require(data[OS_END:].count(experiment.language) == 1, "Missing native resource")
    ported = work / "virtual-port.bin"
    ported.write_bytes(experiment.image[:OS_END] + data[OS_END:])
    system = keys(*(["DOWN"] * 3), *(["RIGHT"] * 3), "EXE")
    boot = ["wait 30000000", *(keys("EXIT") if factory else []), *system]
    for name, image in (("stock", staged), ("ported", ported)):
        commands = [
            *boot,
            f"shot {name}-en-system.pbm",
            *keys("F5"),
            f"shot {name}-en-reset.pbm",
            *keys("EXIT", "F3"),
            f"shot {name}-en-lang.pbm",
        ]
        if name == "ported":
            commands += [
                *keys(*(["DOWN"] * 5), "F1", "EXIT"),
                "shot ported-zh-lang.pbm",
                *keys("EXIT"),
                "shot ported-zh-system.pbm",
                *keys("F5"),
                "shot ported-zh-reset.pbm",
                "status",
                *keys("EXIT", "F3", "DOWN", "F1", "EXIT"),
                "shot ported-back-lang.pbm",
                *keys("EXIT"),
                "shot ported-back-system.pbm",
                *keys("F5"),
                "shot ported-back-reset.pbm",
            ]
        final = f"{name}-final.bin"
        statuses = replay(emu, image, work, [*commands, "status", f"flash-save {final}"], MODEL)
        require(all(s["exceptions"] == 0 for s in statuses), "Unexpected CPU exception")
        require((work / final).read_bytes() == image.read_bytes(), "Language replay changed flash")
    for page, digest in ZH_GOLDENS.items():
        stock, en, zh, back = [
            (work / f"{name}-{page}.pbm").read_bytes()
            for name in ("stock-en", "ported-en", "ported-zh", "ported-back")
        ]
        require(stock == en == back, f"English fallback differs: {page}")
        require(sha256(zh) == digest, f"Chinese LCD differs: {page}")
    restored = bytearray(experiment.image)
    for offset, before, after in experiment.ranges:
        require(restored[offset : offset + len(after)] == after, "Reverse source differs")
        restored[offset : offset + len(before)] = before
    require(bytes(restored) == original and rom.read_bytes() == original, "Reverse differs")
    print(f"PASS: native messages, English fallback, exact inverse; base {experiment.base:#x}")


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
        with tempfile.TemporaryDirectory(prefix="csw-native-renderer-") as directory:
            verify(emu, stage, rom, Path(directory), args.factory_exit)


if __name__ == "__main__":
    main()
