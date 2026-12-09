# SPDX-License-Identifier: GPL-3.0-only
"""Read-only 2.02 message-resource audit and emulator diagnostic fixture.

The old native message format is independent of the Chinese font renderer.
A matching resource table is not a firmware patch or installer target.
"""

from dataclasses import dataclass

from casiowin_zh.native import (
    Entries,
    pack_native,
    read_native,
    sha256,
    unpack_resource,
    wrap_resource,
)

OS_START = 0x10000
OS_END = 0x250000


@dataclass(frozen=True)
class MessageProfile:
    name: str
    offset: int
    count: int
    identity: tuple[bytes, int, int]
    digest: str


LEGACY = MessageProfile(
    "casio-message-0202",
    0x2A394,
    900,
    (b"GY363\0\0\0", 2, 1),
    "5635d4d67811d47e5716921b39fab704f418fed34dba35a0015b60566f30983e",
)
REFERENCE = MessageProfile(
    "casio-message-0205",
    0x2A82C,
    1050,
    (b"PowerUSB", 2, 5),
    "90d06f759af9d590663b7171b041877a13ddffbc7c565d2e844fd0f16aed1c2e",
)

# Individually reviewed same-ID wording changes; not a generic fuzzy matcher.
REVIEWED_WORDING_IDS = frozenset({336, 338})


def audited_entries(data: bytes, profile: MessageProfile) -> Entries:
    """Read an exact, known table from a full dump or raw OS without writing it."""
    if data[OS_START : OS_START + 8] == b"CASIOWIN":
        os = data[OS_START:OS_END]
    elif data[:8] == b"CASIOWIN":
        os = data[: OS_END - OS_START]
    else:
        raise ValueError("Missing CASIOWIN signature")
    offset = profile.offset - OS_START
    entries, end = read_native(os, offset, "message", profile.count, identity=profile.identity)
    if sha256(os[offset:end]) != profile.digest:
        raise ValueError("Message table has not been audited")
    return entries


def compare_active_ids(reference: bytes, target: bytes, ids: list[int]) -> dict[str, object]:
    """Classify existing 2.05 message IDs for the exact audited 2.02 table.

    Same bytes/ID and explicitly reviewed wording changes are static resource
    evidence only. The renderer, call sites and installation remain unverified.
    """
    old = audited_entries(reference, REFERENCE)
    new = audited_entries(target, LEGACY)
    if not ids or len(set(ids)) != len(ids) or any(not 0 < i < len(old) for i in ids):
        raise ValueError("Invalid active message inventory")
    exact: list[int] = []
    reviewed: list[int] = []
    unresolved: list[int] = []
    for i in ids:
        if i < len(new) and old[i] is not None and old[i] == new[i]:
            exact.append(i)
        elif i < len(new) and i in REVIEWED_WORDING_IDS and new[i] is not None:
            reviewed.append(i)
        else:
            unresolved.append(i)
    return {
        "reference": REFERENCE.name,
        "target": LEGACY.name,
        "same_index_exact": exact,
        "same_index_reviewed_wording": reviewed,
        "unresolved": unresolved,
        "renderer_verified": False,
        "installable": False,
    }


def build_ascii_probe(data: bytes) -> bytes:
    """Produce a local ASCII-only test G1L, never a Chinese installable resource."""
    entries = audited_entries(data, LEGACY)
    entries[0] = b"PortProbe\0"
    markers = {
        310: b"PORT PROBE 202",
        312: b"F1:Probe Contrast",
        352: b"Probe Message Lang",
        336: b"F2:Probe Main Memory",
        338: b"F4:Probe Storage",
    }
    for index, marker in markers.items():
        old = entries[index]
        if old is None or len(marker) >= len(old) or not old[:-1].isascii():
            raise ValueError(f"Unexpected probe field {index}")
        entries[index] = marker.ljust(len(old) - 1) + b"\0"
    result = wrap_resource(pack_native(entries, "message", identity=LEGACY.identity))
    if unpack_resource(result, "message", count=LEGACY.count, identity=LEGACY.identity) != entries:
        raise ValueError("Diagnostic message resource round-trip mismatch")
    return result
