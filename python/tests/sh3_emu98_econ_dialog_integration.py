# SPDX-License-Identifier: GPL-3.0-only
"""Exercise native E-CON confirmations, validation and cancellation in four states."""

import argparse
import json
from pathlib import Path

from casiowin_zh.build import OS_END, OS_START
from casiowin_zh.catalog import LOCALE, load_portable_glyphs
from casiowin_zh.portable_mini import build_mini_experiment
from casiowin_zh.porting import build_menu_only
from emu98_integration import pixels, replay, require
from sh3_emu98_econ_storage_integration import (
    CONVERTER,
    MEM,
    MEM_NAME,
    MEM_SAVE,
    NEW,
    PROBE,
    PROBE_SAVE,
    TAGS,
)
from sh3_emu98_language_integration import MODELS, press

DELETE = (*MEM_SAVE, "F4")
OVERWRITE = (*MEM_SAVE, "F2", "XTT", "EXE", "1", "EXE")
PROBE_DELETE = (*PROBE_SAVE, "F4")
PROBE_OVERWRITE = (*PROBE_SAVE, "F2", "EXE", "1", "EXE")
ROUTES = {
    "mem": MEM,
    "mem-name-error": (*MEM_NAME, "EXE"),
    "mem-number-error": (*MEM_NAME, "XTT", "EXE", "0", "EXE"),
    "mem-saved": MEM_SAVE,
    "mem-delete": DELETE,
    "mem-delete-cancel": (*DELETE, "F6"),
    "mem-delete-confirm": (*DELETE, "F1"),
    "mem-overwrite": OVERWRITE,
    "mem-overwrite-cancel": (*OVERWRITE, "F6"),
    "mem-overwrite-reopen": (*OVERWRITE, "F6", "EXIT", "EXIT"),
    "mem-start": (*MEM_SAVE, "F1"),
    "mem-start-cancel": (*MEM_SAVE, "F1", "F6"),
    "probe": PROBE,
    "probe-number-error": (*NEW, "EXE", "0", "EXE"),
    "probe-saved": PROBE_SAVE,
    "probe-delete": PROBE_DELETE,
    "probe-delete-cancel": (*PROBE_DELETE, "F6"),
    "probe-delete-confirm": (*PROBE_DELETE, "F1"),
    "probe-overwrite": PROBE_OVERWRITE,
    "probe-overwrite-cancel": (*PROBE_OVERWRITE, "F6"),
    "probe-overwrite-reopen": (*PROBE_OVERWRITE, "F6", "EXIT", "EXIT"),
    "converter-name-error": (*CONVERTER, "EXE"),
    "converter-calibration-error": (*CONVERTER, "F3", "F1"),
    "converter-zero-error": (*CONVERTER, "F3", "F2"),
    "converter-help": (*CONVERTER, "F6"),
    "converter-help-scroll": (*CONVERTER, "F6", "DOWN"),
    "sampling-connect": ("D", "F4", "EXE"),
    "sampling-cancel": ("D", "F4", "EXE", "AC/ON"),
}
SAVED = tuple(name for name in ROUTES if name.startswith(("mem-", "probe-")))
LABELS = {
    "mem-name-error": ((48, 16, "请输入"), (48, 24, "配置名称")),
    "mem-number-error": ((48, 16, "参数错误"),),
    "mem-delete": ((48, 8, "删除此"), (48, 16, "配置")),
    "mem-overwrite": ((48, 8, "覆盖此"), (48, 16, "配置")),
    "mem-start": ((48, 8, "运行此"), (48, 16, "配置")),
    "probe-number-error": ((48, 16, "参数错误"),),
    "probe-delete": ((48, 8, "删除此"), (36, 16, "自定义探头")),
    "probe-overwrite": ((48, 8, "覆盖"), (48, 16, "此探头")),
    "converter-name-error": ((48, 16, "请输入"), (48, 24, "程序名称")),
    "converter-calibration-error": ((36, 16, "采集设置错误"), (42, 32, "通道"), (64, 32, "传感器")),
    "converter-zero-error": ((36, 16, "采集设置错误"), (42, 32, "通道"), (64, 32, "传感器")),
    "sampling-connect": ((18, 16, "配置"), (30, 40, "取消")),
    "sampling-cancel": ((56, 16, "中断"), (38, 32, "按"), (82, 32, "键")),
}


