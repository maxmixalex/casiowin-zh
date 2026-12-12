# SPDX-License-Identifier: GPL-3.0-only
"""Native 02.02 miscellaneous regression and scoped 02.03 SYSTEM/RUN-MAT replay."""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from casiowin_zh.build import OS_END, OS_START
from casiowin_zh.catalog import object_dict
from casiowin_zh.native import sha256
from casiowin_zh.portable_mini import build_mini_experiment
from casiowin_zh.porting import build_menu_only
from emu98_integration import keys, pixels, replay, require

EDIT = ("3", "F1", "F2", "1", "EXE")
SAMPLE = ("D", "F1", "F2", "DOWN", "EXE")
TIMER = ("D", "F1", "F2", "DOWN", "DOWN", "EXE", "F2")
MATRIX = ("1", "F3", "F1")
MATRIX_CREATE = (*MATRIX, "F3", "2", "EXE", "2", "EXE", "EXE")
MATRIX_VALUE = (*MATRIX_CREATE, "EXE", "5", "EXE")
MATRIX_LIST = (*MATRIX_VALUE, "EXIT")
ROUTES = {
    "eact-list": ("3",),
    "eact-data": ("3", "F1"),
    "eact-road": ("3", "DOWN", "F1"),
    "eact-delete": (*EDIT, "F6", "F2"),
    "eact-cancel": (*EDIT, "F6", "F2", "F6"),
    "eact-capacity": (*EDIT, "2", "+", "3", "EXE", "F1", "F4"),
    "eact-save": (*EDIT, "2", "+", "3", "EXIT", "F1"),
    "conic-focus": ("9", "EXE", "1", "EXE", "F6", "F5", "F1"),
    "conic-vertex": ("9", "EXE", "1", "EXE", "F6", "F5", "F4"),
    "conic-radius": (
        "9",
        *("DOWN",) * 4,
        "EXE",
        "0",
        "EXE",
        "0",
        "EXE",
        "2",
        "EXE",
        "F6",
        "F5",
        "F5",
        "F2",
    ),
    "dynamic-list": ("6",),
    "dynamic-parametric": ("6", "F3", "F3"),
    "dynamic-setup": ("6", "SHIFT", "MENU"),
    "dynamic-error": ("6", "F4"),
    "system-main": ("G",),
    "system-contrast": ("G", "F1"),
    "system-power": ("G", "F2"),
    "system-reset": ("G", "F5"),
    "system-reset-next": ("G", "F5", "F6"),
    "system-reset-cancel": ("G", "F5", "F1", "F6"),
    "econ-main": ("D",),
    "econ-advanced": ("D", "F1", "F2"),
    "econ-preview": ("D", "OPTN"),
    "econ-channel": ("D", "F1", "F2", "EXE"),
    "econ-channel-casio": ("D", "F1", "F2", "EXE", "F1"),
    "econ-channel-vernier": ("D", "F1", "F2", "EXE", "F2"),
    "econ-sample-normal": ("D", "F1", "F2", "DOWN", "EXE"),
    "econ-sample-fast": ("D", "F1", "F2", "DOWN", "EXE", "F2"),
    "econ-sample-extended": ("D", "F1", "F2", "DOWN", "EXE", "F4"),
    "econ-sample-interval-selected": ("D", "F1", "F2", "DOWN", "EXE", "DOWN"),
    "econ-trigger-exe": ("D", "F1", "F2", "DOWN", "DOWN", "EXE"),
    "econ-trigger-countdown": ("D", "F1", "F2", "DOWN", "DOWN", "EXE", "F2"),
    "econ-graph-setup": ("D", "F1", "F2", "DOWN", "DOWN", "DOWN", "EXE"),
    "econ-probes-empty": ("D", "F1", "F2", "DOWN", "DOWN", "DOWN", "DOWN", "EXE"),
    "econ-initialize-confirm": ("D", "F1", "F2", "DOWN", "DOWN", "DOWN", "DOWN", "DOWN", "EXE"),
    "econ-setup-name": ("D", "F2", "F2"),
    "econ-converter-empty-name": ("D", "F3", "F4"),
    "econ-wizard-duration": ("D", "F1", "F1", "F1", "EXE"),
    "econ-assign-custom": ("D", "F1", "F2", "EXE", "F3"),
    "run-math": ("1", "1", "/", "0", "EXE"),
    "run-syntax": ("1", "1", "+", "EXE"),
    "run-setup": ("1", "SHIFT", "MENU"),
    "econ-sample-fast-selected": (*SAMPLE, "F2", "DOWN"),
    "econ-sample-extended-selected": (*SAMPLE, "F4", "DOWN"),
    "econ-sample-number-selected": (*SAMPLE, "DOWN", "DOWN"),
    "econ-sample-warmup-selected": (*SAMPLE, "DOWN", "DOWN", "DOWN"),
    "econ-timer-selected": (*TIMER, "DOWN"),
    "run-matrix-list": MATRIX,
    "run-matrix-dim": (*MATRIX, "F3"),
    "run-matrix-dim-n": (*MATRIX, "F3", "2", "EXE"),
    "run-matrix-create": MATRIX_CREATE,
    "run-matrix-value": MATRIX_VALUE,
    "run-matrix-reopen": (*MATRIX_LIST, "EXE"),
    "run-matrix-defined": MATRIX_LIST,
    "run-matrix-delete": (*MATRIX_LIST, "F1"),
    "run-matrix-delete-all": (*MATRIX_LIST, "F2"),
    "run-matrix-cancel": (*MATRIX_LIST, "F1", "F6", "EXE"),
    "run-matrix-deleted": (*MATRIX_LIST, "F1", "F1"),
}


