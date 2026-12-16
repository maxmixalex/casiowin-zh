# SPDX-License-Identifier: GPL-3.0-only
"""Native, non-writing UI survey for a private staged image and its paired build.

Every state boots independently. Use a disposable initialized storage image.
Stage resources once, verify cold readback and inverse, then compare four states.
No emulator patch, address substitution or seeded language flag is needed.
"""

import argparse
import json
from pathlib import Path

from casiowin_zh.build import CHECKSUM, OS_END, OS_START, ROM_SIZE
from casiowin_zh.catalog import LOCALE, load_portable_glyphs, object_dict
from casiowin_zh.native import sha256
from casiowin_zh.portable_mini import build_mini_experiment
from casiowin_zh.porting import build_menu_only
from emu98_integration import replay, require
from portable_layout_audit import Field, field_raster
from portable_modern_survey_integration import APP_NAMES
from portable_sh4a_archive_integration import MODEL, RESOURCES, stage_with_render
from sh3_emu98_language_integration import MODELS, press

APPS = dict(zip(APP_NAMES, "123456789ABCDEFG", strict=True))
STATES = ("stock", "en", "zh", "back")
LINK_LABELS = ("线缆类型", "唤醒设置", "截屏模式")


# Reviewed LCD regions from the 02.01 RC3072 and 02.00 AU replays.
# Entry screens without fixed titles use their Chinese softkey row. Mask the
# battery icon on MENU, and never match user documents or the RUN history.
SOFTKEY_PAGES = frozenset({"run", "stat", "sheet", "econ"})
ENTRY_GOLDENS = {
    "run": (
        "5bf1092788d1d1e66f98047d8a82639953a093afe73d875a04d49bbae2d72b23",
        "f8e6fe3728143474c2766b9f1872d20fff464cf42655fc16f6c2366e86ccce6f",
    ),
    "stat": ("f558e19b48ae5721418cb35b2cd795c85a1a48684ce700870bcefc2b20782bba",),
    "eact": ("a1acce88d5ef07a3eafa1578a90493c829e4e40f338bfda27849a16bee6b78da",),
    "sheet": ("b70cf8095e57f5a1b50515e48ec86ff167ccbb83c63eb66b3fb818937f8f5ce1",),
    "graph": ("4a6b9d724bf8b66c3ea0769d7c56223e6ffab218f81a6dd31701fe0beaebc52c",),
    "dyna": ("2030cfaf0461c569c7bcd82d686704e02bb0a34a040624c76b1485edbda6951a",),
    "table": ("7c89f297b235170b2c3f46b61daa59bb35db437700308e0b86920616d6b99416",),
    "recur": ("bcf24a41befc4952ccb23a3134e7a95af4a2feac6fb97b80edccf56c6d664013",),
    "conics": ("56fe5c3078531c091f2715d461df1346222c3e5127005e861283fe2c08015b8c",),
    "equa": ("e63aebf2ba23e719754e34ac4ced895b0e3c9fc88af541cb452720546a0d4505",),
    "prgm": ("fe7373b19cd2173cd315d7d5b17c4fc0328b1fbf41352a2f82d8c92c4d641dae",),
    "tvm": ("a853dd91f51eb05ed4b30f3226ea06b44b3ba2663519927a7c90c0f42b864d26",),
    "econ": ("b9a1ac3a794f3152be7504321bb51040903777dc3e823ecac6fca0b5e2a04761",),
    "link": ("b0c257757f69993311c29152f98306a7862d459bbfceea26eb516dbc470cfc80",),
    "memory": ("73bb54736ed7f2c68879f0500f93b842ac9427677a05d5d50a7222349325aaa3",),
    "system": ("123a818cb51c8f83dc88cb399c1a2e1769bcfc47f3a42391e1a7ade1767895c4",),
    "setup": (
        "9c9d16aacedde2e1cc0b24997415618aaaed9c0a3adffd6c0f5b3d1ac390d4c8",
        "c34dcbc375e81b2faa0c255501e402b8c3fc1a518cc1e4e2bef87484b802ace9",
    ),
    "menu": ("3ead198c6804ad5c62f000ea2e1875d423cec53adfaf54222df674971260e6cb",),
    "help": ("5ecc7586d18cac3a4628323806bb44553ce45a9003a725fda6484b3aa7f3be2b",),
    "link-send": ("e2bc6e37e82016dcbf7a44614e0aaeabf8610495e0970990cf0a0c449838cc7f",),
    "backup": ("92dd65d731ec4694a3595b95858e0421973341bf604652b902ec652b863a9c6f",),
}


