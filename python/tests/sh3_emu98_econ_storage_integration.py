# SPDX-License-Identifier: GPL-3.0-only
"""Native E-CON setup/probe storage and converter regression on disposable SH3 archives."""

import argparse
import json
from pathlib import Path

from casiowin_zh.build import OS_END, OS_START
from casiowin_zh.catalog import LOCALE, load_portable_glyphs
from casiowin_zh.portable_mini import build_mini_experiment
from casiowin_zh.porting import build_menu_only
from emu98_integration import pixels, replay, require
from sh3_emu98_language_integration import MODELS, press

MEM = ("D", "F2")
MEM_NAME = (*MEM, "F2")
MEM_NUMBER = (*MEM_NAME, "XTT", "EXE")
MEM_SAVE = (*MEM_NUMBER, "1", "EXE")
ADVANCED = ("D", "F1", "F2")
PROBE = (*ADVANCED, *("DOWN",) * 4, "EXE")
NEW = (*PROBE, "F2")
PROBE_NUMBER = (*NEW, "EXE")
PROBE_SAVE = (*PROBE_NUMBER, "1", "EXE")
CONVERTER = ("D", "F3")
ROUTES = {
    "mem": MEM,
    "mem-name": MEM_NAME,
    "mem-number": MEM_NUMBER,
    "mem-saved": MEM_SAVE,
    "mem-reopen": (*MEM_SAVE, "EXIT", "F2"),
    "probe": PROBE,
    "assign": (*ADVANCED, "EXE", "F3"),
    "probe-new": NEW,
    "probe-slope": (*NEW, "DOWN"),
    "probe-intercept": (*NEW, "DOWN", "DOWN"),
    "probe-unit": (*NEW, "DOWN", "DOWN", "DOWN"),
    "probe-warmup": (*NEW, *("DOWN",) * 4),
    "probe-number": PROBE_NUMBER,
    "probe-saved": PROBE_SAVE,
    "probe-reopen": (*PROBE_SAVE, "EXIT", "EXE"),
    "probe-edit": (*PROBE_SAVE, "F3"),
    "converter": CONVERTER,
    "converter-calc": (*CONVERTER, "F1", "F2"),
    "converter-type": (*CONVERTER, "F2", "F2"),
    "converter-calibration": (*CONVERTER, "F3"),
    "sample-data": ("D", "F5", "F2"),
    "initialize": (*ADVANCED, *("DOWN",) * 5, "EXE"),
    "sampling": ("D", "F4"),
}
SAVED = ("mem-saved", "mem-reopen", "probe-saved", "probe-reopen", "probe-edit")
TAGS = ("stock", "en", "zh", "back")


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
        commands += ["snapshot-load start.snap", "flash-save final.bin", "status"]
        statuses = replay(emu, image, folder, commands, ["--strict-mmio", "--model", model])
        require(
            all(s["exceptions"] == 0 and s["unknown_mmio"] == {} for s in statuses),
            "Native E-CON fault",
        )
        require(
            (folder / "final.bin").read_bytes() == image.read_bytes(), "Restored snapshot differs"
        )
        for name in SAVED:
            require(
                (folder / f"{name}.bin").read_bytes()[:OS_END] == image.read_bytes()[:OS_END],
                "Boot/OS changed",
            )
    require(staged.read_bytes() == original, "Original staged image modified")
    return verify_frames(work, model)


