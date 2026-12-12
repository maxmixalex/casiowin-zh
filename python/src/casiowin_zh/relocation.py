# SPDX-License-Identifier: GPL-3.0-only
"""Offline relocatable 2.05 code-family port; never an on-device installer.

Keep every local byte except explicitly changed code/data and the checksum.
The reference defines the audited ABI and cave; erased bytes alone do not.
"""

import argparse
import json
import struct
from pathlib import Path

from casiowin_zh.assembler import LITERAL_TRACE
from casiowin_zh.build import CHECKSUM, OS_END, OS_START, ROM_SIZE, build_localization
from casiowin_zh.catalog import DATA, load_object, object_dict
from casiowin_zh.native import sha256
from casiowin_zh.packet import integer
from casiowin_zh.renderer import BASE, CONTEXT_TEXT, PIXEL_LABEL_TABLE

CAVE_START = 0x222FE4
CAVE_END = 0x230000  # Do not cross the existing payload erase-sector boundary.
PAYLOAD_START = 0x223000


def allocate_erased(rom: bytes, size: int, start: int, end: int) -> int:
    """First fit in an already audited interval, aligned for SH literal pools."""
    if not 0 <= start < end <= len(rom) or not 0 < size <= end - start:
        raise ValueError("Invalid allocation bounds or size")
    cursor = (start + 3) & ~3
    while cursor + size <= end:
        chunk = rom[cursor : cursor + size]
        if chunk == b"\xff" * size:
            return cursor
        last = max(i for i, value in enumerate(chunk) if value != 0xFF)
        cursor = (cursor + last + 4) & ~3
    raise ValueError("Insufficient contiguous audited erased space")


def verify_image(rom: bytes) -> None:
    if len(rom) != ROM_SIZE or rom[OS_START : OS_START + 8] != b"CASIOWIN":
        raise ValueError("Expected complete 4 MiB CASIOWIN ROM")
    if struct.unpack_from(">I", rom, CHECKSUM)[0] != sum(rom[OS_START:CHECKSUM]) & 0xFFFFFFFF:
        raise ValueError("Invalid original OS checksum")


def rewrite_checksum(image: bytearray) -> None:
    struct.pack_into(">I", image, CHECKSUM, sum(image[OS_START:CHECKSUM]) & 0xFFFFFFFF)


