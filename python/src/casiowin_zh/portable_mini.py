# SPDX-License-Identifier: GPL-3.0-only
"""Version-independent native Mini help port for disposable virtual ROMs.

The stock viewer ABI, calls and source documents are independently checked.
Unmatched resources retain the native renderer. This module only composes images.
"""

import re
import struct
from dataclasses import dataclass, replace
from itertools import pairwise
from pathlib import Path

from casiowin_zh.architecture import startup_family
from casiowin_zh.assembler import Assembler
from casiowin_zh.build import CHECKSUM, OS_END, OS_START, TARGETS, firmware_digest
from casiowin_zh.catalog import DATA, LOCALE, load_glyphs, load_object, object_dict, text_value
from casiowin_zh.context_sites import bind_context, load_anchors
from casiowin_zh.mini import (
    HELP_CALLERS,
    HELP_PADDING_CALLER,
    MINI_LABEL_SITES,
    PREVIEW_INTERVAL_CALLER,
    PREVIEW_SENSOR_CALLER,
    SH3_INTERVAL_CODE,
    SH3_INTERVAL_LIMIT,
    SH3_INTERVAL_UNITS,
    MiniLayout,
    MiniSelection,
    Sh3SensorLabel,
    compile_mini,
    legacy_sensor_records,
)
from casiowin_zh.native import (
    HEADER_SIZE,
    NATIVE_HEADER,
    sha256,
    token_message_table,
    unpack_resource,
    wrap_resource,
)
from casiowin_zh.portable_context import aligned, build_context_experiment
from casiowin_zh.portable_grid_mini import build_grid_mini_experiment
from casiowin_zh.portable_raw_menu import SPAN, add_raw_menu, build_raw_menu_experiment
from casiowin_zh.portable_renderer import (
    RenderExperiment,
    discover_abi,
    locate,
    native_layout,
    read_literal,
)
from casiowin_zh.relocation import allocate_erased
from casiowin_zh.renderer import BASE, pixel_painter

SITES = DATA / "targets" / "mini-sites.tsv"
SOURCES = DATA / "targets" / "mini-source-signatures.json"
WRAPPER = bytes.fromhex("4f222f76b004e7ff7f044f26000b00092f862f962fa62fb6")
VIEWER_TAIL = bytes.fromhex("7e077d013da38bf4e801")
CALLERS = (
    {c for c, _ in MINI_LABEL_SITES}
    | set(HELP_CALLERS)
    | {
        HELP_PADDING_CALLER,
        PREVIEW_INTERVAL_CALLER,
        PREVIEW_SENSOR_CALLER,
    }
)


LEGACY_VIEWER_PREFIX = bytes.fromhex("2f862f962fa62fb62fc62fd62fe64f227face04cd84be501d94b")
LEGACY_VIEWER_RANGES = (
    (0, 0x126, "a877ed4826543d50623ea1e79080a2897a94eafd5cd3c2c3cefbcc7bc024c0b9"),
    (0x166, 0x1CE, "fd63cd25af325a9ed7de2c8512488f1d58da111caa80eb4490695560e4d7c311"),
)
LEGACY_VIEWER_CALLS = (0xD0, 0x112, 0x196, 0x1C6)
LEGACY_VIEWER_LOADS = (0xBC, 0xFE, 0x182, 0x1B6)
LEGACY_PREVIEW_PREFIX = bytes.fromhex(
    "2fb62fc62fd62fe64f227fb8e044d1180f56e0400f46410be405d616460b"
)
LEGACY_PREVIEW_RANGES = (
    (0, 0x34, "c89fd53519d6fa7d039eb3c962e615cb29d92f07aa1cb169ea06430703900f62"),
    (0x80, 0x1BC, "5bac591a4d49d49866239efbf2fe599bba4024b121464aad4f45e96367bb5296"),
)
LEGACY_PREVIEW_CALLS = (0x8E, 0x9C, 0xC6, 0x114, 0x11E, 0x184, 0x18E)
LEGACY_PREVIEW_IDS = (
    0x800CE80E,
    0x800CE81A,
    0x800CE842,
    PREVIEW_SENSOR_CALLER,
    0x800CE8A2,
    PREVIEW_INTERVAL_CALLER,
    0x800CE90A,
)


def discover_legacy_preview(rom: bytes, entry: int) -> dict[int, int]:
    """Audit the old preview's stack frame and all selected native Mini calls."""
    start = locate(rom, LEGACY_PREVIEW_PREFIX)
    for lo, hi, digest in LEGACY_PREVIEW_RANGES:
        if sha256(rom[start + lo : start + hi]) != digest:
            raise ValueError("Unverified legacy preview instructions")
    if any(read_literal(rom, start + pos) != BASE + entry for pos in (0x2C, 0x84)):
        raise ValueError("Legacy preview does not reach native Mini wrapper")
    if any(rom[start + pos - 4 : start + pos - 2] != b"\x4e\x0b" for pos in LEGACY_PREVIEW_CALLS):
        raise ValueError("Legacy preview call layout differs")
    return dict(
        zip(LEGACY_PREVIEW_IDS, (BASE + start + pos for pos in LEGACY_PREVIEW_CALLS), strict=True)
    )


