# SPDX-License-Identifier: GPL-3.0-only
"""Read-only firmware port inventory and audited standalone menu resources.

The discovery report is evidence for a port, never an installation profile.
Only explicitly audited menu tables can produce a G1N. No firmware write,
bootloader modification, or device identity is involved in that operation.
"""

import argparse
import json
import struct
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

from casiowin_zh.bitmap import menu_icon
from casiowin_zh.build import OS_END, OS_START, select_target
from casiowin_zh.catalog import (
    LOCALE,
    TARGET,
    MenuEntry,
    load_glyphs,
    load_int_list,
    load_menus,
    load_object,
)
from casiowin_zh.legacy_messages import LEGACY, REFERENCE, compare_active_ids
from casiowin_zh.native import (
    NATIVE_HEADER,
    SLIM_MESSAGE_COUNT,
    SLIM_MESSAGE_IDENTITY,
    Entries,
    Kind,
    pack_native,
    read_native,
    sha256,
    unpack_resource,
    wrap_resource,
)


@dataclass(frozen=True)
class NativeTable:
    offset: int
    end: int
    kind: Kind
    identity: tuple[bytes, int, int]
    entries: Entries
    digest: str

    def report(self) -> dict[str, object]:
        return {
            "kind": self.kind,
            "offset": f"0x{self.offset:06x}",
            "end": f"0x{self.end:06x}",
            "identity": self.identity[0].rstrip(b"\0").decode("ascii"),
            "format": f"{self.identity[1]}.{self.identity[2]:02d}",
            "entries": len(self.entries),
            "sha256": self.digest,
        }


@dataclass(frozen=True)
class MenuProfile:
    name: str
    count: int
    identity: tuple[bytes, int, int]


# Resource format is independent of the OS build and device identity. Only
# the original entries actually replaced by the catalog need to agree.
MENU_PROFILES = {
    (b"PowerUSB", 2, 0, 1102): "casio-menu-0202",
    (b"PowerUSB", 2, 4, 1114): "casio-menu-0204",
    (b"PowerUSB", 2, 5, 1119): "casio-menu-0205",
    (b"PowerUSB", 2, 7, 1119): "casio-menu-0209",
    (b"PowerUSB", 2, 17, 1151): "casio-menu-0211",
}
MENU_GROUPS = (
    (0, 1102, 625, "2f6bcde10f61ec5fb0e92b62c796793e22cd461cee834e33c040372b38277fff"),
    (1102, 1114, 8, "26a7b30c3b4e2fee35eb8670a71c6a280b9b863c5be6ae175cfab45f0ed0fe63"),
    (1114, 1119, 5, "bd191868e89f51a0ee1eb7d29f1693ccd1a07dd9ef0d6092a48e45a601c11795"),
)


def audited_menu(table: NativeTable) -> MenuProfile:
    count = len(table.entries)
    name = MENU_PROFILES.get((*table.identity, count))
    if table.kind != "menu" or name is None:
        raise ValueError("Menu format has not been audited")
    ids = sorted(item.index for item in load_menus())
    for start, end, expected_count, expected_hash in MENU_GROUPS:
        if start >= count:
            continue
        group = [i for i in ids if start <= i < end]
        source = bytearray()
        for index in group:
            entry = table.entries[index] if index < count else None
            if entry is None or len(entry) != 24:
                raise ValueError(f"Missing audited menu entry {index}")
            source.extend(struct.pack(">H", index))
            source.extend(entry)
        if len(group) != expected_count or sha256(bytes(source)) != expected_hash:
            raise ValueError(f"Menu entries {start}..{end - 1} differ from the audited catalog")
    return MenuProfile(name, count, table.identity)


def menu_profile_name(table: NativeTable) -> str | None:
    try:
        return audited_menu(table).name
    except ValueError:
        return None


def os_view(data: bytes) -> bytes:
    """Use a local full ROM or a CASIOWIN image starting at 0x10000.

    The synthetic prefix is for analysis only; it cannot become a patch.
    Keep offsets in the same coordinate system as a full flash dump.
    """
    if data[OS_START : OS_START + 8] == b"CASIOWIN":
        return data[:OS_END]
    if data[:8] == b"CASIOWIN":
        return bytes(OS_START) + data[: OS_END - OS_START]
    raise ValueError("Missing CASIOWIN signature at a supported input boundary")


