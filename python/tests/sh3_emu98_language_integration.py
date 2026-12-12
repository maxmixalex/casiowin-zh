# SPDX-License-Identifier: GPL-3.0-only
"""Opt-in original SH3 language import/selection regression using Emu98 CLI.

Only use locally obtained archive prefixes without user storage. Never write
physical flash or export a modified firmware. No emulator patches are needed.
"""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from casiowin_zh.build import CHECKSUM, OS_END, OS_START, ROM_SIZE
from casiowin_zh.native import sha256
from casiowin_zh.portable_mini import build_mini_experiment
from casiowin_zh.porting import build_menu_only
from emu98_integration import replay, require
from portable_legacy_finance_integration import pixels

MODELS = ("fx-sh3-boot-experimental", "fx-sh3-slim-experimental", "fx-sh3-gii-experimental")
PAGES = ("system", "main", "stat", "test")
# Visually reviewed common LCD frames, not OS admission fingerprints.
ZH_GOLDENS = {
    "system": "7aab6f240c925fdbf77f0c59ec780a1e2345ad8a801d15b92bd81a8a666489cd",
    "main": "c59e16dd844663c42fba52ccc60d71ecb79effcc9c3e9c90c718c1c80d159603",
    "stat": "e73c555c503afc79111430fdadfaac5fb625022b8d35ed9a55e4f1a3d38fc443",
    "test": "087f7c2fe8f9eeec7c362f2b62daa971f46abde38452e3b5eb2c44fcb68b4a8e",
}


def press(*keys: str) -> list[str]:
    return [command for key in keys for command in (f"tap {key}", "wait 15000000")]


def pages(tag: str) -> list[str]:
    return [
        *press("MENU", "G"),
        f"frame {tag}-system.raw",
        *press("MENU"),
        f"frame {tag}-main.raw",
        *press("2"),
        f"frame {tag}-stat.raw",
        *press("F3"),
        f"frame {tag}-test.raw",
    ]


