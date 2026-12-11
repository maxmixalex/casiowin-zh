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


RESULT_ROUTES = (
    ("si", ("MENU", "C", "F1", "1", "0", "0", "EXE", "5", "EXE", "1", "0", "0", "0", "EXE", "F1")),
    ("sfv", ("EXIT", "F2")),
    ("margin", ("EXIT", "EXIT", "F6", "F1", "1", "0", "0", "EXE", "2", "0", "0", "EXE", "F3")),
    ("days-form", ("EXIT", "EXIT", "F2")),
    ("period", ("F1",)),
    ("date-plus", ("EXIT", "F2")),
    ("date-minus", ("EXIT", "F3")),
    ("bond-form", ("EXIT", "EXIT", "F4")),
    ("folder", ("EXIT", "MENU", "F", "F2", "F4")),
)


# Reviewed native SH3 LCD frames, never used to admit a firmware.
ZH_FINANCE_GOLDENS = {
    "root1": "5f3cf1eccbdd9ca7de2eca5aa12dbbb0f6818e81857a4ac1573c13ad54657c20",
    "simple": "959893c728596456afd19a831d010d48450b854fe9a02e0d171efb7c773055ba",
    "compound": "600171103973057d4e8deef0a1265410ecd85f7c8139701f5f48b6e39f8f4fe8",
    "cash": "a10c280eb278299034bb9928450d32e66427bc6d95e55b48623b41d11d57b386",
    "amort": "08cf22aa5ff0b564ec3de0f0164ed5e72c1dce429f2249fb9bf8623a46e7806c",
    "conversion": "5292f1b3519df4102ce4fa4f1916c0d9060ffde6ef7d78718949d73c25e2e765",
    "root2": "1ddc5a82a689691dbfd7739a28bd92c775397cf79b88627df9014d44807cee2f",
    "cost": "f47ca975404c245162244566dc1506545f5520286c510b8b4cf73777a97bb695",
    "days": "8bac3db99c903e05fd355823574a96517f8df1a36c89395633f1e97f8d196a4e",
    "depr": "e44a145906578d3f3375f93b7db1919446eece1564469265f547f3b5fbf02d86",
    "bond": "ee87429ed7db9e09ff4640c29ccb7fc2ada20f126011ffae4e43ba822244ae94",
}


ZH_RESULT_GOLDENS = {
    "si": "4c67854115f8cf03b4aa1e17a954f7dc2160753aa8717270fe31cc0e63201545",
    "sfv": "6ef81b648f2aa18980517f17b3474db01c38ba1382da3b49f3062ed56875a54f",
    "margin": "0fb57d052483614dbc51bd926d9596ed029474442c0eda5cb83ceb1387e8b7c8",
    "days-form": ZH_FINANCE_GOLDENS["days"],
    "period": "5e73f2719edd9615505d933db9523deb0947a85477037760227b0a2430f42efd",
    "date-plus": "8edbae7c2b9dcaa42be2d0861d9c3dec4cc903128fa6ad5ddd28ecae5ed4ba25",
    "date-minus": "68129a02ddeb723690f9a8c89521c23c504d4d71fa03f905d1388dd39bd1de37",
    "bond-form": ZH_FINANCE_GOLDENS["bond"],
    "folder": "6d2a1d7c176e6c0714d9d450e8ea6057752901be92199ab48964b9fd85ce5e8f",
}


def pixel(frame: bytes, x: int, y: int) -> bool:
    return bool(frame[y * 16 + x // 8] & (128 >> (x % 8)))


def verify_frames(work: Path, scenario: str, goldens: dict[str, str]) -> dict[str, str]:
    digests = {}
    for name, golden in goldens.items():
        stock, en, zh, back = (
            (work / f"{scenario}-{tag}-{name}.raw").read_bytes()
            for tag in ("stock", "en", "zh", "back")
        )
        require(all(len(f) == 1024 for f in (stock, en, zh, back)), "Invalid LCD")
        require(stock == en == back, f"English frame mismatch: {name}")
        require(stock[:128] != zh[:128], f"Expected localized title: {name}")
        date_rows = (
            (1, 2)
            if name in ("days", "bond", "days-form", "bond-form")
            else ((1,) if name in ("date-plus", "date-minus") else ())
        )
        field_rows = (
            (1, 2, 3)
            if name == "cost"
            else ((2,) if name == "cash" else ((1,) if name in ("si", "sfv", "margin") else ()))
        )
        for row in date_rows:
            # Check original digit glyphs after the native date reordering,
            # including the reverse-video selected input row.
            for before, after, width in ((60, 24, 24), (24, 56, 12), (42, 76, 12)):
                require(
                    all(
                        pixel(stock, before + dx, y) == pixel(zh, after + dx, y)
                        for y in range(row * 8, row * 8 + 7)
                        for dx in range(width)
                    ),
                    f"Date digit changed: {name}",
                )
        if not name.startswith("root"):
            for y in range(8, 56):
                for x in range(128):
                    if y // 8 in date_rows and 24 <= x < 126:
                        continue
                    if y // 8 in field_rows and x < 18:
                        continue
                    require(
                        pixel(stock, x, y) == pixel(zh, x, y),
                        f"Financial/input data changed: {name}",
                    )
        digests[name] = sha256(zh)
        require(digests[name] == golden, f"Chinese frame mismatch: {name}")
    return digests


def verify_finance(emu: Path, model: str, work: Path) -> dict[str, object]:
    choose = press(
        "MENU", "G", "F3", *(["DOWN"] * 5), "F1", "EXIT", "F6", "DOWN", "F1", "EXIT", "EXIT"
    )
    restore = press(
        "MENU", "G", "F3", "F6", "UP", "F1", "EXIT", "F6", *(["UP"] * 5), "F1", "EXIT", "EXIT"
    )
    digests = {}
    for scenario, routes, goldens in (
        ("finance", ROUTES, ZH_FINANCE_GOLDENS),
        ("results", RESULT_ROUTES, ZH_RESULT_GOLDENS),
    ):
        # Fresh boots keep input values independent between the menu and
        # actual computation/folder dialog routes.
        for tag, image, setup in (
            ("stock", "staged.bin", []),
            ("en", "localized.bin", []),
            ("zh", "localized.bin", choose),
            ("back", "localized.bin", choose + restore),
        ):
            commands = ["wait 25000000", *setup]
            for name, route in routes:
                commands.extend([*press(*route), f"frame {scenario}-{tag}-{name}.raw", "status"])
            commands.append(f"flash-save {scenario}-{tag}-final.bin")
            statuses = replay(
                emu, work / image, work, commands, ["--strict-mmio", "--model", model]
            )
            require(len(statuses) >= len(routes), "Missing FINANCE checkpoints")
            for status in statuses:
                require(status["exceptions"] == 0 and status["unknown_mmio"] == {}, "Native fault")
                nor = object_dict(status["nor"])
                require(nor["program_words"] == nor["sector_erases"] == 0, "Unexpected flash write")
            require(
                (work / f"{scenario}-{tag}-final.bin").read_bytes() == (work / image).read_bytes(),
                "FINANCE replay changed flash",
            )
        digests.update(verify_frames(work, scenario, goldens))
    return {
        "model": model,
        "pages": len(ROUTES) + len(RESULT_ROUTES),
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