def discover_tables(data: bytes) -> list[NativeTable]:
    rom = os_view(data)
    result: list[NativeTable] = []
    for signature in (b"PowerUSB", b"GY363\0\0\0"):
        offset = OS_START - 1
        while (offset := rom.find(signature, offset + 1)) >= 0:
            if offset + NATIVE_HEADER.size > len(rom):
                continue
            magic, major, minor, low, high = NATIVE_HEADER.unpack_from(rom, offset)
            count = high + 1
            identity = (magic, major, minor)
            slim = identity == SLIM_MESSAGE_IDENTITY and count == SLIM_MESSAGE_COUNT
            if low != 0 or major != 2 or (not 100 <= count <= 4096 and not slim):
                continue
            kinds: tuple[Kind, ...] = ("message", "menu")
            for kind in kinds:
                try:
                    entries, end = read_native(rom, offset, kind, count, identity=identity)
                except ValueError:
                    continue
                if entries[0] != b"English\0":
                    continue
                result.append(
                    NativeTable(offset, end, kind, identity, entries, sha256(rom[offset:end]))
                )
    return sorted(result, key=lambda table: table.offset)


def english_table(tables: list[NativeTable], kind: Kind) -> NativeTable:
    found = [table for table in tables if table.kind == kind]
    if len(found) != 1:
        raise ValueError(f"Expected one canonical English {kind} table; found {len(found)}")
    return found[0]


def same_entries(reference: Entries, target: Entries) -> dict[int, int]:
    """Sequence-aligned byte matches, for review only (not proof of semantics)."""
    matcher = SequenceMatcher(None, reference, target, autojunk=False)
    return {
        i + k: j + k
        for i, j, n in matcher.get_matching_blocks()
        for k in range(n)
        if reference[i + k] is not None
    }


def inventory(data: bytes, reference: bytes | None = None) -> dict[str, object]:
    rom = os_view(data)
    tables = discover_tables(rom)
    report: dict[str, object] = {
        "schema": "casiowin-port-inventory/1",
        "installable": False,
        "layout": "legacy-4mib-os-window",
        "os_bytes": len(rom) - OS_START,
        "os_sha256": sha256(rom[OS_START:]),
        "tables": [table.report() for table in tables],
        "menu_profiles": [name for t in tables if (name := menu_profile_name(t)) is not None],
    }
    if len(data) == 0x400000:
        try:
            report["full_patch_target"] = select_target(data).name
        except ValueError:
            report["full_patch_target"] = None
    if len(rom) == OS_END:
        report["legacy_os_checksum_matches"] = (
            struct.unpack_from(">I", rom, OS_END - 8)[0]
            == sum(rom[OS_START : OS_END - 8]) & 0xFFFFFFFF
        )
    if reference is not None:
        old_tables = discover_tables(reference)
        menu_map = same_entries(
            english_table(old_tables, "menu").entries, english_table(tables, "menu").entries
        )
        msg_map = same_entries(
            english_table(old_tables, "message").entries, english_table(tables, "message").entries
        )
        active_ids = load_int_list(load_object(TARGET)["active_ids"])
        menu_ids = [item.index for item in load_menus()]
        report["comparison"] = {
            "menu_matches": len(menu_map),
            "menu_catalog_candidates": sum(i in menu_map for i in menu_ids),
            "unmatched_menu_catalog_ids": [i for i in menu_ids if i not in menu_map],
            "message_matches": len(msg_map),
            "active_message_candidates": sum(i in msg_map for i in active_ids),
            "unmatched_active_message_ids": [i for i in active_ids if i not in msg_map],
        }
        if (
            english_table(old_tables, "message").digest == REFERENCE.digest
            and english_table(tables, "message").digest == LEGACY.digest
        ):
            report["message_port"] = compare_active_ids(reference, data, active_ids)
    return report


# The fixed production package keeps its original audited menu catalog and
# resource digest. New shared entries are qualified independently for portable
# builds, on either CPU family, by the complete stock raster at the native ID.
REVIEWED_MENU_SOURCES = {
    122: "416d4439d88f7030d9bed3dd1a9863c7394e8688111c913c9ccf01c3a4c7a3e1",
    124: "5507e58ab88f1083b5e3237dacf681dbf3b44989bd909a63b50a2a809b64bd62",
    564: "ba5d10773c183acd4a7d12df8ac52ab9820b0dcb9757d03dcdba72bf0b787d65",
    957: "799eb50234368bebacc4bd9ea40ca3bdb5ff83377d6ad11a8300b4f407eacab4",
    958: "445587014d8135f1b1105849d50f84add614855a79b12eed9dac7f83b1d53b3c",
    959: "7cad0ebcc1e8352e518f374e19edc6df8c591b63123e26b18b19e34a7c0eb73f",
    960: "1b4947471bfd4ed85b50f90bb42be910f25d610401231723564b80d895b1f926",
    1026: "2c888d97ec6aab829ebdf137bfbd6c3895524d89c2c8230f8dacdaa4427985ac",
    1027: "257a9a393b3a64551242cc49481719b82d1a7bf7368b042e68cfb007e1e27f2f",
    242: "05020a157a6f6e6ec81dfbac2d5d2a922a0b7db14aabad9c095da4ff67bd64c3",  # SEE
    1020: "0a3fbf0895606a6d243450231dd5e64f77b92a658e920c287c6b83b617dd31b8",  # e.g.
    1054: "c4247bbcead79e6c975eaa92e70d4c0d978d2b8d639b12d4f691c08e4abcf719",
    1068: "08571e9a8c524d89e97619faa6120b3fdc1ed51d700d9fbff275dcba980e9944",  # ZOOM
}


