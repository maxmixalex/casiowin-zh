# SPDX-License-Identifier: GPL-3.0-only
"""Opt-in SH3 stock/ported cold-boot regression using the external Emu98 CLI."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from casiowin_zh.build import CHECKSUM, OS_END, OS_START, ROM_SIZE
from casiowin_zh.catalog import object_dict
from casiowin_zh.native import sha256
from casiowin_zh.portable_mini import build_mini_experiment
from emu98_integration import execute, require

# Emu98 b6c3c1b, original classic and Slim 02.00 archive-prefix replay.
# These are LCD regression oracles, not firmware admission fingerprints.
GOLDENS = {
    "init": "923ff0a6c2da55fbae27d1b5d7f4f78c293a0d1dd950b676e888f68e6dea46b0",
    "cleared": "6357177f8bee8b990533d745780e7e3c25a7427670b6d0a3f8a6658a7ba7157e",
    "menu": "e93b627753fc1104e20cf63d43ed00fb29cc27c63456db6f7e16e6d4d6aef665",
    "calc": "a13de1945f85423a67fe8cf9e9a53de2380ebacdd0044629740d3040222d4aac",
}
MODELS = ("fx-sh3-boot-experimental", "fx-sh3-slim-experimental")


def verify(emu: Path, path: Path, model: str, work: Path) -> dict[str, object]:
    archive = path.read_bytes()
    # This replay initializes erased storage. Refuse a complete user backup.
    require(len(archive) == OS_END, "Expected an OS archive prefix without user storage")
    require(
        int.from_bytes(archive[CHECKSUM : CHECKSUM + 4], "big")
        == sum(archive[OS_START:CHECKSUM]) & 0xFFFFFFFF,
        "Original OS checksum mismatch",
    )
    stock = archive.ljust(ROM_SIZE, b"\xff")
    result = build_mini_experiment(stock).render
    require(result.abi.architecture == "sh3", "Expected SH3")
    require(result.image[:OS_START] == stock[:OS_START], "Bootcode changed")
    require(result.image[OS_END:] == stock[OS_END:], "Storage changed")
    inverse = bytearray(result.image)
    for offset, before, after in result.ranges:
        require(inverse[offset : offset + len(after)] == after, "Inverse source mismatch")
        inverse[offset : offset + len(before)] = before
    require(bytes(inverse) == stock, "Exact inverse failed")

    def press(key: str) -> list[str]:
        return [f"tap {key}", "wait 15000000"]

    commands = [
        "wait 25000000",
        "frame init.raw",
        *press("F6"),
        *press("EXE"),
        "frame cleared.raw",
        *press("MENU"),
        "frame menu.raw",
        *press("EXE"),
        *press("2"),
        *press("+"),
        *press("3"),
        *press("EXE"),
        "frame calc.raw",
        "status",
        "flash-save final.bin",
    ]
    for tag, image in (("stock", stock), ("ported", result.image)):
        folder = work / tag
        folder.mkdir()
        rom = folder / "input.bin"
        rom.write_bytes(image)
        output = execute(
            [str(emu), str(rom), "--model", model, "--strict-mmio", "--replay", "-"],
            folder,
            "\n".join(commands) + "\n",
        )
        statuses = [
            object_dict(json.loads(line)) for line in output.splitlines() if line.startswith("{")
        ]
        require(bool(statuses), "No native status")
        for status in statuses:
            require(status["illegal"] == status["exceptions"] == 0, "Native CPU fault")
            require(status["unknown_mmio"] == {}, "Unknown MMIO")
            require(status["cycles"] == 145000000, "Incomplete key replay")
        for name, digest in GOLDENS.items():
            frame = (folder / f"{name}.raw").read_bytes()
            require(len(frame) == 1024 and sha256(frame) == digest, f"{tag}: {name} LCD differs")
        require((folder / "final.bin").read_bytes() == image, f"{tag}: virtual flash changed")
    require(path.read_bytes() == archive, "Original archive changed")
    return {
        "model": model,
        "archive_sha256": sha256(archive),
        "patch_ranges": len(result.ranges),
        "native_boots": 2,
        "lcd_matches": len(GOLDENS) * 2,
        "english_fallback": True,
        "calculation": "2+3=5",
        "strict_mmio": True,
        "flash_unchanged": True,
        "exact_inverse": True,
        "native_chinese_resource_import_tested": False,
        "hardware_tested": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--model", choices=MODELS, required=True)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="csw-sh3-emu98-") as folder:
        print(
            json.dumps(verify(args.emu98.resolve(), args.rom.resolve(), args.model, Path(folder)))
        )


if __name__ == "__main__":
    main()
