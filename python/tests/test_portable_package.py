# SPDX-License-Identifier: GPL-3.0-only
"""Host-only local transaction size, range, and endpoint validation."""

import json
import os
import struct
import unittest
from pathlib import Path

from casiowin_zh.build import CHECKSUM, OS_END, OS_START, ROM_SIZE
from casiowin_zh.native import sha256
from casiowin_zh.portable_package import build_package
from casiowin_zh.relocation import local_package, rewrite_checksum


def fixture(offsets: list[int]) -> tuple[bytes, bytes, dict[str, object]]:
    stock = bytearray(b"\xff" * ROM_SIZE)
    stock[OS_START : OS_START + 8] = b"CASIOWIN"
    rewrite_checksum(stock)
    image = bytearray(stock)
    ranges = []
    for index, offset in enumerate(offsets):
        before = bytes(stock[offset : offset + 8])
        after = bytes([index + 1]) * 8
        image[offset : offset + 8] = after
        ranges.append({"offset": offset, "before": before.hex(), "after": after.hex()})
    rewrite_checksum(image)
    ranges.append(
        {
            "offset": CHECKSUM,
            "before": stock[CHECKSUM : CHECKSUM + 4].hex(),
            "after": image[CHECKSUM : CHECKSUM + 4].hex(),
        }
    )
    return (
        bytes(stock),
        bytes(image),
        {
            "schema": "casiowin-offline-relocation/1",
            "simulation_only": True,
            "installable": False,
            "source_sha256": sha256(bytes(stock)),
            "result_sha256": sha256(bytes(image)),
            "ranges": ranges,
        },
    )


class PortablePackageTest(unittest.TestCase):
    def test_dynamic_sector_inventory(self) -> None:
        for count in (2, 5, 10, 36):
            with self.subTest(count=count):
                offsets = [i * 0x10000 + 0x800 for i in range(1, count)]
                stock, image, report = fixture(offsets)
                files = local_package(
                    stock, image, b"language", b"menu", report, protected_start=0x240000
                )
                profile = json.loads(files["host-profile.json"])
                self.assertTrue(profile["simulation_only"])
                self.assertEqual(len(profile["install_order"]), count)
                self.assertEqual(profile["install_order"][-1], CHECKSUM & ~0xFFFF)
                self.assertEqual(profile["uninstall_order"][-1], CHECKSUM & ~0xFFFF)
                self.assertEqual(set(profile["install_order"]), set(profile["uninstall_order"]))
                plan = files["host-plan.bin"]
                self.assertEqual(files["ZH_PLAN.BIN"], plan)
                self.assertEqual(plan[:8], b"CSWOFF01")
                self.assertEqual(len(plan), 188 + count * 8)
                self.assertEqual(
                    struct.unpack_from(">IIIII", plan, 8),
                    (count, 0x240000, profile["packed_size"], 8, 4),
                )
                for i, name in enumerate(
                    (
                        "stock_firmware_sha256",
                        "patched_firmware_sha256",
                        "packed_sha256",
                        "language_sha256",
                        "menu_sha256",
                    )
                ):
                    self.assertEqual(plan[28 + 32 * i : 60 + 32 * i].hex(), profile[name])
                self.assertEqual(
                    struct.unpack_from(f">{count * 2}I", plan, 188),
                    tuple(profile["install_order"] + profile["uninstall_order"]),
                )
                packed = files["ZH_PAGE.BIN"]
                pages, unique = struct.unpack_from(">II", packed, 8)
                self.assertEqual(pages, count * 32)
                self.assertEqual(len(packed), 4096 * (1 + unique))
                for i, sector in enumerate(profile["install_order"]):
                    for bank, endpoint in enumerate((stock, image)):
                        expected = endpoint[sector : sector + 0x10000]
                        restored = bytearray()
                        for j in range(16):
                            at = 16 + 2 * ((i * 2 + bank) * 16 + j)
                            idx = struct.unpack_from(">H", packed, at)[0]
                            self.assertLess(idx, unique)
                            restored.extend(packed[4096 * (1 + idx) : 4096 * (2 + idx)])
                        self.assertEqual(bytes(restored), expected)

    def test_reject_protected_or_cross_sector_range(self) -> None:
        for offset in (0x240000, 0x1FFFC):
            stock, image, report = fixture([offset])
            with self.assertRaisesRegex(ValueError, "protected local transaction range"):
                local_package(stock, image, b"language", b"menu", report, protected_start=0x240000)

    def test_owned_full_packages(self) -> None:
        for variable, legacy, compat, pixel, sectors in (
            ("CASIOWIN_TEST_ROM", 0, 4, 10, 6),
            ("CASIOWIN_TEST_PORT_ROM", 126, 940, 10, 5),
        ):
            with self.subTest(variable=variable):
                path = os.environ.get(variable)
                if not path:
                    self.skipTest(f"{variable} not supplied")
                rom = Path(path).read_bytes()
                files = build_package(rom)
                profile = json.loads(files["host-profile.json"])
                report = json.loads(files["transaction.json"])
                image = files["simulation.bin"]
                self.assertTrue(profile["simulation_only"])
                self.assertFalse(report["installable"])
                self.assertEqual(report["legacy_context_rules"], legacy)
                self.assertEqual(report["compat_context_rules"], compat)
                self.assertEqual(report["pixel_labels"], pixel)
                self.assertEqual(profile["stock_firmware_sha256"], sha256(rom[OS_START:OS_END]))
                self.assertEqual(image[:OS_START], rom[:OS_START])
                self.assertEqual(image[OS_END:], rom[OS_END:])
                self.assertEqual(len(profile["install_order"]), sectors)