# The legacy advanced-setup header first draws the original Grid title and
# then uses Mini for the fixed expert-mode marker at (87,2). Relocation
# changes the two literal displacements, not the argument sequence.
LEGACY_EXPERT_CALL = re.compile(
    rb"\x41\x0b\xe5\x15\xd2.\xe7\x10\xd6.\xe5\x02\x42\x0b\xe4\x57",
    re.S,
)


def discover_legacy_expert(rom: bytes, entry: int) -> int | None:
    """Bind only the unique native Mini expert marker, not arbitrary text."""
    candidates = []
    for match in LEGACY_EXPERT_CALL.finditer(rom, OS_START, OS_END):
        pos = match.start()
        if pos % 2:
            continue
        try:
            target = read_literal(rom, pos + 4)
            source = read_literal(rom, pos + 8) - BASE
        except ValueError:
            continue
        if (
            target == BASE + entry
            and OS_START <= source <= OS_END - len(b"for EXPERT\0")
            and rom[source : source + len(b"for EXPERT\0")] == b"for EXPERT\0"
        ):
            candidates.append(BASE + match.end())
    return candidates[0] if len(candidates) == 1 else None


# The older sampling prompt holds the Mini function in r12 and issues
# three consecutive calls with x=5 and y=13,23,33. The modern help catalog
# provides the same three source strings, in that order.
LEGACY_PROMPT_CALLS = re.compile(
    rb"\xd6.\xe7\x10\xe5\x0d\x4c\x0b\xe4\x05"
    rb"\xd6.\xe7\x10\xe5\x17\x4c\x0b\xe4\x05"
    rb"\xd6.\xe7\x10\xe5\x21\x4c\x0b\xe4\x05",
    re.S,
)
LEGACY_PROMPT_LABELS = (
    (0x801AEF1C, b"*IS THE SENSOR CONNECTED?\0"),
    (0x801AEF26, b"*CONNECT LINK-CABLE FIRMLY?\0"),
    (0x801AEF30, b"*IS SAMPLING DONE?\0"),
)


def discover_legacy_prompt(rom: bytes, entry: int) -> dict[int, int]:
    """Bind a complete, unambiguous E-CON2 prompt or retain native output."""
    candidates = []
    for match in LEGACY_PROMPT_CALLS.finditer(rom, OS_START, OS_END):
        pos = match.start()
        load = pos - 0x164
        if pos % 2 or load < OS_START or match.end() + 0x400 > OS_END:
            continue
        # Check the path from the Mini load through the intervening branches.
        if (
            sha256(rom[load:pos])
            != "2d8f14450d78ab7038abacc47c04edf814b7d2ecf2d78ad10b3a58ff81a5b864"
        ):
            continue
        if read_literal(rom, load) != BASE + entry:
            continue
        sites = {}
        for i, (key, source) in enumerate(LEGACY_PROMPT_LABELS):
            call = pos + 10 * i
            address = read_literal(rom, call) - BASE
            if not OS_START <= address <= OS_END - len(source) or not rom.startswith(
                source, address
            ):
                break
            sites[key] = BASE + call + 10
        else:
            candidates.append(sites)
    return candidates[0] if len(candidates) == 1 else {}


def discover_legacy_viewer(rom: bytes, entry: int) -> tuple[MiniLayout, dict[int, int]]:
    """Check only the audited legacy E-CON viewer code and its Mini targets."""
    start = locate(rom, LEGACY_VIEWER_PREFIX)
    for lo, hi, digest in LEGACY_VIEWER_RANGES:
        if sha256(rom[start + lo : start + hi]) != digest:
            raise ValueError("Unverified legacy help viewer instructions")
    for relative, load in zip(LEGACY_VIEWER_CALLS, LEGACY_VIEWER_LOADS, strict=True):
        if (
            rom[start + relative - 4 : start + relative - 2] != b"\x42\x0b"
            or read_literal(rom, start + load) != BASE + entry
        ):
            raise ValueError("Legacy help caller does not reach native Mini wrapper")
    a, b, c, padding = (BASE + start + pos for pos in LEGACY_VIEWER_CALLS)
    callers = dict(zip((*HELP_CALLERS, HELP_PADDING_CALLER), (a, b, c, padding), strict=True))
    try:
        preview = discover_legacy_preview(rom, entry)
    except ValueError:
        # Unknown preview code remains native; the independent help ABI is valid.
        preview = {}
    callers.update(preview)
    callers.update(discover_legacy_prompt(rom, entry))
    expert = discover_legacy_expert(rom, entry)
    if expert is not None:
        callers[0x801BF39E] = expert
    return (
        MiniLayout(
            entry=entry,
            help_callers=(a, b, c),
            padding_caller=padding,
            end_continuation=padding + 8,
            sensor_caller=preview.get(PREVIEW_SENSOR_CALLER, 0),
            interval_caller=preview.get(PREVIEW_INTERVAL_CALLER, 0),
            legacy_viewer=True,
            sensor_buffer_offset=0,
            code_limit=0x400,
        ),
        callers,
    )


