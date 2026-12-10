import struct
import unittest

from casiowin_zh.native import (
    SLIM_MESSAGE_COUNT,
    SLIM_MESSAGE_IDENTITY,
    Entries,
    pack_native,
    read_native,
    unpack_resource,
    wrap_resource,
)


class NativeTest(unittest.TestCase):
    def test_versioned_native_roundtrip(self) -> None:
        identity = (b"PowerUSB", 2, 0)
        entries: Entries = [b"Chinese\0", bytes(24), None]
        payload = pack_native(entries, "menu", identity=identity)
        self.assertEqual(
            unpack_resource(wrap_resource(payload), "menu", count=3, identity=identity), entries
        )
        with self.assertRaisesRegex(ValueError, "Unsupported"):
            read_native(payload, 0, "menu", 3)

    def test_message_roundtrip(self) -> None:
        entries: Entries = [b"Chinese\0", None, b"Hello\0", b"\xe5\x21\0"]
        payload = pack_native(entries, "message")
        self.assertEqual(read_native(payload, 0, "message", len(entries)), (entries, len(payload)))

    def test_slim_token_message_roundtrip(self) -> None:
        entries: Entries = [b"Chinese\0"] + [None] * (SLIM_MESSAGE_COUNT - 1)
        entries[1] = b"A\x7f\0B\xf7\0C\0"
        entries[336] = b"\xe5\x7f\xe6\xf7\xe7\x21\0"
        entries[-1] = b"last\0"
        identity = SLIM_MESSAGE_IDENTITY
        payload = pack_native(entries, "message", identity=identity)
        self.assertEqual(
            read_native(payload, 0, "message", len(entries), identity=identity),
            (entries, len(payload)),
        )
        self.assertEqual(
            unpack_resource(
                wrap_resource(payload), "message", count=len(entries), identity=identity
            ),
            entries,
        )
        with self.assertRaises(ValueError):
            read_native(payload[:-1], 0, "message", len(entries), identity=identity)
        with self.assertRaises(ValueError):
            pack_native(entries, "message")
        with self.assertRaises(ValueError):
            pack_native(entries[:-1], "message", identity=identity)
        entries[-1] = b"\x7f\0"
        with self.assertRaises(ValueError):
            pack_native(entries, "message", identity=identity)

    def test_menu_roundtrip(self) -> None:
        entries: Entries = [b"Chinese\0", bytes(range(24)), None]
        payload = pack_native(entries, "menu")
        self.assertEqual(read_native(payload, 0, "menu", len(entries)), (entries, len(payload)))

    def test_container_roundtrip(self) -> None:
        entries: Entries = [b"Chinese\0"] + [None] * 1049
        self.assertEqual(
            unpack_resource(wrap_resource(pack_native(entries, "message")), "message"), entries
        )

    def test_message_trailer_requires_exact_opt_in(self) -> None:
        entries: Entries = [b"Chinese\0"] + [None] * 1049
        extra = b"\0\0ZHM1\0\0\0\x08"
        data = wrap_resource(pack_native(entries, "message") + extra)
        with self.assertRaisesRegex(ValueError, "trailing"):
            unpack_resource(data, "message")
        with self.assertRaisesRegex(ValueError, "trailing"):
            unpack_resource(data, "message", expected_trailer=extra[:-1])
        self.assertEqual(unpack_resource(data, "message", expected_trailer=extra), entries)
        menus: Entries = [b"Chinese\0"] + [None] * 1118
        with self.assertRaisesRegex(ValueError, "trailing"):
            unpack_resource(
                wrap_resource(pack_native(menus, "menu") + extra),
                "menu",
                expected_trailer=extra,
            )

    def test_offset_alias_rejected(self) -> None:
        payload = bytearray(pack_native([b"Chinese\0", b"A\0"], "message"))
        struct.pack_into(">H", payload, 16, 0)
        with self.assertRaises(ValueError):
            read_native(bytes(payload), 0, "message", 2)

    def test_missing_name_rejected(self) -> None:
        payload = bytearray(pack_native([b"Chinese\0"], "message"))
        struct.pack_into(">H", payload, 14, 0xFFFF)
        with self.assertRaises(ValueError):
            read_native(bytes(payload), 0, "message", 1)

    def test_truncated_bitmap_rejected(self) -> None:
        payload = pack_native([b"Chinese\0", bytes(24)], "menu")
        with self.assertRaises(ValueError):
            read_native(payload[:-1], 0, "menu", 2)

    def test_invalid_message_rejected(self) -> None:
        with self.assertRaises(ValueError):
            pack_native([b"Chinese\0", b"A\0B\0"], "message")

    def test_bad_container_size_rejected(self) -> None:
        entries: Entries = [b"Chinese\0"] + [None] * 1049
        container = wrap_resource(pack_native(entries, "message"))
        with self.assertRaises(ValueError):
            unpack_resource(container + b"\0", "message")
