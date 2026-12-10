# SH3 native renderer port, 2026-12-10

Add-in-capable SH3 firmware is now a target alongside SH4A. No SH3-specific
hardware write path has been qualified. Do not flash the virtual images.

## Native ABI and resources

SH3 uses R13 for the advanced source pointer, a six-word displaced grid
entry, distinct native main-menu loops, and R5 for the special soft-key
bitmap copy. Verified local instruction sequences and decoded syscall
literals establish the active language pointer, cursor, VRAM and native draw
entry. No complete OS hash is used to admit the renderer. The GY363 2.0
message table uses the same reviewed 41 source entries as GY363 2.1;
PowerUSB 2.4 tables also match the existing 41-entry catalog.

Public archive root: https://bible.planet-casio.com/common/casio/os_boot_setup/

| Archive path | Build stamp | G1N | Native body/menu/raw test |
| --- | --- | ---: | --- |
| fx9860_g2/os/2.00.bin | 2009.0303.1254 | 625 | pass |
| fx9860_g2/os/2.01.bin | 2010.1115.1723 | 625 | pass |
| fx9860_g2/os/2.04.bin | 2014.0121.1711 | 633 | pass |
| fx9860_g2/os/2.08.bin | 2015.1201.1219 | 633 | pass |
| fx9860/os/2.00.bin | 2009.0323.0933 | 625 | pass |
| fx9860/os/2.01.bin | 2010.1227.0915 | 625 | pass |
| fx9860_au/os/2.01.bin | 2010.1227.1142 | 625 | pass |
| fx9860_slim/os/2.00.bin | 2009.0409.0909 | not qualified | missing canonical message table |

All eight OS windows differ and their original OS checksums validate.
Seven native builds and exact inverse checks pass. Each runs 41 native
messages in normal and reverse modes, one main-menu header, sixteen
application icons, and 34 special soft-key bitmaps against stock, patched
English and patched Chinese. Total: 931 routes, 99,568 glyph pixels,
unchanged English frames, exact reversal. The CPU fixture checks bounded
memory, return and stack state; it executes authentic original integer SH
instructions via the unchanged Emu98 e255cc0 executor, not an SH3 machine
model. Language selection is seeded in fixture RAM, not exercised through
native file import. Partial archive images receive a synthetic erased tail
only in temporary files; no patched ROM is a deployment artifact.

## Reproduction

    c++ -std=c++20 -O2 -I/path/to/emu98/include tools/sh3-native-render.cpp /path/to/emu98/core/cpu.cpp -o /tmp/sh3-render
    PYTHONPATH=python/src python tools/sh3_native_integration.py --harness /tmp/sh3-render local.bin

For a complete local ROM, `python -m casiowin_zh.firmware_matrix
--compile-native local.bin` audits the basic combined build and its inverse.
The SH3 stage is distinct from full context/Mini qualification. 02.06 still
needs a verified sample; Slim, further regions, SH3 context and Mini/help,
real boot and native resource loading, and hardware Flash geometry/recovery
are open. No SH3 physical writer, simulator fork or model conversion is
provided. Initial 01.xx is not yet evaluated.
