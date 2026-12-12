# SPDX-License-Identifier: GPL-3.0-only
"""Render raw Emu98 128x64 LCD frame pairs without fractional scaling.

Optional Pillow dependency; no ROM, firmware, or flash files are read.
"""

import argparse
from pathlib import Path

from PIL import Image, ImageDraw

WIDTH, HEIGHT = 128, 64


def lcd(path: Path, scale: int) -> Image.Image:
    if scale < 1:
        raise ValueError("LCD scale must be a positive integer")
    raw = path.read_bytes()
    if len(raw) != WIDTH * HEIGHT // 8:
        raise ValueError(f"Expected a native 128x64 LCD frame: {path}")
    image = Image.frombytes("1", (WIDTH, HEIGHT), bytes(value ^ 255 for value in raw))
    return image.resize((WIDTH * scale, HEIGHT * scale), Image.Resampling.NEAREST)


def montage(stock: Path, localized: Path, names: list[str], scale: int) -> Image.Image:
    width, height = WIDTH * scale, HEIGHT * scale
    margin, gap, label, padding = 12, 12, 19, 12
    canvas = Image.new(
        "RGB",
        (margin * 2 + width * 2 + gap, margin * 2 + 22 + len(names) * (label + height + padding)),
        "white",
    )
    draw = ImageDraw.Draw(canvas)
    draw.text((margin, margin), "Stock", fill="black")
    draw.text((margin + width + gap, margin), "zh-CN", fill="black")
    for i, name in enumerate(names):
        y = margin + 22 + i * (label + height + padding)
        draw.text((margin, y), name, fill="black")
        for x, folder in ((margin, stock), (margin + width + gap, localized)):
            frame = lcd(folder / f"{name}.raw", scale)
            canvas.paste(frame.convert("RGB"), (x, y + label))
            draw.rectangle((x - 1, y + label - 1, x + width, y + label + height), outline="#bdbdbd")
    return canvas


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stock", type=Path, required=True)
    parser.add_argument("--localized", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--scale", type=int, choices=(1, 2, 3, 4, 5, 6), default=2)
    parser.add_argument("pages", nargs="+")
    args = parser.parse_args()
    montage(args.stock, args.localized, args.pages, args.scale).save(args.output)


if __name__ == "__main__":
    main()
