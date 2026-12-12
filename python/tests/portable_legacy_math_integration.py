# SPDX-License-Identifier: GPL-3.0-only
"""Native legacy SH4A math regression with both Chinese resources selected.

Use a disposable initialized 02.02 full ROM staged with both current language
resources through guest USB. Permissive MMIO only; no hardware admission.
"""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from casiowin_zh.build import OS_END, OS_START
from casiowin_zh.catalog import object_dict
from casiowin_zh.native import sha256
from casiowin_zh.portable_mini import build_mini_experiment
from casiowin_zh.porting import build_menu_only
from emu98_integration import keys, replay, require
from sh3_emu98_chart_solver_integration import SCENARIOS as NUMERICAL_ROUTES
from sh3_emu98_math_integration import SCENARIOS as MATH_ROUTES
from sh3_emu98_math_settings_integration import SCENARIOS as SETTING_ROUTES

# Independent type changes exercise the same heading caller with the original
# mathematical type suffixes, including the exact parameter form.
TYPES = {
    "graph-y": ("5",),
    "graph-r": ("5", "F3", "F2"),
    "graph-param": ("5", "F3", "F3"),
    "graph-x": ("5", "F3", "F4"),
    "graph-ineq": ("5", "F3", "F6", "F1"),
    "table-y": ("7",),
    "table-r": ("7", "F3", "F2"),
    "table-param": ("7", "F3", "F3"),
    "dyna-y": ("6",),
    "dyna-type": ("6", "F3"),
    "dyna-r": ("6", "F3", "F2"),
    "dyna-param": ("6", "F3", "F3"),
    "recur-n": ("8", "F3", "F1"),
    "recur-n1": ("8", "F3", "F2"),
    "recur-n2": ("8", "F3", "F3"),
}
ROUTES = {
    "equation": (
        *MATH_ROUTES["equation"],
        ("poly-existing", ("EXIT", "EXIT", "EXIT", "MENU", "A", "F2")),
    ),
    "graph": MATH_ROUTES["graph"],
    "table": MATH_ROUTES["table"],
    "window": SETTING_ROUTES["window"],
    "recurrence": NUMERICAL_ROUTES["recurrence"],
    "solver": NUMERICAL_ROUTES["solver"],
    "graphsolve": NUMERICAL_ROUTES["graphsolve"],
}
PAGES = (
    *(f"type-{name}" for name in TYPES),
    *(f"{scenario}-{name}" for scenario, routes in ROUTES.items() for name, _ in routes),
)