def reviewed_menu_entries(table: NativeTable, locale: Path = LOCALE) -> list[MenuEntry]:
    catalog = locale / "menus-portable.tsv"
    if not catalog.exists():
        return []
    additions = load_menus(catalog)
    base_ids = {entry.index for entry in load_menus()}
    selected = []
    for entry in additions:
        expected = REVIEWED_MENU_SOURCES.get(entry.index)
        if expected is None or entry.index in base_ids:
            raise ValueError(f"Unaudited portable menu addition {entry.index}")
        # The exact same reviewed source may occur on several OS versions.
        # A missing or different raster remains native, never a guessed label.
        if entry.index < len(table.entries):
            original = table.entries[entry.index]
            if original is not None and len(original) == 24 and sha256(original) == expected:
                selected.append(entry)
    return selected


# The frozen production catalog misread the numeric 60 bitmap as GO.
# Preserve its exact native raster in portable resources; the genuine GO
# entry (965) remains translated. Do not change fixed production packages.
NATIVE_NUMERIC_MENU = {
    994: bytes.fromhex("ffffe0800000839c00821400839400829400839c00800000"),
}


def retain_native_menu(index: int, bitmap: bytes) -> bool:
    expected = NATIVE_NUMERIC_MENU.get(index)
    if expected is None:
        return False
    if bitmap != expected:
        raise ValueError(f"Numeric menu source {index} differs from reviewed bitmap")
    return True


def build_menu_only(data: bytes, locale: Path = LOCALE) -> tuple[bytes, str, int]:
    """Build a native bitmap menu file for an audited table, with no OS patch."""
    table = english_table(discover_tables(data), "menu")
    profile = audited_menu(table)
    entries = list(table.entries)
    entries[0] = b"Chinese\0"
    glyphs = load_glyphs(locale / "glyphs.json")
    translated = 0
    audited_ids = {item.index for item in load_menus()}
    for item in load_menus(locale / "menus.tsv"):
        if item.index not in audited_ids:
            raise ValueError(f"Menu ID {item.index} is outside the audited translation catalog")
        if item.index >= profile.count:
            continue
        old = entries[item.index]
        if old is None:
            raise ValueError(f"Missing native menu entry {item.index}")
        if retain_native_menu(item.index, old):
            continue
        entries[item.index] = menu_icon(old, item.translation, glyphs)
        translated += 1
    for item in reviewed_menu_entries(table, locale):
        old = table.entries[item.index]
        if old is None:
            raise ValueError(f"Missing reviewed menu entry {item.index}")
        entries[item.index] = menu_icon(old, item.translation, glyphs)
        translated += 1
    payload = wrap_resource(pack_native(entries, "menu", identity=table.identity))
    if unpack_resource(payload, "menu", count=profile.count, identity=table.identity) != entries:
        raise ValueError("Menu-only resource round-trip mismatch")
    return payload, profile.name, translated


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path, help="Locally owned ROM or extracted OS image")
    parser.add_argument("--reference", type=Path, help="Optional audited 2.05 reference ROM")
    parser.add_argument("--menu-only", type=Path, help="Create a standalone G1N, never a patch")
    args = parser.parse_args()
    try:
        data = args.rom.read_bytes()
        if args.menu_only is not None:
            payload, target, count = build_menu_only(data)
            if args.rom.read_bytes() != data:
                raise ValueError("Input changed during compilation")
            with args.menu_only.open("xb") as stream:
                stream.write(payload)
            print(
                json.dumps(
                    {
                        "target": target,
                        "translated": count,
                        "sha256": sha256(payload),
                        "firmware_patch": False,
                    }
                )
            )
        else:
            reference = args.reference.read_bytes() if args.reference is not None else None
            print(json.dumps(inventory(data, reference), indent=2))
    except (OSError, ValueError) as exc:
        parser.exit(1, f"casiowin-port: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