def check_entry(name: str, frame: bytes) -> None:
    if name in SOFTKEY_PAGES:
        region = frame[-128:]
    elif name == "menu":
        region = b"".join(frame[i + 6 : i + 10] for i in range(0, 112, 16))
    else:
        region = frame[:112]
    require(sha256(region) in ENTRY_GOLDENS[name], f"Unreviewed Chinese LCD region: {name}")


def select(tag: str) -> list[str]:
    if tag not in STATES:
        raise ValueError("Unknown language state")
    commands = press("MENU", "G", "MENU")
    if tag in ("zh", "back"):
        commands += press(
            "G", "F3", *("DOWN",) * 5, "F1", "EXIT", "F6", "DOWN", "F1", "EXIT", "EXIT", "MENU"
        )
    if tag == "back":
        commands += press(
            "G", "F3", "F6", "UP", "F1", "EXIT", "F6", *("UP",) * 5, "F1", "EXIT", "EXIT", "MENU"
        )
    return commands


def survey() -> dict[str, tuple[str, ...]]:
    # Start each app with the native hexadecimal menu shortcut. No operations
    # below request a save, transfer or deletion.
    routes: dict[str, tuple[str, ...]] = {"menu": ()}
    for name, key in APPS.items():
        routes[name] = (key,) if name == "run" else ("MENU", key)
        if name == "run":
            routes["setup"] = ("SHIFT", "MENU")
            routes["run-return"] = ("EXIT",)
        elif name == "econ":
            routes["help"] = ("F6",)
            routes["help-scroll"] = ("DOWN",)
            routes["help-return"] = ("EXIT",)
        elif name == "link":
            routes["link-send"] = ("F1",)
            routes["link-return"] = ("EXIT",)
        elif name == "memory":
            routes["backup"] = ("F4",)
            routes["memory-return"] = ("EXIT",)
    return routes


LINK_MENU = {
    "link": ("E",),
    "cable": ("F4",),
    "pin": ("F2",),
    "wake": ("F5",),
    "off": ("F2",),
    "capture": ("F6",),
    "screen": ("F2",),
    "proj": ("F6", "F3"),
    "recv": ("F6", "F4"),
    "memory": ("F6", "F1"),
    "on": ("F5", "F1"),
    "usb": ("F4", "F1"),
}


def stage_pair(emu: Path, path: Path, work: Path, model: str, *, initialized: bool) -> None:
    """Keep all test outputs in a new, private directory. Never edit the input."""
    raw = path.read_bytes()
    sh3 = model in MODELS
    if initialized:
        require(not sh3 and len(raw) == ROM_SIZE, "Expected initialized SH4A storage")
    else:
        # Some Japanese SH3 updaters include a complete factory storage area.
        # Build the same fresh, empty virtual storage for all SH3 variants.
        lengths = (OS_END, 0x270000, ROM_SIZE) if sh3 else (OS_END, 0x270000)
        require(len(raw) in lengths, "Unexpected archive size")
    require(
        int.from_bytes(raw[CHECKSUM : CHECKSUM + 4], "big") == sum(raw[OS_START:CHECKSUM]),
        "Stock checksum mismatch",
    )
    work.mkdir()
    stock = raw if initialized else raw[:OS_END].ljust(ROM_SIZE, b"\xff")
    if not sh3 and not initialized:
        _, render = stage_with_render(emu, path, work)
        stock = (work / "stock.bin").read_bytes()
    else:
        render = build_mini_experiment(stock).render
    require(render.abi.architecture == ("sh3" if sh3 else "sh4a"), "Unexpected architecture")
    require(
        render.image[:OS_START] == stock[:OS_START] and render.image[OS_END:] == stock[OS_END:],
        "Boot/storage changed",
    )
    inverse = bytearray(render.image)
    for offset, before, after in render.ranges:
        require(inverse[offset : offset + len(after)] == after, "Invalid inverse source")
        inverse[offset : offset + len(before)] = before
    require(bytes(inverse) == stock, "Inverse differs from original")
    payloads = (render.language, build_menu_only(stock)[0])

    def run(image: str, commands: list[str], extra: list[str] | None = None) -> None:
        flags = ["--model", model, "--strict-mmio"] if sh3 else MODEL
        for status in replay(
            emu, work / image, work, [*commands, "status"], [*flags, *(extra or [])]
        ):
            require(status["exceptions"] == 0, "CPU exception")
            if sh3:
                require(status["unknown_mmio"] == {}, "Unexpected SH3 MMIO")

    if sh3 or initialized:
        (work / "stock.bin").write_bytes(stock)
        for name, payload in zip(RESOURCES, payloads, strict=True):
            (work / name).write_bytes(payload)
    if sh3:
        run("stock.bin", ["wait 25000000", *press("F6", "EXE", "MENU"), "flash-save clean.bin"])
        require(
            (work / "clean.bin").read_bytes()[:OS_END] == stock[:OS_END],
            "Initialization changed OS",
        )
        run(
            "clean.bin",
            ["wait 25000000", "flash-save staged.bin"],
            ["--import", RESOURCES[0], "--import", RESOURCES[1]],
        )
        run("staged.bin", [f"storage-export {name} readback-{name}" for name in RESOURCES])
    elif initialized:
        connect = [
            "wait 25000000",
            "usb-connect on",
            "wait 20000000",
            "tap F1",
            "wait 12000000",
            "usb-enumerate",
        ]
        disconnect = ["usb-end", "usb-connect off", "wait 20000000"]
        run(
            "stock.bin",
            [
                "usb-enable",
                *connect,
                *(f"usb-put {name} {name}" for name in RESOURCES),
                *disconnect,
                "cold-restart",
                *connect,
                *(f"usb-get {name} readback-{name}" for name in RESOURCES),
                *disconnect,
                "flash-save staged.bin",
            ],
        )
    staged = (work / "staged.bin").read_bytes()
    require(
        staged[:OS_END] == stock[:OS_END] and path.read_bytes() == raw, "Boot/OS or source changed"
    )
    for name, payload in zip(RESOURCES, payloads, strict=True):
        require(
            (work / f"readback-{name}").read_bytes() == payload
            and staged[OS_END:].count(payload) == 1,
            f"Resource mismatch: {name}",
        )
    localized = render.image[:OS_END] + staged[OS_END:]
    (work / "localized.bin").write_bytes(localized)
    receipt = {
        "os_sha256": sha256(stock[OS_START:OS_END]),
        "arch": render.abi.architecture,
        "model": model,
        "factory": not sh3 and not initialized,
        "boot_sha256": sha256(stock[:OS_START]),
        "stamp": stock[0x24FFE0:0x24FFEE].decode(),
        "header": stock[0x10020:0x1002A].decode(),
        "localized_os_sha256": sha256(localized[OS_START:OS_END]),
        "native_cold_readback": True,
        "exact_inverse": True,
        "resource_bytes": sum(map(len, payloads)),
        "resource_sha256": [sha256(b) for b in payloads],
    }
    (work / "stage.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")


