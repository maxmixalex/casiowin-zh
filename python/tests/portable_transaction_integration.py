# SPDX-License-Identifier: GPL-3.0-only
"""Exercise one portable host executable against local, disposable OS samples."""

import argparse
import json
import subprocess
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from tempfile import TemporaryDirectory

from casiowin_zh.build import OS_END, OS_START, ROM_SIZE
from casiowin_zh.native import sha256
from casiowin_zh.portable_package import build_package

SECTOR = 0x10000


def command(
    installer: Path,
    action: str,
    rom: Path,
    package: Path,
    output: Path | None = None,
    *,
    reject: bool = False,
) -> str:
    args = [str(installer), action, str(rom), str(package)]
    if output is not None:
        args.append(str(output))
    result = subprocess.run(args, capture_output=True, text=True, timeout=30, check=False)
    if reject:
        if result.returncode == 0 or (output is not None and output.exists()):
            raise RuntimeError(f"Accepted invalid transaction: {action}")
    elif result.returncode != 0:
        raise RuntimeError(f"{action}: {result.stderr.strip()}")
    return result.stdout.strip()


def verify(
    installer: Path,
    rom: Path,
    deep: bool = False,
    nor: Path | None = None,
    nor_deep: bool = False,
) -> dict[str, object]:
    original = rom.read_bytes()
    stock = original.ljust(ROM_SIZE, b"\xff")
    if len(stock) != ROM_SIZE or len(original) < OS_END:
        raise ValueError("Invalid sample size")
    files = build_package(stock)
    profile = json.loads(files["host-profile.json"])
    if not profile["simulation_only"]:
        raise RuntimeError("Unexpected device admission")
    localized = files["simulation.bin"]
    nor_result: object = None
    with TemporaryDirectory(prefix="csw-portable-") as folder:
        work = Path(folder)
        package = work / "package"
        package.mkdir()
        for name in ("host-plan.bin", "ZH_PAGE.BIN", "ZH_CN.G1L", "ZH_MENU.G1N"):
            (package / name).write_bytes(files[name])
        input_file = work / "stock.bin"
        input_file.write_bytes(stock)
        if nor is not None:
            (package / "simulation.bin").write_bytes(localized)
            args = [str(nor), str(input_file), str(package)]
            if nor_deep:
                args.append("--deep")
            # The exhaustive run repeats two full recoveries at each sampled
            # operation in every sector. Keep the short timeout for smoke runs.
            result = subprocess.run(
                args, capture_output=True, text=True, timeout=900 if nor_deep else 180, check=False
            )
            if result.returncode:
                raise RuntimeError(f"TimedNor: {result.stderr.strip()}")
            nor_result = json.loads(result.stdout)
        if "stock," not in command(installer, "portable-check", input_file, package):
            raise RuntimeError("Stock state not recognized")
        command(installer, "portable-apply", input_file, package, work / "installed")
        applied = work / "installed/flash.bin"
        if applied.read_bytes() != localized:
            raise RuntimeError("Installation differs from generated composition")
        if "localized," not in command(installer, "portable-check", applied, package):
            raise RuntimeError("Localized state not recognized")
        command(installer, "portable-undo", applied, package, work / "restored")
        if (work / "restored/flash.bin").read_bytes() != stock:
            raise RuntimeError("Uninstallation differs from stock")
        # Simulate interrupted programming in every affected sector. Change
        # bootcode and storage to prove they survive recovery unchanged.
        interrupted = bytearray(stock)
        interrupted[0x20:0x24] = b"TEST"
        interrupted[OS_END : OS_END + 4] = b"DATA"
        for offset in profile["install_order"]:
            interrupted[offset : offset + SECTOR] = b"\xff" * SECTOR
            interrupted[offset : offset + 4] = b"\x00\x12\x34\x56"
        input_file.write_bytes(interrupted)
        if "recoverable," not in command(installer, "portable-check", input_file, package):
            raise RuntimeError("Interrupted state not recognized")
        for target, endpoint in (("stock", stock), ("localized", localized)):
            output = work / f"recovered-{target}"
            command(installer, f"portable-recover-{target}", input_file, package, output)
            expected = (
                bytes(interrupted[:OS_START])
                + endpoint[OS_START:OS_END]
                + bytes(interrupted[OS_END:])
            )
            if (output / "flash.bin").read_bytes() != expected:
                raise RuntimeError("Recovery differs or changed non-OS data")
        # An unrelated damaged OS sector must never be repaired implicitly.
        untouched = next(
            offset
            for offset in range(OS_START, OS_END, SECTOR)
            if offset not in profile["install_order"]
        )
        interrupted[untouched + 32] ^= 1
        input_file.write_bytes(interrupted)
        command(installer, "portable-recover-stock", input_file, package, work / "bad", reject=True)
        negative = 1
        if deep:
            input_file.write_bytes(stock)
            command(installer, "portable-undo", input_file, package, work / "bad", reject=True)
            command(installer, "portable-apply", applied, package, work / "bad", reject=True)
            for name, pos in (
                ("host-plan.bin", 0),
                ("host-plan.bin", 12),
                ("host-plan.bin", 188),
                ("ZH_PAGE.BIN", 16),
                ("ZH_CN.G1L", 1),
                ("ZH_MENU.G1N", 1),
            ):
                file = package / name
                initial = file.read_bytes()
                corrupt = bytearray(initial)
                corrupt[pos] ^= 0x80
                file.write_bytes(corrupt)
                command(installer, "portable-apply", input_file, package, work / "bad", reject=True)
                file.write_bytes(initial)
                negative += 1
            negative += 2
        if rom.read_bytes() != original:
            raise RuntimeError("Original input modified")
    return {
        "name": rom.name,
        "os_sha256": sha256(stock[OS_START:OS_END]),
        "localized_os_sha256": sha256(localized[OS_START:OS_END]),
        "header": stock[OS_START + 32 : OS_START + 42].decode("ascii"),
        "sectors": len(profile["install_order"]),
        "archive_bytes": len(files["ZH_PAGE.BIN"]),
        "install": True,
        "uninstall": True,
        "recover_stock": True,
        "recover_localized": True,
        "preserve_boot_storage": True,
        "rejected": negative,
        **({"timed_nor": nor_result} if nor_result is not None else {}),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installer", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--deep", action="store_true")
    parser.add_argument(
        "--nor", type=Path, help="Optional host-only Emu98 TimedNor test executable"
    )
    parser.add_argument(
        "--nor-deep",
        action="store_true",
        help="Cut at erase and first/middle/last program of each sector",
    )
    parser.add_argument("roms", nargs="+", type=Path)
    args = parser.parse_args()
    if args.nor_deep and args.nor is None:
        parser.error("--nor-deep requires --nor")
    nor = args.nor.resolve() if args.nor is not None else None
    results: list[dict[str, object]] = []
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        futures = {
            pool.submit(
                verify, args.installer.resolve(), rom.resolve(), args.deep, nor, args.nor_deep
            ): rom
            for rom in args.roms
        }
        for future in as_completed(futures):
            rom = futures[future]
            try:
                result = future.result()
                print("PASS", rom.name, result["sectors"], flush=True)
            except Exception as exc:
                result = {"name": rom.name, "error": str(exc)}
                print("FAIL", rom.name, exc, flush=True)
            results.append(result)
            args.out.write_text(
                json.dumps(sorted(results, key=lambda row: str(row["name"])), indent=2)
            )
    if any("error" in row for row in results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