def relocate(reference: bytes, target: bytes) -> tuple[bytes, bytes, bytes, dict[str, object]]:
    """Generate a local simulation image and exact reversible transaction.

    Reference must be an audited 2.05 code family. Target need not have an
    allowlisted digest; code/data outside the verified cave must still match.
    New ABI families need independent proof, not a relaxed comparison.
    """
    verify_image(reference)
    verify_image(target)
    if (
        reference[OS_START:CAVE_START] != target[OS_START:CAVE_START]
        or reference[CAVE_END:CHECKSUM] != target[CAVE_END:CHECKSUM]
        or reference[CHECKSUM + 4 : OS_END] != target[CHECKSUM + 4 : OS_END]
    ):
        raise ValueError("Different or unaudited code/data ABI outside the verified cave")
    if reference[CAVE_START:CAVE_END] != b"\xff" * (CAVE_END - CAVE_START):
        raise ValueError("Reference cave is not erased")
    trace: dict[int, int] = {}
    token = LITERAL_TRACE.set(trace)
    try:
        built = build_localization(reference)
    finally:
        LITERAL_TRACE.reset(token)
    raw = built.manifest["ranges"]
    if not isinstance(raw, list):
        raise ValueError("Invalid reference range list")
    patches: dict[int, bytearray] = {}
    for value in raw:
        row = object_dict(value)
        offset = integer(row["offset"])
        if offset != CHECKSUM:
            patches[offset] = bytearray.fromhex(str(row["after_hex"]))
    end = max(offset + len(data) for offset, data in patches.items() if offset >= PAYLOAD_START)
    if end > CAVE_END:
        raise ValueError("Reference payload exceeds verified cave")
    size = end - PAYLOAD_START
    base = allocate_erased(target, size, max(CAVE_START, PAYLOAD_START), CAVE_END)
    delta = base - PAYLOAD_START
    relocations: set[int] = set()

    def move_pointer(address: int, value: int) -> None:
        if not BASE + PAYLOAD_START <= value <= BASE + end:
            return
        for offset, data in patches.items():
            if offset <= address and address + 4 <= offset + len(data):
                pos = address - offset
                if address in relocations or struct.unpack_from(">I", data, pos)[0] != value:
                    raise ValueError("Relocation collision or unexpected pointer")
                struct.pack_into(">I", data, pos, value + delta)
                relocations.add(address)
                return
        raise ValueError("Relocation outside generated patch")

    def pointer_at(address: int) -> None:
        for offset, data in patches.items():
            if offset <= address and address + 4 <= offset + len(data):
                move_pointer(address, struct.unpack_from(">I", data, address - offset)[0])
                return
        raise ValueError("Pointer outside generated patch")

    # Explicit assembler literal pools and typed data-table pointer fields.
    for address, value in trace.items():
        move_pointer(address - BASE, value)
    for offset, data in patches.items():
        if offset < PAYLOAD_START:
            pointer_at(offset + len(data) - 4)
    for index in range(0, len(patches[0x225300]), 16):
        pointer_at(0x225300 + index)
    for index in range(integer(built.manifest["pixel_label_count"])):
        for field in (8, 12):
            pointer_at(PIXEL_LABEL_TABLE + index * 16 + field)
    grid_count = integer(built.manifest["grid_mini_label_count"])
    grid_start = CONTEXT_TEXT + len(patches[CONTEXT_TEXT]) - (grid_count + 1) * 16
    for index in range(grid_count):
        for field in (8, 12):
            pointer_at(grid_start + index * 16 + field)

    image = bytearray(target)
    ranges: list[dict[str, object]] = []
    for offset, data in sorted(patches.items()):
        destination = offset + delta if offset >= PAYLOAD_START else offset
        if destination >= PAYLOAD_START and not (
            base <= destination < destination + len(data) <= base + size
        ):
            raise ValueError("Relocated range exceeds allocation")
        before = target[destination : destination + len(data)]
        if destination >= PAYLOAD_START and before != b"\xff" * len(data):
            raise ValueError("Relocated patch overlaps occupied data")
        image[destination : destination + len(data)] = data
        ranges.append({"offset": destination, "before": before.hex(), "after": data.hex()})
    rewrite_checksum(image)
    ranges.append(
        {
            "offset": CHECKSUM,
            "before": target[CHECKSUM : CHECKSUM + 4].hex(),
            "after": image[CHECKSUM : CHECKSUM + 4].hex(),
        }
    )
    report: dict[str, object] = {
        "schema": "casiowin-offline-relocation/1",
        "simulation_only": True,
        "installable": False,
        "source_sha256": sha256(target),
        "result_sha256": sha256(bytes(image)),
        "payload_base": base,
        "payload_span": size,
        "relocation_count": len(relocations),
        "ranges": ranges,
    }
    return bytes(image), built.language, built.menu, report


def undo(image: bytes, report: dict[str, object]) -> bytes:
    """Restore exactly the target's original bytes, never reference sectors."""
    if report.get("schema") != "casiowin-offline-relocation/1" or sha256(image) != report.get(
        "result_sha256"
    ):
        raise ValueError("Not the exact local simulation transaction result")
    raw = report.get("ranges")
    if not isinstance(raw, list):
        raise ValueError("Invalid transaction ranges")
    original = bytearray(image)
    for value in raw:
        row = object_dict(value)
        offset = integer(row["offset"])
        before, after = bytes.fromhex(str(row["before"])), bytes.fromhex(str(row["after"]))
        if (
            not (OS_START <= offset < offset + len(after) <= OS_END)
            or len(before) != len(after)
            or original[offset : offset + len(after)] != after
        ):
            raise ValueError("Invalid reversible range")
        original[offset : offset + len(before)] = before
    if sha256(bytes(original)) != report.get("source_sha256"):
        raise ValueError("Transaction restoration mismatch")
    return bytes(original)


