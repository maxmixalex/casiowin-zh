# SPDX-License-Identifier: GPL-3.0-only
"""Native early SH4A sheet transfers and legacy management replays."""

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
from sh3_emu98_apps_integration import ROUTES as LINK
from sh3_emu98_chart_solver_integration import SCENARIOS as CHARTS
from sh3_emu98_program_integration import ROUTES as PROGRAM
from sh3_emu98_sheet_navigation_integration import SCENARIOS as NAV
from sh3_emu98_sheet_transfer_integration import RECALL_ROUTES
from sh3_emu98_sheet_transfer_integration import ROUTES as STORE

ROUTES = {
    "transfer": (
        *STORE,
        *RECALL_ROUTES,
        ("varread", ("EXIT", "EXIT", "MENU", "1", "ALPHA", "XTT", "EXE")),
    ),
    **{k: NAV[k] for k in ("jump", "delete", "matrix", "file")},
    "clear": CHARTS["clear"],
    "program": PROGRAM,
    "link": LINK,
    "folder": (
        ("folder", ("MENU", "F", "F2", "F4")),
        ("name", ("1", "EXE")),
        ("existing", ("EXE",)),
    ),
}

# Actual native LCDs after reviewing the complete Chinese replay. This is
# an opt-in regression on the staged 02.02 fixture, not an admission hash.
GOLDENS = {
    "clear-cancel": "39b7cae26231e46f806df2f231ae1ece1b767d4cab79ef656d283b3bc6e0d36c",
    "clear-confirm": "292620c1140f905f0be282048738dabe7f4955edd8cd41742f9e187aecffea46",
    "clear-dialog": "b22ba18565f2669620dff5b20a811758f5272b3df87aa2da51f52b298052ab52",
    "clear-dialog2": "b22ba18565f2669620dff5b20a811758f5272b3df87aa2da51f52b298052ab52",
    "clear-new": "8f21c7e7d8bae45ccfef249269d71da8ae009fd604ff29aff5bf2e137d8e5558",
    "clear-value": "7164b37564526facbffab53e3e4d0642eb918839a5be0498ffd06cb06a6da95a",
    "delete-cancel": "589801690183edb738e63e94d63faed3ce45f24d8bdb478f1e51c3720a50e248",
    "delete-confirm": "553db623c662643709788f72b48008794f8067c78652ec4226808938afeaf6f5",
    "delete-dialog": "cb1c0b61d3864c2450aad22443a627b313ae029ea68091bad6d4c6aa82ba41c3",
    "delete-dialog2": "cb1c0b61d3864c2450aad22443a627b313ae029ea68091bad6d4c6aa82ba41c3",
    "delete-list": "8166095e4a7e34bbb1c8674991bf946db8ba192bb49bc4a3f68e83c5e8b24471",
    "delete-new": "8f21c7e7d8bae45ccfef249269d71da8ae009fd604ff29aff5bf2e137d8e5558",
    "delete-open": "1f5348dd1f1eaa1d6fa72b40f38668511c42b664e806f37f2c400733a5ca76b5",
    "delete-reopen": "324ffdc79fe04729b9e01fcb45ddcdc3b1542abfc2296651794d884f70660c43",
    "delete-select": "589801690183edb738e63e94d63faed3ce45f24d8bdb478f1e51c3720a50e248",
    "delete-value": "7164b37564526facbffab53e3e4d0642eb918839a5be0498ffd06cb06a6da95a",
    "file-fill": "91eb71207b1ad31b9d39cc0ab4c16fa26f1ed0981923ae4a789fd2e0a4af689a",
    "file-filled": "53fb755c046753007172165789bb0653be7866960877208778595f01538d90d3",
    "file-formula": "32de343175f8efb00746cbb81d1a68f58e1bd964343308ca642d67805a1625d5",
    "file-recall": "fec1838edd8f8f6aad260bf7fb6b2f4f4614ba5e2dbc8a0d730a8042514cc831",
    "file-recall2": "dce69b8cb7f80f89d9ff401eeeb0eab879a63e4e18412a387e3143752755306b",
    "file-result": "6e808c9072c75089607b0a4c11e7eb8984b4f536e4e741fac4f8d186e249d6a9",
    "file-second": "bbdbb04df4e78ad803658a9d48986cf1795df1048c44a98ccf98957b4c93ca72",
    "file-store": "2601255f722c40f5f1a30c846f0f0141d7de8696dd547ded5ae98bd0de94ddd6",
    "file-stored": "0110d9389a18541c2fc0ed7dc7bf1f3b16d3795dc72e3897f9c84acdf7adba80",
    "folder-existing": "d860f6e512bb6489ba7cab917118710044659a9fb3ed53485e79f46fa6c1fd30",
    "folder-folder": "acae20ebbaf64de6ffd7dfa00ec016027c71d97add61bd15948a71dec2fc86cc",
    "folder-name": "0ba36d8bc4f844a2be7fcff5a06dd0864ee0947590161fde7fc296e191f35e34",
    "jump-back": "90dbd8df907bb0385288486db4facf0402b54132df9966b44802cedc8807d013",
    "jump-dialog": "0cdfe4b50e0b2362a9f24d3d3e02dae1d21b6dc8c365c129adc133d5b2fc92b1",
    "jump-jump": "f560ee51ad82f794730d7c4ecc3dabdb7808732fcba214687913239ed188d110",
    "jump-value": "540528892d799680545b17e586f3242953f8cf0af0531738ca067e4db8b3683d",
    "link-cable-3pin": "0923e35b8358e36a204163c22806983119dad566826e255af9d40655da55e4a7",
    "link-cable": "d860b379684041aa22c35988271970be59b823aff2df41de4e8e797b49e661ac",
    "link-cancel": "6b348db775084a74f3c73d28aadb2101e9d3b474745d79529854934a0a87eb38",
    "link-capture-memory": "0923e35b8358e36a204163c22806983119dad566826e255af9d40655da55e4a7",
    "link-capture-projector": "26d3dfdc10672ef1962adc6046652843e9131d2a4f9b6507279db2c1eafdb70d",
    "link-capture-receiver": "b5d72d6a08fca65e017f1fa5da27ed92d26aac6e6deb6f5565972f0ec590e969",
    "link-capture-screen": "dbe852a2bbc8bd5f93725078e246bc70ed9f959bf96e0d222c71009689dc1227",
    "link-capture": "f726595d4cfccd33a18067ba061f1c8ec4891014db434da58a7eaef2083c0728",
    "link-data-type": "5789336fc2265c580e104f4ac684533d03edb1c8014d1538208f6c43f6f1b43a",
    "link-link-return": "0923e35b8358e36a204163c22806983119dad566826e255af9d40655da55e4a7",
    "link-link-root": "0a91b4073147d3d16414c58cb60c869c71b1a53ccbb4406bf9b28659151c717c",
    "link-main-memory": "3f98e27ac5e69211aa38154dc7d48afb3ed8ebda6e32d94345dde8f9202090a8",
    "link-memory-root": "f03b19943f8eb8188600d88e769eb5f1540aabd982ba59c3d90d2bbdff862e8d",
    "link-receive": "443e6aa70c825351cceff15b945c1d88a8a6049412c3053e6d0bcc53ad290a4e",
    "link-select-items": "9d33e34d1f586e49c85036c96c523ac92c22700228b2735f647cb31226ba3c74",
    "link-storage-memory": "417e807329a776ef5a7eda8b7f803b3f5f26b25b0bf2ba5b668ecad36e42e1ce",
    "link-transmit-type": "6899821748bfc3fe5b8029fbd4f863b863968d2aab7037957f19be8f2658d3aa",
    "link-wakeup-off": "7b198ad5f5a10e20e0caee73f66e226c76e2e3bc3dbf062c133ab512f07d8fd2",
    "link-wakeup": "45fe1ac938017b46c2f5973f37f47534e25a67fe30d13e635ece9707f283c395",
    "matrix-fill": "91eb71207b1ad31b9d39cc0ab4c16fa26f1ed0981923ae4a789fd2e0a4af689a",
    "matrix-filled": "53fb755c046753007172165789bb0653be7866960877208778595f01538d90d3",
    "matrix-formula": "32de343175f8efb00746cbb81d1a68f58e1bd964343308ca642d67805a1625d5",
    "matrix-recall": "217a02d7cd27233e0681cf92d2ff6ce1963530dd3fb39ff74e748639b3d81740",
    "matrix-recall2": "45ad7fb4739d060fb15d26155055db7b6d05ee1754edf96b238ee1b106afdf2c",
    "matrix-result": "6e808c9072c75089607b0a4c11e7eb8984b4f536e4e741fac4f8d186e249d6a9",
    "matrix-second": "60434163dc47976d0cdd89d936383953af904eb2a2aecd78c72d6bae2d3b842b",
    "matrix-store": "6e862685c62284b2272b14d46fb2e5a099984c3df0e4fdab801b6f3e65b987e9",
    "matrix-stored": "0110d9389a18541c2fc0ed7dc7bf1f3b16d3795dc72e3897f9c84acdf7adba80",
    "program-main-memory": "3f98e27ac5e69211aa38154dc7d48afb3ed8ebda6e32d94345dde8f9202090a8",
    "program-program-delete-all": "531da2c41393d08bc26c6436e40416c97c432d84f4db68d26e8a52ccba6f4a00",
    "program-program-delete": "792df363c3b1b0175241274be213e9826acb08f5fd0019d32d825e67e958c63d",
    "program-program-editor": "66564916f97705a8a3176e0c6c77fe3efea8685a75f55d87cf41dc72a30eecc8",
    "program-program-empty": "6d437ec0381e8318fb0cbc83778f7cb98bca8d48e5fd253ec9e3385f9016d142",
    "program-program-list": "7dda23e42acfba81d2f42610507512a8dd8552ec36304a3d0e0c3077529571a8",
    "program-program-new": "5d2a85d740eb022f389f1212064546661f7686b439a9a75062855d1fbd923ab2",
    "program-program-rename": "a020b78c25a1fd3515a37c0b1456c944f5c5c8819f22a265e75dcdd5bb22df54",
    "program-program-result": "c8dd5ebfce62464a041fd8ed24162d23e0cc6cc5d1a7e24d9dcefa39afe8eb0a",
    "program-program-retained": "7dda23e42acfba81d2f42610507512a8dd8552ec36304a3d0e0c3077529571a8",
    "program-program-search": "3d9314b3d80e8d850d49cd29525377829016b1134d27d00a6c2f339ba2f8a597",
    "program-storage-memory": "417e807329a776ef5a7eda8b7f803b3f5f26b25b0bf2ba5b668ecad36e42e1ce",
    "program-storage-search": "ea87512244a1c1ff70ad8173b200724a80d5258d7e5448e600ccf2e7441ad34f",
    "transfer-filesecond": "bbdbb04df4e78ad803658a9d48986cf1795df1048c44a98ccf98957b4c93ca72",
    "transfer-fill": "91eb71207b1ad31b9d39cc0ab4c16fa26f1ed0981923ae4a789fd2e0a4af689a",
    "transfer-filled": "53fb755c046753007172165789bb0653be7866960877208778595f01538d90d3",
    "transfer-formula": "32de343175f8efb00746cbb81d1a68f58e1bd964343308ca642d67805a1625d5",
    "transfer-listsecond": "4f1b63a7523d485c3a31ce0eeb7954b82c8ca3b997dc02ae56784c7be1aea001",
    "transfer-matsecond": "60434163dc47976d0cdd89d936383953af904eb2a2aecd78c72d6bae2d3b842b",
    "transfer-recalled": "6e808c9072c75089607b0a4c11e7eb8984b4f536e4e741fac4f8d186e249d6a9",
    "transfer-recallfile": "fec1838edd8f8f6aad260bf7fb6b2f4f4614ba5e2dbc8a0d730a8042514cc831",
    "transfer-recalllist": "d07d03ee51939f4651251347d21ea6d97ee95f6aec78c896a1b298fc7f9d7d32",
    "transfer-recallmat": "217a02d7cd27233e0681cf92d2ff6ce1963530dd3fb39ff74e748639b3d81740",
    "transfer-recallsecond": "a11aca93e61a4608a1a0ca3fe811b8093d92c767d17eb451f07063051f1272f9",
    "transfer-rfile2": "dce69b8cb7f80f89d9ff401eeeb0eab879a63e4e18412a387e3143752755306b",
    "transfer-rmat2": "45ad7fb4739d060fb15d26155055db7b6d05ee1754edf96b238ee1b106afdf2c",
    "transfer-stored": "0110d9389a18541c2fc0ed7dc7bf1f3b16d3795dc72e3897f9c84acdf7adba80",
    "transfer-storefile": "2601255f722c40f5f1a30c846f0f0141d7de8696dd547ded5ae98bd0de94ddd6",
    "transfer-storelist": "647ead17f638eb4ed7cc3e6be9d1c011f5305161fd237483ede48dff84c84318",
    "transfer-storemat": "6e862685c62284b2272b14d46fb2e5a099984c3df0e4fdab801b6f3e65b987e9",
    "transfer-storevar": "7e9ba972fbea8eb008458ea11f51db34bcf0639a6a362f1ed0a04231ae804297",
    "transfer-varread": "0c288ff56cc769aa61b1c2593e5d72a76264d0d8011bfbab8d902a2baa505873",
    "transfer-varsecond": "47b91166539fced2bb20ba28a8ffed57b0ec7668e703e1968611ea646a38becc",
    "transfer-varstored": "0110d9389a18541c2fc0ed7dc7bf1f3b16d3795dc72e3897f9c84acdf7adba80",
}