SH3_VIEWER_PREFIX = bytes.fromhex("2fe62fd62fc62fb62fa62f96ea01d31a2f864f227f941f47430b2fa2")
SH3_VIEWER_RANGES = (
    (0, 0x6A, "6b608b30ff3c337f5eddb3eb1eda59f222ac102d35f4afe8732c8723f86b9111"),
    (0x96, 0x192, "d9a19a444efa3b13704ec82631f2d0ec9401a1f20bb7f3c3cd5e4662a0e4efef"),
    (0x1A2, 0x254, "3602efe5b660f2882af093a534b6658901a573b086505e7573ac9dadd4e822ba"),
    (0x264, 0x2A0, "8b3d2a3f9ecc25207fcf11b3b74530cc63229e71187545660b56b13ef2127064"),
)
SH3_WRAPPER = bytes.fromhex("4f2263737ffc2f722f76b004e7ff7f084f26000b0009")
SH3_HELP_CALLS = (0x1CA, 0x1F2, 0x14E, 0x17E)


def discover_sh3_viewer(rom: bytes) -> tuple[MiniLayout, dict[int, int]]:
    """Verify the original SH3 help viewer and its native Mini call ABI."""
    abi = discover_abi(rom)
    entry = abi.grid + 0x6DC
    if abi.architecture != "sh3" or rom[entry : entry + len(SH3_WRAPPER)] != SH3_WRAPPER:
        raise ValueError("Unverified SH3 Mini wrapper")
    start = locate(rom, SH3_VIEWER_PREFIX)
    for lo, hi, digest in SH3_VIEWER_RANGES:
        if sha256(rom[start + lo : start + hi]) != digest:
            raise ValueError("Unverified SH3 help viewer instructions")
    if read_literal(rom, start + 0xD2) != BASE + entry or any(
        rom[start + pos - 4 : start + pos - 2] != b"\x48\x0b" for pos in SH3_HELP_CALLS
    ):
        raise ValueError("SH3 viewer does not reach native Mini wrapper")
    a, b, c, padding = (BASE + start + pos for pos in SH3_HELP_CALLS)
    return (
        MiniLayout(
            entry=entry,
            help_callers=(a, b, c),
            padding_caller=padding,
            end_continuation=BASE + start + 0x188,
            sensor_caller=0,
            interval_caller=0,
            code_limit=0x400,
            sh3=True,
        ),
        dict(zip((*HELP_CALLERS, HELP_PADDING_CALLER), (a, b, c, padding), strict=True)),
    )


# Both original preview functions use the same label coordinates and source
# records, but not the same stack frame. The digest ranges exclude only the
# PC-relative literal pools. Each translated source is resolved by its own
# verified load, not by searching for an arbitrary equal string.
SH3_PREVIEW_PREFIX = bytes.fromhex("2fe62fd62fc62fb66c43")
SH3_PREVIEW_LAYOUTS = (
    (
        0xBC,
        0xE8,
        0x126,
        0x1A0,
        "8a50cc5fa128b866fff9e1a3c288f12b98e049edb64aeefea1e9fa6d5187ddef",
        "0f6dfc11615cc7405c02b0f57aec4065c3b525d84921424754abf381a9fc1f93",
    ),
    (
        0xA4,
        0xF2,
        0x132,
        0x1AC,
        "4e5922657750ad32d97cab7e33b857989e8718a79141110f92d1962d98137d6c",
        "6550687551ffb99ac583fbec1ee7029958067c020322ed80fea56b6cca6916d2",
    ),
)
SH3_CHECK_PREFIX = bytes.fromhex("2fe6e5012fd62fc62fb64f222f46dd584d0b6453de57d4584e0be515db57")
SH3_CHECK_DIGEST = "b727890f9dad561fb97e093a827d01c6d8507afbe9dbcd24b355b7842199f1d9"
SH3_EXPERT = bytes.fromhex("e710d636e502d336430be457")


def discover_sh3_preview(rom: bytes, entry: int) -> tuple[int, bool] | None:
    """Verify the native preview before exposing any source/caller binding."""
    pos = OS_START - 1
    matches: list[tuple[int, bool]] = []
    while (pos := rom.find(SH3_PREVIEW_PREFIX, pos + 1, OS_END)) >= 0:
        for flag, end1, start2, end2, digest1, digest2 in SH3_PREVIEW_LAYOUTS:
            if (
                rom[pos + 14 : pos + 16] == bytes((0x7F, flag))
                and sha256(rom[pos : pos + end1]) == digest1
                and sha256(rom[pos + start2 : pos + end2]) == digest2
                and read_literal(rom, pos + 28) == BASE + entry
            ):
                matches.append((pos, flag == 0xBC))
    return matches[0] if len(matches) == 1 else None


def discover_sh3_interval(rom: bytes, entry: int) -> tuple[int, int, int] | None:
    """Verify the preview's buffer and original time-unit selector routine."""
    preview = discover_sh3_preview(rom, entry)
    if preview is None:
        return None
    start, old = preview
    caller = start + (0x168 if old else 0x174)
    formatter = read_literal(rom, start + (0x156 if old else 0x162)) - BASE
    if (
        not OS_START <= formatter <= OS_END - 0x70
        or sha256(rom[formatter : formatter + 0x70])
        != "140790b09a674083d44247a0eedc482f0ca1812135d78c708377c62ff87e9987"
        or rom[caller - 10 : caller] != bytes.fromhex("e71066d3e5224e0be437")
    ):
        return None
    for index, (suffix, _, _) in enumerate(SH3_INTERVAL_UNITS):
        source = read_literal(rom, formatter + 0x2C + 6 * index) - BASE
        if (
            not OS_START <= source <= OS_END - len(suffix)
            or rom[source : source + len(suffix)] != suffix
        ):
            return None
    return BASE + caller, 28 if old else 52, BASE + formatter


