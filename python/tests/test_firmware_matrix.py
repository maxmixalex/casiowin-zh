# SPDX-License-Identifier: GPL-3.0-only
"""Firmware evidence is not a compatibility allowlist."""

import unittest
from unittest.mock import patch

from casiowin_zh.architecture import SH3_ENTRY, SH4_ENTRY
from casiowin_zh.build import CHECKSUM, OS_END, OS_START, ROM_SIZE
from casiowin_zh.firmware_matrix import (
    inspect_firmware,
    os_window,
    source_coverage,
    summarize,
)


def fixture(entry: bytes, version: bytes = b"02.04.0000") -> bytes:
    image = bytearray(ROM_SIZE)
    image[OS_START : OS_START + 8] = b"CASIOWIN"
    image[OS_START + 0x20 : OS_START + 0x2A] = version
    image[OS_START + 0x80 : OS_START + 0xA0] = entry
    image[0x24FFE0:0x24FFEE] = b"2014.0121.1646"
    image[CHECKSUM : CHECKSUM + 4] = (sum(image[OS_START:CHECKSUM]) & 0xFFFFFFFF).to_bytes(4, "big")
    return bytes(image)


class FirmwareMatrixTest(unittest.TestCase):
    def test_geometry_and_checksum(self) -> None:
        data = fixture(SH4_ENTRY)
        for candidate, label in (
            (data, "full-rom"),
            (data[:0x270000], "updater-payload"),
            (data[:OS_END], "boot-os-prefix"),
            (data[OS_START:OS_END], "os-only"),
        ):
            rom, representation = os_window(candidate)
            self.assertEqual(representation, label)
            self.assertEqual(rom[OS_START:], data[OS_START:OS_END])
        with self.assertRaisesRegex(ValueError, "size/layout"):
            os_window(data[:0x200000])
        changed = bytearray(data)
        changed[OS_START + 100] ^= 1
        with self.assertRaisesRegex(ValueError, "checksum"):
            os_window(bytes(changed))

    def test_architecture_and_release_scope(self) -> None:
        with patch("casiowin_zh.firmware_matrix.build_menu_only") as compiler:
            report = inspect_firmware(fixture(bytes(32)), compile_virtual=True)
            self.assertEqual(report["startup_family"], "unknown")
            self.assertIn("blocker", report)
            self.assertFalse(report["installable"])
            self.assertNotIn("components", report)
            compiler.assert_not_called()
        with patch("casiowin_zh.firmware_matrix.build_menu_only", side_effect=ValueError("G1N")):
            report = inspect_firmware(fixture(SH3_ENTRY), compile_native=True)
            self.assertEqual(report["startup_family"], "observed-sh3")
            self.assertFalse(report["virtual_build_passed"])
            self.assertFalse(report["installable"])
            self.assertIn("components", report)
        for version in (b"01.03.0000", b"03.02.0000"):
            with self.assertRaisesRegex(ValueError, "in-scope"):
                inspect_firmware(fixture(SH4_ENTRY, version))
        for version in (b"02.10.0000", b"02.12.0000"):
            report = inspect_firmware(fixture(SH4_ENTRY, version))
            self.assertEqual(report["header_version"], version.decode("ascii"))
            self.assertFalse(report["installable"])

    def test_combined_gate(self) -> None:
        with (
            patch("casiowin_zh.firmware_matrix.build_menu_only", side_effect=ValueError("G1N")),
            patch("casiowin_zh.firmware_matrix.build_grid_mini_experiment") as compiler,
        ):
            result = inspect_firmware(fixture(SH4_ENTRY), compile_virtual=True)
            self.assertFalse(result["virtual_build_passed"])
            compiler.assert_not_called()

    def test_observed_future_02xx_is_not_dropped(self) -> None:
        row: dict[str, object] = {
            "startup_family": "observed-sh4a",
            "header_version": "02.12.0000",
            "os_sha256": "new-build",
        }
        report = summarize([row])
        counts = report["header_family_counts"]
        self.assertIsInstance(counts, dict)
        assert isinstance(counts, dict)
        self.assertEqual(counts["02.12"], 1)
        self.assertFalse(report["release_qualified"])

    def test_resource_evidence(self) -> None:
        result = source_coverage(
            [b"English\0", b"same\0", b"move\0", b"duplicate\0", b"duplicate\0", b"lost\0"],
            [b"English\0", b"same\0", None, b"move\0", b"duplicate\0"],
            [1, 2, 3, 4, 5],
        )
        self.assertEqual(result, {"same_index": 2, "unique_moved": [(2, 3)], "unresolved": [3, 5]})

    def test_deduplication_preserves_header_uncertainty(self) -> None:
        row: dict[str, object] = {
            "startup_family": "observed-sh4a",
            "header_version": "02.02.0000",
            "os_sha256": "one-build",
            "menu_resource_profile": "casio-menu-0205",
        }
        report = summarize([row, row.copy(), {**row, "startup_family": "observed-sh3"}])
        self.assertEqual(report["distinct_sh4a_os_windows"], 1)
        self.assertEqual(report["distinct_sh3_os_windows"], 1)
        self.assertIsInstance(report["unobserved_headers"], list)
        self.assertEqual(
            report["unobserved_headers"],
            [
                "02.00",
                "02.01",
                "02.03",
                "02.04",
                "02.05",
                "02.06",
                "02.07",
                "02.08",
                "02.09",
                "02.10",
                "02.11",
            ],
        )
        self.assertEqual(report["menu_resource_profile_counts"], {"casio-menu-0205": 1})
        self.assertEqual(
            report["samples"], [row, row.copy(), {**row, "startup_family": "observed-sh3"}]
        )
        self.assertFalse(report["release_qualified"])


if __name__ == "__main__":
    unittest.main()
