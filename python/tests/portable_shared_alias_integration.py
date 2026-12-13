# SPDX-License-Identifier: GPL-3.0-only
"""Opt-in native SH4A legacy/shared context regression on a disposable staged image.

Use a locally initialized stock ROM with ZH_CN.G1L and ZH_MENU.G1N transferred
through the original guest USB protocol. No hardware transport is involved.
"""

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

ROUTES = {
    "graph": ("5",),
    "window": ("5", "SHIFT", "F3"),
    "window-bottom": ("5", "SHIFT", "F3", *("DOWN",) * 9),
    "table": ("7",),
    "table-range": ("7", "F5"),
    "recur": ("8",),
    "recur-range": ("8", "F3", "F2", "F5"),
    "program": ("B",),
    "program-new": ("B", "F3"),
    "memory": ("F",),
    "memory-backup": ("F", "F4"),
    "link": ("E",),
    "link-send": ("E", "F1"),
    "stat": ("2", "F1", "F6"),
    "sheet": ("4", "F2", "F5"),
    "finance": ("C", "F2"),
}
# Visually checked LCD results for the early 02.02/02.03 regression fixtures.
# These are test oracles, never used for portable firmware admission.
GOLDENS = {
    "finance": "b6f89dc196417bedfafaf52217da918144890e9e38e9938e7fb1aa0dc275530f",
    "graph": "30b81e64fb59fdb712b7356907e55ab5701fb5da83cd99a7febd5f8750f99f17",
    "link-send": "7de331365bbd6dbe240364e7a56d61de0d3c1912080302223d102c8b397adf77",
    "link": "f2bdcbc3ce8e7c7484a90ec77ece07d0b942ab8a5d7ea57dbde096a1415e5a71",
    "memory-backup": "7093b451e009886c75d6396a559542a2a29594f303c8a3f153d6bd6ed84d99e2",
    "memory": "0a2a2001e67af55f274501523fe6cb432c4fcc41283d69d22e2eb55cd23decd0",
    "program-new": "062d9579762a26db256cecfbbd51a3341fc15ce8b49e4303e8fbce345921d3c3",
    "program": "4edac1b0a181cc9d5f9dd73fd937d009bfce87e26d5d1a15590c43aa17d2fbd8",
    "recur-range": "ebdde8fafcee0edeb3bedb899e2dd6e47dac2a358a64cc79f68f8fcbb1112c6a",
    "recur": "8df4d7d34f777a5403acde2adcceceb399937c6c815b9d85387c2f7fb2ff7aa8",
    "sheet": "609f05f0510060da1796922867d302cdad0e3b123c4209243713761e36e04a7a",
    "stat": "9742eb077c6e54c5258dcd87e48b272dcffd8ee34ea1d0acd362d3f195c9a014",
    "table-range": "71f346bbb29f8cbd636ef4dd59ba77e108432629c12d49bfc5c5ad8aa86a84a3",
    "table": "bcd591083b9b917c7f829572840dbaaac6257a218981908d2cd27abd1be85688",
    "window-bottom": "3b76c9b9345c877abe2cc47076e8780cbcdf75f760c0b0f322be35b4b63b06a5",
    "window": "940ac0d061f34b73b1b76899be5a6173e0437d06d9a5a97ac0e25bef1e89c781",
}
MODERN_BACKUP = "0bc44d44a37e319168ae7ac1ec5b03816431fcc44e933abd109766a3302616b7"