def discover_sh3_fixed_labels(rom: bytes, entry: int) -> dict[tuple[int, int], tuple[int, int]]:
    """Bind only immutable ROM labels in the audited SH3 native routes."""
    result: dict[tuple[int, int], tuple[int, int]] = {}

    def add(caller: int, offset: int, start: int, ret: int, load: int) -> None:
        source = read_literal(rom, start + load) - BASE
        if not OS_START <= source < OS_END:
            raise ValueError("SH3 Mini source outside OS")
        result[caller, offset] = (BASE + start + ret, source)

    preview = discover_sh3_preview(rom, entry)
    if preview is not None:
        start, old = preview
        add(0x800CE80E, 0x1DD1F8, start, 0x3A, 0x26)
        add(0x800CE80E, 0x1DD210, start, 0x3A, 0x2E)
        add(0x800CE81A, 0x1DD220, start, 0x44, 0x3A)
        add(0x800CE842, 0x1DD22C, start, 0x72, 0x6A)
        # All subsequent offsets differ because the old routine truncates
        # the copied sensor name directly, rather than calling the formatter.
        add(0x800CE8A2, 0x1DD23C, start, 0xC8 if old else 0xD2, 0xBE if old else 0xCA)
        add(0x800CE900, 0x1DD248, start, 0x168 if old else 0x174, 0xE2 if old else 0xEC)
        add(0x800CE90A, 0x1DD250, start, 0x172 if old else 0x17E, 0x16A if old else 0x176)

    try:
        check = locate(rom, SH3_CHECK_PREFIX)
        if (
            sha256(rom[check : check + 0x150]) == SH3_CHECK_DIGEST
            and read_literal(rom, check + 0x1C) == BASE + entry
        ):
            for caller, offset, ret, load in (
                (0x801AEF1C, 0x1F3FD0, 0x13C, 0x134),
                (0x801AEF26, 0x1F3E1C, 0x146, 0x13C),
                (0x801AEF30, 0x1F3E98, 0x150, 0x148),
            ):
                add(caller, offset, check, ret, load)
    except ValueError:
        pass
    try:
        expert = locate(rom, SH3_EXPERT)
        if read_literal(rom, expert + 6) == BASE + entry:
            add(0x801BF39E, 0x1F9ED8, expert, 12, 2)
    except ValueError:
        pass
    return result


# Exact source identities for the original SH3 preview's *group* names,
# not the newer per-subtype labels. The ID sets are checked independently
# against the actual firmware's 48-byte records, and the original return
# column was replayed with the native Mini font on each acquired build.
SH3_SENSOR_GROUPS = (
    ((0,), "a51ad9ee4c1a460069eb1e05d3a1ed269248ccad439b710ccc2095ab03bd169f", "无", 74, 98),
    ((2,), "140a572be1ede23dc5a145331452e17b01a5487fe3936191dca4bcaf923ecd66", "电压", 83, 95),
    (
        (7, 8, 76, 77),
        "f30740907f6a0ef680f2d306e138a5071ac7b444c4cdba18c28d7d73d08b51ce",
        "温度",
        99,
        99,
    ),
    ((9,), "e836bd245006c00ea75a5d925c4bd9dd8e4c0cbeaa931fdc0c9ebf954a7595b5", "光学", 81, 93),
    (
        (10,),
        "bf85af4ebdda31b939c70539ae70a2bd5ae1cde36060bece08d9ed7dc09b59b9",
        "电压(6针)",
        94,
        94,
    ),
    (
        (102, 103),
        "c8fbf68ca9f3a2ef1fe13f32bee4ace4ababc7c968397064ba2d2ccc284d75a2",
        "运动",
        80,
        96,
    ),
    (
        (83, 111, 121, 122),
        "547d72f6ea7c154c4e46aafae81242a8990396f5a7a05d4e4df77b96bf725e77",
        "麦克风",
        97,
        97,
    ),
    (
        (112, 113),
        "3551a84c18f56438445eaecde61d469131d77e1f0e6c062cec7ee0a86c792cb8",
        "扬声器",
        84,
        96,
    ),
    (
        (11, 12, 90, 91),
        "8b4de400cb40f73b3b251729390352b0709ed472c9fc07508eb5cb046a5a5ec8",
        "加速度计",
        98,
        98,
    ),
    (
        (13, 14, 52, 53),
        "bc8d13f292fdcaa5418e8692ef43bdaa67e0c8b59bd0f6248582b382edb4b99a",
        "气压计",
        95,
        99,
    ),
    ((79,), "1edd5457547d8254f294468e68a9a4b9c97b384a49a53351e77c7d4ccdc8bee9", "二氧化碳", 83, 95),
    (
        (15, 16, 17, 18, 19, 20),
        "e13fc3d6890293adfe4015bd965cf5834d96cb0efb82188ff1948c00c8d66f2e",
        "电导率",
        92,
        92,
    ),
    ((21,), "9306e3f1e1e9181f6c28bfcbd41b67cfdfb5976c6bfcc83c70215199af59e704", "电流", 86, 98),
    ((22,), "30cc53c9b6d4d9e7b07e2f13db924a9eebc8f4e6d966f36001e6983774d42504", "差分电压", 93, 93),
    ((41,), "ade0ecc04a93c1fd69fd0b05abe0235acdf15d243bcdcad5f221af9830f1e689", "溶解氧", 88, 96),
    (
        (23, 24),
        "16bfd4689aa4e065fb1ec0a6082a5c94b22fbcda116d4bc85db13c53a5cf5ac4",
        "双量程力计",
        96,
        96,
    ),
    ((43,), "179aa4e11d8aa43aeec847341c63ca4ad6683abcfd177295e7a1558667de2560", "心电图", 68, 96),
    (
        (58, 59, 60, 61, 62, 63),
        "12d305734a8fef792576e7a50ff94b2e43ffca5ab3e370ec3ae17e1456579ce1",
        "气体压力",
        96,
        96,
    ),
    ((26,), "78f52877740fdb9e21ff2af8fc5238d84029185270d20b5cf5098904655b2973", "心率", 96, 96),
    (
        (28, 29, 92, 93),
        "0882184becd2b18f39c2d8ccc561ebb8c2e1a61bb1072c517408ab06c742e2ee",
        "磁场",
        94,
        94,
    ),
    ((84, 85), "3dea96f357f56ed8799482de9d1e247c7dd67d18f9dfc554a9f4a93323bfa7a6", "氧气", 79, 95),
    ((31,), "2a13f931e83c5843f240213fe20bf54a5e5a3767ea6d8504391c099181e6817e", "pH 值", 63, 95),
    (
        (30, 89),
        "1a6c09f70168f1204d876ed52dd5ed1490995ca490b8e35f02b1713111b6545c",
        "光电门",
        91,
        95,
    ),
    (
        (32, 73, 74, 75),
        "8a36449dc745429d48b4dcdca241ac748161f83cef70d5f611f8852a5594dcea",
        "压力",
        89,
        97,
    ),
    ((27,), "89787c55435d85def3f6315a0f9e82b19276515aca9c3819179a996c751189f3", "相对湿度", 93, 93),
    ((33,), "e99ad119c2d58a2c18e21c7bffafcd23009c62b7b4127170493f14b529ce3769", "热电偶", 98, 98),
)


