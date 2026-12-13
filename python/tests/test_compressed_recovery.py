# SPDX-License-Identifier: GPL-3.0-only
import hashlib
import random
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from casiowin_zh.compressed_recovery import (
    MAX_BLOCK,
    OS_END,
    OS_START,
    PAGE,
    ROM_SIZE,
    SECTOR,
    apply_delta,
    backup_live,
    combine_legacy,
    decode_block,
    encode_block,
    expand,
    main,
    pack_forward,
    pack_stock,
    replacement_records,
    split_descriptor,
    split_legacy,
    unpack_forward,
    unpack_stock,
)


class CompressedRecoveryTests(unittest.TestCase):
    def test_codec_and_raw_fallback(self) -> None:
        rng = random.Random(2211)
        for n in [1, 4, 11, 12, 15, 16, 255, 256, PAGE, MAX_BLOCK]:
            for raw in [bytes([255]) * n, bytes(rng.randrange(256) for _ in range(n))]:
                packed = encode_block(raw)
                if packed is not None:
                    self.assertLess(len(packed), n)
                    self.assertEqual(decode_block(packed, n), raw)
                    with self.assertRaises(ValueError):
                        decode_block(packed[:-1], n)
        self.assertIsNone(encode_block(bytes(range(64))))
        for invalid in [b"\0", b"\xf0\xff", b"\x10A\x00\x00", b"\x10A\x02\x00"]:
            with self.assertRaises(ValueError):
                decode_block(invalid, PAGE)

    def test_delta_and_bounds(self) -> None:
        source = bytes([255]) * PAGE
        target = bytearray(source)
        target[1:9] = b"changed!"
        target[-1] = 1
        for kind, record in replacement_records(source, bytes(target)):
            self.assertEqual(apply_delta(source, kind, record), bytes(target))
        # Invalid run, zero length, overlapping/out-of-range runs, truncated mask.
        for kind, record in [
            (1, b"\x10\0\0\x01A"),
            (1, b"\0\0\0\0"),
            (1, b"\0\0\0\x01A\0\0\0\x01B"),
            (2, b"\xff" * 513),
            (0, b"A"),
        ]:
            with self.assertRaises(ValueError):
                apply_delta(source, kind, record)

    def test_live_backup_and_exact_legacy(self) -> None:
        rom = bytearray([255]) * ROM_SIZE
        sectors = (OS_START, OS_END - SECTOR)
        # Synthetic OS region, not original firmware. Include repeated and random pages.
        rom[OS_START : OS_START + 8] = b"CASIOWIN"
        source = [bytes(rom[i : i + PAGE]) for s in sectors for i in range(s, s + SECTOR, PAGE)]
        target = source.copy()
        target[1] = bytes([42]) * PAGE
        target[-1] = target[-1][:-1] + b"\x00"
        old = combine_legacy(source, target)
        self.assertEqual(split_legacy(old), (source, target))
        stock = pack_stock(source)
        forward = pack_forward(source, target)
        self.assertEqual(unpack_forward(unpack_stock(stock), forward), target)
        plan = bytearray(188 + 8 * len(sectors))
        plan[:8] = b"CSWOFF01"
        struct.pack_into(">IIIII", plan, 8, len(sectors), OS_END - SECTOR, len(old), 1, 1)
        plan[28:60] = hashlib.sha256(rom[OS_START:OS_END]).digest()
        plan[92:124] = hashlib.sha256(old).digest()
        struct.pack_into(">4I", plan, 188, *sectors, *sectors)
        self.assertEqual(backup_live(bytes(rom), forward, bytes(plan)), stock)
        self.assertEqual(expand(stock, forward, bytes(plan)), old)
        descriptor = split_descriptor(bytes(plan), forward)
        self.assertEqual(descriptor[:8], b"CSWSPL02")
        self.assertEqual(descriptor[92:124], hashlib.sha256(forward).digest())
        self.assertEqual(struct.unpack_from(">I", descriptor, 16)[0], len(forward))
        self.assertEqual(descriptor[28:92], plan[28:92])
        with self.assertRaises(ValueError):
            split_descriptor(bytes(plan), forward[:-1])
        # Device input package omits all original stock data; the Add-in
        # constructs that file itself. Resource digests must match first.
        plan[124:156] = hashlib.sha256(b"L").digest()
        plan[156:188] = hashlib.sha256(b"M").digest()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            package = root / "private"
            package.mkdir()
            (package / "ZH_PAGE.BIN").write_bytes(old)
            (package / "host-plan.bin").write_bytes(plan)
            (package / "ZH_CN.G1L").write_bytes(b"L")
            (package / "ZH_MENU.G1N").write_bytes(b"M")
            source_rom = root / "rom.bin"
            source_rom.write_bytes(rom)
            device = root / "device"
            with patch(
                "sys.argv",
                [
                    "compress",
                    str(package),
                    "--rom",
                    str(source_rom),
                    "--out",
                    str(device),
                    "--device-only",
                ],
            ):
                self.assertEqual(main(), 0)
            self.assertEqual(
                {p.name for p in device.iterdir()},
                {"ZH_PATCH.BIN", "ZH_CN.G1L", "ZH_MENU.G1N"},
            )
            self.assertEqual(
                (device / "ZH_PATCH.BIN").read_bytes(),
                split_descriptor(bytes(plan), forward) + forward,
            )

        # Bootcode/storage are not backed up or used for OS identity.
        rom[0] = 1
        rom[-1] = 2
        self.assertEqual(backup_live(bytes(rom), forward, bytes(plan)), stock)
        rom[OS_START + 8] = 3
        with self.assertRaises(ValueError):
            backup_live(bytes(rom), forward, bytes(plan))
        for bad_stock, bad_forward in [
            (stock[:-1], forward),
            (stock, forward[:-1]),
            (stock + b"\0", forward),
            (stock, forward + b"\0"),
            (stock[:16] + b"\xff\xff" + stock[18:], forward),
        ]:
            with self.assertRaises(ValueError):
                expand(bad_stock, bad_forward, bytes(plan))
        bad_plan = bytearray(plan)
        bad_plan[92] ^= 1
        with self.assertRaises(ValueError):
            expand(stock, forward, bytes(bad_plan))


if __name__ == "__main__":
    unittest.main()