def check_link(frames: dict[str, bytes], architecture: str, options: bool) -> None:
    labels = load_portable_glyphs(LOCALE, architecture)
    expected = {"link": ("", "开", "主存")}
    if options:
        expected.update(
            {
                "pin": ("三针", "开", "主存"),
                "off": ("三针", "关", "主存"),
                "screen": ("三针", "关", "屏幕"),
                "proj": ("三针", "开", "投影"),
                "recv": ("三针", "开", "接收"),
                "memory": ("三针", "开", "主存"),
                "on": ("三针", "开", "主存"),
                "usb": ("", "开", "主存"),
            }
        )
        require(frames["usb"] == frames["link"], "LINK settings failed to return to defaults")
    for page, values in expected.items():
        for row, (label, value) in enumerate(zip(LINK_LABELS, values, strict=True), 2):
            for x, text in [(0, label), (84 if architecture == "sh3" else 80, value)]:
                if not text:
                    continue
                issues, _ = field_raster(
                    frames[page],
                    row * 8,
                    Field(x, x + 8 * len(text), text, 0),
                    labels,
                    inverse=False,
                )
                require(not issues, f"Missing LINK field {page}/{text}: {issues}")


def check_frames(work: Path, architecture: str, *, options: bool = False) -> dict[str, object]:
    hashes: dict[str, dict[str, str]] = {}
    frames: dict[str, bytes] = {}
    changed: list[str] = []
    for name in LINK_MENU if options else survey():
        stock, en, zh, back = ((work / tag / f"{name}.raw").read_bytes() for tag in STATES)
        require(len(stock) == len(zh) == 1024, f"Invalid LCD on {name}")
        require(stock == en == back, f"English fallback differs on {name}")
        frames[name] = zh
        if stock != zh:
            changed.append(name)
        hashes[name] = {"stock": sha256(stock), "zh": sha256(zh)}
    check_link(frames, architecture, options)
    if options:
        require(len(changed) == len(LINK_MENU), "Missing translated LINK state")
        return {"states": list(STATES), "frames": len(hashes) * len(STATES), "lcd_sha256": hashes}
    for page in ENTRY_GOLDENS:
        check_entry(page, frames[page])
    require(len({frames[name] for name in APPS}) == len(APPS), "Duplicated application screens")
    require(set(APPS) <= set(changed), f"Missing Chinese entry: {set(APPS) - set(changed)}")
    for name in ("menu", "setup", "help", "help-scroll", "link-send", "backup"):
        require(name in changed, f"Missing Chinese page: {name}")
    require(frames["help"] != frames["help-scroll"], "No help scrolling")
    require(frames["help-return"] == frames["econ"], "Help did not return to E-CON")
    require(frames["link-return"] == frames["link"], "LINK did not return")
    require(frames["memory-return"] == frames["memory"], "MEMORY did not return")
    return {
        "apps": list(APPS),
        "states": list(STATES),
        "frames": len(hashes) * len(STATES),
        "changed": changed,
        "lcd_sha256": hashes,
    }


