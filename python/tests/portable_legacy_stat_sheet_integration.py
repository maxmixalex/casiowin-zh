# SPDX-License-Identifier: GPL-3.0-only
"""Native 02.02 STAT and SSHT replay, with both Chinese resources selected."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from casiowin_zh.build import OS_END, OS_START
from casiowin_zh.catalog import object_dict
from casiowin_zh.native import sha256
from casiowin_zh.portable_mini import build_mini_experiment
from casiowin_zh.porting import build_menu_only
from emu98_integration import keys, replay, require
from sh3_emu98_chart_solver_integration import SCENARIOS as CHARTS
from sh3_emu98_sheet_integration import ROUTES as SEQUENCE

STAT_DATA = ("MENU", "2", "1", "EXE", "2", "EXE", "3", "EXE", "4", "EXE", "5", "EXE")
TWO_LISTS = (
    *STAT_DATA,
    *("UP",) * 5,
    "RIGHT",
    "2",
    "EXE",
    "4",
    "EXE",
    "6",
    "EXE",
    "8",
    "EXE",
    "1",
    "0",
    "EXE",
)
ROUTES = {
    "onevar": (
        ("data", STAT_DATA),
        ("calc", ("F2",)),
        ("result", ("F1",)),
        ("down", ("DOWN",) * 5),
    ),
    "linear": (("data", TWO_LISTS), ("calc", ("F2",)), ("two", ("F2",)), ("down", ("DOWN",) * 6)),
    "graph-reg": (
        ("data", TWO_LISTS),
        ("graph", ("F1", "F1")),
        ("calc", ("F1",)),
        ("reg", ("F3",)),
    ),
    "stat-set": (
        ("stat", ("MENU", "2", "F2", "F6")),
        *((f"down{i}", ("DOWN",)) for i in range(1, 5)),
    ),
    "sequence": SEQUENCE,
    "pie": CHARTS["pie"],
    "bar": CHARTS["bar"],
}

# Exact reviewed Chinese LCDs from actual native calculation, no synthetic text.
GOLDENS: dict[str, str] = {
    "onevar-data": "38495d90112079ec7b689dcb96ca6e0b935533ce1d80d365d522900c73abda03",
    "onevar-calc": "011acb556749ba59773f4b2e26b3d6a87a620d90045539d873675fbf720b9875",
    "onevar-result": "bac2893ee132d6db9e7485dedbd7a40677806abe947dac094631ed1862fed777",
    "onevar-down": "56172ed8d4dc3092f10d9526a5323377f7af557d41c7bc8d222fe08721c812dc",
    "linear-data": "2ee618f66a574b925e5b035911b5842becbc1bc7b48220a1af1ae4b850fe039f",
    "linear-calc": "f9b48da9b6b12c13e7d33966cb09fd199fd6346f310d10448a5b5e8a005d0f8c",
    "linear-two": "38f80f0b705ec7acd05377cbbceb186f48c3bc29d3b5f8f52c096cab110cfa8b",
    "linear-down": "694b6ff8daccc45426c2079d376d5ce4bf7c1a85f8ab170d9880ca905ef90026",
    "graph-reg-data": "2ee618f66a574b925e5b035911b5842becbc1bc7b48220a1af1ae4b850fe039f",
    "graph-reg-graph": "06bd0acfa24439c821d5e2c0de8e04541c33883b342734d35954da2d78865e2d",
    "graph-reg-calc": "ae1c28f5940c2c066ca01659160abf46328bbaa19e93b191a62c376e14ca15ce",
    "graph-reg-reg": "31cfb42fb4ff657c7308ce38f5f8c1e84cd6234e53083bf8e4a40e9908d0fe20",
    "stat-set-stat": "45e2abd2021f92b82c0b559540c28f0838ec720ba2681491022c5027bcfa9780",
    "stat-set-down1": "73a6f3e6640f2d5f40c19ce129d0a3998d24ac680517d7ae0b6a12090b29d889",
    "stat-set-down2": "362a2585fb8dd3a57fe16289ead45d55d186c188b622becac10320e78986bb47",
    "stat-set-down3": "b958ac70e00f3084edb033e2453bc37db68e9f0ea374018d6d0592e86f548180",
    "stat-set-down4": "efa87981aabe18fadab558b0d2c91998893283b47167c018c366b14da5a30fe0",
    "sequence-sequence": "873f0cb50428aa967e20c806c94aae7a27b70e266cd0522c220f9163363b7103",
    "sequence-expr": "710ca8229a86bd012e0c72d1df04508a0bcb0336dd550c4b25a7d1f611f3288c",
    "sequence-var": "1e71c70c593ceec6eaec48ce1de63734b2f7138eb2f9b234500c6a2050901199",
    "sequence-start": "980a58cd745111e346b1bdf7f1186b4df5fd25145224a7bc7b0180befe996805",
    "sequence-end": "fb28ccbec9d63a272df5bf0c461f70de8ed1bad56b1002669d08f76bc70ded14",
    "sequence-increment": "b8dab69d40508a765309a7445759d9c5093352a51c02bf4d10abec92f1b88a84",
    "sequence-filled": "c09c8013afc1a75439632f9f45fe6dbfa3c73005cee503f4623c92414dde68ef",
    "sequence-root": "24b0f5ada83ede1d2f4759fd8a1b830a2c81b8cf7caab44ff5c0319161ad46d9",
    "sequence-statset": "6537a5ed19323f4ef5bb269ef6ca384bc13094baed7e6b6205f4c09ef0123ecd",
    "sequence-freq": "370ffb413f4e3dcf74358909a67ede137ee73a3e5424401d703890dadff2bc59",
    "sequence-x2": "1c9feb895b24dd528c33cda056f81fe1ce2af881e4e2431ef4016b8b04bafb66",
    "sequence-y2": "da0471502c9b0c316d60523dab81d24803c2881970f88204593d59810563efdf",
    "sequence-freq2": "19f55fb18b9fc692de95c0e918242aa9d43b1a344dd1658f9c70bee50e9f0a35",
    "sequence-return": "d24aaba52dd350f4bc91c4c295691eac6c030b0d4443561f18ffdaaf279644ed",
    "sequence-onevar": "bac2893ee132d6db9e7485dedbd7a40677806abe947dac094631ed1862fed777",
    "pie-type": "51e4ab1fb5c75c087354dc4f141c6791f51ddf4e8030869945b33d6aa82a4468",
    "pie-category": "b54b77a2ad0b7578d67a6173588340fee7509d8dea74058d9dead96414e7e6b8",
    "pie-data": "f5c0d29e585746a3692d49af71e35ff8e0ba1f673e6ea736857d8ed6de071134",
    "pie-display": "038a5af63fda9dcb1245789bc877d700079e0411702ccb65d9746a57c4a84abf",
    "pie-value": "129d0c668e900fb134ba1e00a3416a1ebf1553d26c89c6ca446c3e00271e0848",
    "pie-percent": "038a5af63fda9dcb1245789bc877d700079e0411702ccb65d9746a57c4a84abf",
    "pie-store": "46830f9b52dea7e59746542bfb01be4a9bcd276bdd63397977ab60399a7fb683",
    "pie-draw": "03c71cd9b86de2aa2e29e1a53b225433e538ca52f26e17e1b66b62369903ccd9",
    "bar-type": "77443a10ca06b987e0682b4ab3c143c934d0a1e6890fa435f0eacb350e2614eb",
    "bar-category": "0c3cc8b0bdef9b9fb0897a26c409601ff1d3e10fa653742e295d6880cee49c1a",
    "bar-data1": "ee8c578edbd27f06d4228f13f90554c8a1f3cc1f0200877e93094ba6c77cfaa0",
    "bar-data2": "67fd331a73b20ac002c960e57e0bee4d5ce30301294bfe8aee5e46c276d29d44",
    "bar-data3": "ef8a41bd79c247150e83c64391121906b80efeff4e7460ee108dbaede6e7d994",
    "bar-style": "ff68626a71f2ec3f3582b41a960c1b749f3f548fd5dfc38b39480c64349a97bc",
    "bar-horizontal": "03e4be1b6c2636ea3163d826d4d09a0dff6d17fec2e466611ecb7a072ef7b2a9",
    "bar-vertical": "ff68626a71f2ec3f3582b41a960c1b749f3f548fd5dfc38b39480c64349a97bc",
    "bar-draw": "36d83a22a2129a0361214711e3befd0946e2e266322135c1875e19d858cfb851",
}

# Translation fields are native row widths, not entire numeric/result pages.
RESULTS = {
    "onevar-result",
    "onevar-down",
    "linear-two",
    "linear-down",
    "graph-reg-reg",
    "sequence-onevar",
}
UNCHANGED_BODIES = {
    "onevar-data",
    "onevar-calc",
    "linear-data",
    "linear-calc",
    "graph-reg-data",
    "graph-reg-graph",
    "graph-reg-calc",
    "sequence-filled",
    "sequence-root",
    "sequence-return",
    "pie-draw",
    "bar-draw",
}


def verify(emu: Path, staged: Path, work: Path) -> dict[str, object]:
    original = staged.read_bytes()
    experiment = build_mini_experiment(original)
    result = experiment.render
    require(result.abi.architecture == "sh4a" and result.abi.legacy, "Legacy SH4A expected")
    menu, _, _ = build_menu_only(original)
    require(original[OS_END:].count(result.language) == 1, "Missing staged G1L")
    require(original[OS_END:].count(menu) == 1, "Missing staged G1N")
    require(result.image[:OS_START] == original[:OS_START], "Bootcode changed")
    require(result.image[OS_END:] == original[OS_END:], "Storage changed")
    inverse = bytearray(result.image)
    for offset, before, after in result.ranges:
        require(inverse[offset : offset + len(after)] == after, "Reverse source differs")
        inverse[offset : offset + len(before)] = before
    require(bytes(inverse) == original, "Exact inverse failed")
    localized = work / "localized.bin"
    localized.write_bytes(result.image)
    choose = keys(
        "MENU",
        "G",
        "F3",
        *("DOWN",) * 5,
        "F1",
        "EXIT",
        "EXIT",
        "MENU",
        "G",
        "F3",
        "F6",
        "DOWN",
        "F1",
        "EXIT",
        "EXIT",
        "MENU",
    )
    restore = keys(
        "MENU",
        "G",
        "F3",
        "F6",
        "UP",
        "F1",
        "EXIT",
        "F6",
        *("UP",) * 5,
        "F1",
        "EXIT",
        "EXIT",
        "MENU",
    )
    initial = ["usb-enable", "wait 25000000", *keys("MENU", "G", "MENU")]
    mmio: dict[str, set[str]] = {}
    for tag, rom, setup in (
        ("stock", staged, []),
        ("en", localized, []),
        ("zh", localized, choose),
        ("back", localized, choose + restore),
    ):
        commands = [*initial, *setup, f"snapshot-save {tag}.snap"]
        for scenario, rows in ROUTES.items():
            commands.append(f"snapshot-load {tag}.snap")
            for i, (name, route) in enumerate(rows):
                commands.extend(
                    [
                        *keys(*(route[1:] if i == 0 and route[0] == "MENU" else route)),
                        f"frame {tag}-{scenario}-{name}.raw",
                        "status",
                    ]
                )
            commands.append(f"flash-save {tag}-{scenario}.bin")
        statuses = replay(emu, rom, work, commands, ["--model", "gii-sh4a-experimental"])
        require(all(s["exceptions"] == 0 for s in statuses), "CPU exception")
        mmio[tag] = {addr for s in statuses for addr in object_dict(s["unknown_mmio"])}
        require(mmio[tag] <= mmio["stock"], f"New unknown MMIO: {tag}")
        for scenario in ROUTES:
            final = (work / f"{tag}-{scenario}.bin").read_bytes()
            require(final[:OS_END] == rom.read_bytes()[:OS_END], "Boot/OS changed")
            require(
                final[OS_END:] == (work / f"stock-{scenario}.bin").read_bytes()[OS_END:],
                f"Storage differs: {scenario}/{tag}",
            )
    checked = 0
    frames = {}
    for scenario, rows in ROUTES.items():
        for name, _ in rows:
            key = f"{scenario}-{name}"
            stock, en, zh, back = (
                (work / f"{tag}-{key}.raw").read_bytes() for tag in ("stock", "en", "zh", "back")
            )
            require(stock == en == back, f"English fallback differs: {key}")
            if key in RESULTS:
                require(stock[:128] != zh[:128], f"Untranslated result title: {key}")
                require(stock[128:896] == zh[128:896], f"Result data changed: {key}")
                checked += 768 * 8
            elif key in UNCHANGED_BODIES:
                require(stock[:896] == zh[:896], f"Native data changed: {key}")
                checked += 896 * 8
            else:
                require(stock[:896] != zh[:896], f"Untranslated settings: {key}")
            frames[key] = sha256(zh)
            require(frames[key] == GOLDENS[key], f"Chinese LCD differs: {key}")
    require(staged.read_bytes() == original, "Original image changed")
    return {
        "compat_rules": experiment.compat_context_rules,
        "pages": len(frames),
        "nontranslation_pixels": checked,
        "storage_identical": True,
        "exact_inverse": True,
        "unknown_mmio": sorted(mmio["stock"]),
        "strict_mmio": False,
        "frames": frames,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--staged", type=Path, required=True)
    parser.add_argument("--work", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="csw-legacy-stat-sheet-") as folder:
        work = args.work.resolve() if args.work else Path(folder)
        if args.work:
            work.mkdir(parents=True, exist_ok=False)
        print(json.dumps(verify(args.emu98.resolve(), args.staged.resolve(), work)))


if __name__ == "__main__":
    main()