# Exact observed cursor phases, including the original alphabet-input
# indicator which alternates with the character under the cursor.
CURSORS = {
    "jump-dialog": (72, 32, 2, "00000000000000", "03030303030303"),
    "program-program-editor": (18, 8, 2, "00000000000000", "03030303030303"),
    "program-program-new": (6, 8, 6, "00000000000000", "040a0e0a0a111b"),
    "program-program-search": (6, 8, 6, "040a0e0a0a111b", "00000000000000"),
    "program-program-rename": (6, 8, 6, "1111111111110e", "040a0e0a0a111b"),
}


def normalize_cursor(frame: bytes, key: str) -> bytes:
    require(len(frame) == 1024, "Invalid LCD frame")
    if key not in CURSORS:
        return frame
    x, y, width, first, second = CURSORS[key]
    phase = bytearray()
    result = bytearray(frame)
    for row in range(y, y + 7):
        value = 0
        for col in range(x, x + width):
            index = row * 16 + col // 8
            mask = 128 >> (col % 8)
            value = (value << 1) | int(bool(frame[index] & mask))
            result[index] &= 255 ^ mask
        phase.append(value)
    require(phase.hex() in (first, second), f"Unexpected cursor phase: {key}")
    return bytes(result)


def verify(emu: Path, staged: Path, work: Path, *, modern_203: bool = False) -> dict[str, object]:
    # The 02.03 sample shares every reviewed SSHT golden except RUN-MAT's
    # cursor after variable readback. Do not reuse the legacy management
    # goldens for applications that have only exploratory 02.03 evidence.
    routes = (
        {k: ROUTES[k] for k in ("transfer", "matrix", "file", "jump", "delete", "clear")}
        if modern_203
        else ROUTES
    )
    goldens = dict(GOLDENS)
    if modern_203:
        goldens["transfer-varread"] = (
            "5fed70ced1192797ac0e80bd889bdbd7ca03f0a975ced3c9d4ac853382d73380"
        )
    original = staged.read_bytes()
    experiment = build_mini_experiment(original)
    result = experiment.render
    require(
        result.abi.architecture == "sh4a" and result.abi.legacy != modern_203,
        "Unexpected early SH4A ABI for selected fixture",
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
    mmio: dict[str, set[str]] = {}
    for tag, rom, setup in (
        ("stock", staged, []),
        ("en", localized, []),
        ("zh", localized, choose),
        ("back", localized, choose + restore),
    ):
        commands = [*initial, *setup, f"snapshot-save {tag}.snap"]
        for scenario, rows in routes.items():
            commands.append(f"snapshot-load {tag}.snap")
            for i, (name, route) in enumerate(rows):
                commands.extend(
                    [
                        *keys(*(route[1:] if i == 0 and route[0] == "MENU" else route)),
                        f"frame {tag}-{scenario}-{name}.raw",
                        "status",
                    ]
                )
            commands.append(f"flash-save {tag}-{scenario}.bin")
        statuses = replay(emu, rom, work, commands, ["--model", "gii-sh4a-experimental"])
        require(all(s["exceptions"] == 0 for s in statuses), "CPU exception")
        mmio[tag] = {addr for s in statuses for addr in object_dict(s["unknown_mmio"])}
        require(mmio[tag] <= mmio["stock"], f"New unknown MMIO: {tag}")
        for scenario in routes:
            final = (work / f"{tag}-{scenario}.bin").read_bytes()
            require(final[:OS_END] == rom.read_bytes()[:OS_END], "Boot/OS changed")
            require(
                final[OS_END:] == (work / f"stock-{scenario}.bin").read_bytes()[OS_END:],
                f"Storage differs: {scenario}/{tag}",
            )
    checked = 0
    frames = {}
    for scenario, rows in routes.items():
        for name, _ in rows:
            key = f"{scenario}-{name}"
            stock, en, zh, back = (
                (work / f"{tag}-{key}.raw").read_bytes() for tag in ("stock", "en", "zh", "back")
            )
            require(
                normalize_cursor(stock, key)
                == normalize_cursor(en, key)
                == normalize_cursor(back, key),
                f"English fallback differs: {key}",
            )
            require(sha256(zh) == goldens[key], f"Chinese LCD differs: {key}")
            # The formula, cell coordinates, numeric selectors, and target
            # variable/matrix names begin at the original column 10.
            if scenario in ("transfer", "matrix", "file") and name not in (
                "filled",
                "varstored",
                "stored",
                "recalled",
                "varread",
                "result",
            ):
                require(
                    all(
                        (stock[y * 16 + 7] & 15) == (zh[y * 16 + 7] & 15)
                        and stock[y * 16 + 8 : y * 16 + 16] == zh[y * 16 + 8 : y * 16 + 16]
                        for y in range(8, 24)
                    ),
                    f"Native field value changed: {key}",
                )
                checked += 68 * 16
            # Keep numerical result bodies and original cell grid exact.
            if (
                (
                    scenario in ("transfer", "matrix", "file")
                    and name in ("filled", "varstored", "stored", "recalled", "varread", "result")
                )
                or (scenario == "jump" and name != "dialog")
                or key
                in (
                    "delete-new",
                    "delete-value",
                    "delete-reopen",
                    "clear-new",
                    "clear-value",
                    "clear-confirm",
                    "program-program-result",
                    "program-program-editor",
                )
            ):
                require(stock[:896] == zh[:896], f"Native result changed: {key}")
                checked += 896 * 8
            if key in (
                "program-storage-memory",
                "link-storage-memory",
                "folder-name",
                "folder-existing",
                "program-program-list",
                "program-program-retained",
                "program-main-memory",
                "link-main-memory",
            ):
                require(stock[128:768] == zh[128:768], f"File rows changed: {key}")
                checked += 640 * 8
            if key in (
                "program-storage-search",
                "program-program-new",
                "program-program-search",
                "program-program-rename",
                "folder-folder",
            ):
                require(stock[128:896] == zh[128:896], f"Input field changed: {key}")
                checked += 768 * 8
            frames[key] = sha256(zh)
    require(staged.read_bytes() == original, "Original image changed")
    return {
        "compat_rules": experiment.compat_context_rules,
        "pages": len(frames),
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
    parser.add_argument("--work", type=Path)
    parser.add_argument("--modern-203", action="store_true", help="02.03 SSHT fixture only")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="csw-legacy-transfer-") as folder:
        work = args.work.resolve() if args.work else Path(folder)
        if args.work:
            work.mkdir(parents=True, exist_ok=False)
        print(
            json.dumps(
                verify(
                    args.emu98.resolve(), args.staged.resolve(), work, modern_203=args.modern_203
                )
            )
        )


if __name__ == "__main__":
    main()
