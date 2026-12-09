# SPDX-License-Identifier: GPL-3.0-only
"""Build the audited reversible patch packet from locally owned inputs."""

import json
import struct

from casiowin_zh.build import BuildResult, checked_digest, firmware_digest, select_target
from casiowin_zh.catalog import DATA, load_object, object_dict, text_value

PROFILE = DATA / "targets" / "roadstar-installer.json"
MAGIC = b"CSWZH001"


def integer(value: object) -> int:
    if type(value) is not int:
        raise ValueError("Expected integer in installer profile")
    return value


def make_packet(rom: bytes, result: BuildResult) -> bytes:
    """Never package preview or unaudited localization data for installation."""
    profile = load_object(select_target(rom).profile)
    if firmware_digest(rom[: integer(profile["firmware_size"])]) != text_value(
        profile["stock_firmware_sha256"]
    ):
        raise ValueError("Unexpected stock firmware SHA-256")
    checked_digest(result.language, text_value(profile["language_sha256"]), "language")
    checked_digest(result.menu, text_value(profile["menu_sha256"]), "menu")
    checked_digest(
        (json.dumps(result.manifest, indent=2) + "\n").encode(),
        text_value(profile["manifest_sha256"]),
        "manifest",
    )
    if result.manifest.get("preview_only"):
        raise ValueError("Preview data cannot be packaged")
    ranges = result.manifest.get("ranges")
    if not isinstance(ranges, list) or len(ranges) != integer(profile["range_count"]):
        raise ValueError("Invalid patch range inventory")
    rows = sorted((object_dict(row) for row in ranges), key=lambda row: integer(row["offset"]))
    packet = bytearray(MAGIC + struct.pack(">I", len(rows)))
    for row in rows:
        offset, length = integer(row["offset"]), integer(row["length"])
        before = rom[offset : offset + length]
        after = bytes.fromhex(text_value(row["after_hex"]))
        if len(before) != length or len(after) != length:
            raise ValueError("Invalid patch range length")
        checked_digest(before, text_value(row["before_sha256"]), "patch source")
        packet.extend(struct.pack(">II", offset, length))
        packet.extend(before)
        packet.extend(after)
    if len(packet) != integer(profile["patch_size"]):
        raise ValueError("Invalid patch size")
    checked_digest(bytes(packet), text_value(profile["patch_sha256"]), "patch packet")
    return bytes(packet)
