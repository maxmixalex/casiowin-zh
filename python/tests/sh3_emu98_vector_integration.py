# SPDX-License-Identifier: GPL-3.0-only
"""Native SH3 GII vector editor and Matrix/Vector switch regression.

Use a vector-capable original 02.04 GII archive, not the 02.08 IB update.
The exact stock LCD checks deliberately reject a different native entry path.
"""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from casiowin_zh.build import OS_END
from casiowin_zh.catalog import LOCALE, load_glyphs
from casiowin_zh.native import sha256
from emu98_integration import pixels, replay, require
from sh3_emu98_language_integration import press
from sh3_emu98_language_integration import verify as verify_language

MODEL = "fx-sh3-gii-experimental"
ROUTES = (
    ("matrix", ("MENU", "1", "F3")),
    ("list", ("F6",)),
    ("move", ("DOWN",)),
    ("move-back", ("UP",)),
    ("scroll", ("DOWN",) * 6),
    ("ans", ("DOWN",) * 20),
    ("wrap", ("DOWN",)),
    ("dim", ("F3",)),
    ("editor", ("2", "EXE", "1", "EXE", "EXE")),
    ("value", ("5", "EXE", "6", "EXE")),
    ("single", ("EXIT", "F1")),
    ("cancel", ("F6",)),
    ("reopen", ("EXE",)),
    ("all", ("EXIT", "F2")),
    ("cancel-all", ("F6",)),
    ("reopen-all", ("EXE",)),
    ("confirm-single", ("EXIT", "F1", "F1")),
    ("recreate", ("F3", "2", "EXE", "1", "EXE", "EXE", "5", "EXE", "6", "EXE")),
    ("confirm-all", ("EXIT", "F2", "F1")),
    ("matrix-back", ("F6",)),
    ("vector-back", ("F6",)),
)
EMPTY = "f6c8839d48126c27f42081c3dedcb4c93f753689040a14ceb2805aae4451a270"
MATRIX = "9653df228c232b471a7cd9527aeed555cf73aef26b2ddad804adda52c82c9cde"
VALUE = "467eea5aa53693e82e0029e75ce42ad1e532e1506ba5fa1d70f974bfe87a2106"
REOPEN = "e75b4c1f9a08eb5154307734b125f3569ab404a02314cf83903d738aed5c5bf4"
RESULTS = {
    **dict.fromkeys(("list", "wrap", "confirm-single", "confirm-all", "vector-back"), EMPTY),
    **dict.fromkeys(("matrix", "matrix-back"), MATRIX),
    "ans": "870811ad6c2b375f3bf34067079419f8f7eb60e5313721952869bbd13c596e6f",
    "editor": "a7c34ce9b0ac9772f5c5db388a69ae05a39e97e9d479ec2bef3f62a4f7933d7d",
    "value": VALUE,
    "recreate": VALUE,
    "reopen": REOPEN,
    "reopen-all": REOPEN,
    "cancel": "87e54957f6db702c99300f5ff69ab31ce721d7680ea5da38a850baa872cfe46d",
}


