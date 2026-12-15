# SPDX-License-Identifier: GPL-3.0-only
"""No installer, Bootcode or OS image is required for these tests."""

import hashlib
import importlib.util
import unittest
from pathlib import Path
from types import ModuleType
from unittest.mock import patch


def tool(name: str) -> ModuleType:
    path = Path(__file__).resolve().parents[2] / "tools" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ArchiveTests(unittest.TestCase):
    def test_known_gap_layouts(self) -> None:
        decoder = tool("extract_sh4a_payload")
        self.assertEqual(
            sorted(byte for byte, _ in decoder.GAP_FORMATS.values()), [0x33, 0x34, 0xD3, 0xD8, 0xDC]
        )
        for context, (byte, (start, _)) in decoder.GAP_FORMATS.items():
            with self.subTest(byte=byte):
                raw = bytes(decoder.GAP - 8) + context
                page = bytes(range(256))
                image = bytes(start) + page
                rule = (byte, (start, hashlib.sha256(page).hexdigest()))
                with (
                    patch.dict(decoder.GAP_FORMATS, {context: rule}),
                    patch.object(decoder, "decompress", return_value=image) as decompress,
                ):
                    self.assertEqual(decoder.decode(raw), image)
                    decompress.assert_called_once_with(
                        raw[: decoder.GAP] + bytes([byte]) + raw[decoder.GAP :]
                    )
                    # An OS checksum alone cannot detect damage before 0x10000.
                    decompress.return_value = image[:-1] + b"\x00"
                    with self.assertRaisesRegex(ValueError, "boot window"):
                        decoder.decode(raw)

    def test_unknown_layout_does_not_guess(self) -> None:
        decoder = tool("extract_sh4a_payload")
        raw = bytes(decoder.GAP + 8)
        with patch.object(decoder, "decompress", side_effect=ValueError) as decompress:
            with self.assertRaisesRegex(ValueError, "No verified"):
                decoder.decode(raw)
            decompress.assert_called_once_with(raw)
        for data in (b"", bytes(8), b"\x00\x00\x27\x00\xff"):
            with self.assertRaises(ValueError):
                decoder.decode(data)

    def test_reference_needs_both_exact_inputs(self) -> None:
        ref = tool("recover_0202_reference")
        with self.assertRaisesRegex(ValueError, "full owner"):
            ref.recover(b"", b"")
        owner, donor = bytes(0x400000), bytes(ref.END)
        with self.assertRaisesRegex(ValueError, "input OS"):
            ref.recover(owner, donor)
        with patch.object(ref, "OWNER", hashlib.sha256(owner[ref.START : ref.END]).hexdigest()):
            with self.assertRaisesRegex(ValueError, "input OS"):
                ref.recover(owner, donor)


if __name__ == "__main__":
    unittest.main()
