# SPDX-License-Identifier: GPL-3.0-only
"""Local OS startup evidence; not a physical-device identification oracle."""

from casiowin_zh.build import OS_START

SH4_ENTRY = bytes.fromhex("df1ed41f440ed11fe500d41fe710d21f4718de1fe6ff21222452e5081474e7a0")
SH3_ENTRY = bytes.fromhex("d042400ed0426100e27f21292010d041d1412012d1412012d041e1002010d041")


def startup_family(rom: bytes) -> str:
    entry = rom[OS_START + 0x80 : OS_START + 0xA0]
    if entry == SH4_ENTRY:
        return "observed-sh4a"
    if entry == SH3_ENTRY:
        return "observed-sh3"
    return "unknown"
