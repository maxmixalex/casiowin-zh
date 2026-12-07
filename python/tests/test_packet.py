# SPDX-License-Identifier: GPL-3.0-only
import os
import unittest
from pathlib import Path

from casiowin_zh.build import BuildResult, build_localization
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