# Reviewed complete LCD frames of the initialized legacy fixture.
GOLDENS = {
    "type-graph-y": "09a58112700a3e2a599391a1f2081b07dc46ce874614392d777a20d480df64d5",
    "type-graph-r": "2858baa5c4f8c2f1cce0dd93c2f5716174091c58b2cf72dfe3639508a3771d6d",
    "type-graph-param": "42b8bfc90cb35c3721c04a56104e1e4c71de434e6cdbced761055457b4dddbbd",
    "type-graph-x": "88ade4957cd273ddc3a52bd373b1b9ecf6241cf85869c4c578cb16114be948a6",
    "type-graph-ineq": "d33e2f28964ae68a0ccad1ebbb4c9deea5b3dbaebd13f95657bf3165d296826c",
    "type-table-y": "8995310dcf81912c007bddec020888cef4a7df06a09bf516a78e8c60660c72b8",
    "type-table-r": "d2646d84da257b8f77fccb7f7fe3640c878b1cb501d0bb2d36e3dfed8394bc13",
    "type-table-param": "a1de7b8955be709412638ca54dff07a2ac6c88f48571a750dd78ba36bc96cadb",
    "type-dyna-y": "7dbb8f73e7b20dba69853b81f2925b38ff38ec22f4722c22b2643c176035d1a5",
    "type-dyna-type": "d16cbf0fdce0f9b978e139984f8064bc8ca53cef41a79c304fb8f844f4647a3e",
    "type-dyna-r": "0bec2a2af669f5166db481660b730727f8c6ea037269d5f846800175799e0d9e",
    "type-dyna-param": "2d490c38afe29519b5b42affc1f3abdce01da077194ac620a666b20d506d4999",
    "type-recur-n": "713cfe19034cc4cedcd9a3d559961990d8a8af0c07d8c4501a86b1a0522b91a2",
    "type-recur-n1": "d90782c13fe626c15f3de52f8b6ecad43b97d70f999e54e505e6f4424dc14037",
    "type-recur-n2": "bc5bf08c1855cc0c26eebb23d45596c1d7af365f61eba5628a808c0024329471",
    "equation-root": "de54aa348c2c8e8f9a125f413aaa42ffeba95ba0c5067603ff5776fc00f210a0",
    "equation-sim-select": "31781f2c832a971a71d663879072ed78ac97d2a3c2b5cd9ec33c2898a0c142cc",
    "equation-sim-input": "5ebb421855de5bee951918db9ea188d88dd4e3bd095b4adb3b9ccb240189657e",
    "equation-sim-result": "944389309c6d5f3560e8b807cc4cca724418d6df67f84360a5ef6de013699632",
    "equation-poly-select": "c481dd6951f8ff4cc0098400f55e7790ab6c94aca67ec23a90055a7c8cb81dab",
    "equation-poly-input": "c81d5bec3d455266f2f2a46a77d7a669f8bc72eebdc6ebf1cdbff53cd16116ed",
    "equation-poly-result": "90e6aaf5d5cf0a1c167f0d151b9833211c94d2709b0cef821d7925e608468731",
    "equation-poly-existing": "18810cae581baf90e3b36111189a91b62b311434ccbc5ef362bde24ae0c86442",
    "graph-root": "09a58112700a3e2a599391a1f2081b07dc46ce874614392d777a20d480df64d5",
    "graph-type": "6dbe5e48b6641ea5b0ba92ec07e46dfd5dea68b2c89149cddac2fee814ae5ec2",
    "graph-param": "42b8bfc90cb35c3721c04a56104e1e4c71de434e6cdbced761055457b4dddbbd",
    "graph-return": "09a58112700a3e2a599391a1f2081b07dc46ce874614392d777a20d480df64d5",
    "graph-function": "743a638ed0e3f6203eddef9ebd38fb033163c2ca6224b0d02bea41812d1597c4",
    "graph-draw": "fb7b54ba777b00c580c48837f8f7370996edf278c1859d10914d31f4054a1b2d",
    "table-root": "8995310dcf81912c007bddec020888cef4a7df06a09bf516a78e8c60660c72b8",
    "table-settings-start": "71f346bbb29f8cbd636ef4dd59ba77e108432629c12d49bfc5c5ad8aa86a84a3",
    "table-settings-end": "c934438af17cbe9d07ddf62a0b5bb87907a595542c22a9f6a69f20bf60d5d260",
    "table-settings-step": "a06086f6884c01234a1d858b9bbb3e35b4e9b5197c8e40e719149595b7140d24",
    "table-function": "5f06b281b393d181a7aa9c43cf43cd66c9efa04130aa4acc10701c5ff42ff300",
    "table-values": "c228d2563db020576493e9dfacd7b180ab9a125863694a50004fce77f9b51d8f",
    "window-xmin": "caf752f4eb25fd249d375182e5944c4e263e48ec5be506cd6ccf08feff8309a7",
    "window-xmax": "9ec2ac6d4b0595b2327c5adbb63fd1fbe9b9de675fe5d26b714d374545a1ad82",
    "window-xscale": "e1239854f881096707b6f363b03f1818f23f5d46e7793b3a7e310b47593d5a4f",
    "window-dot": "5f6fa5d5f4c17ca3db2258f73725540b87c9903b90497b665eff1520a7e120cb",
    "window-ymin": "53ab3bf19158e58381d3885aec79ec5081c4b1febdcdf8522988db7671900f20",
    "window-ymax": "63da9c48de46f6fd1fdf11700fc7c5b1869af17003eb1263f431d7dd66c350f0",
    "window-yscale": "577b4ec293560bc8ddd0da25c97705879e08582e277197e6f9d7622fca91a68d",
    "window-tmin": "f666f168506b5d1d9228da526e8b18153d0c8b0d3617452d312496c004c3cc2e",
    "window-tmax": "80ad142bbd039dccb834305741588b3174ca274850845bbaafb0e25e0afb6ee4",
    "window-pitch": "42d7acbc127368c8b3378997f20a836efe97d08bde3c998c0e784c2e3ae05143",
    "recurrence-root": "713cfe19034cc4cedcd9a3d559961990d8a8af0c07d8c4501a86b1a0522b91a2",
    "recurrence-expr": "b66dfaf957986b7938825cd2423d46dfdb129cccd80f5ecaad79d9be2d372e35",
    "recurrence-range": "af5f3e19310851c973fdb27aaea9bbdece666943f8a832982b8ae8fa47a8c16c",
    "recurrence-table": "78a8460abaaee2848ef2385cd7423e105e9ee649772a8944e6028709815c3f83",
    "solver-menu": "33020ca91df69d870bb62f2fe32a315816053b5cb2a4fbefb50068e53ff3be96",
    "solver-expr": "7cd74b3f010374123653e0ac09f844050a32d242a84d8f3ab540f217be7acae4",
    "solver-lower": "630f45a46f747ab3e6cef3d0b2ae05bdb556a336fc63742587468751fd1c0ff4",
    "solver-upper": "12ddba69165753450a74beeb2592057eab67237a8b0e7e8bc3b17691bc58984f",
    "solver-solved": "e7242394b5ecd8121279a1d33f50c7cbdf57cbd23edd12e74316d1db89d34472",
    "graphsolve-root": "09a58112700a3e2a599391a1f2081b07dc46ce874614392d777a20d480df64d5",
    "graphsolve-formula": "743a638ed0e3f6203eddef9ebd38fb033163c2ca6224b0d02bea41812d1597c4",
    "graphsolve-draw": "fb7b54ba777b00c580c48837f8f7370996edf278c1859d10914d31f4054a1b2d",
    "graphsolve-analysis": "0a4ff53db77d1f90b62fd92ac6ce041e374b8925062725009b48f29d775820f8",
    "graphsolve-result": "4e51e8f958339a79735143ad95a54352573785545a7185ed800c047b736ae489",
}