def verify_vector(emu: Path, work: Path) -> dict[str, object]:
    choose = press(
        "MENU", "G", "F3", *(["DOWN"] * 5), "F1", "EXIT", "F6", "DOWN", "F1", "EXIT", "EXIT"
    )
    restore = press(
        "MENU", "G", "F3", "F6", "UP", "F1", "EXIT", "F6", *(["UP"] * 5), "F1", "EXIT", "EXIT"
    )
    storage = []
    for tag, image, setup in (
        ("stock", "staged.bin", []),
        ("en", "localized.bin", []),
        ("zh", "localized.bin", choose),
        ("back", "localized.bin", choose + restore),
    ):
        commands = ["wait 25000000", *setup]
        for name, keys in ROUTES:
            commands.extend([*press(*keys), f"frame vector-{tag}-{name}.raw", "status"])
        commands.append(f"flash-save vector-{tag}-final.bin")
        statuses = replay(emu, work / image, work, commands, ["--strict-mmio", "--model", MODEL])
        require(
            all(s["exceptions"] == 0 and s["unknown_mmio"] == {} for s in statuses),
            "Native vector replay fault",
        )
        final = (work / f"vector-{tag}-final.bin").read_bytes()
        require(final[:OS_END] == (work / image).read_bytes()[:OS_END], "Vector changed boot/OS")
        storage.append(final[OS_END:])
    require(all(s == storage[0] for s in storage), "Vector storage differs")
    glyphs = load_glyphs(supplement=LOCALE / "glyphs-sh3.json")
    checked = outside = 0

    def check_text(frame: bytes, x: int, y: int, text: str, inverse: bool = False) -> None:
        nonlocal checked
        for char in text:
            rows = glyphs[char].rows[:7]
            expected = tuple(
                int(bool(row & (128 >> dx)) ^ inverse) for row in rows for dx in range(8)
            )
            require(pixels(frame, x, y, 8, 7) == expected, f"Wrong vector glyph {char} at {x},{y}")
            checked += 56
            x += 8

    editor = {"editor", "value", "reopen", "reopen-all", "recreate"}
    dialogs = {"dim", "single", "all"}
    for name, _ in ROUTES:
        stock, en, zh, back = (
            (work / f"vector-{tag}-{name}.raw").read_bytes()
            for tag in ("stock", "en", "zh", "back")
        )
        require(all(len(f) == 1024 for f in (stock, en, zh, back)), "Invalid vector frame")
        require(stock == en == back, f"Vector English fallback differs: {name}")
        if name in RESULTS:
            require(
                sha256(stock[:896]) == RESULTS[name], f"Unexpected original vector page: {name}"
            )
        fields: list[tuple[int, int, int]] = []
        if name not in editor:
            fields.append((0, 36, 0))
            if name not in dialogs:
                check_text(zh, 0, 0, "矩阵" if name.startswith("matrix") else "向量")
                for row in range(1, 7):
                    if name in ("cancel", "cancel-all") and row == 1:
                        continue  # original defined dimensions must stay exact
                    inverse = bool(pixels(stock, 120, row * 8, 1, 1)[0])
                    check_text(zh, 78, row * 8, "未定义", inverse)
                    fields.append((78, 102, row))
            elif name == "dim":
                check_text(zh, 12, 8, "维数")
                fields.extend(((12, 72, 1), (78, 102, 5), (78, 102, 6)))
            elif name == "single":
                check_text(zh, 12, 8, "删除向量")
                fields.extend(
                    ((12, 114, 1), (12, 114, 3), (12, 114, 4), (78, 102, 5), (78, 102, 6))
                )
            else:
                check_text(zh, 12, 8, "删除")
                check_text(zh, 12, 16, "全部向量")
                fields.extend(
                    ((12, 114, 1), (12, 114, 2), (12, 114, 4), (12, 114, 5), (78, 102, 6))
                )
        for row in range(7):
            for x in range(128):
                if any(lo <= x < hi and r == row for lo, hi, r in fields):
                    continue
                require(
                    pixels(stock, x, row * 8, 1, 8) == pixels(zh, x, row * 8, 1, 8),
                    f"Vector nontranslation pixels changed: {name}/{x}/{row}",
                )
                outside += 8
    return {
        "pages": len(ROUTES),
        "glyph_pixels": checked,
        "outside_field_pixels": outside,
        "reopened_vector": [5, 6],
        "english_fallback": True,
        "storage_byte_identical": True,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--work", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="csw-sh3-vector-") as folder:
        work = (args.work or Path(folder)).resolve()
        work.mkdir(parents=True, exist_ok=True)
        report = verify_language(args.emu98.resolve(), args.rom.resolve(), MODEL, work)
        report["vector"] = verify_vector(args.emu98.resolve(), work)
        print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
