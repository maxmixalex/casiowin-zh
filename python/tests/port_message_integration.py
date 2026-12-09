# SPDX-License-Identifier: GPL-3.0-only
"""Opt-in 2.02 native message format QA, without any firmware modification."""

import argparse
import tempfile
from pathlib import Path

from casiowin_zh.legacy_messages import OS_END, build_ascii_probe
from casiowin_zh.native import sha256
from emu98_integration import keys, replay, require

# LCD frames captured from the original 2.02 renderer after selecting the ASCII
# probe. The RESET page is viewed only; no reset action is confirmed.
PROBE_GOLDENS = {
    "language": "13c45967b907317e3ef0de32040187ca22f7c0902bbf859fc76986f00ed2ca27",
    "system": "899341f7c8b91d0a84a5e3109e4fc16c5a2573067dd675bb980650a47ff06567",
    "reset": "1779195845238d71d6ae72ed602acebe9e24e1808393b49ff0e69ffe8fc1f45e",
}


def test_messages(emu: Path, rom: Path, work: Path) -> None:
    original = rom.read_bytes()
    require(len(original) == 0x400000, "QA requires a full local ROM")
    payload = build_ascii_probe(original)
    (work / "PROBE.G1L").write_bytes(payload)
    replay(
        emu,
        rom,
        work,
        ["wait 25000000", "status", "flash-save staged.bin"],
        ["--import", "PROBE.G1L", "--import-bfile"],
    )
    staged = work / "staged.bin"
    image = staged.read_bytes()
    require(image[:OS_END] == original[:OS_END], "Native import modified firmware")
    require(image[OS_END:].count(payload) == 1, "Probe not staged exactly once")
    system = keys(*(["DOWN"] * 3), *(["RIGHT"] * 3), "EXE")
    statuses = replay(
        emu,
        staged,
        work,
        [
            "wait 25000000",
            *system,
            "shot en-system.pbm",
            *keys("F5"),
            "shot en-reset.pbm",
            *keys("EXIT", "F3"),
            "shot en-language.pbm",
            "status",
            *keys(*(["DOWN"] * 5), "F1", "EXIT"),
            "shot probe-language.pbm",
            *keys("EXIT"),
            "shot probe-system.pbm",
            *keys("F5"),
            "shot probe-reset.pbm",
            "status",
            *keys("EXIT", "F3", "DOWN", "F1", "EXIT"),
            "shot back-language.pbm",
            *keys("EXIT"),
            "shot back-system.pbm",
            *keys("F5"),
            "shot back-reset.pbm",
            "status",
            "flash-save restored.bin",
        ],
    )
    require(bool(statuses), "No CPU status received")
    require(all(s["exceptions"] == 0 for s in statuses), "Unexpected CPU exception")
    for name, digest in PROBE_GOLDENS.items():
        en, probe, back = [
            (work / f"{lang}-{name}.pbm").read_bytes() for lang in ("en", "probe", "back")
        ]
        require(en == back, f"English fallback differs: {name}")
        require(en != probe and sha256(probe) == digest, f"Probe not rendered: {name}")
        print(f"PASS {name}: native messages rendered, English restored")
    require((work / "restored.bin").read_bytes() == image, "Language selection wrote Flash")
    require(rom.read_bytes() == original, "Original ROM changed")
    print("PASS native Bfile import, unchanged firmware and reversible language selection")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--out", type=Path, help="Optional new local evidence directory")
    args = parser.parse_args()
    if args.out is not None:
        args.out.mkdir()
        test_messages(args.emu98.resolve(), args.rom.resolve(), args.out.resolve())
    else:
        with tempfile.TemporaryDirectory(prefix="csw-port-message-") as directory:
            test_messages(args.emu98.resolve(), args.rom.resolve(), Path(directory))


if __name__ == "__main__":
    main()