def discover_sh3_sensor_labels(rom: bytes, entry: int) -> tuple[Sh3SensorLabel, ...]:
    preview = discover_sh3_preview(rom, entry)
    if preview is None:
        return ()
    start, old = preview
    caller = BASE + start + (0xBE if old else 0xC8)
    formatter = read_literal(rom, start + 0x9E) - BASE
    if not OS_START <= formatter <= OS_END - 0x12E:
        return ()
    if sha256(
        rom[formatter : formatter + 0x88]
    ) != "32d64cf3b20839370a40bcb5f3fda5f2fab28a7959564f9f8fb5c3ef1dcdcfe1" or sha256(
        rom[formatter + 0x9C : formatter + 0x12E]
    ) != (
        "a621e1f8cdf6e046d63d27717e31c4291e133d20ccd5098a4cd260bd8483e0a0"
        if old
        else "0c560071f17b4f66ab9d73263aa5ffbbf58be869a504c268866bbeedec52dad2"
    ):
        return ()
    copy_formatter = 0 if old else read_literal(rom, start + 0xB2)
    if copy_formatter and (
        not BASE + OS_START <= copy_formatter <= BASE + OS_END - 0xB8
        or sha256(rom[copy_formatter - BASE : copy_formatter - BASE + 0xB8])
        != "e31a7d54054566f5064f4ae3dfbed864a9dffb0268f9921f2db0b224cc4bbc1e"
    ):
        return ()
    base = read_literal(rom, formatter + 0x2C) - BASE
    if not OS_START <= base <= OS_END - 74 * 48:
        return ()
    # Native first-match search; subtype 2 selects the preceding group row.
    records = [base + index * 48 for index in range(74)]
    identifiers = [int.from_bytes(rom[pos + 28 : pos + 30], "big") for pos in records]
    types = [int.from_bytes(rom[pos + 26 : pos + 28], "big") for pos in records]
    rows: list[Sh3SensorLabel] = []
    for ids, digest, translation, column, padded_column in SH3_SENSOR_GROUPS:
        for selector in ids:
            if selector == 0:
                source = read_literal(rom, start + 0xA8) - BASE
            elif selector == 10:
                source = read_literal(rom, formatter + 0x26) - BASE
            elif selector in identifiers:
                index = identifiers.index(selector)
                if types[index] == 2:
                    while index > 0 and types[index] not in (0, 3):
                        index -= 1
                source = records[index]
            else:
                continue
            if not OS_START <= source <= OS_END - 16:
                continue
            end = rom.find(b"\0", source, source + 16)
            if end < 0 or sha256(rom[source : end + 1]) != digest:
                continue
            rows.append(
                Sh3SensorLabel(
                    caller,
                    source,
                    selector,
                    translation,
                    column if old else padded_column,
                    BASE + formatter,
                    copy_formatter,
                )
            )
    return tuple(sorted(rows, key=lambda row: row.selector))


