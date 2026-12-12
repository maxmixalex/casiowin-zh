# SPDX-License-Identifier: GPL-3.0-only
"""Native financial calculations and three-step date entry in local SH3 ROMs."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from casiowin_zh.catalog import object_dict
from casiowin_zh.native import sha256
from casiowin_zh.porting import discover_tables, english_table, reviewed_menu_entries
from emu98_integration import replay, require
from sh3_emu98_finance_integration import pixel
from sh3_emu98_language_integration import MODELS, press
from sh3_emu98_language_integration import verify as verify_language

# Each group begins at a fresh boot. Cash flow uses an actual list of -1000,
# 600, 600, not seeded RAM or an artificial result screen. PBP must precede
# IRR because the native IRR operation replaces the interest rate.
ROUTES = {
    "tvm": (
        (
            "compound-fv",
            (
                "MENU",
                "C",
                "F2",
                "1",
                "2",
                "EXE",
                "5",
                "EXE",
                "1",
                "0",
                "0",
                "0",
                "EXE",
                "0",
                "EXE",
                "F5",
            ),
        ),
        ("compound-pv", ("EXIT", "F3")),
        ("amort-form", ("EXIT", "EXIT", "F4")),
        (
            "amort-bal",
            (
                "1",
                "EXE",
                "2",
                "EXE",
                "1",
                "2",
                "EXE",
                "5",
                "EXE",
                "1",
                "0",
                "0",
                "0",
                "EXE",
                "1",
                "0",
                "0",
                "EXE",
                "F1",
            ),
        ),
        ("amort-int", ("EXIT", "F2")),
        ("amort-prn", ("EXIT", "F3")),
        ("conversion-eff", ("EXIT", "EXIT", "F5", "1", "2", "EXE", "5", "EXE", "F1")),
        ("conversion-apr", ("EXIT", "F2")),
        (
            "depreciation-sl",
            (
                "EXIT",
                "EXIT",
                "F6",
                "F3",
                "5",
                "EXE",
                "2",
                "0",
                "EXE",
                "1",
                "0",
                "0",
                "0",
                "EXE",
                "1",
                "0",
                "0",
                "EXE",
                "1",
                "EXE",
                "1",
                "2",
                "EXE",
                "F1",
            ),
        ),
        ("depreciation-syd", ("EXIT", "F3")),
        ("depreciation-db", ("EXIT", "F4")),
        ("depreciation-fp-menu", ("EXIT", "F2")),
        ("depreciation-fp", ("F1",)),
    ),
    "cash": (
        (
            "cash-list",
            (
                "MENU",
                "2",
                "NEG",
                "1",
                "0",
                "0",
                "0",
                "EXE",
                "6",
                "0",
                "0",
                "EXE",
                "6",
                "0",
                "0",
                "EXE",
            ),
        ),
        ("cash-form", ("MENU", "C", "F3", "5", "EXE")),
        ("cash-npv", ("F1",)),
        ("cash-pbp", ("EXIT", "F3")),
        ("cash-nfv", ("EXIT", "F4")),
        ("cash-irr", ("EXIT", "F2")),
    ),
    "bond": (
        ("edit-month", ("MENU", "C", "F6", "F4", "DOWN", "1", "2")),
        ("edit-day", ("EXE", "3", "1")),
        ("edit-year", ("EXE", "1", "9", "9", "7")),
        ("bond-updated", ("EXE",)),
        ("bond-prc", ("1", "0", "0", "EXE", "5", "EXE", "0", "EXE", "4", "EXE", "F1")),
        ("bond-yld", ("EXIT", "F2")),
    ),
}


ZH_RESULT_GOLDENS = {
    "compound-fv": "47cc39850b00633f33f125dad9aa70f27580eff738e8ceb021194dbacc0bca5b",
    "compound-pv": "8d583d0a5b60c264beaea3a216d9c3c79af22026a23f8bc1cbc9b1a245115c4d",
    "amort-form": "9e08696cfbff6fbed3ee6f6f81a26aeb45e9551459a24642600fd9326a242dee",
    "amort-bal": "1da0378af005b94877946f25b365796502bc0dc1bdc03dc6144cbbaad00886c2",
    "amort-int": "d11b63bba1c1fa81eb76960715fb2ef4ab8b8c09ea6948ecbd4e9484cd081a0b",
    "amort-prn": "3c7d4e39d8bebe95451688ce9cc280ed0320acc976bf9c7f7bec0d61bf369a85",
    "conversion-eff": "fa47a236fe064d5013a064eab79f12dddcb7bbbb58f83aeb0f3bed76f05b1891",
    "conversion-apr": "24b271f8723ebfbeeb1269c2e030905facb6cb0c9a5adf0f2f07b066941b7fb0",
    "depreciation-sl": "5fbc88ca67b3f3d98c676c2783fcd6a9af0b7ee8652baa7db30632ad1ff50c2d",
    "depreciation-syd": "bbf5780535c5a0127f0a2ea1dd1e745cf8f9325040f90eabe297bc6152fcd84c",
    "depreciation-db": "dc8e8362f688418413faea3abce48817352bb6eb24c0e6e82790e2e23be697a6",
    "depreciation-fp-menu": "3858669bc11402186772fcf318dd09ec875072b1d3319205f3d19623004e12b8",
    "depreciation-fp": "34c0cbf2db522dfd69ac11d741b951e089bb0265b3ecda0fafd7ff2adfe337f1",
    "cash-list": "0c8cdbfe87f41acde355077979169fdd288e511b62288ee22d93cfe90741ab15",
    "cash-form": "6bb922a6034180106a31ec48aaef620d1a44f86b20fdc7e028db8079d92f4596",
    "cash-npv": "0f02792896e4f6f053594e952ec60610a0b8bb305c55fd97ed50ef61b23725e0",
    "cash-pbp": "0ade9842c142cbde0f06a81cca3e54102499844996c62026bffbb2fb60417a1d",
    "cash-nfv": "405d1fb22703dc843664b683d91f46e19623a4e0b11fc03c774cc82c776eed7d",
    "cash-irr": "76abbf28473ae09b95288f7e3f8fd286db2ed9dec0ad26736f65038b5b5388f7",
    "edit-month": "d0becc703e397e556c1f6fccab8c003dbb9a8a3e6d508cd73b8983207c54fff1",
    "edit-day": "a285d46b9f098e9030f57dfeb164f79168e3f73bf0d9616734692cf3141841b2",
    "edit-year": "8160d00be69717d73ca7313975f33e2dede8abfca0d28e852d174a397274652e",
    "bond-updated": "37bc69cade1fe01033739aa5d10dc2e940ce5714361ba9605a3b5d96541673ab",
    "bond-prc": "ce74dec89eaaa3756aef862fae8c769f5efd38e5f46ceb46df63182be6bd0fe7",
    "bond-yld": "a6caf3088db1df8b5481394df35f9723cc6386b61ea8a1d186b0b08a3f791f48",
}


# Only the newly reviewed F5 bitmap changes on the two bond result pages.
MEMO_GOLDENS = {
    "bond-prc": "6699e0dbb5a5a5ddf89325c31891eddc58ac8a0608e9dddf551f28d56b525ff5",
    "bond-yld": "9dbe398d54a43f1b18be751efb334e280799b1b5e51f930ad6eb12fc60b1df25",
}


def verify_frames(work: Path, scenario: str) -> dict[str, str]:
    table = english_table(discover_tables((work / "staged.bin").read_bytes()), "menu")
    has_memo = any(entry.index == 1054 for entry in reviewed_menu_entries(table))
    hashes = {}
    for name, _ in ROUTES[scenario]:
        stock, en, zh, back = (
            (work / f"{scenario}-{tag}-{name}.raw").read_bytes()
            for tag in ("stock", "en", "zh", "back")
        )
        require(all(len(f) == 1024 for f in (stock, en, zh, back)), "Invalid LCD")
        require(stock == en == back, f"English frame mismatch: {name}")
        require(stock != zh, f"Expected translated frame: {name}")
        for y in range(8, 56):
            for x in range(128):
                # The native STAT list's left gutter and bottom soft keys
                # can be localized. Its three numeric list entries must not.
                if name == "cash-list" and x < 16:
                    continue
                if name == "cash-form" and 16 <= y < 24 and x < 18:
                    continue
                if name == "bond-updated" and 8 <= y < 24 and 24 <= x < 126:
                    continue
                # The date-entry modal has its two message rows at y=8..22;
                # the bottom numeric field (M/D/Y, bounds, entered digits,
                # cursor), border, and rest of the form must remain native.
                if name.startswith("edit-") and (
                    (8 <= y < 15 and (12 <= x < 114 or x >= 118))
                    or (16 <= y < 23 and (66 <= x < 114 or x >= 118))
                ):
                    continue
                require(
                    pixel(stock, x, y) == pixel(zh, x, y),
                    f"Numeric/body pixel changed: {name} ({x},{y})",
                )
        if name == "bond-updated":
            for row in (1, 2):
                for before, after, width in ((60, 24, 24), (24, 56, 12), (42, 76, 12)):
                    require(
                        all(
                            pixel(stock, before + dx, y) == pixel(zh, after + dx, y)
                            for y in range(row * 8, row * 8 + 7)
                            for dx in range(width)
                        ),
                        "Bond date digits changed",
                    )
        hashes[name] = sha256(zh)
        expected = (
            MEMO_GOLDENS.get(name, ZH_RESULT_GOLDENS[name]) if has_memo else ZH_RESULT_GOLDENS[name]
        )
        require(hashes[name] == expected, f"Chinese frame mismatch: {name}")
    return hashes


def verify_results(
    emu: Path, model: str, work: Path, scenarios: tuple[str, ...] = tuple(ROUTES)
) -> dict[str, object]:
    choose = press(
        "MENU", "G", "F3", *(["DOWN"] * 5), "F1", "EXIT", "F6", "DOWN", "F1", "EXIT", "EXIT"
    )
    restore = press(
        "MENU", "G", "F3", "F6", "UP", "F1", "EXIT", "F6", *(["UP"] * 5), "F1", "EXIT", "EXIT"
    )
    digests = {}
    for scenario in scenarios:
        routes = ROUTES[scenario]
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
            require(len(statuses) >= len(routes), "Missing financial result checkpoints")
            for status in statuses:
                require(status["exceptions"] == 0 and status["unknown_mmio"] == {}, "Native fault")
                nor = object_dict(status["nor"])
                require(nor["program_words"] == nor["sector_erases"] == 0, "Unexpected flash write")
            require(
                (work / f"{scenario}-{tag}-final.bin").read_bytes() == (work / image).read_bytes(),
                "Financial replay changed flash",
            )
        digests.update(verify_frames(work, scenario))
    return {
        "model": model,
        "pages": len(digests),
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
    parser.add_argument("--scenario", action="append", choices=tuple(ROUTES))
    parser.add_argument("--work", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="csw-sh3-finance-results-") as folder:
        work = args.work.resolve() if args.work else Path(folder)
        if args.work:
            work.mkdir(parents=True, exist_ok=False)
        result = verify_language(args.emu98.resolve(), args.rom.resolve(), args.model, work)
        result.update(
            verify_results(args.emu98.resolve(), args.model, work, tuple(args.scenario or ROUTES))
        )
        print(json.dumps(result))


if __name__ == "__main__":
    main()