def verify(emu: Path, path: Path, model: str, work: Path) -> dict[str, object]:
    archive = path.read_bytes()
    require(len(archive) in (OS_END, 0x270000), "Expected an archive without user storage")
    require(
        int.from_bytes(archive[CHECKSUM : CHECKSUM + 4], "big")
        == sum(archive[OS_START:CHECKSUM]) & 0xFFFFFFFF,
        "Original OS checksum mismatch",
    )
    stock = archive.ljust(ROM_SIZE, b"\xff")
    result = build_mini_experiment(stock).render
    require(result.abi.architecture == "sh3", "Expected SH3")
    menu, _, _ = build_menu_only(stock)
    (work / "stock.bin").write_bytes(stock)
    resources = {"ZH_CN.G1L": result.language, "ZH_MENU.G1N": menu}
    for name, payload in resources.items():
        (work / name).write_bytes(payload)
    extra = ["--strict-mmio", "--model", model]

    def run(image: str, commands: list[str], options: list[str] | None = None) -> None:
        statuses = replay(
            emu, work / image, work, [*commands, "status"], [*extra, *(options or [])]
        )
        for status in statuses:
            require(status["exceptions"] == 0, "Native CPU exception")
            require(status["unknown_mmio"] == {}, "Unknown native MMIO")

    # On a blank archival image the original first-use flow must be completed
    # before Bfile_CreateEntry can allocate storage; do not bypass it.
    run("stock.bin", ["wait 25000000", *press("F6", "EXE", "MENU"), "flash-save clean.bin"])
    clean = (work / "clean.bin").read_bytes()
    require(clean[: len(archive)] == archive, "Initialization changed archive bytes")
    run(
        "clean.bin",
        ["wait 25000000", "flash-save staged.bin"],
        ["--import", "ZH_CN.G1L", "--import", "ZH_MENU.G1N"],
    )
    staged = (work / "staged.bin").read_bytes()
    require(staged[: len(archive)] == archive, "Resource staging changed archive bytes")
    run(
        "staged.bin",
        [f"storage-export {name} readback-{name}" for name in resources],
    )
    for name, payload in resources.items():
        require(
            (work / f"readback-{name}").read_bytes() == payload, "Cold resource readback differs"
        )

    # Compose only verified OS ranges into a disposable copy after native
    # import on the stock firmware. No storage-driver or admission bypass.
    localized = result.image[:OS_END] + staged[OS_END:]
    require(localized[:OS_START] == staged[:OS_START], "Bootcode changed")
    inverse = bytearray(localized)
    for offset, before, after in result.ranges:
        require(inverse[offset : offset + len(after)] == after, "Inverse source mismatch")
        inverse[offset : offset + len(before)] = before
    require(bytes(inverse) == staged, "Exact inverse failed")
    (work / "localized.bin").write_bytes(localized)

    run("staged.bin", ["wait 25000000", *pages("stock"), "flash-save stock-final.bin"])
    # The original SYSTEM > LANG menus select separate G1L and G1N languages.
    choose = press(
        "MENU", "G", "F3", *(["DOWN"] * 5), "F1", "EXIT", "F6", "DOWN", "F1", "EXIT", "EXIT"
    )
    restore = press(
        "MENU", "G", "F3", "F6", "UP", "F1", "EXIT", "F6", *(["UP"] * 5), "F1", "EXIT", "EXIT"
    )
    run(
        "localized.bin",
        [
            "wait 25000000",
            *pages("en"),
            *choose,
            *pages("zh"),
            *restore,
            *pages("back"),
            "flash-save localized-final.bin",
        ],
    )
    for page in PAGES:
        frames = [
            (work / f"{tag}-{page}.raw").read_bytes() for tag in ("stock", "en", "zh", "back")
        ]
        require(all(len(frame) == 1024 for frame in frames), f"Invalid LCD frame: {page}")
        require(frames[0] == frames[1] == frames[3], f"English fallback differs: {page}")
        require(sha256(frames[2]) == ZH_GOLDENS[page], f"Chinese LCD differs: {page}")
        if page in ("stat", "test"):
            # The SUB row label in the left gutter is also localized.
            # Compare the list data grid, excluding the gutter and soft keys.
            require(
                all(
                    frames[0][y * 16 + 2 : y * 16 + 16] == frames[2][y * 16 + 2 : y * 16 + 16]
                    for y in range(8, 56)
                ),
                f"STAT data region changed: {page}",
            )
    require((work / "stock-final.bin").read_bytes() == staged, "Stock replay wrote flash")
    require((work / "localized-final.bin").read_bytes() == localized, "Language replay wrote flash")
    basic = False
    reset_banner = False
    if model == "fx-sh3-slim-experimental":
        for tag, image, setup in (
            ("stock", "staged.bin", []),
            ("en", "localized.bin", []),
            ("zh", "localized.bin", choose),
            ("back", "localized.bin", choose + restore),
        ):
            run(
                image,
                [
                    "wait 25000000",
                    *setup,
                    *press("MENU", "G", "F5"),
                    f"frame reset-{tag}-1.raw",
                    *press("F6"),
                    f"frame reset-{tag}-2.raw",
                    f"flash-save reset-{tag}-final.bin",
                ],
            )
            require(
                (work / f"reset-{tag}-final.bin").read_bytes() == (work / image).read_bytes(),
                "Reset menu changed flash",
            )
        for reset_page in (1, 2):
            en, ported, zh, back = (
                (work / f"reset-{tag}-{reset_page}.raw").read_bytes()
                for tag in ("stock", "en", "zh", "back")
            )
            require(en == ported == back, "RESET English fallback differs")
            require(pixels(en, 0, 0, 30, 8) == pixels(zh, 0, 0, 30, 8), "Left stars changed")
            require(pixels(en, 96, 0, 30, 8) == pixels(zh, 94, 0, 30, 8), "Right stars changed")
        reset_banner = True
        # Exercise the extended token resource in the real Slim editor.
        # Separate fresh boots prevent previous program names or editor state
        # from making the token and calculation scenarios dependent.
        editor = press("MENU", "B", "F3", "1", "EXE", "2", "+", "3")
        for tag, image, setup in (("stock", "staged.bin", []), ("zh", "localized.bin", choose)):
            run(
                image,
                [
                    "wait 25000000",
                    *setup,
                    *editor,
                    f"frame {tag}-editor.raw",
                    *press("SHIFT", "VARS", "F1"),
                    f"frame {tag}-token-menu.raw",
                    *press("F1"),
                    f"frame {tag}-if-token.raw",
                ],
            )
            run(
                image,
                [
                    "wait 25000000",
                    *setup,
                    *editor,
                    *press("EXIT", "F1"),
                    f"frame {tag}-basic-result.raw",
                ],
            )
        stock_editor, zh_editor = (
            (work / f"{tag}-editor.raw").read_bytes() for tag in ("stock", "zh")
        )
        require(stock_editor[:896] == zh_editor[:896], "BASIC editor text changed")
        require(stock_editor[896:] != zh_editor[896:], "BASIC editor menu not localized")
        for page, golden in (
            ("token-menu", "4cfaf40b6f7ab1a2c86838b37ccfc6495deb33189303d6900e0ba38d138c28ba"),
            ("if-token", "fc4c35733ff41990075cf8c851bae411b27a38d28381843b17909c8dac061894"),
            ("basic-result", "c8dd5ebfce62464a041fd8ed24162d23e0cc6cc5d1a7e24d9dcefa39afe8eb0a"),
        ):
            stock_frame, zh_frame = (
                (work / f"{tag}-{page}.raw").read_bytes() for tag in ("stock", "zh")
            )
            require(
                stock_frame == zh_frame and sha256(zh_frame) == golden,
                f"BASIC token or result frame changed: {page}",
            )
        basic = True
    require(path.read_bytes() == archive, "Original archive changed")
    return {
        "model": model,
        "archive_sha256": sha256(archive),
        "native_resource_bytes": sum(map(len, resources.values())),
        "native_resource_readback": True,
        "native_language_selection": True,
        "english_fallback": True,
        "chinese_pages": list(PAGES),
        "chinese_frame_sha256": {
            page: sha256((work / f"zh-{page}.raw").read_bytes()) for page in PAGES
        },
        "flash_unchanged": True,
        "exact_inverse": True,
        "slim_basic_editor_and_result": basic,
        "slim_reset_banner": reset_banner,
        "hardware_tested": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--model", choices=MODELS, required=True)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="csw-sh3-language-") as folder:
        print(
            json.dumps(verify(args.emu98.resolve(), args.rom.resolve(), args.model, Path(folder)))
        )


if __name__ == "__main__":
    main()
