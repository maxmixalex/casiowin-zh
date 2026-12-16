# SPDX-License-Identifier: GPL-3.0-only
"""Native main menu port, with local code and per-icon semantic validation.

The original application table remains intact. Only the language-guarded
rendering path uses a copy with localized icon pointers. Emulator-only.
"""

import struct
from dataclasses import dataclass
from pathlib import Path

from casiowin_zh.architecture import startup_family
from casiowin_zh.assembler import Assembler
from casiowin_zh.bitmap import main_menu
from casiowin_zh.build import CHECKSUM, OS_END, OS_START
from casiowin_zh.catalog import LOCALE, load_glyphs, load_main_menu
from casiowin_zh.native import HEADER_SIZE, sha256
from casiowin_zh.portable_renderer import (
    RenderExperiment,
    build_experiment,
    locate,
    native_layout,
    read_literal,
)
from casiowin_zh.relocation import allocate_erased
from casiowin_zh.renderer import BASE, MainMenuLayout, menu_code

HEADER_PREFIX = bytes.fromhex("e6046403e5004618470b6e0364e3")
ICON_PREFIX = bytes.fromhex("64f3e64ce500470bec103ec38907")
HEADER_DIGEST = "e17766289b34eef1c357145a7cc41ae7c94ee24534297d17179e6d6f66180a8f"
# Individual 68-byte original rasters, in native menu order. E-CON2 and
# E-CON3 use distinct stock icons but share the generic Chinese label.
ICON_DIGESTS = (
    "6e2d6e4d9ec276fada480266992b657827e88c617361930b0d2255c4d5f6a8df",
    "2685e33626970f5429524601c19402e1c3df994efc9a3c6dfc324379915848ca",
    "7cb52e3ed3d8232601f8b14f7c7ab039f1fb277730fd7bd0f73fe43e72a5ae7b",
    "4a841d94f4371bd6d86e5d18296fa3bcb5b893d834785ae56439ab3d093d738c",
    "9cc1287a29899c3ca9874a7823a7e2cd2a8ffa48c454dd5ef95bf243e7671969",
    "1ae8966e3fba7a444d63991ea723b365d838e6d16fc06ac1cbb9a396b9094d31",
    "ae3699fce512a2668242bdb2bec4ceb2bb8cac75d176650a964e7f4cb4bfefb9",
    "fe1d40185ec3af9779402353163da82cad3964f1cafb04c434b55aa53551a989",
    "986df549b3e5c4cd9cc9c3c64034d1544554cbadba276f918b32cc9f3a553085",
    "f75b03312b17f35e2c4b2dfbf13bda69bc6e01fb524d094773490183057cb844",
    "0862955b202b9469094eba6d98ce17644bb9daa3868f052827f26089dbc35b39",
    "ee277c176df5eb761a7a18bb0787b75de3f571a7a66e6dfcd2f8ff8bc0e48710",
    "905c36fcbfa6cc4bf55ebe7f108f0bccbb95305433b502fbf443686953b2062b",
    "cea71f7b05c9b93855335d899e75aa540448fad0f0c078b6d0693e9f27e8bccd",
    "4c06ada90afbde475a40496e79a0620d28e22869bc91d0c2679df129e3edd55e",
    "b46b9a07ea2219758e6970f0c4b99a36e5a0bc055a009f84877cba8cdb33ad2c",
)
OLD_ECON = "71963a938395c8a14f64e9cd83b3146f94a8aeb83221349cc3ccbc4b5a8aec2d"


@dataclass(frozen=True)
class MainMenuABI:
    header_hook: int
    icon_hook: int
    header: int
    table: int
    sh3: bool = False


def inspect_icon_loop(rom: bytes) -> tuple[int, int]:
    """Read the original MOV #count,R12 immediately before its bounds check."""
    matches: list[tuple[int, int]] = []
    for count in range(8, 17):
        prefix = ICON_PREFIX[:9] + bytes((count,)) + ICON_PREFIX[10:]
        if prefix in rom[OS_START:OS_END]:
            matches.append((locate(rom, prefix) + len(prefix), count))
    if len(matches) != 1:
        raise ValueError("Missing or ambiguous bounded native main menu loop")
    return matches[0]


def locate_icon_hook(rom: bytes) -> int:
    """Keep the full-menu renderer restricted to the validated 16 slots."""
    hook, count = inspect_icon_loop(rom)
    if count != len(ICON_DIGESTS):
        raise ValueError("Missing full native menu")
    return hook


SH3_HEADER_PREFIX = bytes.fromhex("6e03961fe500d212420b6403")
SH3_HEADER_TAIL = bytes.fromhex("e6706593e40034ec75016374356224308ffa7401")
SH3_ICON_PREFIX = bytes.fromhex("e500430b64c3e2103e238906")
SH3_ICON_TAIL = bytes.fromhex("41084108031ea00a2f32")