def discover_layout(rom: bytes) -> tuple[MiniLayout, dict[int, int]]:
    if startup_family(rom) == "observed-sh3":
        layout, callers = discover_sh3_viewer(rom)
        labels = discover_sh3_fixed_labels(rom, layout.entry)
        callers.update({site[0]: target[0] for site, target in labels.items()})
        sensors = discover_sh3_sensor_labels(rom, layout.entry)
        if sensors:
            callers[PREVIEW_SENSOR_CALLER] = sensors[0].caller
            layout = replace(
                layout,
                sensor_caller=sensors[0].caller,
                sensor_buffer_offset=28,
                sensor_padded=bool(sensors[0].copy_formatter),
            )
        interval = discover_sh3_interval(rom, layout.entry)
        if interval is not None:
            caller, buffer, formatter = interval
            layout = replace(
                layout,
                interval_caller=caller,
                interval_buffer_offset=buffer,
                interval_formatter=formatter,
                code_limit=SH3_INTERVAL_CODE + SH3_INTERVAL_LIMIT,
            )
        return layout, callers
    entry = locate(rom, WRAPPER)
    callers = bind_context(rom, load_anchors(SITES))
    if set(callers) != CALLERS:
        return discover_legacy_viewer(rom, entry)
    a, b, c = (callers[x] for x in HELP_CALLERS)
    padding = callers[HELP_PADDING_CALLER]
    if (b - a, c - a, padding - a) != (0x4A, 0xD8, 0x10A):
        raise ValueError("Native help viewer relative call layout differs")
    for caller in (a, b, c, padding):
        pos = caller - BASE
        if rom[pos - 4 : pos - 2] != b"\x42\x0b" or read_literal(rom, pos - 14) != BASE + entry:
            raise ValueError("Help caller does not reach native Mini wrapper")
    at = padding - BASE
    if rom[at : at + len(VIEWER_TAIL)] != VIEWER_TAIL:
        raise ValueError("Help viewport continuation differs")
    return MiniLayout(
        entry=entry,
        help_callers=(a, b, c),
        padding_caller=padding,
        end_continuation=padding + len(VIEWER_TAIL),
        sensor_caller=callers[PREVIEW_SENSOR_CALLER],
        interval_caller=callers[PREVIEW_INTERVAL_CALLER],
    ), callers


def source_offsets(rom: bytes, digest: str, signature: dict[str, object]) -> list[int]:
    size = signature["size"]
    if type(size) is not int or not 2 <= size <= 4096:
        raise ValueError("Invalid Mini source length")
    prefix = bytes.fromhex(text_value(signature["prefix"]))
    if len(prefix) != 2 or len(bytes.fromhex(digest)) != 32:
        raise ValueError("Invalid Mini source signature")
    result = []
    pos = OS_START - 1
    while (pos := rom.find(prefix, pos + 1, OS_END)) >= 0:
        end = pos + size
        if end <= OS_END and rom[end - 1] == 0 and sha256(rom[pos:end]) == digest:
            result.append(pos)
    return result


def select_sources(
    rom: bytes,
    callers: dict[int, int],
    locale: Path = LOCALE,
    *,
    legacy: bool = False,
    sh3: bool = False,
) -> MiniSelection:
    signatures = load_object(SOURCES)
    catalog = load_object(locale / "help-text.json")
    variants = load_object(locale / "help-legacy-variants.json")["documents"]
    labels, documents = catalog["labels"], catalog["documents"]
    if (
        not isinstance(labels, list)
        or not isinstance(documents, list)
        or not isinstance(variants, list)
    ):
        raise ValueError("Invalid portable Mini catalog")
    cache: dict[str, list[int]] = {}

    def matches(row: dict[str, object]) -> list[int]:
        digest = text_value(row["sha256"])
        if digest not in cache:
            cache[digest] = source_offsets(rom, digest, object_dict(signatures[digest]))
        return cache[digest]

    fixed = discover_sh3_fixed_labels(rom, discover_abi(rom).grid + 0x6DC) if sh3 else {}
    early_records = legacy_sensor_records(rom) if legacy and not sh3 else {}
    bound: dict[tuple[int, int], tuple[int, int]] = {}
    for item in labels:
        row = object_dict(item)
        caller = int(text_value(row["caller"]), 16)
        offset = int(text_value(row["offset"]), 16)
        if sh3:
            site = fixed.get((caller, offset))
            if site is not None and callers.get(caller) == site[0] and site[1] in matches(row):
                bound[(caller, offset)] = site
            continue
        candidates = matches(row)
        if caller not in callers:
            continue
        target = callers[caller]
        sensor = row.get("sensor_id")
        if type(sensor) is int:
            if caller == PREVIEW_SENSOR_CALLER and sensor in early_records:
                candidates = [early_records[sensor]]
            elif sensor == 0:
                # The verified preview branch copies the native None label.
                candidates = [
                    p
                    for p in candidates
                    if BASE + p == read_literal(rom, target - BASE - (20 if legacy else 30))
                ]
            else:
                candidates = [
                    p
                    for p in candidates
                    if p + 30 <= OS_END and struct.unpack_from(">H", rom, p + 28)[0] == sensor
                ]
                if len(candidates) > 1:
                    # Resolve duplicate names and IDs only by the reviewed record.
                    records = object_dict(
                        object_dict(signatures[text_value(row["sha256"])]).get("records", {})
                    )
                    record = records.get(text_value(row["offset"]))
                    candidates = [p for p in candidates if sha256(rom[p : p + 30]) == record]
        elif legacy and caller == 0x801BF39E:
            # The legacy expert marker uses the verified source literal.
            candidates = [p for p in candidates if BASE + p == read_literal(rom, target - BASE - 8)]
        elif caller == 0x800CE81A:
            # NAME occurs in several applications; the preview's exact literal selects it.
            candidates = [
                p
                for p in candidates
                if BASE + p == read_literal(rom, target - BASE - (14 if legacy else 12))
            ]
        if len(candidates) == 1:
            bound[(caller, offset)] = (target, candidates[0])

    docs: dict[int, tuple[int, dict[str, object]]] = {}
    by_offset: dict[int, list[dict[str, object]]] = {}
    for item in [*documents, *variants]:
        row = object_dict(item)
        by_offset.setdefault(int(text_value(row["offset"]), 16), []).append(row)
    for offset, rows in by_offset.items():
        candidates_with_rows = [(p, row) for row in rows for p in matches(row)]
        if len(candidates_with_rows) == 1:
            docs[offset] = candidates_with_rows[0]
    if len({p for p, _ in docs.values()}) != len(docs):
        raise ValueError("Ambiguous native help documents")
    sensors = (
        tuple(
            row
            for row in discover_sh3_sensor_labels(rom, discover_abi(rom).grid + 0x6DC)
            if callers.get(PREVIEW_SENSOR_CALLER) == row.caller
        )
        if sh3
        else ()
    )
    return MiniSelection(bound, docs, sensors)