# Reviewed Chinese frames for the initialized 2011.0801.1932 fixture.
GOLDENS = {
    "conic-focus": "e09dcee511e71fbfd2650ea324ebbd45581a774ebcbd0e441089c84cb05704eb",
    "conic-radius": "c202abd2281c3d7202671559dcbf94ae44a41a54b8c9b83387aa88fabd4cc997",
    "conic-vertex": "90c77c49f084aee7288ecd38cd1e07ff20c296830807354d111e02440a6afe51",
    "dynamic-error": "9ce94505bc2698bdfe8415decb4fe1c9aa9fe9ce6ac4f04df6e955ad58354eaa",
    "dynamic-list": "7dbb8f73e7b20dba69853b81f2925b38ff38ec22f4722c22b2643c176035d1a5",
    "dynamic-parametric": "2d490c38afe29519b5b42affc1f3abdce01da077194ac620a666b20d506d4999",
    "dynamic-setup": "624a376ab973db7a61ece41cc738baa8eebd3a9f04db3fe532cae9f466271d34",
    "eact-cancel": "ef64d543d6311e96740382e86388bb3b07032622b5f13261b24609d89b17414a",
    "eact-capacity": "2ac205d423da0edb56a343b684ba5fde1192eaa2984e81156ec8d0f1c90afb84",
    "eact-data": "937e24f54435376981656db0c1b54f5513d540dc341d5ba65ef77b6e67174b06",
    "eact-delete": "b327177cac69da0172cbd5923dd68554dcdbfc7e340d4895beebb7b81537dce9",
    "eact-list": "62ceb42c81fabb516fe9fb6dba3a51538e1a1d88bbc78353c45ce4837b33ef39",
    "eact-road": "fccd58e29bbb87a1115549710e13575ad41822bb0c5f41a7c0bafceaeff079bf",
    "eact-save": "7dc5e096f7a5367f436c117ef25babffbeeab8a36fb9b14ca926a30b4ce440e4",
    "system-contrast": "82a4411d53e2e8ed9ddaf74f38272b161d10f665b07fe302936b294f36178294",
    "system-main": "7aab6f240c925fdbf77f0c59ec780a1e2345ad8a801d15b92bd81a8a666489cd",
    "system-power": "06cb13169c28a2d40c8d9636e97306576c5a1afba235dff0c6025eba6987fda3",
    "system-reset": "c4ebde8c94fe6704ff4a2a0fe4a93ab825f4ddbbaa190dee0e72afae41f70e41",
    "system-reset-next": "9a90373ed9bb069a5470a6796e31aff9e1a0450bab429756f3e71179a5b93707",
    "system-reset-cancel": "c4ebde8c94fe6704ff4a2a0fe4a93ab825f4ddbbaa190dee0e72afae41f70e41",
    "econ-main": "7d627d77e665995b8a904791adfc0e3b246db47e8c21ba5a729c2c37a9fe39e3",
    "econ-advanced": "e8e01adecaecfe16a2bd50abd1be311c9ff9e009d6fcdc3284877f597434e0df",
    "econ-preview": "4ed61816e59884130f29fb4d1c2ce747f35d69ea4aecbd29518cd934e5982115",
    "econ-channel": "feeb7c32f563c189242fe2ec825ba238489976b51e4c68b721329870027a7cd5",
    "econ-channel-casio": "cd2958f1d435d269cb1976beb97a10ff77d1c92055c679668f9c338a6a0fc520",
    "econ-channel-vernier": "15ee75362a319ccaa464e439272ac4df2fa9e60fcc34d10894981a00f3dd1af1",
    "econ-sample-normal": "933aae3721509e5804cdfb7063d0a32fb3bbceabdc3573352613a9055312eec8",
    "econ-sample-fast": "42ffb40eb182061eec5ca41cec6cba9f59092daa1ef53860089c759abbc1bbcb",
    "econ-sample-extended": "d776781a0f56d62462a30bf1e3d36b4b49b9a5ab46a28d4aa137ea0e2cea2a03",
    "econ-sample-interval-selected": "f3b567c1799f207f141f634e3d3102ae2e3a9202cf6a003b42fb4dbf288c185d",
    "econ-trigger-exe": "c68dc2468bcf862ddd6a40cb5912f786c7bbca9738ae51533f56606f46a069fa",
    "econ-trigger-countdown": "c4edbfdb44caa8b7df5b44e1df90596826cc3d436cf0e9cc8f5dcc3587df8743",
    "econ-graph-setup": "2b4949c26bbc9e8a6895f5297d8a952f193a22dc356fe501483dfcb67fa3b62e",
    "econ-probes-empty": "a1be3a629258ce82165537472ca6f7ae4501a73988a77c49e6b5cd07c8807665",
    "econ-initialize-confirm": "8da3692217509f8a751c745d88f3246be6a2ccf63fdd15b11dec45116ba258ac",
    "econ-setup-name": "59241d006ac0c83da78c933b6b37814fc5262f75d364cbbef53e634cfa15e566",
    "econ-converter-empty-name": "637bd82b808cd4308e5165b707b844d4b203c949f63d8418b456d278413a2a17",
    "econ-wizard-duration": "f768bf04ca20199163218b0b14523bed5ca133f7992df16b0e43426ad87355bf",
    "econ-assign-custom": "ef01fd27898a4c6199948761d0861e75038d88545142498acd5cac1eb9050038",
    "run-math": "22cb689bf743caf254eff0b442cd65309cd13f47b104834fd6a0f7fc0d3d664b",
    "run-syntax": "9aa0c268848691404c505dd3ff9dfe7564f591410a410ef9f4692076ccef023e",
    "run-setup": "c19cc567b7a3c9ca545f17a7ac43f631cb61c6c4c41354946b8520001c9e7501",
    "econ-sample-extended-selected": "387cf5dadef5a0041b9f0bc03ae0132ed1155c3506d5c891f0e3591856e2ce98",
    "econ-sample-fast-selected": "79585059f666e3b684fb3742904cd0663bbc78f50b2d813585789aed21fcc5ea",
    "econ-sample-number-selected": "270f7cd03a0e56a53d8ce5a368f1bd475a65dde1ed38c5bf5f29e112a9db2faa",
    "econ-sample-warmup-selected": "e031e8251893e6d95fa5216132efec58151a98c38b42935c7aa31c049b645041",
    "econ-timer-selected": "37f78e738176f776833bc0792a5f68191f96e89c3f15bd96cf2e7c8cdd83faf6",
    "run-matrix-cancel": "7479a10ff926f376dfc519e660605b94408fb125e6dbc9b61390a579c07fba06",
    "run-matrix-create": "9fe3d85d64fed5a92e62f5510bfc17ea37aab7c422befd9b0e21135c7e89ab8b",
    "run-matrix-defined": "76d7491b8270f30c24768f906830d4a357ae2e69f90fadfbb211c8dd20030d07",
    "run-matrix-delete": "8430494656b012ae18c8d8ed91721184cef6adedb041c6e5aa5b9d89ce19f882",
    "run-matrix-delete-all": "2a9312c00d106eb1aa901181b1237c6172d6fa97ca8bd4ac37778bb18c44ebc9",
    "run-matrix-deleted": "f0a6dc84a16906249ec96c5ec621280bb35a4363676717674689cd2ee22433a6",
    "run-matrix-dim": "d8cf1614010538797008724be3ae95c31f8f5305774abd7aa7139adb7e2c6c06",
    "run-matrix-dim-n": "904874d2cbf486e5d7b8e2e44f69b20f43d5f639d6afc0609479551072fa54ed",
    "run-matrix-list": "f0a6dc84a16906249ec96c5ec621280bb35a4363676717674689cd2ee22433a6",
    "run-matrix-reopen": "7479a10ff926f376dfc519e660605b94408fb125e6dbc9b61390a579c07fba06",
    "run-matrix-value": "cced43caadc62a43ba0c4a7d5ddf05673c679ed5949e163e0b4ddf67822b3234",
}


