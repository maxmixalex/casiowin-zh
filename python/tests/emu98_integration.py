# SPDX-License-Identifier: GPL-3.0-only
"""Opt-in, local whole-machine regression with an owned Roadstar ROM."""

import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from casiowin_zh.build import build_localization, firmware_digest
from casiowin_zh.catalog import load_object, object_dict, text_value
from casiowin_zh.native import sha256
from casiowin_zh.packet import PROFILE, integer, make_packet

# Emu98 7bdf990: PBM pixel goldens for the audited stock OS and zh-CN build.
EXIT_GOLDEN = "f14079dc45c2be2c581922616c57f05a0c11f1ffcb79dd5287af4882f79aeb05"
GOLDENS = {
    "stock-f3.pbm": "1f267fdcf83596c316177df9397ceecfecd01e5c680801824dcc19cab3010dde",
    "localized-f3.pbm": "ef84e63caa9208c3631ccbbc140e6c716ad74e29d5199859c21a3c0b956a9ae4",
    "stock-f2.pbm": "91fdcadce43979db71b175fdf58538b5bad8a317692536f521e7b5a6a1e54b1a",
    "stock-f4.pbm": "878e0bdfcaa9b5eaf238a439bca9b8d9465aa4e63c65f82b345c2cb5a6f36499",
    "localized-f4.pbm": "878e0bdfcaa9b5eaf238a439bca9b8d9465aa4e63c65f82b345c2cb5a6f36499",
    "corrupt-f4.pbm": "3992924afd9584e04c599c97d8852f2af8c22cdfdbc4a422bec19de345dbd463",
    "zh-calc.pbm": "3a98ff2b103227afef52f32dd5c8306b40b66cd6157fd758493b82f93c05ecb1",
    "zh-system.pbm": "998f45111e9cf987876d10d7e83772353e59b7ddfef3a77c34648cae350c4393",
    "zh-menu.pbm": "f41694314b3d20e4e2f1865aa7716888d2c971c897c57de64b1ffe322e046746",
    "zh-finance-setup.pbm": "2e824370ca34b480245461b1295c2a274719896067618ce2db18134bb4833abb",
}


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def execute(command: list[str], work: Path, replay: str | None = None) -> str:
    result = subprocess.run(
        command, cwd=work, input=replay, capture_output=True, text=True, timeout=900, check=False
    )
    require(result.returncode == 0, f"{command[0]} failed: {result.stderr}")
    return result.stdout


def replay(
    emu: Path, rom: Path, work: Path, commands: list[str], extra: list[str] | None = None
) -> list[dict[str, object]]:
    output = execute(
        [str(emu), str(rom), "--nor-timed", *(extra or []), "--replay", "-"],
        work,
        "\n".join(commands) + "\n",
    )
    statuses: list[dict[str, object]] = []
    for line in output.splitlines():
        if not line.startswith("{"):
            continue
        status = object_dict(json.loads(line))
        if "illegal" not in status:
            continue
        require(status["illegal"] == 0, "Unexpected illegal instruction")
        nor = object_dict(status["nor"])
        require(nor["rejected_commands"] == 0 and nor["busy"] is False, "Unexpected NOR state")
        statuses.append(status)
    require(bool(statuses), "No emulator status returned")
    return statuses


def keys(*names: str) -> list[str]:
    return [command for key in names for command in (f"tap {key}", "wait 12000000")]


