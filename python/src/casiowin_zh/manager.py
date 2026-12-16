# SPDX-License-Identifier: GPL-3.0-only
"""Prepare the four storage files locally for an exact, pinned Manager target."""

import argparse
import json
import tempfile
from pathlib import Path

from casiowin_zh.build import CHECKSUM, OS_END, OS_START, select_target
from casiowin_zh.catalog import load_object
from casiowin_zh.native import sha256
from casiowin_zh.packet import integer
from casiowin_zh.portable_package import build_package

RESOURCES = ("ZH_CN.G1L", "ZH_MENU.G1N", "ZH_PAGE.BIN")


def describe(rom: bytes, files: dict[str, bytes]) -> dict[str, object]:
    """Independently compare the payload with the fixed installer write policy."""
    policy = load_object(select_target(rom).profile)
    image = files["simulation.bin"]
    if (
        len(image) != len(rom)
        or image[:OS_START] != rom[:OS_START]
        or image[OS_END:] != rom[OS_END:]
    ):
        raise ValueError("Boot or storage changed")
    sector = integer(policy["sector_size"])
    boundary = integer(policy["protected_start"])
    order = policy["install_order"]
    if not isinstance(order, list) or len(order) != 5 or len(set(order)) != 5:
        raise ValueError("Unexpected write policy")
    changed = {
        n for n in range(OS_START, OS_END, sector) if image[n : n + sector] != rom[n : n + sector]
    }
    if (
        changed != set(order)
        or image[boundary:CHECKSUM] != rom[boundary:CHECKSUM]
        or image[CHECKSUM + 4 : OS_END] != rom[CHECKSUM + 4 : OS_END]
    ):
        raise ValueError("Installer write outside approved sectors")
    local = json.loads(files["host-profile.json"])
    for key in (
        "stock_firmware_sha256",
        "install_order",
        "uninstall_order",
        "sector_size",
        "checksum_offset",
    ):
        if local[key] != policy[key]:
            raise ValueError(f"Unexpected installer policy: {key}")
    for label, name in zip(
        ("language", "menu", "packed", "patch"), (*RESOURCES, "ZH_PATCH.BIN"), strict=True
    ):
        policy[label + "_size"] = len(files[name])
        policy[label + "_sha256"] = sha256(files[name])
    policy["range_count"] = int.from_bytes(files["ZH_PATCH.BIN"][8:12], "big")
    policy["patched_firmware_sha256"] = sha256(image[OS_START:OS_END])
    # Exclude boot, storage and individual device identifiers from public metadata.
    del policy["manifest_sha256"]
    policy["manifest_sha256"] = sha256(json.dumps(policy, sort_keys=True).encode())
    return policy


def prepare(rom: bytes, managers: Path, destination: Path) -> None:
    target = select_target(rom)
    profile = load_object(target.profile.with_name(target.name + "-manager.json"))
    addin = (managers / target.name / "ZHINST.G1A").read_bytes()
    if sha256(addin) != (managers / target.name / "SHA256").read_text(encoding="ascii").strip():
        raise ValueError("Damaged Manager add-in")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"Output already exists: {destination}")
    if any(
        str(profile[key]).encode("ascii") not in addin
        for key in (
            "stock_firmware_sha256",
            "patched_firmware_sha256",
            "language_sha256",
            "menu_sha256",
            "packed_sha256",
        )
    ):
        raise ValueError("Manager and target do not match")
    files = build_package(rom)
    if describe(rom, files) != profile:
        raise ValueError("Local files differ from the pinned Manager build")
    with tempfile.TemporaryDirectory(dir=destination.parent) as folder:
        temp = Path(folder) / "files"
        temp.mkdir()
        for name in RESOURCES:
            (temp / name).write_bytes(files[name])
        (temp / "ZHINST.G1A").write_bytes(addin)
        temp.rename(destination)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("-o", "--output", type=Path, default=Path("CASIOWIN-ZH"))
    parser.add_argument("--managers", type=Path, default=Path("managers"))
    args = parser.parse_args()
    try:
        if args.rom.stat().st_size != 4 * 1024 * 1024:
            raise ValueError("Expected a complete 4 MiB ROM backup")
        rom = args.rom.read_bytes()
        target = select_target(rom)
        print(f"{target.name} — preparing local resources…", flush=True)
        prepare(rom, args.managers, args.output)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(f"Ready: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
