# SPDX-License-Identifier: GPL-3.0-only
"""Synthetic rejection checks and optional owned-ROM legacy message audit."""

import os
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from casiowin_zh.catalog import TARGET, load_int_list, load_object
from casiowin_zh.legacy_messages import (
    LEGACY,
    OS_START,
    REFERENCE,
    MessageProfile,
    audited_entries,
    build_ascii_probe,
    compare_active_ids,
)
from casiowin_zh.native import Entries, pack_native, sha256, unpack_resource


def fixture(profile: MessageProfile, entries: Entries) -> tuple[bytes, MessageProfile]:
    payload = pack_native(entries, "message", identity=profile.identity)
    data = b"CASIOWIN".ljust(profile.offset - OS_START, b"\xff") + payload
    return data, replace(profile, digest=sha256(payload))


class LegacyMessagesTest(unittest.TestCase):
    def test_audited_table_rejects_mutation_and_accepts_os_only(self) -> None:
        entries: Entries = [b"English\0", b"Sample\0"] + [None] * (LEGACY.count - 2)
        data, profile = fixture(LEGACY, entries)
        self.assertEqual(audited_entries(data, profile), entries)
        self.assertEqual(audited_entries(bytes([0xA5]) * OS_START + data, profile), entries)
        changed = data[:-2] + b"x\0"
        with self.assertRaisesRegex(ValueError, "not been audited"):
            audited_entries(changed, profile)
        with self.assertRaisesRegex(ValueError, "Missing CASIOWIN"):
            audited_entries(bytes(len(data)), profile)
        with self.assertRaisesRegex(ValueError, "not been audited"):
            build_ascii_probe(data)

    def test_comparison_distinguishes_exact_reviewed_and_unresolved(self) -> None:
        old: Entries = [b"English\0"] + [None] * (REFERENCE.count - 1)
        new: Entries = [b"English\0"] + [None] * (LEGACY.count - 1)
        old[1] = new[1] = b"Same\0"
        old[336] = b"Old\0"
        new[336] = b"New\0"
        old[338] = new[338] = b"Same\0"
        old[2] = b"Absent\0"
        old[900] = b"Newer\0"
        reference, rp = fixture(REFERENCE, old)
        target, tp = fixture(LEGACY, new)
        with (
            patch("casiowin_zh.legacy_messages.REFERENCE", rp),
            patch("casiowin_zh.legacy_messages.LEGACY", tp),
        ):
            result = compare_active_ids(reference, target, [1, 2, 336, 338, 900])
            self.assertEqual(result["same_index_exact"], [1, 338])
            self.assertEqual(result["same_index_reviewed_wording"], [336])
            self.assertEqual(result["unresolved"], [2, 900])
            self.assertFalse(result["renderer_verified"])
            self.assertFalse(result["installable"])
            for ids in ([], [1, 1], [0], [1050]):
                with self.assertRaisesRegex(ValueError, "Invalid active message"):
                    compare_active_ids(reference, target, ids)

    def test_owned_roms(self) -> None:
        rp = os.environ.get("CASIOWIN_TEST_ROM")
        tp = os.environ.get("CASIOWIN_TEST_PORT_ROM")
        if not rp or not tp:
            self.skipTest("CASIOWIN_TEST_ROM and CASIOWIN_TEST_PORT_ROM not supplied")
        reference = Path(rp).read_bytes()
        target = Path(tp).read_bytes()
        ids = load_int_list(load_object(TARGET)["active_ids"])
        report = compare_active_ids(reference, target, ids)
        self.assertEqual(report["same_index_exact"], [i for i in ids if i not in (336, 338)])
        self.assertEqual(report["same_index_reviewed_wording"], [336, 338])
        self.assertEqual(report["unresolved"], [])
        probe = build_ascii_probe(target)
        self.assertEqual(build_ascii_probe(target[OS_START:]), probe)
        self.assertEqual(build_ascii_probe(bytes([0xA5]) * OS_START + target[OS_START:]), probe)
        original = audited_entries(target, LEGACY)
        entries = unpack_resource(probe, "message", count=LEGACY.count, identity=LEGACY.identity)
        self.assertEqual(entries[0], b"PortProbe\0")
        self.assertEqual(
            [i for i, (a, b) in enumerate(zip(original, entries, strict=True)) if a != b],
            [0, 310, 312, 336, 338, 352],
        )
