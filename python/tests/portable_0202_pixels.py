# SPDX-License-Identifier: GPL-3.0-only
"""Check final early SH4A LCD pixels after portable_ui_audit.py --verify-english.

The Grid audit requires an observed, paired native row. These fixed fields
also exercise Mini text and fail if a whole label disappears from a trace.
"""

import argparse
import json
from pathlib import Path

from casiowin_zh.catalog import LOCALE, load_portable_glyphs
from emu98_integration import pixels, require
from portable_layout_audit import Field, field_raster

# Only the Han characters are checked. Editable names, parameter values,
# application state, formula, and punctuation outside each field stay native.
LABELS = (
    ("coverage-sys-reset-main", 44, 8, "确定重置"),
    ("coverage-sys-reset-main", 18, 16, "主存"),
    ("coverage-sys-reset-main", 30, 32, "是"),
    ("coverage-sys-reset-main", 30, 40, "否"),
    ("deep-list-delete", 12, 8, "删除列表"),
    ("extended-table-active-f2", 12, 8, "删除数表"),
    ("extended-program-edit-f3", 0, 0, "查找文本"),
    ("deep-catalog", 0, 0, "命令目录"),
    ("deep-stat6-linear1", 0, 0, "线性回归"),
    ("econ-storage-probe-edit", 0, 0, "编辑斜率"),
    ("econ-sampling-prompt", 11, 12, "传感器已连接"),
    ("econ-sampling-prompt", 11, 22, "连接线已插紧"),
    ("econ-sampling-prompt", 11, 32, "已完成采样"),
    *((f"econ-preview-sensor-{i:04}", 55, 25, "电导率") for i in range(15, 21)),
    ("econ-preview-sensor-0030", 55, 25, "光电门"),
    ("econ-preview-sensor-0089", 55, 25, "光电门转轮"),
)


def verify(work: Path) -> dict[str, int]:
    glyphs = load_portable_glyphs(LOCALE, "sh4a")
    checked = 0
    for name, x, y, text in LABELS:
        stock, zh, en, back = (
            (work / state / f"{name}.raw").read_bytes() for state in ("stock", "zh", "en", "back")
        )
        require(len(stock) == len(zh) == 1024, f"Truncated frame: {name}")
        require(stock == en == back, f"English fallback differs: {name}")
        width = 8 * len(text)
        require(
            pixels(stock, x, y, width, 7) != pixels(zh, x, y, width, 7),
            f"Unchanged field: {name} {text}",
        )
        errors, count = field_raster(zh, y, Field(x, x + width, text, 0), glyphs, inverse=False)
        require(not errors and count == width * 7, f"Wrong field: {name} {text} {errors}")
        checked += count
    return {"pages": len({row[0] for row in LABELS}), "fields": len(LABELS), "pixels": checked}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.work)))


if __name__ == "__main__":
    main()
