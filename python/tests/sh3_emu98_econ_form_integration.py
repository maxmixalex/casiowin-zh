# SPDX-License-Identifier: GPL-3.0-only
"""Replay original E-CON forms and verify native numeric and selection fields."""

import argparse
import json
from pathlib import Path

from casiowin_zh.catalog import load_glyphs
from emu98_integration import pixels, require
from portable_legacy_misc_integration import sampling_pixels
from sh3_emu98_econ_sensor_integration import capture
from sh3_emu98_language_integration import MODELS

CHANNEL = ("D", "F1", "F2", "EXE")
SAMPLE = ("D", "F1", "F2", "DOWN", "EXE")
TRIGGER = ("D", "F1", "F2", "DOWN", "DOWN", "EXE")
GRAPH = ("D", "F1", "F2", "DOWN", "DOWN", "DOWN", "EXE")
ROUTES = {
    "channel": CHANNEL,
    "channel-next": (*CHANNEL, "DOWN"),
    "sample-normal": SAMPLE,
    "sample-realtime": (*SAMPLE, "F1"),
    "sample-fast": (*SAMPLE, "F2"),
    "sample-extended": (*SAMPLE, "F4"),
    "sample-interval-selected": (*SAMPLE, "DOWN"),
    "sample-fast-selected": (*SAMPLE, "F2", "DOWN"),
    "sample-extended-selected": (*SAMPLE, "F4", "DOWN"),
    "sample-number-selected": (*SAMPLE, "DOWN", "DOWN"),
    "sample-warmup-selected": (*SAMPLE, "DOWN", "DOWN", "DOWN"),
    "trigger-exe": TRIGGER,
    "trigger-countdown": (*TRIGGER, "F2"),
    "timer-selected": (*TRIGGER, "F2", "DOWN"),
    "trigger-channel": (*TRIGGER, "F3"),
    "trigger-threshold": (*TRIGGER, "F3", "DOWN"),
    "graph": GRAPH,
    "graph-off": (*GRAPH, "F2"),
    "graph-coordinate": (*GRAPH, "DOWN", "F2"),
    "graph-analysis": ("D", "F5"),
}


def verify(emu: Path, staged: Path, model: str, work: Path) -> dict[str, object]:
    capture(emu, staged, model, work, ROUTES)
    return verify_frames(work, model)


def verify_frames(work: Path, model: str) -> dict[str, object]:
    glyphs = load_glyphs()
    checked = preserved = 0
    for name in ROUTES:
        stock, en, zh, back = (
            (work / tag / f"{name}.raw").read_bytes() for tag in ("stock", "en", "zh", "back")
        )
        require(stock == en == back and len(zh) == 1024, f"English fallback differs: {name}")
        fields: list[tuple[int, int, str, bool]] = []
        if name.startswith("channel"):
            fields = [(0, 0, "通道设置", False), (6, 32, "超声波", False)]
            if name == "channel":
                fields.append((0, 48, "量程", False))
            require(pixels(stock, 36, 48, 90, 8) == pixels(zh, 36, 48, 90, 8), "Range changed")
            preserved += 720
        elif name.startswith("sample"):
            mode = (
                "快速"
                if "fast" in name
                else "扩展"
                if "extended" in name
                else "实时"
                if "realtime" in name
                else "常规"
            )
            fields = [
                (0, 0, "采样设置", False),
                (72, 8, mode, not name.endswith("selected")),
                (
                    6,
                    16,
                    "采样间隔",
                    "interval-selected" in name
                    or "fast-selected" in name
                    or "extended-selected" in name,
                ),
                (6, 24, "采样数", "number-selected" in name),
            ]
            if name == "sample-realtime":
                require(
                    pixels(stock, 72, 16, 6, 8) == pixels(zh, 72, 16, 6, 8),
                    "Real-time interval changed",
                )
                require(
                    pixels(stock, 72, 24, 56, 8) == pixels(zh, 72, 24, 56, 8),
                    "Real-time sample count changed",
                )
                preserved += 496
                # The real-time duration is [0h01m40s], with the same
                # original digit/bracket positions as the normal duration.
                duration = "[0h01m40s]"
                sx = (21 - len(duration)) * 6
                dx = sx - 4 * 3
                for char in duration:
                    if char in "hms":
                        dx += 10
                    else:
                        require(
                            pixels(stock, sx, 32, 6, 8) == pixels(zh, dx, 32, 6, 8),
                            "Real-time duration digit changed",
                        )
                        dx += 6
                        preserved += 48
                    sx += 6
                require(sx == dx == 126, "Real-time duration alignment changed")
            else:
                preserved += sampling_pixels(stock, zh, "econ-" + name)
        elif name.startswith("trigger") or name == "timer-selected":
            fields = [
                (0, 0, "触发设置", False),
                (6, 8, "触发源", name not in ("timer-selected", "trigger-threshold")),
            ]
            if name in ("trigger-countdown", "timer-selected"):
                fields.append((66, 8, "倒计时", name != "timer-selected"))
                preserved += sampling_pixels(stock, zh, "econ-" + name)
            if name.startswith("trigger-channel") or name == "trigger-threshold":
                fields.extend(
                    (
                        (6, 24, "阈值", name == "trigger-threshold"),
                        (12, 32, "单位", False),
                        (6, 40, "边沿", False),
                    )
                )
                for x, y, width in ((66, 8, 18), (66, 24, 60), (66, 32, 60)):
                    require(
                        pixels(stock, x, y, width, 8) == pixels(zh, x, y, width, 8),
                        "Trigger value or unit changed",
                    )
                    preserved += width * 8
        elif name == "graph-analysis":
            fields = [
                (0, 0, "模式", False),
                (6, 8, "图", True),
                (6, 24, "图", False),
                (6, 40, "图", False),
            ]
            for y in (16, 32, 48):
                require(
                    pixels(stock, 0, y, 128, 8) == pixels(zh, 0, y, 128, 8), "Graph data changed"
                )
                preserved += 1024
        else:
            fields = [
                (0, 0, "绘图设置", False),
                (0, 8, "显示函数式", name != "graph-coordinate"),
                (0, 16, "坐标", name == "graph-coordinate"),
                (0, 24, "采集坐标轴", False),
                (0, 32, "实时滚动", False),
                (78, 8, "关" if name == "graph-off" else "开", name != "graph-coordinate"),
            ]
        for x, y, text, inverse in fields:
            for i, ch in enumerate(text):
                expected = tuple(
                    int(bool(row & (128 >> bit)) ^ inverse)
                    for row in glyphs[ch].rows[:7]
                    for bit in range(8)
                )
                require(
                    pixels(zh, x + i * 8, y, 8, 7) == expected,
                    f"Wrong form glyph: {name}/{ch}/{x + i * 8},{y}",
                )
                checked += 56
    return {
        "model": model,
        "pages": len(ROUTES),
        "frames": 4 * len(ROUTES),
        "glyph_pixels": checked,
        "numeric_pixels": preserved,
        "english_fallback": True,
        "flash_unchanged": True,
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
