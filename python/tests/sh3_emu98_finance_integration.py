# SPDX-License-Identifier: GPL-3.0-only
"""Opt-in native FINANCE navigation, using the SH4A-reviewed translations."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from casiowin_zh.catalog import object_dict
from casiowin_zh.native import sha256
from emu98_integration import replay, require
from sh3_emu98_language_integration import MODELS, press
from sh3_emu98_language_integration import verify as verify_language

ROUTES = (
    ("root1", ("MENU", "C")),
    ("simple", ("F1",)),
    ("compound", ("EXIT", "F2")),
    ("cash", ("EXIT", "F3")),
    ("amort", ("EXIT", "F4")),
    ("conversion", ("EXIT", "F5")),
    ("root2", ("EXIT", "F6")),
    ("cost", ("F1",)),
    ("days", ("EXIT", "F2")),
    ("depr", ("EXIT", "F3")),
    ("bond", ("EXIT", "F4")),
)


# Reviewed native SH3 LCD frames, never used to admit a firmware.
ZH_FINANCE_GOLDENS = {
    "root1": "5f3cf1eccbdd9ca7de2eca5aa12dbbb0f6818e81857a4ac1573c13ad54657c20",
    "simple": "959893c728596456afd19a831d010d48450b854fe9a02e0d171efb7c773055ba",
    "compound": "600171103973057d4e8deef0a1265410ecd85f7c8139701f5f48b6e39f8f4fe8",
    "cash": "7a215254162c21cb48432fddca56637c208677fc5898e02eed90ab0c05d46786",
    "amort": "08cf22aa5ff0b564ec3de0f0164ed5e72c1dce429f2249fb9bf8623a46e7806c",
    "conversion": "5292f1b3519df4102ce4fa4f1916c0d9060ffde6ef7d78718949d73c25e2e765",
    "root2": "1ddc5a82a689691dbfd7739a28bd92c775397cf79b88627df9014d44807cee2f",
    "cost": "52f5bccdf7342e536bfc621dfd3e9b9ce4dcff60976097a26082a40860656245",
    "days": "93560164b6e58dccf441e39a94ef56a84d5e06a5a002c67f6e28287837a24d1a",
    "depr": "e44a145906578d3f3375f93b7db1919446eece1564469265f547f3b5fbf02d86",
    "bond": "599d7c95c8c779ae50997c9376c2be22bb1da1d0c2991ef3447d3067181d4a6e",
}


def verify_finance(emu: Path, model: str, work: Path) -> dict[str, object]:
    choose = press(
        "MENU", "G", "F3", *(["DOWN"] * 5), "F1", "EXIT", "F6", "DOWN", "F1", "EXIT", "EXIT"
    )
    restore = press(
        "MENU", "G", "F3", "F6", "UP", "F1", "EXIT", "F6", *(["UP"] * 5), "F1", "EXIT", "EXIT"
    )
    for tag, image, setup in (
        ("stock", "staged.bin", []),
        ("en", "localized.bin", []),
        ("zh", "localized.bin", choose),
        ("back", "localized.bin", choose + restore),
    ):
        commands = ["wait 25000000", *setup]
        for name, route in ROUTES:
            commands.extend([*press(*route), f"frame finance-{tag}-{name}.raw", "status"])
        commands.append(f"flash-save finance-{tag}-final.bin")
        statuses = replay(emu, work / image, work, commands, ["--strict-mmio", "--model", model])
        require(len(statuses) >= len(ROUTES), "Missing FINANCE checkpoints")
        for s in statuses:
            require(s["exceptions"] == 0 and s["unknown_mmio"] == {}, "Native fault")
            nor = object_dict(s["nor"])
            require(nor["program_words"] == nor["sector_erases"] == 0, "Unexpected flash write")
        require(
            (work / f"finance-{tag}-final.bin").read_bytes() == (work / image).read_bytes(),
            "FINANCE replay changed flash",
        )
    digests = {}
    for name, _ in ROUTES:
        stock, en, zh, back = (
            (work / f"finance-{tag}-{name}.raw").read_bytes()
            for tag in ("stock", "en", "zh", "back")
        )
        require(all(len(f) == 1024 for f in (stock, en, zh, back)), "Invalid LCD")
        require(stock == en == back, f"English frame mismatch: {name}")
        require(stock[:128] != zh[:128], f"Expected localized title: {name}")
        if not name.startswith("root"):
            require(stock[128:896] == zh[128:896], f"Financial data changed: {name}")
        digests[name] = sha256(zh)
        require(digests[name] == ZH_FINANCE_GOLDENS[name], f"Chinese frame mismatch: {name}")
    return {
        "model": model,
        "pages": len(ROUTES),
        "chinese_frame_sha256": digests,
        "english_fallback": True,
        "financial_data_preserved": True,
        "flash_unchanged": True,
        "hardware_tested": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--model", choices=MODELS, required=True)
    parser.add_argument("--work", type=Path, help="Retain local disposable images and frames")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="csw-sh3-finance-") as folder:
        work = args.work.resolve() if args.work else Path(folder)
        if args.work:
            work.mkdir(parents=True, exist_ok=False)
        result = verify_language(args.emu98.resolve(), args.rom.resolve(), args.model, work)
        result.update(verify_finance(args.emu98.resolve(), args.model, work))
        print(json.dumps(result))


if __name__ == "__main__":
    main()