def discover_menu(rom: bytes) -> MainMenuABI:
    sh3 = startup_family(rom) == "observed-sh3"
    if sh3:
        h = locate(rom, SH3_HEADER_PREFIX) + len(SH3_HEADER_PREFIX)
        i = locate(rom, SH3_ICON_PREFIX) + len(SH3_ICON_PREFIX)
        if (
            h % 4 != 2
            or i % 4 != 2
            or rom[h : h + 2] != b"\xe9\x00"
            or rom[h + 2] != 0xD7
            or rom[h + 4 : h + 24] != SH3_HEADER_TAIL
            or rom[i : i + 2] != b"\x61\xe3"
            or rom[i + 2] != 0xD0
            or rom[i + 4 : i + 14] != SH3_ICON_TAIL
        ):
            raise ValueError("SH3 native main menu ABI differs")
        header = read_literal(rom, h + 2) - BASE
        table = read_literal(rom, i + 2) - BASE
    else:
        # The surrounding instructions must be unique. Only PC-relative literal
        # displacements vary between the two original implementation families.
        h = locate(rom, HEADER_PREFIX[4:]) + len(HEADER_PREFIX) - 4
        i = locate_icon_hook(rom)
        if (
            h % 2 != 0
            or i % 4 != 2
            or rom[h : h + 4] != bytes.fromhex("e170e600")
            or rom[h + 4] != 0xD5
            or rom[h + 6 : h + 18] != bytes.fromhex("76016254361224208ffa7401")
            or rom[i] != 0xD6
            or rom[i + 2 : i + 16] != bytes.fromhex("60e340084008026ee04ca00b0f26")
        ):
            raise ValueError("Native main menu ABI differs")
        header = read_literal(rom, h + 4) - BASE
        table = read_literal(rom, i) - BASE
    if not (OS_START <= header <= OS_END - 112 and OS_START <= table <= OS_END - 16 * 16):
        raise ValueError("Main menu source outside OS")
    if sha256(rom[header : header + 112]) != HEADER_DIGEST:
        raise ValueError("Unknown main menu header raster")
    for index, expected in enumerate(ICON_DIGESTS):
        ptr = struct.unpack_from(">I", rom, table + index * 16)[0] - BASE
        if not OS_START <= ptr <= OS_END - 68:
            raise ValueError("Main menu icon outside OS")
        digest = sha256(rom[ptr : ptr + 68])
        if digest != expected and not (index == 12 and digest == OLD_ECON):
            raise ValueError("Full native main menu layout differs")
    return MainMenuABI(h, i, header, table, sh3)


def header_jump(hook: int, target: int) -> bytes:
    """Emit an aligned SH absolute jump inside the validated 18-byte copy loop."""
    if hook % 2 or target % 2 or not OS_START <= hook <= OS_END - 18:
        raise ValueError("Invalid native main menu jump")
    a = Assembler(BASE + hook)
    a.lit(0, BASE + target)
    a.op(0x402B)
    a.op(0x0009)
    data = a.finish()
    if len(data) > 18:
        raise ValueError("Main menu jump exceeds displaced loop")
    return data


def menu_candidate_base(rom: bytes, message_base: int) -> int:
    # Keep the 8 KiB message-renderer reservation intact. The new 4 KiB
    # candidate can sit in a separate virtual sector. Not a hardware cave audit.
    base = allocate_erased(rom, 0x1000, message_base + 0x2000, 0x240000)
    if base + 0x1000 > (base & ~0xFFFF) + 0x10000:
        base = allocate_erased(rom, 0x1000, (base + 0xFFFF) & ~0xFFFF, 0x240000)
    return base


def build_menu_experiment(rom: bytes, locale: Path = LOCALE) -> RenderExperiment:
    result = build_experiment(rom, locale)
    abi = discover_menu(rom)
    base = menu_candidate_base(rom, result.base)
    menu = MainMenuLayout(
        header_hook=abi.header_hook,
        icon_hook=abi.icon_hook,
        stock_header=abi.header,
        stock_table=abi.table,
        header_code=base,
        icon_code=base + 0x100,
        header=base + 0x200,
        table=base + 0x300,
        sh3=abi.sh3,
    )
    # The language guard needs only the relocated message-table body offset.
    count = struct.unpack_from(">H", result.language, HEADER_SIZE + 12)[0] + 1
    native = native_layout(rom, result.abi, 14 + 2 * count, result.base, result.language)
    header, table, icons = main_menu(
        rom,
        load_main_menu(locale / "main-menu.json"),
        load_glyphs(locale / "glyphs.json"),
        header_offset=abi.header,
        table_offset=abi.table,
        bitmap_address=BASE + base + 0x400,
    )
    length = len(result.language) - HEADER_SIZE
    patches = {
        abi.header_hook: header_jump(abi.header_hook, menu.header_code),
        abi.icon_hook: bytes.fromhex("d001402b0009") + struct.pack(">I", BASE + menu.icon_code),
        menu.header_code: menu_code(length, "header", layout=native, menu=menu),
        menu.icon_code: menu_code(length, "icon", layout=native, menu=menu),
        menu.header: header,
        menu.table: table,
        base + 0x400: icons,
    }
    if (
        len(patches[menu.header_code]) > 0x100
        or len(patches[menu.icon_code]) > 0x100
        or len(header) != 112
        or len(table) != 16 * 16
        or len(icons) != 16 * 68
    ):
        raise ValueError("Invalid main menu payload layout")
    image = bytearray(result.image)
    ranges = [row for row in result.ranges if row[0] != CHECKSUM]
    for offset, after in sorted(patches.items()):
        if offset >= base and offset + len(after) > base + 0x1000:
            raise ValueError("Main menu payload exceeds virtual reservation")
        before = rom[offset : offset + len(after)]
        if image[offset : offset + len(after)] != before or (
            offset >= base and any(b != 255 for b in before)
        ):
            raise ValueError("Main menu overlaps existing patch or data")
        image[offset : offset + len(after)] = after
        ranges.append((offset, before, after))
    checksum = struct.pack(">I", sum(image[OS_START:CHECKSUM]) & 0xFFFFFFFF)
    image[CHECKSUM : CHECKSUM + 4] = checksum
    ranges.append((CHECKSUM, rom[CHECKSUM : CHECKSUM + 4], checksum))
    return RenderExperiment(
        bytes(image), result.language, result.abi, result.base, tuple(sorted(ranges))
    )