@dataclass(frozen=True)
class MiniExperiment:
    render: RenderExperiment
    labels: int
    documents: int
    lines: int
    glyphs: int
    legacy_documents: int
    pixel_labels: int = 0
    legacy_context_rules: int = 0
    fixed_mini_labels: int = 0
    preview_sensor_selectors: int = 0
    preview_interval_units: int = 0
    integral_bound_sites: int = 0
    setup_context_sites: int = 0
    setup_context_rules: int = 0
    econ_context_sites: int = 0
    econ_context_rules: int = 0
    error_context_sites: int = 0
    error_context_rules: int = 0
    fixed_context_sites: int = 0
    fixed_context_rules: int = 0
    shared_context_rules: int = 0
    context_catalog_rules: int = 0
    grid_mini_labels: int = 0
    raw_menu_labels: int = 0
    stat_context_sites: int = 0
    stat_context_rules: int = 0
    detached_index_bytes: int = 0
    link_context_sites: int = 0
    link_context_rules: int = 0
    memory_context_sites: int = 0
    memory_context_rules: int = 0
    finance_context_sites: int = 0
    finance_context_rules: int = 0
    program_context_sites: int = 0
    program_context_rules: int = 0
    math_context_sites: int = 0
    math_context_rules: int = 0
    compat_context_rules: int = 0