def verify(emu: Path, staged: Path, model: str, work: Path) -> dict[str, object]:
    original = staged.read_bytes()
    result = build_mini_experiment(original).render
    require(result.abi.architecture == "sh3", "Expected SH3")
    require(original[OS_END:].count(result.language) == 1, "Missing native G1L")
    require(original[OS_END:].count(build_menu_only(original)[0]) == 1, "Missing native G1N")
    require(result.image[:OS_START] == original[:OS_START], "Bootcode changed")
    require(result.image[OS_END:] == original[OS_END:], "Storage changed")
    localized = work / "localized.bin"
    localized.write_bytes(result.image)
    choose = press(
        "MENU", "G", "F3", *("DOWN",) * 5, "F1", "EXIT", "F6", "DOWN", "F1", "EXIT", "EXIT"
    )
    restore = press(
        "MENU", "G", "F3", "F6", "UP", "F1", "EXIT", "F6", *("UP",) * 5, "F1", "EXIT", "EXIT"
    )
    for tag, image, setup in (
        ("stock", staged, []),
        ("en", localized, []),
        ("zh", localized, choose),
        ("back", localized, choose + restore),
    ):
        folder = work / tag
        folder.mkdir()
        commands = ["wait 25000000", *setup, *press("MENU"), "snapshot-save start.snap"]
        for name, route in ROUTES.items():
            commands += ["snapshot-load start.snap", *press(*route), f"frame {name}.raw", "status"]
            if name in SAVED:
                commands.append(f"flash-save {name}.bin")
        statuses = replay(emu, image, folder, commands, ["--strict-mmio", "--model", model])
        require(
            all(s["exceptions"] == 0 and s["unknown_mmio"] == {} for s in statuses),
            "Native E-CON fault",
        )
        for name in SAVED:
            require(
                (folder / f"{name}.bin").read_bytes() == image.read_bytes(),
                "Unexpected flash write in native E-CON list operation",
            )
    require(staged.read_bytes() == original, "Original staged image modified")
    return verify_frames(work, model)


def verify_frames(work: Path, model: str) -> dict[str, object]:
    glyphs = load_portable_glyphs(LOCALE, "sh3")
    checked = 0
    for name in ROUTES:
        stock, en, zh, back = ((work / tag / f"{name}.raw").read_bytes() for tag in TAGS)
        require(stock == en == back and len(zh) == 1024, f"English fallback differs: {name}")
        for x, y, text in LABELS.get(name, ()):
            for ch in text:
                expected = tuple(
                    int(bool(row & (128 >> bit))) for row in glyphs[ch].rows[:7] for bit in range(8)
                )
                require(pixels(zh, x, y, 8, 7) == expected, f"Wrong glyph: {name}/{ch}/{x},{y}")
                x += 8
                checked += 56
    for name in SAVED:
        storage = (work / "stock" / f"{name}.bin").read_bytes()[OS_END:]
        require(
            all((work / tag / f"{name}.bin").read_bytes()[OS_END:] == storage for tag in TAGS),
            f"Stored data differs: {name}",
        )
    for tag in TAGS:
        folder = work / tag
        for family in ("mem", "probe"):
            # These lists are session state, not evidence of a NOR write.
            # Verify the saved entry is present and survives cancellation,
            # then verify an explicitly confirmed deletion restores the empty list.
            saved = (folder / f"{family}-saved.raw").read_bytes()
            empty = (folder / f"{family}.raw").read_bytes()
            require(saved != empty, f"Missing saved {family} record")
            actions: tuple[str, ...] = ("delete-cancel", "overwrite-reopen")
            if family == "mem":
                actions += ("start-cancel",)
            for action in actions:
                require(
                    (folder / f"{family}-{action}.raw").read_bytes() == saved,
                    f"Cancel changed {family} list: {action}",
                )
            require(
                (folder / f"{family}-delete-confirm.raw").read_bytes() == empty,
                f"Delete did not restore empty {family} list",
            )
        require(
            (folder / "sampling-connect.raw").read_bytes()
            != (folder / "sampling-cancel.raw").read_bytes(),
            "Cancel did not change sampling state",
        )
    before = (work / "zh" / "converter-help.raw").read_bytes()
    after = (work / "zh" / "converter-help-scroll.raw").read_bytes()
    require(
        pixels(before, 0, 8, 128, 56) == pixels(after, 0, 0, 128, 56),
        "Translated help did not scroll one row",
    )
    return {
        "model": model,
        "pages": len(ROUTES),
        "frames": 4 * len(ROUTES),
        "glyph_pixels": checked,
        "english_fallback": True,
        "flash_unchanged": True,
        "list_cancellation_and_deletion": True,
        "help_scroll_pixels": 128 * 56,
        "strict_mmio": True,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--staged", type=Path, required=True)
    parser.add_argument("--model", choices=MODELS, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir()
    print(
        json.dumps(
            verify(args.emu98.resolve(), args.staged.resolve(), args.model, args.out.resolve())
        )
    )


if __name__ == "__main__":
    main()
