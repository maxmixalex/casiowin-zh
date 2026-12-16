# SPDX-License-Identifier: GPL-3.0-only
"""Assemble an offline distribution from two local fxSDK builds, without ROMs."""

import argparse
import hashlib
import json
import subprocess
import tomllib
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "python/src/casiowin_zh"
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]


def assemble(builds: Path, output: Path) -> None:
    targets = sorted((PACKAGE / "data/targets").glob("*-manager.json"))
    if len(targets) != 2:
        raise ValueError("Expected two pinned Manager targets")
    files = {}
    for path in targets:
        profile = json.loads(path.read_bytes())
        name = path.name.removesuffix("-manager.json")
        directory = builds / name
        cache = (directory / "CMakeCache.txt").read_text(encoding="utf-8")
        if f"PROFILE_FILE:FILEPATH={path.as_posix()}\n" not in cache:
            raise ValueError(f"Unexpected CMake profile for {name}")
        binary = (directory / "ZHINST.G1A").read_bytes()
        if bytes(b ^ 255 for b in binary[:8]) != b"USBPower" or any(
            profile[key].encode("ascii") not in binary
            for key in (
                "stock_firmware_sha256",
                "patched_firmware_sha256",
                "language_sha256",
                "menu_sha256",
                "packed_sha256",
            )
        ):
            raise ValueError(f"Unexpected binary for {name}")
        files[f"managers/{name}/ZHINST.G1A"] = binary
        files[f"managers/{name}/SHA256"] = (hashlib.sha256(binary).hexdigest() + "\n").encode()
    for path in [*PACKAGE.glob("*.py"), *(PACKAGE / "data").rglob("*")]:
        if path.is_file() and path.suffix in {".py", ".tsv", ".json"}:
            files[path.relative_to(PACKAGE.parent).as_posix()] = path.read_bytes()
    for path in [
        ROOT / "LICENSE",
        ROOT / "README.md",
        ROOT / "README.zh-CN.md",
        ROOT / "docs/build.md",
        ROOT / "docs/portable-workflows-20261216.json",
        ROOT / "docs/manager-0.36.0-rc1.json",
        *sorted((ROOT / "licenses").glob("*.txt")),
        *sorted((ROOT / "assets").glob("*.png")),
        ROOT / "assets/install.gif",
    ]:
        files[path.relative_to(ROOT).as_posix()] = path.read_bytes()
    files["prepare.py"] = (ROOT / "tools/prepare.py").read_bytes()
    files["prepare.cmd"] = (
        (ROOT / "tools/prepare.cmd").read_text(encoding="utf-8").replace("\n", "\r\n").encode()
    )
    # Include matching build scripts and sources alongside the binaries.
    sources = [
        "CMakeLists.txt",
        "installer",
        "python",
        "pyproject.toml",
        "poetry.lock",
        "LICENSE",
        "licenses",
        "tools",
        "docs",
        "assets",
        "README.md",
        "README.zh-CN.md",
        ".github/workflows/ci.yml",
    ]
    subprocess.run(
        ["git", "diff", "--exit-code", "HEAD", "--", *sources],
        cwd=ROOT,
        check=True,
        stdout=subprocess.DEVNULL,
    )
    files["source.zip"] = subprocess.check_output(
        ["git", "archive", "--format=zip", "HEAD", "--", *sources], cwd=ROOT
    )
    files["SHA256SUMS"] = "".join(
        f"{hashlib.sha256(data).hexdigest()}  {file}\n" for file, data in sorted(files.items())
    ).encode()
    with ZipFile(output, "x", compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for file, data in sorted(files.items()):
            archive.writestr(f"CASIOWIN-ZH-{VERSION}/{file}", data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("builds", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    assemble(args.builds, args.output)