def build_mini_experiment(rom: bytes, locale: Path = LOCALE) -> MiniExperiment:
    mini, callers = discover_layout(rom)
    selection = select_sources(rom, callers, locale, legacy=mini.legacy_viewer, sh3=mini.sh3)
    if not selection.documents:
        raise ValueError("No reviewed Mini documents matched")
    context = build_context_experiment(rom, locale)
    pools = [
        offset
        for offset, _, after in context.render.ranges
        if context.context_base <= offset < context.context_base + context.context_bytes
        and aligned(offset + len(after)) == context.context_base + context.context_bytes
    ]
    if len(pools) != 1:
        raise ValueError("Cannot identify context text allocation")
    text_start = pools[0]
    grid = build_grid_mini_experiment(rom, locale, context=context)
    # The two installer targets must stay inside the original payload sector.
    # Pack both wrappers into the erased gap immediately before Grid.
    tight = firmware_digest(rom[:OS_END]) in TARGETS
    if tight:
        gap = context.context_base - 0x7C0
        if grid.context.render.image[gap : context.context_base] != b"\xff" * 0x7C0:
            raise ValueError("Occupied installer wrapper reservation")
        raw = add_raw_menu(rom, grid.context.render, gap, locale)
        if raw.base != gap:
            raise ValueError("Unexpected installer wrapper location")
    else:
        raw = build_raw_menu_experiment(rom, locale, context=grid.context)
    result = raw.render
    pool = next(after for offset, _, after in result.ranges if offset == text_start)
    length = len(result.language) - HEADER_SIZE
    magic, major, minor, _, high = NATIVE_HEADER.unpack_from(result.language, HEADER_SIZE)
    count = high + 1
    identity = (magic, major, minor)
    compact = token_message_table("message", identity, count)
    if compact and not mini.sh3:
        raise ValueError("Slim compact language requires SH3 Mini ABI")
    native = replace(
        native_layout(
            rom, result.abi, NATIVE_HEADER.size + 2 * count, result.base, result.language
        ),
        context_text=text_start,
    )
    # The Slim G1L file class has a 16-bit size limit. Keep every native
    # entry, glyph and translated help line; move immutable Mini indices to
    # the same bounded virtual ROM allocation as the native Mini wrapper.
    reserve = mini.code_limit + (0x1000 if compact else 0)
    if tight:
        payload = next(after for offset, _, after in result.ranges if offset == raw.base)
        base = aligned(raw.base + len(payload))
        if base + reserve > context.context_base:
            raise ValueError("Installer wrappers exceed erased reservation")
    else:
        base = allocate_erased(result.image, reserve, raw.base + SPAN, 0x240000)
    if base + reserve > (base & ~0xFFFF) + 0x10000:
        base = allocate_erased(result.image, reserve, (base + 0xFFFF) & ~0xFFFF, 0x240000)
    if base + reserve > (base & ~0xFFFF) + 0x10000:
        raise ValueError("Mini virtual allocation crosses sector")
    mini = replace(mini, code=base)
    index_at = base + mini.code_limit
    code, trailer, mini_text, mini_glyph, glyphs, docs, lines, index = compile_mini(
        rom,
        locale / "help-text.json",
        load_glyphs(locale / "glyphs.json"),
        length,
        selection=selection,
        layout=mini,
        native_layout=native,
        index_address=BASE + index_at if compact else 0,
        mixed_spacing=True,
    )
    if len(index) > reserve - mini.code_limit:
        raise ValueError("Detached Mini index exceeds reservation")
    language = wrap_resource(result.language[HEADER_SIZE:] + trailer)
    if compact and len(language) > 0xFFFF:
        raise ValueError("Slim language resource exceeds native file class limit")
    if unpack_resource(
        language,
        "message",
        count=count,
        identity=identity,
        expected_trailer=trailer,
        shared_offsets=compact,
    ) != unpack_resource(
        result.language, "message", count=count, identity=identity, shared_offsets=compact
    ):
        raise ValueError("Extended portable language changed native entries")
    tag = struct.unpack_from(">II", trailer, aligned(length) - length + 8) if compact else ()
    painter = pixel_painter(
        length + len(trailer),
        len(pool),
        mini_text,
        aligned(length),
        mini_glyph,
        layout=native,
        mini_tag=tag,
        mixed_spacing=True,
    )
    if len(painter) > 0x400:
        raise ValueError("Extended pixel painter exceeds reservation")
    jump = Assembler(BASE + mini.entry)
    jump.lit(0, BASE + base)
    jump.op(0x402B)
    jump.op(0x0009)
    hook = jump.finish()
    if len(hook) > 16:
        raise ValueError("Mini wrapper hook exceeds displaced instructions")
    patches = {native.code: painter, mini.entry: hook, base: code}
    if index:
        patches[index_at] = index
    image = bytearray(result.image)
    ranges = []
    for offset, before, after in result.ranges:
        if offset in (native.code, CHECKSUM):
            if image[offset : offset + len(after)] != after:
                raise ValueError("Original virtual component changed")
            image[offset : offset + len(before)] = before
        else:
            ranges.append((offset, before, after))
    for offset, after in sorted(patches.items()):
        before = rom[offset : offset + len(after)]
        if image[offset : offset + len(after)] != before or (
            offset in (base, native.code, index_at) and any(x != 255 for x in before)
        ):
            raise ValueError("Mini overlaps existing code or occupied data")
        image[offset : offset + len(after)] = after
        ranges.append((offset, before, after))
    checksum = struct.pack(">I", sum(image[OS_START:CHECKSUM]) & 0xFFFFFFFF)
    image[CHECKSUM : CHECKSUM + 4] = checksum
    ranges.append((CHECKSUM, rom[CHECKSUM : CHECKSUM + 4], checksum))
    ranges.sort()
    if any(a + len(x) > b for (a, _, x), (b, _, _) in pairwise(ranges)):
        raise ValueError("Overlapping final Mini patch ranges")
    original = load_object(locale / "help-text.json")["documents"]
    if not isinstance(original, list):
        raise ValueError("Invalid original document catalog")
    known = {text_value(object_dict(row)["sha256"]) for row in original}
    legacy = sum(text_value(row["sha256"]) not in known for _, row in selection.documents.values())
    return MiniExperiment(
        replace(result, image=bytes(image), language=language, ranges=tuple(ranges)),
        len(selection.labels) + len(selection.sh3_sensors),
        docs,
        lines,
        glyphs,
        legacy,
        context.pixel_labels,
        context.legacy_rules,
        len(selection.labels) if mini.sh3 else 0,
        len(selection.sh3_sensors),
        len(SH3_INTERVAL_UNITS) if mini.sh3 and mini.interval_formatter else 0,
        grid.bound_sites,
        context.setup_sites,
        context.setup_rules,
        context.econ_sites,
        context.econ_rules,
        context.error_sites,
        context.error_rules,
        context.fixed_sites,
        context.fixed_rules,
        context.mapped_rules,
        context.total_rules,
        grid.labels,
        raw.translated,
        context.stat_sites,
        context.stat_rules,
        len(index),
        context.link_sites,
        context.link_rules,
        context.memory_sites,
        context.memory_rules,
        context.finance_sites,
        context.finance_rules,
        context.program_sites,
        context.program_rules,
        context.math_sites,
        context.math_rules,
        context.compat_rules,
    )