# The initialized legacy full ROM has different default numeric/backup data
# and native title pixel layouts from the archive-based modern fixture.
# Select a reviewed alternate frame only for its exact matching stock LCD.
LEGACY_GOLDENS = {
    "graph": (
        "60c175ca80cb5779eef6eae61ea5233bb8e36e23658b849dfda360016ba3da2b",
        "1e401c2489baa23025eab97034577a18349b1976968d3eca6a4be3aa699c3e3f",
    ),
    "table": (
        "d86feee999076645b4996ba709513c92d9dfb61186d691a0ef6177e0c4916391",
        "6d3733253a42bdb7c27c9c01f5cd28683a174f042d161eb41a2ccc90105068e4",
    ),
    "recur": (
        "d0d86c878c7911eb06dee26f99254d6fe0d564f69a6af936d9533c898fad4239",
        "974c34bfde1434327a80a4f0d1d8658168549615200f77f549105c7926f7c983",
    ),
    "window": (
        "cb2b823a394ee0468ba37fd3db5700ca9fb494106b8ddc6bb516b889dba4316a",
        "868f9f006a8d49fdbfce7e8275ff43b51b49272e7a28c374e0b5949bf26bb52f",
    ),
    "window-bottom": (
        "f4200ff9d4afb1916a237bac76b365c0823e615eac9e4c047cc3f97f385594a1",
        "0f63f6a7f56b3248b66e232ee07becf0cb34b6de03e85a7d3496f5505670f23c",
    ),
    "memory": (
        "b1871b8eef0e9825eb463b405958b5d094363319ca5a4838d04a42561745897a",
        "c21b0cd4925e02a8644482423f6894876ebb21c031fb59111e0adababe014902",
    ),
    "memory-backup": (
        "00ce067e53dbd38a6e255b78453ed837cafbd27cb22238ebeb11775d90057037",
        "c2ab58925c81411db48902071eaf303899362d744d6ddb70c212f35d9452e343",
    ),
}


# Native 2011.0801.1921 archive (blank storage initialized by the original
# OS). These stock-frame pairs account for the distinct graph list and
# default window/backup values, and the current mixed-script typography.
# They are test oracles, never firmware admission fingerprints.
ARCHIVE_GOLDENS = {
    "graph": (
        "77de724098487e86f4662127d1ab09b4224ed03a628b69c06d2fee01337c66a6",
        GOLDENS["graph"],
    ),
    "table": (
        "25282436fb3ed49f3cee2c195d00d3e93171410bc481696d6807f42ddb38faa8",
        GOLDENS["table"],
    ),
    "recur": (
        "6ce16559951ab84d78600f30fbf0898765077e6ac415f2ae635aa15d73611ede",
        GOLDENS["recur"],
    ),
    "window": (
        "55b9624ef80a2c777a91cee313f0bbd78d62be45c7cd218ede8650991d27909b",
        "205dc035df744a95571a13b00f60cc767f56ff358f0d5c8db5b631e8acd1faac",
    ),
    "window-bottom": (
        "561a5524c52dc7545c5d6c3d40281041ac0f2b99838eebd4683e448cd6b9440c",
        "60eb6ed9d89b87dc5236cb66247f233fa6769e52cdb85a7a119177b2d1c25a29",
    ),
    "memory": (
        "b1871b8eef0e9825eb463b405958b5d094363319ca5a4838d04a42561745897a",
        "37cd9d41a05075534e938e9b097dad8ed48e30e8e23e0a7e61e9b818a0390d52",
    ),
    "memory-backup": (
        "e86b6f0beb59273b76d28cb1121f35720cfef8f171d0d3a63e000661a5417d20",
        "4beea0672f9bf60be488ebb7b280e1809b838f4f9766694a58588ca86609ad86",
    ),
    "stat": (
        "08eb52b9481a7bf524e6ea373754a71c1152a3a17f9ef08bb514eeb1400a2b74",
        "651e0c7fd186cde4c895853888d49857ae7aa80e25f7d2a5730386b46dbed8e8",
    ),
}


def expected_frame(name: str, stock: bytes, legacy: bool) -> str:
    if legacy and name in ARCHIVE_GOLDENS:
        baseline, localized = ARCHIVE_GOLDENS[name]
        if sha256(stock) == baseline:
            return localized
    if legacy and name in LEGACY_GOLDENS:
        baseline, localized = LEGACY_GOLDENS[name]
        if sha256(stock) == baseline:
            return localized
        # Never let a different fixture pass on obsolete untranslated title
        # goldens; the reviewed native title result is required.
        if name in ("graph", "table", "recur"):
            return localized
    return MODERN_BACKUP if name == "memory-backup" and not legacy else GOLDENS[name]