# Native grid cell ranges [start, end), at the specified eight-pixel row.
# The colon/type suffix, equations, numeric fields and cursor locations are
# not translation fields. Parameter headings retain their exact colon.
FIELDS: dict[str, tuple[tuple[int, int, int], ...]] = {
    **{
        f"type-{name}": ((0, 12, 0), (13, 21, 0)) if name.endswith("param") else ((0, 12, 0),)
        for name in TYPES
        if not name.startswith("recur-")
    },
    **{f"type-{name}": ((0, 21, 0),) for name in TYPES if name.startswith("recur-")},
    **{f"graph-{name}": ((0, 12, 0),) for name in ("root", "type", "return", "function")},
    "graph-param": ((0, 12, 0), (13, 21, 0)),
    "table-root": ((0, 12, 0),),
    "table-function": ((0, 12, 0),),
    **{
        f"table-settings-{name}": ((0, 21, 0), (1, 6, 3), (1, 6, 4), (1, 6, 5))
        for name in ("start", "end", "step")
    },
    "equation-root": ((0, 21, 0), (0, 21, 3), (3, 21, 4), (3, 21, 5), (3, 21, 6)),
    "equation-sim-select": ((0, 21, 0), (0, 21, 1), (10, 18, 3), (0, 21, 6)),
    "equation-poly-select": ((0, 21, 0), (0, 21, 1), (0, 21, 6)),
    "equation-poly-existing": ((0, 21, 0), (0, 21, 1), (12, 18, 3), (0, 21, 6)),
    **{
        f"window-{name}": ((0, 21, 0), *((0, 6, row) for row in range(1, 7)))
        for name in ("xmin", "xmax", "xscale", "dot", "ymin", "ymax", "yscale")
    },
    "window-tmin": ((0, 21, 0), *((0, 6, row) for row in range(1, 6)), (2, 6, 6)),
    "window-tmax": ((0, 21, 0), *((0, 6, row) for row in range(1, 5)), (2, 6, 5), (2, 6, 6)),
    "window-pitch": (
        (0, 21, 0),
        *((0, 6, row) for row in range(1, 4)),
        *((2, 6, row) for row in range(4, 7)),
    ),
    "recurrence-root": ((0, 21, 0),),
    "recurrence-expr": ((0, 21, 0),),
    "recurrence-range": ((0, 16, 0), (1, 6, 1), (1, 6, 2)),
    "solver-menu": ((0, 3, 0),),
    **{f"solver-{name}": ((0, 3, 0), (1, 7, 2), (1, 7, 3)) for name in ("expr", "lower", "upper")},
    "solver-solved": ((0, 3, 0), (0, 4, 2), (0, 4, 3)),
    "graphsolve-root": ((0, 12, 0),),
    "graphsolve-formula": ((0, 12, 0),),
}


def verify_frames(work: Path) -> dict[str, object]:
    require(len(PAGES) == len(set(PAGES)) and set(PAGES) == set(GOLDENS), "Page coverage mismatch")
    preserved = 0
    hashes: dict[str, str] = {}
    for name in PAGES:
        stock, english, chinese, back = (
            (work / f"{tag}-{name}.raw").read_bytes() for tag in ("stock", "en", "zh", "back")
        )
        require(all(len(f) == 1024 for f in (stock, english, chinese, back)), "Invalid LCD frame")
        require(stock == english == back, f"English fallback differs: {name}")
        digest = sha256(chinese)
        require(digest == GOLDENS[name], f"Chinese LCD differs: {name}")
        hashes[name] = digest
        fields = FIELDS.get(name, ())
        # The graph root result label is native pixel text, not a grid or
        # Fn menu. Include its numeric coordinate line in the comparison.
        height = 64 if name in ("graph-draw", "graphsolve-draw", "graphsolve-result") else 56
        for y in range(height):
            for x in range(128):
                if any(
                    lo * 6 <= x < hi * 6 and row * 8 <= y < row * 8 + 8 for lo, hi, row in fields
                ):
                    continue
                if name == "graphsolve-result" and 112 <= x <= 127 and 48 <= y <= 56:
                    continue
                at, bit = y * 16 + x // 8, 0x80 >> (x % 8)
                require(not ((stock[at] ^ chinese[at]) & bit), f"Math data changed: {name} {x},{y}")
                preserved += 1
    return {
        "pages": len(PAGES),
        "language_states": 4,
        "english_fallback": True,
        "outside_field_pixels": preserved,
        "chinese_frames": hashes,
    }


