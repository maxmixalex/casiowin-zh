# SPDX-License-Identifier: GPL-3.0-only
import os
import unittest
from pathlib import Path

from casiowin_zh.build import (
    DEVICE_ID_OFFSET,
    DEVICE_ID_SIZE,
    BuildResult,
    build_localization,
    require_rom,
)
from casiowin_zh.catalog import load_object, text_value
from casiowin_zh.native import sha256
from casiowin_zh.packet import MAGIC, PROFILE, make_packet


class PacketTest(unittest.TestCase):
    def test_unknown_firmware_rejected(self) -> None:
        with self.assertRaises(ValueError):
            make_packet(b"invalid", BuildResult(b"", b"", {}))

    def test_owned_packet(self) -> None:
        path = os.environ.get("CASIOWIN_TEST_ROM")
        if not path:
            self.skipTest("CASIOWIN_TEST_ROM not supplied")
        rom = Path(path).read_bytes()
        result = build_localization(rom)
        packet = make_packet(rom, result)
        profile = load_object(PROFILE)
        self.assertTrue(packet.startswith(MAGIC))
        self.assertEqual(len(packet), profile["patch_size"])
        self.assertEqual(sha256(packet), text_value(profile["patch_sha256"]))
        with self.assertRaises(ValueError):
            make_packet(rom, BuildResult(result.language, result.menu + b"x", result.manifest))
        preview = build_localization(rom, preview=True)
        with self.assertRaises(ValueError):
            make_packet(rom, preview)
        self.assertEqual(Path(path).read_bytes(), rom)

    def test_distinct_device_identity(self) -> None:
        path = os.environ.get("CASIOWIN_TEST_ROM")
        if not path:
            self.skipTest("CASIOWIN_TEST_ROM not supplied")
        original = Path(path).read_bytes()
        variant = bytearray(original)
        variant[DEVICE_ID_OFFSET : DEVICE_ID_OFFSET + DEVICE_ID_SIZE] = bytes(
            b ^ 0x5A for b in variant[DEVICE_ID_OFFSET : DEVICE_ID_OFFSET + DEVICE_ID_SIZE]
        )
        self.assertNotEqual(sha256(original), sha256(variant))
        source = build_localization(original)
        target = build_localization(bytes(variant))
        self.assertEqual(source, target)
        self.assertEqual(make_packet(original, source), make_packet(bytes(variant), target))
        for offset in (DEVICE_ID_OFFSET - 1, DEVICE_ID_OFFSET + DEVICE_ID_SIZE):
            variant[offset] ^= 1
            with self.assertRaises(ValueError):
                require_rom(bytes(variant))
            variant[offset] ^= 1
        self.assertEqual(Path(path).read_bytes(), original)