def normalize_cursor(frame: bytes, name: str) -> bytes:
    if name != "program-new":
        return frame
    # The only observed variation is the exact blinking alpha indicator.
    off = bytes.fromhex("38002000200020002000200038000000")
    on = bytes.fromhex("384020a020e020a020a0211039b00000")
    glyph = b"".join(frame[y * 16 : y * 16 + 2] for y in range(8, 16))
    require(glyph in (off, on), "Unexpected program-name cursor")
    image = bytearray(frame)
    for row in range(8):
        image[(row + 8) * 16 : (row + 8) * 16 + 2] = off[2 * row : 2 * row + 2]
    return bytes(image)


def pages(tag: str) -> list[str]:
    commands = [f"snapshot-save {tag}.snap"]
    for name, route in ROUTES.items():
        commands.extend(
            [f"snapshot-load {tag}.snap", *keys(*route), f"frame {tag}-{name}.raw", "status"]
        )
    return [*commands, f"snapshot-load {tag}.snap"]


def verify(emu: Path, staged: Path, work: Path) -> dict[str, object]:
    original = staged.read_bytes()
    experiment = build_mini_experiment(original)
    result = experiment.render
    require(result.abi.architecture == "sh4a", "SH4A expected")
    menu, _, _ = build_menu_only(original)
    require(original[OS_END:].count(result.language) == 1, "Missing staged language")
    require(original[OS_END:].count(menu) == 1, "Missing staged menu")
    localized = result.image
    require(localized[:OS_START] == original[:OS_START], "Bootcode changed")
    require(localized[OS_END:] == original[OS_END:], "Storage changed")
    restored = bytearray(localized)
    for offset, before, after in result.ranges:
        require(restored[offset : offset + len(after)] == after, "Reverse source differs")
        restored[offset : offset + len(before)] = before
    require(bytes(restored) == original, "Reverse differs")
    (work / "localized.bin").write_bytes(localized)
    extra = ["--model", "gii-sh4a-experimental"]
    initial = ["usb-enable", "wait 25000000", *keys("MENU", "G", "MENU")]
    choose = keys("MENU", "G", "F3", *("DOWN",) * 5, "F1", "EXIT", "EXIT", "MENU")
    restore = keys("MENU", "G", "F3", *("UP",) * 5, "F1", "EXIT", "EXIT", "MENU")
    # Some legacy peripherals are not modeled in strict-MMIO mode. Check
    # CPU exceptions and require the same unknown address set as stock.
    stock = replay(
        emu, staged, work, [*initial, *pages("stock"), "flash-save stock-final.bin"], extra
    )
    port = replay(
        emu,
        work / "localized.bin",
        work,
        [
            *initial,
            *pages("en"),
            *choose,
            *pages("zh"),
            *restore,
            *pages("back"),
            "flash-save localized-final.bin",
        ],
        extra,
    )
    for s in [*stock, *port]:
        require(s["exceptions"] == 0, "Native CPU exception")
    stock_mmio = {address for s in stock for address in object_dict(s["unknown_mmio"])}
    port_mmio = {address for s in port for address in object_dict(s["unknown_mmio"])}
    require(port_mmio <= stock_mmio, f"New unknown MMIO addresses: {port_mmio - stock_mmio}")
    chinese = {}
    for name in ROUTES:
        frames = [
            normalize_cursor((work / f"{tag}-{name}.raw").read_bytes(), name)
            for tag in ("stock", "en", "zh", "back")
        ]
        require(frames[0] == frames[1] == frames[3], f"English fallback differs: {name}")
        expected = expected_frame(name, frames[0], result.abi.legacy)
        require(sha256(frames[2]) == expected, f"Chinese LCD differs: {name}")
        chinese[name] = expected
    require((work / "stock-final.bin").read_bytes() == original, "Stock replay wrote flash")
    require(
        (work / "localized-final.bin").read_bytes() == localized, "Localized replay wrote flash"
    )
    require(staged.read_bytes() == original, "Original image changed")
    return {
        "compat_rules": experiment.compat_context_rules,
        "pages": len(ROUTES),
        "english_fallback": True,
        "exact_inverse": True,
        "flash_unchanged": True,
        "unknown_mmio": sorted(stock_mmio),
        "chinese_frames": chinese,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--staged", type=Path, required=True)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="csw-sh4a-alias-") as folder:
        print(json.dumps(verify(args.emu98.resolve(), args.staged.resolve(), Path(folder))))


if __name__ == "__main__":
    main()
