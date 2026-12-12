# SPDX-License-Identifier: GPL-3.0-only
"""Opt-in native legacy SH4A finance/date regression on a disposable staged ROM.

Stage both language resources via the original guest USB protocol first.
This is a permissive-MMIO replay, not physical or strict-MMIO qualification.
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

simple = ("C", "F1", "1", "0", "0", "EXE", "5", "EXE", "1", "0", "0", "0", "EXE")
root2 = ("C", "F6")
cost = (*root2, "F1")
days = (*root2, "F2")
bond = (*root2, "F4", "DOWN", "1", "2")
ROUTES = {
    "simple-form": ("C", "F1"),
    "simple-si": (*simple, "F1"),
    "simple-sfv": (*simple, "F2"),
    "cost": (*cost, "DOWN", "1", "0", "0", "EXE", "2", "0", "EXE", "F1"),
    "sale": (*cost, "8", "0", "EXE", "DOWN", "2", "0", "EXE", "F2"),
    "margin": (*cost, "1", "0", "0", "EXE", "2", "0", "0", "EXE", "F3"),
    "days-form": days,
    "period": (*days, "F1"),
    "date-plus": (*days, "F2"),
    "date-minus": (*days, "F3"),
    "month": bond,
    "day": (*bond, "EXE", "3", "1"),
    "year": (*bond, "EXE", "3", "1", "EXE", "1", "9", "9", "7"),
    "stat-test": ("2", "F3", "F1", "F1"),
    "stat-interval": ("2", "F4", "F1", "F1"),
    "stat-normal": ("2", "F5", "F1", "F1"),
    "math-error": ("1", "1", "/", "0", "EXE"),
    "syntax-error": ("1", "1", "+", "EXE"),
}


# Reviewed fixture LCD hashes, for regression only (not firmware admission).
GOLDENS = {
    "cost": "59e0ee2f6ee69269638e884f3a6dfd2a151721c3b705bdd3d3e5918cb5b5811f",
    "date-minus": "3cadf6b01540380bb15de224f7152cc90942cb9ddc8a7f3e98b8aa4bf4ccd9a1",
    "date-plus": "6abcc7da78c30d3b520c325a0cbf7625b085b11c994654672bbf8a2b48e6e443",
    "day": "bd15d2cbfbe7ab712d37139b14b3b2eac43273ea6ab8503a9821539a7328597a",
    "days-form": "993b8555674b4436583753f26545839031dd523e788573c7b9276742909cf80e",
    "margin": "d1f3d0c6a7e97a3a35fa8d231347ed1f50ead69cc2140a77a2d12c56b768ff80",
    "math-error": "add39af521d08149ce2b13a26fa7fd34ec88ffb59ce2fca6b3a5021963dbcc0f",
    "month": "976c35d47993a29a1fe03c0458f16e1290494712e9840a931134fe74718c43d4",
    "period": "5753b1f99744ad7904272caf1fcb698dbd08602aa146433ff9ed150a415b713e",
    "sale": "53e38d870190c91d622a6766cacad0082cbfe7799787189c93bf1d641a879879",
    "simple-form": "44fbbc2ef2278c55e8b1542c314329cbe0e664c35de1ac412ca9ab6f1f5bc642",
    "simple-sfv": "34de5452b4916e9961e1c81d3a4635156f9ceb3a5c4dd8644eeb21426dcb67fe",
    "simple-si": "c419b860dce04cbd064e348c81bf3c2407df6231c60178a540a9bb89a5396eec",
    "stat-interval": "775c47acf9c380facc83f7ed7e27f869a0fc241d9b43de4fbe17cb93b844bff7",
    "stat-normal": "b303f1146e4c276290b238d26d7aed19aaf5ba763c1beb15f5d1d038c9b922be",
    "stat-test": "edf91ebe25cfcb761f5defe29c0055d483e73df8aa9cbfac411ca28267098cff",
    "syntax-error": "3d3405a7155cc5b45731e94df1d3b3b8976e695fece2c9722a78a2748a7434a9",
    "year": "006f1d9d60008fce5cbf77a78caf438a2f85a455854177b69c725aedbd0c7422",
}


def normalize_cursor(frame: bytes, name: str) -> bytes:
    require(len(frame) == 1024, "Invalid LCD frame")
    if name != "month":
        return frame
    # Only the observed 2 x 7 pixel input cursor at (108, 32) is normalized.
    indices = [y * 16 + 13 for y in range(32, 39)]
    require(
        all(frame[i] & 12 == 0 for i in indices) or all(frame[i] & 12 == 12 for i in indices),
        "Unexpected month cursor",
    )
    result = bytearray(frame)
    for i in indices:
        result[i] &= 0xF3
    return bytes(result)


def pages(tag: str) -> list[str]:
    commands = [f"snapshot-save {tag}.snap"]
    for name, route in ROUTES.items():
        commands.extend(
            [f"snapshot-load {tag}.snap", *keys(*route), f"frame {tag}-{name}.raw", "status"]
        )
    return [*commands, f"snapshot-load {tag}.snap"]


def pixels(frame: bytes, x: int, y: int, width: int, height: int) -> tuple[int, ...]:
    return tuple(
        (frame[row * 16 + col // 8] >> (7 - col % 8)) & 1
        for row in range(y, y + height)
        for col in range(x, x + width)
    )


def verify(emu: Path, staged: Path, work: Path) -> dict[str, object]:
    original = staged.read_bytes()
    experiment = build_mini_experiment(original)
    result = experiment.render
    require(result.abi.architecture == "sh4a" and result.abi.legacy, "Legacy SH4A expected")
    menu, _, _ = build_menu_only(original)
    require(original[OS_END:].count(result.language) == 1, "Missing staged language")
    require(original[OS_END:].count(menu) == 1, "Missing staged menu")
    localized = result.image
    require(localized[:OS_START] == original[:OS_START], "Bootcode changed")
    require(localized[OS_END:] == original[OS_END:], "Storage changed")
    inverse = bytearray(localized)
    for offset, before, after in result.ranges:
        require(inverse[offset : offset + len(after)] == after, "Reverse source differs")
        inverse[offset : offset + len(before)] = before
    require(bytes(inverse) == original, "Reverse differs")
    (work / "localized.bin").write_bytes(localized)
    extra = ["--model", "gii-sh4a-experimental"]
    initial = ["wait 25000000", *keys("MENU", "G", "MENU")]
    choose = keys("MENU", "G", "F3", *("DOWN",) * 5, "F1", "EXIT", "EXIT", "MENU")
    restore = keys("MENU", "G", "F3", *("UP",) * 5, "F1", "EXIT", "EXIT", "MENU")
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
    for status in [*stock, *port]:
        require(status["exceptions"] == 0, "Native CPU exception")
    stock_mmio = {addr for status in stock for addr in object_dict(status["unknown_mmio"])}
    port_mmio = {addr for status in port for addr in object_dict(status["unknown_mmio"])}
    extra_mmio = port_mmio - stock_mmio
    # Report the unresolved legacy peripheral difference, never claim strict
    # MMIO equivalence. Any additional unknown address is a regression.
    require(extra_mmio <= {"a4d80000"}, f"Unexpected unknown MMIO: {extra_mmio}")
    checked = 0
    chinese = {}
    for name in ROUTES:
        a, b, c, d = [
            normalize_cursor((work / f"{tag}-{name}.raw").read_bytes(), name)
            for tag in ("stock", "en", "zh", "back")
        ]
        require(a == b == d, f"English fallback differs: {name}")
        require(sha256(c) == GOLDENS[name], f"Chinese LCD differs: {name}")
        if name in ("simple-si", "simple-sfv", "cost", "sale", "margin", "period"):
            require(
                pixels(a, 18, 8, 110, 8) == pixels(c, 18, 8, 110, 8),
                f"Result digits changed: {name}",
            )
            checked += 880
        if name in ("days-form", "date-plus", "date-minus"):
            # The original date digits are reused, only their order changes.
            for row in (8, 16) if name == "days-form" else (8,):
                for sx, dx, width in ((60, 24, 24), (24, 56, 12), (42, 76, 12)):
                    require(
                        pixels(a, sx, row, width, 7) == pixels(c, dx, row, width, 7),
                        f"Date digit changed: {name}",
                    )
                    checked += width * 7
        chinese[name] = sha256(c)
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
        "numeric_pixels": checked,
        "stock_unknown_mmio": sorted(stock_mmio),
        "additional_unknown_mmio": sorted(extra_mmio),
        "strict_mmio": False,
        "chinese_frames": chinese,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--staged", type=Path, required=True)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="csw-legacy-finance-") as folder:
        print(json.dumps(verify(args.emu98.resolve(), args.staged.resolve(), Path(folder))))


if __name__ == "__main__":
    main()