def local_package(
    target: bytes,
    image: bytes,
    language: bytes,
    menu: bytes,
    report: dict[str, object],
    *,
    protected_start: int | None = None,
) -> dict[str, bytes]:
    """Produce the existing C++ host transaction format from local endpoints.

    The profile's hashes describe this transaction, not a known device.
    Profiles generated here are explicitly host-only.
    """
    verify_image(target)
    verify_image(image)
    if undo(image, report) != target:
        raise ValueError("Local endpoints do not round-trip")
    raw = report["ranges"]
    if not isinstance(raw, list):
        raise ValueError("Invalid transaction ranges")
    rows = sorted((object_dict(value) for value in raw), key=lambda row: integer(row["offset"]))
    profile = load_object(DATA / "targets" / "roadstar-installer.json")
    boundary = integer(profile["protected_start"]) if protected_start is None else protected_start
    if not OS_START < boundary <= 0x240000:
        raise ValueError("Invalid protected OS boundary")
    sector_size = integer(profile["sector_size"])
    checksum_sector = CHECKSUM // sector_size * sector_size
    touched: set[int] = set()
    payload: set[int] = set()
    hooks: set[int] = set()
    end = OS_START
    checksum_seen = False
    packet = bytearray(b"CSWZH001" + struct.pack(">I", len(rows)))
    for row in rows:
        offset = integer(row["offset"])
        before, after = bytes.fromhex(str(row["before"])), bytes.fromhex(str(row["after"]))
        size = len(before)
        sector = offset // sector_size * sector_size
        checksum = offset == CHECKSUM and size == 4
        if (
            not end <= offset < offset + size <= OS_END
            or len(after) != size
            or offset + size > sector + sector_size
            or (offset + size > boundary and not checksum)
            or target[offset : offset + size] != before
            or image[offset : offset + size] != after
        ):
            raise ValueError("Invalid or protected local transaction range")
        end = offset + size
        touched.add(sector)
        if checksum:
            checksum_seen = True
        elif all(value == 255 for value in before):
            payload.add(sector)
        else:
            hooks.add(sector)
        packet.extend(struct.pack(">II", offset, size))
        packet.extend(before)
        packet.extend(after)
    if not checksum_seen or not touched or checksum_sector not in touched:
        raise ValueError("Missing local checksum transaction")
    # Host image composition only, not an approved physical write schedule.
    # Mixed sectors are treated as hook sectors; the checksum is always last.
    payload_only = sorted(payload - hooks - {checksum_sector})
    hook_sectors = sorted(touched - set(payload_only) - {checksum_sector})
    sectors = [*payload_only, *hook_sectors, checksum_sector]
    reverse = [*hook_sectors, *payload_only, checksum_sector]
    pages: dict[bytes, int] = {}
    indices = bytearray()
    for offset in sectors:
        for endpoint in (target, image):
            for pos in range(offset, offset + 0x10000, 0x1000):
                page = endpoint[pos : pos + 0x1000]
                indices.extend(struct.pack(">H", pages.setdefault(page, len(pages))))
    header = b"CSWPAGE1" + struct.pack(">II", len(indices) // 2, len(pages)) + indices
    packed = header.ljust(0x1000, b"\0") + b"".join(pages)
    manifest = (json.dumps(report, indent=2) + "\n").encode()
    profile.update(
        simulation_only=True,
        protected_start=boundary,
        install_order=sectors,
        uninstall_order=reverse,
        stock_firmware_sha256=sha256(target[OS_START:OS_END]),
        patched_firmware_sha256=sha256(image[OS_START:OS_END]),
        language_size=len(language),
        language_sha256=sha256(language),
        menu_size=len(menu),
        menu_sha256=sha256(menu),
        manifest_sha256=sha256(manifest),
        patch_size=len(packet),
        patch_sha256=sha256(bytes(packet)),
        range_count=len(rows),
        packed_size=len(packed),
        packed_sha256=sha256(packed),
    )
    # Binary host-only descriptor, intentionally not a physical admission profile.
    # The same executable can read the sector inventory for any local package.
    descriptor = b"CSWOFF01" + struct.pack(
        ">IIIII", len(sectors), boundary, len(packed), len(language), len(menu)
    )
    descriptor += b"".join(
        bytes.fromhex(str(profile[key]))
        for key in (
            "stock_firmware_sha256",
            "patched_firmware_sha256",
            "packed_sha256",
            "language_sha256",
            "menu_sha256",
        )
    )
    descriptor += struct.pack(f">{2 * len(sectors)}I", *sectors, *reverse)
    return {
        "host-plan.bin": descriptor,
        # Same simulation-only descriptor under a native 8.3 filename.
        "ZH_PLAN.BIN": descriptor,
        "ZH_PATCH.BIN": bytes(packet),
        "ZH_PAGE.BIN": packed,
        "transaction.json": manifest,
        "host-profile.json": (json.dumps(profile, indent=2) + "\n").encode(),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        target = args.target.read_bytes()
        image, language, menu, report = relocate(args.reference.read_bytes(), target)
        package = local_package(target, image, language, menu, report)
        args.out.mkdir(parents=True, exist_ok=False)
        (args.out / "simulation.bin").write_bytes(image)
        (args.out / "ZH_CN.G1L").write_bytes(language)
        (args.out / "ZH_MENU.G1N").write_bytes(menu)
        for name, payload in package.items():
            (args.out / name).write_bytes(payload)
        print(json.dumps({k: v for k, v in report.items() if k != "ranges"}, indent=2))
    except (OSError, ValueError) as exc:
        parser.exit(1, f"casiowin-relocation: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