def verified_pair(paired: Path) -> tuple[dict[str, object], bytes, bytes]:
    """Check both input images and the cold-read resources before replay."""
    stock, localized = (paired / f"{name}.bin" for name in ("staged", "localized"))
    before, after = stock.read_bytes(), localized.read_bytes()
    receipt = object_dict(json.loads((paired / "stage.json").read_text(encoding="utf-8")))
    require(len(before) == len(after) == ROM_SIZE, "Expected full images")
    require(
        before[:OS_START] == after[:OS_START] and before[OS_END:] == after[OS_END:],
        "Boot/storage changed",
    )
    require(
        receipt["native_cold_readback"] is True and receipt["exact_inverse"] is True,
        "Incomplete staging",
    )
    for path, data, key in (
        (stock, before, "os_sha256"),
        (localized, after, "localized_os_sha256"),
    ):
        require(sha256(data[OS_START:OS_END]) == receipt[key], f"Wrong {path.name}")
        require(
            sum(data[OS_START:CHECKSUM]) == int.from_bytes(data[CHECKSUM : CHECKSUM + 4], "big"),
            "Checksum mismatch",
        )
    architecture = str(receipt["arch"])
    require(architecture in ("sh3", "sh4a"), "Unsupported architecture")
    sh3 = architecture == "sh3"
    model = str(receipt["model"])
    require((model in MODELS) if sh3 else model == MODEL[-1], "Unexpected model")
    require(sha256(before[:OS_START]) == receipt["boot_sha256"], "Boot mismatch")
    resources = [(paired / name).read_bytes() for name in RESOURCES]
    require(
        [sha256(blob) for blob in resources] == receipt["resource_sha256"]
        and all(before[OS_END:].count(blob) == 1 for blob in resources),
        "Staged resources changed",
    )
    return receipt, before, after


def verify(emu: Path, paired: Path, work: Path, *, options: bool = False) -> dict[str, object]:
    receipt, before, after = verified_pair(paired)
    stock, localized = (paired / f"{name}.bin" for name in ("staged", "localized"))
    architecture = str(receipt["arch"])
    sh3 = architecture == "sh3"
    model = str(receipt["model"])
    extra = ["--model", model, "--strict-mmio"] if sh3 else MODEL
    routes = LINK_MENU if options else survey()
    first = press("EXIT") if receipt["factory"] else []
    baseline: set[str] = set()
    work.mkdir()
    for tag in STATES:
        folder = work / tag
        folder.mkdir()
        commands = [*([] if sh3 else ["usb-enable"]), "wait 25000000", *first, *select(tag)]
        for name, keys in routes.items():
            commands.extend([*press(*keys), f"frame {name}.raw", "status"])
        image = stock if tag == "stock" else localized
        results = replay(emu, image, folder, commands, extra)
        require(len(results) >= len(routes), f"Missing status on {tag}")
        for status in results:
            require(status["exceptions"] == 0, "CPU exception")
            unknown = set(object_dict(status["unknown_mmio"]))
            if tag == "stock" and not sh3:
                baseline.update(unknown)
            require(unknown <= baseline, f"Unexpected MMIO: {unknown - baseline}")
    require(stock.read_bytes() == before and localized.read_bytes() == after, "Input changed")
    return {**receipt, **check_frames(work, architecture, options=options)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--paired", type=Path, help="Existing private directory with stage.json")
    source.add_argument(
        "--archive", type=Path, help="Local archive. SH3 starts with disposable blank storage."
    )
    source.add_argument("--initialized", type=Path, help="Private initialized SH4A test image")
    parser.add_argument("--model", choices=(*MODELS, MODEL[-1]))
    parser.add_argument(
        "--link-options",
        action="store_true",
        help="Exercise all eight LINK values from default settings",
    )
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    emu = args.emu98.resolve()
    work = args.out.resolve()
    if args.paired:
        if args.model:
            parser.error("Model comes from stage.json for a paired survey")
        paired = args.paired.resolve()
    else:
        if not args.model:
            parser.error("Staging requires --model")
        work.mkdir()
        paired = work / "paired"
        stage_pair(
            emu,
            (args.archive or args.initialized).resolve(),
            paired,
            args.model,
            initialized=bool(args.initialized),
        )
        work = work / "lcd"
    result = verify(emu, paired, work, options=args.link_options)
    (args.out / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(result["os_sha256"], result["frames"])


if __name__ == "__main__":
    main()