def verify_frames(work: Path, model: str) -> dict[str, object]:
    glyphs = load_portable_glyphs(LOCALE, "sh3")
    checked = preserved = 0
    for name in ROUTES:
        stock, en, zh, back = ((work / tag / f"{name}.raw").read_bytes() for tag in TAGS)
        require(stock == en == back and len(zh) == 1024, f"English fallback differs: {name}")
        fields: list[tuple[int, int, str, bool]] = []
        if name == "mem":
            fields = [(0, 0, "配置列表", False), (24, 24, "无配置", False)]
        elif name in ("mem-saved", "mem-reopen"):
            fields = [(0, 0, "配置列表", False)]
        elif name == "mem-name":
            fields = [(0, 0, "配置名称", False)]
        elif name in ("mem-number", "probe-number"):
            fields = [(24, 16, "存储编号", False)]
        elif name == "probe":
            fields = [(0, 0, "自定义探头列表", False), (36, 24, "无自定义探头", False)]
        elif name == "assign":
            fields = [(0, 0, "指定自定义探头", False), (36, 24, "无自定义探头", False)]
        elif name in ("probe-saved", "probe-reopen"):
            fields = [(0, 0, "自定义探头列表", False)]
        elif name.startswith("probe-"):
            selected = {
                "probe-new": ("输入探头名称", -1),
                "probe-slope": ("输入斜率", 24),
                "probe-intercept": ("输入截距", 32),
                "probe-unit": ("输入单位名称", 40),
                "probe-warmup": ("输入预热时间", 48),
                "probe-edit": ("编辑斜率", 24),
            }
            title, y = selected[name]
            fields = [
                (0, 0, title, False),
                (6, 24, "斜率", y == 24),
                (6, 32, "截距", y == 32),
                (6, 40, "单位名称", y == 40),
                (6, 48, "预热", y == 48),
            ]
            for row in (8, 24, 32, 40):
                x = 0 if row == 8 else 66
                require(
                    pixels(stock, x, row, 128 - x, 8) == pixels(zh, x, row, 128 - x, 8),
                    f"Probe name/value changed: {name}/{row}",
                )
                preserved += (128 - x) * 8
        elif name.startswith("converter"):
            fields = [
                (18, 32, "计算器", False),
                (18, 40, "型号", False),
                (18, 48, "校准", False),
                (90, 48, "无", False),
            ]
            for row in (32, 40):
                require(
                    pixels(stock, 90, row, 38, 8) == pixels(zh, 90, row, 38, 8),
                    "Converter model value changed",
                )
                preserved += 304
        elif name == "sample-data":
            fields = [(0, 0, "采样数据列表", False), (42, 24, "无采样数据", False)]
        elif name == "initialize":
            fields = [
                (36, 8, "初始化", False),
                (30, 16, "当前配置", False),
                (36, 32, "是", False),
                (36, 40, "否", False),
            ]
        elif name == "sampling":
            fields = [(30, 48, "按", False)]
        for x, y, text, inverse in fields:
            for ch in text:
                expected = tuple(
                    int(bool(row & (128 >> bit)) ^ inverse)
                    for row in glyphs[ch].rows[:7]
                    for bit in range(8)
                )
                require(pixels(zh, x, y, 8, 7) == expected, f"Wrong glyph: {name}/{ch}/{x},{y}")
                x += 8
                checked += 56
        if name in ("mem-saved", "mem-reopen", "probe-saved", "probe-reopen"):
            require(stock[128:896] == zh[128:896], f"Saved name/data row changed: {name}")
            preserved += 6144
    for tag in TAGS:
        for a, b in (("mem-saved", "mem-reopen"), ("probe-saved", "probe-reopen")):
            require(
                (work / tag / f"{a}.raw").read_bytes() == (work / tag / f"{b}.raw").read_bytes(),
                "Saved record not reopened",
            )
    for name in SAVED:
        storage = (work / "stock" / f"{name}.bin").read_bytes()[OS_END:]
        require(
            all((work / tag / f"{name}.bin").read_bytes()[OS_END:] == storage for tag in TAGS),
            "Stored data differs across languages",
        )
    require(
        (work / "stock" / "mem-saved.raw").read_bytes()
        != (work / "stock" / "mem.raw").read_bytes(),
        "Configuration not saved",
    )
    require(
        (work / "stock" / "probe-saved.raw").read_bytes()
        != (work / "stock" / "probe.raw").read_bytes(),
        "Probe not saved",
    )
    return {
        "model": model,
        "pages": len(ROUTES),
        "frames": 4 * len(ROUTES),
        "glyph_pixels": checked,
        "preserved_pixels": preserved,
        "saved_data_identical": True,
        "english_fallback": True,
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
