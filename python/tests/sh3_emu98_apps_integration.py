# SPDX-License-Identifier: GPL-3.0-only
"""Opt-in actual LINK and MEMORY navigation on locally owned SH3 archives."""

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
    ("link-root", ("MENU", "E")),
    ("cable", ("F4",)),
    ("cable-3pin", ("F2",)),
    ("wakeup", ("F5",)),
    ("wakeup-off", ("F2",)),
    ("capture", ("F6",)),
    ("capture-screen", ("F2",)),
    ("capture-projector", ("F6", "F3")),
    ("capture-receiver", ("F6", "F4")),
    ("capture-memory", ("F6", "F1")),
    ("data-type", ("F1",)),
    ("transmit-type", ("F1",)),
    ("select-items", ("F1",)),
    ("link-return", ("EXIT", "EXIT", "EXIT")),
    ("receive", ("F2",)),
    ("cancel", ("AC/ON",)),
    ("memory-root", ("EXIT", "MENU", "F")),
    ("main-memory", ("F1",)),
    ("storage-memory", ("EXIT", "F2")),
)


# Reviewed common frames across all eight archive replays. The SD option and
# storage capacity vary by OS/model; those two pages use the structural checks.
ZH_APP_GOLDENS = {
    "link-root": "53a753f547329b7255f8c2cdd280b70f50dee395d9303376d1b3b0199d9a0942",
    "cable": "d860b379684041aa22c35988271970be59b823aff2df41de4e8e797b49e661ac",
    "cable-3pin": "99a1b094e002a942787b1ea9364afc185544381dfc5edf99caa5916a28ea4470",
    "wakeup": "45fe1ac938017b46c2f5973f37f47534e25a67fe30d13e635ece9707f283c395",
    "wakeup-off": "859c5e41b203087a0128b7ae6fe855b07df5dde4c6ff02755edb496f47e1bd5e",
    "capture": "f726595d4cfccd33a18067ba061f1c8ec4891014db434da58a7eaef2083c0728",
    "capture-screen": "3358e87ed0f2d44674fbc922b1b4364fc5fd72f18068035503c4acb4b5ac1bfa",
    "capture-projector": "aa4b9b200ffdba6788f4feec31cdc3a590b4772d0e45ffbb0bfc15deaf0db570",
    "capture-receiver": "2cc8573f359015dd05525f4974deb6788411e50c65b47eed2027f875e7c5bb87",
    "capture-memory": "99a1b094e002a942787b1ea9364afc185544381dfc5edf99caa5916a28ea4470",
    "data-type": "5789336fc2265c580e104f4ac684533d03edb1c8014d1538208f6c43f6f1b43a",
    "transmit-type": "6899821748bfc3fe5b8029fbd4f863b863968d2aab7037957f19be8f2658d3aa",
    "select-items": "661defd8d04012b9db8eb8b6216ba0b81853edcb5fb24bac33d315e82ac2315f",
    "link-return": "99a1b094e002a942787b1ea9364afc185544381dfc5edf99caa5916a28ea4470",
    "receive": "c8f0eeb78fb27f8a3912a50e0baf6141d1f85419410d6c49fa277c5fce931c52",
    "cancel": "7f392d9714cb01ae9f3f0580da915defaf7d7d4d110103c21d49e56689348f71",
    "main-memory": "2e9d0a498ee409849ced5c07c75d9ec2fd853fbf54486ddaf54682b0c15d397a",
}


def pixel(frame: bytes, x: int, y: int) -> bool:
    return bool(frame[y * 16 + x // 8] & (128 >> (x % 8)))


def verify_apps(emu: Path, model: str, work: Path) -> dict[str, object]:
    choose = press(
        "MENU", "G", "F3", *(["DOWN"] * 5), "F1", "EXIT", "F6", "DOWN", "F1", "EXIT", "EXIT"
    )
    restore = press(
        "MENU", "G", "F3", "F6", "UP", "F1", "EXIT", "F6", *(["UP"] * 5), "F1", "EXIT", "EXIT"
    )
    # Fresh boots ensure identical settings/storage in all four runs.
    for tag, image, setup in (
        ("stock", "staged.bin", []),
        ("en", "localized.bin", []),
        ("zh", "localized.bin", choose),
        ("back", "localized.bin", choose + restore),
    ):
        commands = ["wait 25000000", *setup]
        for name, route in ROUTES:
            commands.extend([*press(*route), f"frame app-{tag}-{name}.raw", "status"])
        commands.append(f"flash-save app-{tag}-final.bin")
        statuses = replay(emu, work / image, work, commands, ["--strict-mmio", "--model", model])
        require(len(statuses) >= len(ROUTES), "Missing application checkpoints")
        for s in statuses:
            require(s["exceptions"] == 0 and s["unknown_mmio"] == {}, "Native fault")
            nor = object_dict(s["nor"])
            require(nor["program_words"] == nor["sector_erases"] == 0, "Unexpected flash write")
        require(
            (work / f"app-{tag}-final.bin").read_bytes() == (work / image).read_bytes(),
            "Application replay changed flash",
        )
    digests = {}
    for name, _ in ROUTES:
        stock, en, zh, back = (
            (work / f"app-{tag}-{name}.raw").read_bytes() for tag in ("stock", "en", "zh", "back")
        )
        require(all(len(f) == 1024 for f in (stock, en, zh, back)), "Invalid LCD")
        require(stock == en == back, f"English frame mismatch: {name}")
        require(zh != stock, f"Expected localized page: {name}")
        if name in ("select-items", "main-memory", "storage-memory"):
            # Original list contents and the seven capacity digits are not
            # translation targets. Soft-key menu localization is independent.
            require(stock[128:768] == zh[128:768], f"List data changed: {name}")
            require(
                all(
                    pixel(stock, x, y) == pixel(zh, x, y) for y in range(48, 56) for x in range(42)
                ),
                f"Capacity digits changed: {name}",
            )
        digests[name] = sha256(zh)
        if name in ZH_APP_GOLDENS:
            require(digests[name] == ZH_APP_GOLDENS[name], f"Chinese frame mismatch: {name}")
    return {
        "model": model,
        "pages": len(ROUTES),
        "chinese_frame_sha256": digests,
        "english_fallback": True,
        "file_list_and_capacity_preserved": True,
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
    with TemporaryDirectory(prefix="csw-sh3-apps-") as folder:
        work = args.work.resolve() if args.work else Path(folder)
        if args.work:
            work.mkdir(parents=True, exist_ok=False)
        result = verify_language(args.emu98.resolve(), args.rom.resolve(), args.model, work)
        result.update(verify_apps(args.emu98.resolve(), args.model, work))
        print(json.dumps(result))


if __name__ == "__main__":
    main()