def pixels(frame: bytes, x: int, y: int, width: int, height: int) -> tuple[int, ...]:
    return tuple(
        (frame[row * 16 + col // 8] >> (7 - col % 8)) & 1
        for row in range(y, y + height)
        for col in range(x, x + width)
    )


def expect_frame(work: Path, name: str) -> None:
    require(sha256((work / name).read_bytes()) == GOLDENS[name], f"LCD mismatch: {name}")


def launch_check(emu: Path, image: Path, work: Path, mode: str, key: str) -> None:
    name = f"{mode}-{key.lower()}"
    commands = [
        "wait 25000000",
        *keys(*(["DOWN"] * 4), "RIGHT", "RIGHT"),
        "tap EXE",
        "wait 25000000",
        "status",
        f"tap {key}",
        "wait 1500000000" if key == "F4" else "wait 1000000000",
        "status",
        f"shot {name}.pbm",
        "tap EXIT",
        "wait 25000000",
        "status",
        f"shot {name}-exit.pbm",
        f"flash-save {name}.bin",
    ]
    statuses = replay(emu, image, work, commands)
    # The CLI emits an additional final status after its replay. Use the
    # frame digest, not the instantaneous interrupt/sleep state, as the oracle.
    require(len(statuses) >= 3, f"{name} missing status checkpoints")
    for count in ("program_words", "sector_erases", "rejected_commands"):
        require(
            len({integer(object_dict(s["nor"])[count]) for s in statuses}) == 1,
            f"{name} changed NOR counters: {count}",
        )
    expect_frame(work, f"{name}.pbm")
    require(
        sha256((work / f"{name}-exit.pbm").read_bytes()) == EXIT_GOLDEN,
        f"{name} did not return to native menu",
    )
    require((work / f"{name}.bin").read_bytes() == image.read_bytes(), f"{name} changed flash")
    print(f"PASS: {name} / LCD and complete flash", flush=True)


def integration(
    emu: Path, installer: Path, rom: Path, addin: Path, work: Path, *, compact_only: bool = False
) -> None:
    original = rom.read_bytes()
    profile = load_object(PROFILE)
    boundary = integer(profile["firmware_size"])
    built = build_localization(original)
    (work / "ZH_CN.G1L").write_bytes(built.language)
    (work / "ZH_MENU.G1N").write_bytes(built.menu)
    (work / "ZH_PATCH.BIN").write_bytes(make_packet(original, built))
    shutil.copyfile(addin, work / "ZHCHK.G1A")
    execute([str(installer), "backup", str(rom), str(work), "backup"], work)
    execute([str(installer), "compact", str(rom), "backup/recovery.bin", "compact"], work)
    shutil.copyfile(work / "compact" / "ZH_PAGE.BIN", work / "ZH_PAGE.BIN")
    packed = (work / "ZH_PAGE.BIN").read_bytes()
    # Native Bfile stages the known resource types. The BIN packet and compact
    # archive are transferred through guest USB Protocol 7.
    replay(
        emu,
        rom,
        work,
        [
            "usb-enable",
            "wait 25000000",
            "usb-connect on",
            "wait 20000000",
            *keys("F1"),
            "usb-enumerate",
            "usb-put ZH_PATCH.BIN ZH_PATCH.BIN",
            "usb-put ZH_PAGE.BIN ZH_PAGE.BIN",
            "usb-end",
            "usb-connect off",
            "wait 20000000",
            "cold-restart",
            "wait 25000000",
            "status",
            "flash-save staged.bin",
        ],
        ["--import", "ZHCHK.G1A", "--import", "ZH_CN.G1L", "--import", "ZH_MENU.G1N"],
    )
    staged = work / "staged.bin"
    staged_bytes = staged.read_bytes()
    require(staged_bytes[:boundary] == original[:boundary], "Staging changed firmware")
    require(staged_bytes[boundary:].count(packed) == 1, "Compact storage mapping mismatch")
    launch_check(emu, staged, work, "stock", "F4")
    # Deliberately corrupt one archive byte in a disposable image, not the input
    # ROM or the host backup. F4 must reject it before any NOR operation.
    damaged = bytearray(staged_bytes)
    archive_offset = staged_bytes.index(packed, boundary)
    damaged[archive_offset + 4096 + 123] ^= 1
    corrupt = work / "damaged-archive.bin"
    corrupt.write_bytes(damaged)
    launch_check(emu, corrupt, work, "corrupt", "F4")
    if not compact_only:
        launch_check(emu, staged, work, "stock", "F2")
        launch_check(emu, staged, work, "stock", "F3")
    print(
        execute([str(installer), "apply", str(staged), str(work), "applied"], work).strip(),
        flush=True,
    )
    applied = work / "applied" / "flash.bin"
    applied_bytes = applied.read_bytes()
    require(applied_bytes[boundary:] == staged_bytes[boundary:], "Apply changed user storage")
    require(
        firmware_digest(applied_bytes[:boundary]) == text_value(profile["patched_firmware_sha256"]),
        "Localized firmware digest mismatch",
    )
    launch_check(emu, applied, work, "localized", "F4")
    if not compact_only:
        launch_check(emu, applied, work, "localized", "F3")
        replay(
            emu,
            applied,
            work,
            [
                "wait 25000000",
                *keys("EXE", "2", "+", "3", "EXE"),
                "status",
                "shot zh-calc.pbm",
                *keys(
                    "MENU", "DOWN", "DOWN", "DOWN", "RIGHT", "EXE", "MENU", "RIGHT", "RIGHT", "EXE"
                ),
                *keys("F3", *(["DOWN"] * 5), "F1", "EXIT", "EXIT"),
                *keys("F3", "F6", "DOWN", "F1", "EXIT", "EXIT"),
                "status",
                "shot zh-system.pbm",
                *keys("MENU", "UP", "UP", "UP"),
                "status",
                "shot zh-menu.pbm",
                *keys("DOWN", "DOWN", "EXE", "F2", "SHIFT", "MENU"),
                "status",
                "shot zh-finance-setup.pbm",
            ],
        )
        for name in ("zh-calc.pbm", "zh-system.pbm", "zh-menu.pbm", "zh-finance-setup.pbm"):
            expect_frame(work, name)
        print("PASS: original calculator, system language and Chinese menu pixels", flush=True)
    print(
        execute([str(installer), "undo", str(applied), str(work), "restored"], work).strip(),
        flush=True,
    )
    require(
        (work / "restored" / "flash.bin").read_bytes() == staged_bytes,
        "Undo did not restore all flash",
    )
    require(rom.read_bytes() == original, "Original ROM was changed")
    print("PASS: entire 4 MiB restored, original ROM unchanged", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", required=True, type=Path)
    parser.add_argument("--installer", required=True, type=Path)
    parser.add_argument("--rom", required=True, type=Path)
    parser.add_argument("--addin", required=True, type=Path)
    parser.add_argument("--compact-only", action="store_true", help="Run F4 regression only")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="csw-emu98-") as tmp:
        integration(
            args.emu98.resolve(),
            args.installer.resolve(),
            args.rom.resolve(),
            args.addin.resolve(),
            Path(tmp),
            compact_only=args.compact_only,
        )


if __name__ == "__main__":
    main()
