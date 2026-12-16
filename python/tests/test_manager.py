# SPDX-License-Identifier: GPL-3.0-only
"""Offline distribution and placement invariants, independent of private ROMs."""

import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from casiowin_zh.build import TARGETS
from casiowin_zh.catalog import (
    CONTEXT_RECORD,
    ContextRule,
    compile_context,
    context_leading_padding,
    load_glyphs,
    portable_context_label,
)
from casiowin_zh.manager import prepare
from casiowin_zh.native import sha256


class ManagerTests(unittest.TestCase):
    def test_profiles_preserve_the_approved_sector_policy(self) -> None:
        for digest, target in TARGETS.items():
            old = json.loads(target.profile.read_bytes())
            new = json.loads(target.profile.with_name(target.name + "-manager.json").read_bytes())
            self.assertEqual(new["stock_firmware_sha256"], digest)
            for field in (
                "protected_start",
                "checksum_offset",
                "device_id_offset",
                "device_id_size",
                "install_order",
                "uninstall_order",
                "rom_size",
                "sector_size",
                "firmware_size",
            ):
                self.assertEqual(old[field], new[field])
            self.assertEqual(len(set(new["install_order"])), 5)
            self.assertEqual(set(new["install_order"]), set(new["uninstall_order"]))
            digest = new.pop("manifest_sha256")
            self.assertEqual(digest, sha256(json.dumps(new, sort_keys=True).encode()))

    def test_wrong_addin_and_unsupported_system_leave_no_output(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            out = path / "result"
            with self.assertRaisesRegex(ValueError, "Unsupported"):
                prepare(bytes(4194304), path, out)
            target = next(iter(TARGETS.values()))
            folder = path / target.name
            folder.mkdir()
            (folder / "ZHINST.G1A").write_bytes(b"wrong")
            (folder / "SHA256").write_text(sha256(b"wrong"))
            with patch("casiowin_zh.manager.select_target", return_value=target):
                with self.assertRaisesRegex(ValueError, "do not match"):
                    prepare(b"", path, out)
                self.assertFalse(out.exists())
                out.mkdir()
                with self.assertRaises(FileExistsError):
                    prepare(b"", path, out)

    def test_field_offset_is_scoped_to_the_portable_renderer(self) -> None:
        glyphs = load_glyphs()
        base = ContextRule(0x80010000, 0, 21, 1, 7, b" Lower=\2", "下限=", 0, 0, "")
        for rule, pixels in [
            (base, 14),
            (replace(base, pattern=b" Upper=\2", translation="上限="), 14),
            (replace(base, pattern=b"Eq:\2", translation="式:", start=0, end=3), 4),
            (replace(base, pattern=b"Lft=\2", translation="左式=", start=0, end=4), 2),
            (replace(base, pattern=b"Rgt=\2", translation="右式=", start=0, end=4), 2),
        ]:
            fixed, _, _ = compile_context([rule], glyphs)
            portable, _, _ = compile_context([rule], glyphs, mixed_spacing=True)
            self.assertEqual(CONTEXT_RECORD.unpack_from(fixed)[-1], 0)
            self.assertEqual(CONTEXT_RECORD.unpack_from(portable)[-1], pixels)
            self.assertEqual(context_leading_padding(replace(rule, x=1), mixed_spacing=True), 0)
        dialog = replace(
            base,
            bound=0,
            start=2,
            end=19,
            pattern=b"\xf9\xc9" * 2 + b" Ma ERROR        \0",
            translation="数学错误",
        )
        for start in (2, 3):
            centered = portable_context_label(replace(dialog, start=start))
            self.assertTrue(centered.centered)
            self.assertEqual(context_leading_padding(centered, mixed_spacing=True), 36)
            row, _, _ = compile_context([centered], glyphs, mixed_spacing=True)
            self.assertEqual(CONTEXT_RECORD.unpack_from(row)[-1], 36)
        split = replace(base, secondary_translation="式", secondary_start=9, secondary_end=12)
        row, _, _ = compile_context([split], glyphs, mixed_spacing=True)
        self.assertEqual(CONTEXT_RECORD.unpack_from(row)[-2:], (9, 12))
