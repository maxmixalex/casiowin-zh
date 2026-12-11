# SPDX-License-Identifier: GPL-3.0-only
"""Opt-in SH3 program and directory UI replay on disposable native resources."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from casiowin_zh.build import OS_END
from casiowin_zh.catalog import object_dict
from casiowin_zh.native import sha256
from emu98_integration import replay, require
from sh3_emu98_language_integration import MODELS, press
from sh3_emu98_language_integration import verify as verify_language

ROUTES = (
    ("main-memory", ("MENU", "F", "F1")),
    ("storage-memory", ("EXIT", "F2")),
    ("storage-search", ("F3",)),
    ("program-empty", ("EXIT", "MENU", "B")),
    ("program-new", ("F3",)),
    ("program-editor", ("1", "EXE", "2", "+", "3")),
    ("program-list", ("EXIT",)),
    ("program-delete", ("F4",)),
    ("program-delete-all", ("F6", "F5")),
    ("program-search", ("F6", "F6", "F1")),
    ("program-rename", ("EXIT", "F6", "F2")),
    ("program-retained", ("EXIT",)),
    ("program-result", ("F1",)),
)

# Reviewed LCD hashes are populated from the real native replay, not used
# as firmware admission fingerprints.
ZH_PROGRAM_GOLDENS = {
    "main-memory": "2e9d0a498ee409849ced5c07c75d9ec2fd853fbf54486ddaf54682b0c15d397a",
    "storage-search": "c2916a849f97b808ba53136e27d89f9102784a69340035336f8f27e9e1b70398",
    "program-empty": "6d437ec0381e8318fb0cbc83778f7cb98bca8d48e5fd253ec9e3385f9016d142",
    "program-new": "1bbc53ce884682b8f2e1ce0c527290c35572308e725270b35ee5e86723a0e566",
    "program-editor": "90b7c1c89e346624180490adb403e13589652a7f50128e34f6b72da01b19c64d",
    "program-list": "7dda23e42acfba81d2f42610507512a8dd8552ec36304a3d0e0c3077529571a8",
    "program-delete": "792df363c3b1b0175241274be213e9826acb08f5fd0019d32d825e67e958c63d",
    "program-delete-all": "531da2c41393d08bc26c6436e40416c97c432d84f4db68d26e8a52ccba6f4a00",
    "program-search": "3d9314b3d80e8d850d49cd29525377829016b1134d27d00a6c2f339ba2f8a597",
    "program-rename": "1ec2bb6467855d46505cabcb37b195f603b209e91bef09542b408af621fd49a7",
    "program-retained": "7dda23e42acfba81d2f42610507512a8dd8552ec36304a3d0e0c3077529571a8",
    "program-result": "c8dd5ebfce62464a041fd8ed24162d23e0cc6cc5d1a7e24d9dcefa39afe8eb0a",
}


def editor_cursor_on(frame: bytes) -> bytes:
    # The reviewed 2+3 fixture has a 2x7 cursor at x=18,y=8. Slim can
    # sample the off phase after restoring English. Accept only a uniform
    # on/off cursor and leave every other pixel (including the token) exact.
    indices = [y * 16 + 2 for y in range(8, 15)]
    phases = {frame[i] & 0x30 for i in indices}
    require(phases in ({0}, {0x30}), "Unexpected BASIC editor cursor pixels")
    normalized = bytearray(frame)
    for i in indices:
        normalized[i] |= 0x30
    return bytes(normalized)


def verify_program(emu: Path, model: str, work: Path) -> dict[str, object]:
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
            commands.extend([*press(*route), f"frame program-{tag}-{name}.raw", "status"])
        commands.append(f"flash-save program-{tag}-final.bin")
        statuses = replay(emu, work / image, work, commands, ["--strict-mmio", "--model", model])
        require(len(statuses) >= len(ROUTES), "Missing program checkpoints")
        for status in statuses:
            require(status["exceptions"] == 0 and status["unknown_mmio"] == {}, "Native fault")
            nor = object_dict(status["nor"])
            require(nor["program_words"] == nor["sector_erases"] == 0, "Unexpected flash write")
        require(
            (work / f"program-{tag}-final.bin").read_bytes() == (work / image).read_bytes(),
            "Program replay changed flash",
        )
    digests = {}
    for name, _ in ROUTES:
        stock, en, zh, back = (
            (work / f"program-{tag}-{name}.raw").read_bytes()
            for tag in ("stock", "en", "zh", "back")
        )
        require(all(len(frame) == 1024 for frame in (stock, en, zh, back)), "Invalid LCD")
        if name == "program-editor":
            stock, en, zh, back = map(editor_cursor_on, (stock, en, zh, back))
        require(stock == en == back, f"English mismatch: {name}")
        if name == "program-result":
            require(stock == zh, "BASIC calculation result changed")
        elif name == "program-editor":
            require(stock[:896] == zh[:896], "BASIC token display changed")
            require(stock[896:] != zh[896:], "BASIC menu not localized")
        else:
            require(stock[:896] != zh[:896], f"Expected body localization: {name}")
        if name in ("main-memory", "storage-memory", "program-list", "program-retained"):
            require(stock[128:768] == zh[128:768], f"File/program rows changed: {name}")
        if name in ("storage-search", "program-new", "program-search", "program-rename"):
            require(stock[128:896] == zh[128:896], f"Native input field changed: {name}")
        if name == "storage-memory":
            require(
                sha256(zh[:128])
                == "ff7ccf3f89101650523d38b6d46dce146af64f0339ef348c8a9a4531e62dbc0c",
                "Chinese storage-directory title mismatch",
            )
        digests[name] = sha256(zh)
        if name in ZH_PROGRAM_GOLDENS:
            require(digests[name] == ZH_PROGRAM_GOLDENS[name], f"Chinese LCD mismatch: {name}")
    return {
        "model": model,
        "pages": len(ROUTES),
        "chinese_frame_sha256": digests,
        "english_fallback": True,
        "program_data_and_result_preserved": True,
        "flash_unchanged": True,
        "hardware_tested": False,
    }


def verify_directory(emu: Path, model: str, work: Path) -> dict[str, object]:
    """Create a temporary empty folder only in the disposable staged images."""
    choose = press(
        "MENU", "G", "F3", *(["DOWN"] * 5), "F1", "EXIT", "F6", "DOWN", "F1", "EXIT", "EXIT"
    )
    final_images = []
    writes = []
    for tag, image, setup in (
        ("stock", "staged.bin", []),
        ("zh", "localized.bin", choose),
    ):
        commands = [
            "wait 25000000",
            *setup,
            *press("MENU", "F", "F2", "F4", "1", "EXE", "EXE"),
            f"frame directory-{tag}-empty.raw",
            "status",
            f"flash-save directory-{tag}-final.bin",
        ]
        statuses = replay(emu, work / image, work, commands, ["--strict-mmio", "--model", model])
        for status in statuses:
            require(status["exceptions"] == 0 and status["unknown_mmio"] == {}, "Native fault")
        nor = object_dict(statuses[-1]["nor"])
        require(
            isinstance(nor["program_words"], int) and nor["program_words"] > 0, "No folder write"
        )
        require(nor["sector_erases"] == 0, "Unexpected erase for folder creation")
        writes.append(nor["program_words"])
        final = (work / f"directory-{tag}-final.bin").read_bytes()
        require(final[:OS_END] == (work / image).read_bytes()[:OS_END], "OS changed")
        final_images.append(final)
    require(writes[0] == writes[1], "Native folder write counts changed")
    require(final_images[0][OS_END:] == final_images[1][OS_END:], "Native storage contents changed")
    stock, zh = ((work / f"directory-{tag}-empty.raw").read_bytes() for tag in ("stock", "zh"))
    require(len(stock) == len(zh) == 1024, "Invalid directory LCD")
    require(
        sha256(zh[:128]) == "4aef7663f3500659ba56f0720c7c227cfbdbdff97d99b697444d2da3ec2d63f2",
        "Wrong Chinese directory title",
    )
    require(
        sha256(zh[128:768]) == "1066fdcfd3b8e6b388d3401d688722a1bfb966a6172a4297b86a8d02fc933d25",
        "Wrong Chinese empty-directory body",
    )
    # Preserve the path after its translated label and the free-byte digits.
    require(
        all(stock[y * 16 + 9 : y * 16 + 16] == zh[y * 16 + 9 : y * 16 + 16] for y in range(8)),
        "Folder path changed",
    )
    require(
        all(stock[y * 16 : y * 16 + 5] == zh[y * 16 : y * 16 + 5] for y in range(48, 55)),
        "Free-byte digits changed",
    )
    return {
        "empty_directory_chinese": True,
        "native_folder_write_words": writes[0],
        "storage_byte_identical": True,
        "boot_os_unchanged": True,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--model", choices=MODELS, required=True)
    parser.add_argument("--work", type=Path, help="Retain local disposable images and frames")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="csw-sh3-program-") as folder:
        work = args.work.resolve() if args.work else Path(folder)
        if args.work:
            work.mkdir(parents=True, exist_ok=False)
        result = verify_language(args.emu98.resolve(), args.rom.resolve(), args.model, work)
        result.update(verify_program(args.emu98.resolve(), args.model, work))
        result.update(verify_directory(args.emu98.resolve(), args.model, work))
        print(json.dumps(result))


if __name__ == "__main__":
    main()