def sampling_pixels(stock: bytes, zh: bytes, name: str) -> int:
    """Verify numeric glyphs, spacing and right edge of the native duration."""
    if name.startswith("econ-sample-"):
        number, duration = (
            ("20", "[0h00m00.1s]")
            if "fast" in name
            else ("5", "[8h20m00s]")
            if "extended" in name
            else ("0.02", "[0h00m02s]")
        )
        width = 6 * len(number)
        require(
            pixels(stock, 72, 16, width, 8) == pixels(zh, 72, 16, width, 8),
            f"Interval digits changed: {name}",
        )
        require(
            pixels(stock, 72, 24, 56, 8) == pixels(zh, 72, 24, 56, 8),
            f"Sample count changed: {name}",
        )
        inverted = name.endswith("interval-selected") or name in (
            "econ-sample-fast-selected",
            "econ-sample-extended-selected",
        )
        require(
            set(pixels(zh, 72 + width, 16, 2, 8)) == {int(inverted)},
            f"Interval unit gap changed: {name}",
        )
        checked = (width + 56 + 2) * 8
        sx = (21 - len(duration)) * 6
        units = sum(c in "dhms" for c in duration)
        dx = sx - 3 * units
        gap = 2 if dx >= units else 1
        if gap == 2:
            dx -= units
        for char in duration:
            if char in "dhms":
                require(
                    set(pixels(zh, dx, 32, gap, 8)) == {0}, f"Duration unit spacing changed: {name}"
                )
                checked += gap * 8
                dx += 8 + gap
            else:
                require(
                    pixels(stock, sx, 32, 6, 8) == pixels(zh, dx, 32, 6, 8),
                    f"Duration digit or bracket changed: {name}",
                )
                checked += 48
                dx += 6
            sx += 6
        require(sx == dx == 126, f"Duration lost right alignment: {name}")
        return checked
    if name in ("econ-trigger-countdown", "econ-timer-selected"):
        require(
            pixels(stock, 66, 16, 6, 8) == pixels(zh, 66, 16, 6, 8),
            f"Countdown digits changed: {name}",
        )
        require(
            set(pixels(zh, 72, 16, 2, 8)) == {int(name == "econ-timer-selected")},
            f"Countdown unit gap changed: {name}",
        )
        return 64
    return 0