def pages(tag: str) -> list[str]:
    commands = [f"snapshot-save {tag}.snap"]
    for name, route in TYPES.items():
        commands.extend(
            [f"snapshot-load {tag}.snap", *keys(*route), f"frame {tag}-type-{name}.raw", "status"]
        )
    for scenario, routes in ROUTES.items():
        commands.append(f"snapshot-load {tag}.snap")
        for i, (name, route) in enumerate(routes):
            commands.extend(
                [
                    *keys(*(route[1:] if i == 0 and route[0] == "MENU" else route)),
                    f"frame {tag}-{scenario}-{name}.raw",
                    "status",
                ]
            )
        commands.extend([f"flash-save {tag}-{scenario}-final.bin", "status"])
    return [*commands, f"snapshot-load {tag}.snap"]


def capture(emu: Path, staged: Path, work: Path) -> dict[str, object]:
    original = staged.read_bytes()
    experiment = build_mini_experiment(original)
    render = experiment.render
    require(render.abi.architecture == "sh4a" and render.abi.legacy, "Legacy SH4A expected")
    menu, _, _ = build_menu_only(original)
    require(original[OS_END:].count(render.language) == 1, "Missing staged G1L")
    require(original[OS_END:].count(menu) == 1, "Missing staged G1N")
    require(render.image[:OS_START] == original[:OS_START], "Bootcode changed")
    require(render.image[OS_END:] == original[OS_END:], "Storage changed")
    inverse = bytearray(render.image)
    for offset, before, after in render.ranges:
        require(inverse[offset : offset + len(after)] == after, "Inverse source mismatch")
        inverse[offset : offset + len(before)] = before
    require(bytes(inverse) == original, "Exact inverse failed")
    localized = work / "localized.bin"
    localized.write_bytes(render.image)
    extra = ["--model", "gii-sh4a-experimental"]
    initial = ["usb-enable", "wait 25000000", *keys("MENU", "G", "MENU")]
    choose = keys(
        "MENU", "G", "F3", *("DOWN",) * 5, "F1", "EXIT", "F6", "DOWN", "F1", "EXIT", "EXIT", "MENU"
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
    stock = replay(emu, staged, work, [*initial, *pages("stock")], extra)
    port = replay(
        emu,
        localized,
        work,
        [*initial, *pages("en"), *choose, *pages("zh"), *restore, *pages("back")],
        extra,
    )
    require(all(s["exceptions"] == 0 for s in (*stock, *port)), "Native CPU exception")
    stock_mmio = {a for s in stock for a in object_dict(s["unknown_mmio"])}
    port_mmio = {a for s in port for a in object_dict(s["unknown_mmio"])}
    require(port_mmio <= stock_mmio, f"New unknown MMIO: {port_mmio - stock_mmio}")
    for tag, image in (
        ("stock", original),
        ("en", render.image),
        ("zh", render.image),
        ("back", render.image),
    ):
        for scenario in ROUTES:
            require(
                (work / f"{tag}-{scenario}-final.bin").read_bytes() == image,
                f"Math operation wrote flash: {tag}/{scenario}",
            )
    require(staged.read_bytes() == original, "Original image changed")
    return {
        "compat_rules": experiment.compat_context_rules,
        "legacy_rules": experiment.legacy_context_rules,
        "shared_rules": experiment.shared_context_rules,
        "flash_unchanged": True,
        "exact_inverse": True,
        "strict_mmio": False,
        "unknown_mmio": sorted(stock_mmio),
        "additional_unknown_mmio": sorted(port_mmio - stock_mmio),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--emu98", type=Path, required=True)
    parser.add_argument("--staged", type=Path, required=True)
    parser.add_argument("--work", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="csw-legacy-math-") as folder:
        work = args.work.resolve() if args.work else Path(folder)
        work.mkdir(parents=True, exist_ok=True)
        result = capture(args.emu98.resolve(), args.staged.resolve(), work)
        result.update(verify_frames(work))
        print(json.dumps(result))


if __name__ == "__main__":
    main()