# 02.03 opens the matrix manager directly with F3. These are deliberately
# scoped goldens: page-two reset labels and matrix dialog titles remain English.
MODERN_ROUTES = {
    "system-reset": ("G", "F5"),
    "system-reset-next": ("G", "F5", "F6"),
    "modern-matrix-list": ("1", "F3"),
    "modern-matrix-delete": ("1", "F3", "F1"),
    "modern-matrix-delete-all": ("1", "F3", "F2"),
    "modern-matrix-dim": ("1", "F3", "F3"),
}
MODERN_GOLDENS = {
    "system-reset": GOLDENS["system-reset"],
    "system-reset-next": "dd8c25b92f3f5fccf52be1f5f05de9500b4a3d56d79d8d912922682b5309c195",
    "modern-matrix-list": "f0a6dc84a16906249ec96c5ec621280bb35a4363676717674689cd2ee22433a6",
    "modern-matrix-delete": "c9cd942a9dcde161423536b5f4cd20f8c059980afb8251079332826c5010898c",
    "modern-matrix-delete-all": "9f4e9f459188568767eaf1f873c7f14cf7532a20718f5adeea725dff7ac92210",
    "modern-matrix-dim": GOLDENS["run-matrix-dim"],
}


def verify(emu: Path, staged: Path, work: Path, *, modern_203: bool = False) -> dict[str, object]:
    routes = MODERN_ROUTES if modern_203 else ROUTES
    goldens = MODERN_GOLDENS if modern_203 else GOLDENS
    original = staged.read_bytes()
    experiment = build_mini_experiment(original)
    result = experiment.render
    require(
        result.abi.architecture == "sh4a" and result.abi.legacy != modern_203,
        "Expected SH4A fixture ABI",
    )
    menu, _, _ = build_menu_only(original)
    require(original[OS_END:].count(result.language) == 1, "Missing staged G1L")
    require(original[OS_END:].count(menu) == 1, "Missing staged G1N")
    require(result.image[:OS_START] == original[:OS_START], "Bootcode changed")
    require(result.image[OS_END:] == original[OS_END:], "Storage changed")
    inverse = bytearray(result.image)
    for offset, before, after in result.ranges:
        require(inverse[offset : offset + len(after)] == after, "Reverse source differs")
        inverse[offset : offset + len(before)] = before
    require(bytes(inverse) == original, "Exact inverse failed")
    localized = work / "localized.bin"
    localized.write_bytes(result.image)
    choose = keys(
        "MENU",
        "G",
        "F3",
        *("DOWN",) * 5,
        "F1",
        "EXIT",
        "EXIT",
        "MENU",
        "G",
        "F3",
        "F6",
        "DOWN",
        "F1",
        "EXIT",
        "EXIT",
        "MENU",
    )
    restore = keys(
        "MENU",
        "G",
        "F3",
        "F6",
        "UP",
        "F1",
        "EXIT",
        "F6",
        *("UP",) * 5,
        "F1",
        "EXIT",
        "EXIT",
        "MENU",
    )
    initial = ["usb-enable", "wait 25000000", *keys("MENU", "G", "MENU")]

    def run(tag: str, rom: Path, setup: list[str]) -> set[str]:
        folder = work / tag
        folder.mkdir()
        commands = [*initial, *setup, "snapshot-save start.snap"]
        for name, route in routes.items():
            commands.extend(
                [
                    "snapshot-load start.snap",
                    *keys(*route),
                    f"frame {name}.raw",
                    "status",
                    f"flash-save {name}.bin",
                ]
            )
        statuses = replay(emu, rom, folder, commands, ["--model", "gii-sh4a-experimental"])
        require(all(s["exceptions"] == 0 for s in statuses), f"CPU exception: {tag}")
        for name in routes:
            require(
                (folder / f"{name}.bin").read_bytes()[:OS_END] == rom.read_bytes()[:OS_END],
                f"Boot/OS changed: {tag}/{name}",
            )
        return {addr for s in statuses for addr in object_dict(s["unknown_mmio"])}

    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {
            tag: pool.submit(run, tag, rom, setup)
            for tag, rom, setup in (
                ("stock", staged, []),
                ("en", localized, []),
                ("zh", localized, choose),
                ("back", localized, choose + restore),
            )
        }
        mmio = {tag: job.result() for tag, job in futures.items()}
    for tag in ("en", "zh", "back"):
        require(mmio[tag] <= mmio["stock"], f"New unknown MMIO: {tag}")
    frames: dict[str, str] = {}
    checked = 0
    for name in routes:
        stock, en, zh, back = (
            (work / tag / f"{name}.raw").read_bytes() for tag in ("stock", "en", "zh", "back")
        )
        require(stock == en == back, f"English fallback differs: {name}")
        require(sha256(zh) == goldens[name], f"Chinese LCD differs: {name}")
        expected_storage = (work / "stock" / f"{name}.bin").read_bytes()[OS_END:]
        for tag in ("en", "zh", "back"):
            require(
                (work / tag / f"{name}.bin").read_bytes()[OS_END:] == expected_storage,
                f"Storage differs: {name}/{tag}",
            )
        if name.startswith("conic-"):
            # Preserve displayed coordinates, radius, equations and graph. The
            # graph analysis label is the only translated region (bottom right).
            require(
                pixels(stock, 0, 0, 128, 48) == pixels(zh, 0, 0, 128, 48),
                f"Graph geometry differs: {name}",
            )
            require(
                pixels(stock, 0, 48, 104, 9) == pixels(zh, 0, 48, 104, 9),
                f"Graph analysis body differs: {name}",
            )
            require(
                pixels(stock, 0, 57, 128, 7) == pixels(zh, 0, 57, 128, 7),
                f"Numeric result differs: {name}",
            )
            checked += 128 * 55 + 104 * 9
        if name == "system-power":
            require(stock[896:] == zh[896:], "Numeric power menu changed")
            checked += 1024
        if name.startswith("system-reset"):
            require(
                pixels(stock, 0, 0, 30, 8) == pixels(zh, 0, 0, 30, 8),
                "Left banner ornament changed",
            )
            require(
                pixels(stock, 96, 0, 30, 8) == pixels(zh, 94, 0, 30, 8),
                "Right banner ornament changed",
            )
            checked += 480
        checked += sampling_pixels(stock, zh, name)
        if name in (
            "run-matrix-create",
            "run-matrix-value",
            "run-matrix-reopen",
            "run-matrix-cancel",
        ):
            require(stock[:896] == zh[:896], f"Matrix editor data changed: {name}")
            checked += 7168
        if name in ("run-matrix-dim", "run-matrix-dim-n"):
            require(
                pixels(stock, 12, 24, 104, 16) == pixels(zh, 12, 24, 104, 16),
                f"Matrix dimensions changed: {name}",
            )
            checked += 1664
        frames[name] = sha256(zh)
    require(staged.read_bytes() == original, "Original staged image changed")
    return {
        "pages": len(frames),
        "compat_rules": experiment.compat_context_rules,
        "nontranslation_pixels": checked,
        "storage_identical": True,
        "exact_inverse": True,
        "unknown_mmio": sorted(mmio["stock"]),
        "strict_mmio": False,
        "frames": frames,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--staged", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--modern-203", action="store_true")
    args = parser.parse_args()
    if args.out is not None:
        args.out.mkdir()
        report = verify(
            args.emu98.resolve(),
            args.staged.resolve(),
            args.out.resolve(),
            modern_203=args.modern_203,
        )
    else:
        with TemporaryDirectory(prefix="csw-misc-") as directory:
            report = verify(
                args.emu98.resolve(),
                args.staged.resolve(),
                Path(directory),
                modern_203=args.modern_203,
            )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
