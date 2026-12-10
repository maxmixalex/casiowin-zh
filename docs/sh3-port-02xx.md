# SH3 native renderer port, 2026-12-10

Add-in-capable SH3 02.xx firmware of the first two fx-9860G generations is
in scope alongside SH4A. No SH3-specific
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
| fx9860_slim/os/2.00.bin | 2009.0409.0909 | 625 | pass |

All eight OS windows differ and their original OS checksums validate.
All eight native builds and exact inverse checks pass. Each runs 41 native
messages in normal and reverse modes, one main-menu header, sixteen
application icons, and 34 special soft-key bitmaps against stock, patched
English and patched Chinese. Total: 1,064 routes, 113,792 glyph pixels,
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
needs a verified sample; further regional builds, SH3 context and Mini/help,
real boot and native resource loading, and hardware Flash geometry/recovery
are open. No SH3 physical writer, simulator fork or model conversion is
provided. 01.xx and 03.xx are excluded.

## Slim message table follow-up

Slim 02.00 uses GY363 2.00 with 6,025 16-bit index slots, including 3,530
absent entries and a 64,907-byte original string pool. Its original first
900 entries agree with the initial fx-9860G 02.00 table. Stock token prefixes
0x7F and 0xF7 can contain a NUL in the second byte. The parser consumes the
stock pairs and the existing Chinese glyph prefixes (0xE5–0xE7) only for
this audited message layout; ordinary tables retain strict NUL parsing.
The original table repacks byte-for-byte. Of all 6,025 slots, only the
language name and the 41 reviewed message IDs change. The original menu
catalog and native ABI are reused. All eight archive samples were rerun
with the unmodified Emu98 CPU executor; the Slim sample adds 133 native
function routes and 14,224 Chinese glyph pixel comparisons.

## Fixed-context and grid-mini follow-up

The previously unmatched SH3 context stage now has a separate fixed-call
port. The decoder verifies the original SH3 Grid ABI and discovers immediate
native call setups for four mode/bound wrappers and the direct Grid entry.
Only fixed ROM strings with reviewed exact translations are admitted. A
runtime PR/source-pointer guard rejects arbitrary RAM text, even if it has
the same bytes, before the existing coordinate/text matching dispatcher.
The SH4A catalog counts remain separate: 22 fixed sites and 90 coordinate
rules per sample are not 90 independent catalog translations.

All eight archived SH3 samples passed the combined body/menu/raw/context
build and exact inverse: 720 coordinate cases, 5,040 native CPU executions,
137,536 glyph pixels and 5,428,992 outside-field pixel comparisons. English
frames, native return and cursor state matched; 720 RAM-pointer and 720
wrong-caller cases remained native. The existing original call setup and
its delay slot are executed in the positive cases.

GridMini now handles the distinct halfword-aligned SH3 wrapper, its
original graph/statistics call routes and native return-column convention.
All eight samples passed 19 exact labels each (18 graph statuses and SUB):
152 cases, 760 native CPU executions, 18,368 glyph pixels and 1,204,864
outside-field pixel comparisons, unchanged English frames and exact native
returns. The wrong-caller checks and complete image inverse also passed.
The GridMini fixture seeds native call arguments; it does not execute the
whole graph application or verify graph-screen transitions. SH3 integral
bounds, dynamic context, non-help PrintMini labels, native resource
loading, boot and physical Flash qualification remain incomplete.

Reproduce with the existing CPU harness and locally obtained archives:

    PYTHONPATH=python/src python tools/sh3-context-integration.py --harness /tmp/sh3-render local.bin
    PYTHONPATH=python/src python tools/sh3-grid-mini-integration.py --harness /tmp/sh3-render local.bin

For complete local ROMs, `firmware_matrix --compile-context` reports the
fixed context stage separately; `--compile-virtual` adds grid-mini. Neither
stage implies full `--compile-mini` or physical device support.


## Native scrolling help follow-up

All eight SH3 samples share the original Mini wrapper and audited E-CON
viewer instruction sequences. The immutable document pointer is at native
SP+28, source line end at SP+8, scratch line at SP+56, row in R13, and EOF
at SP+32. The hook verifies the native caller, buffer, document and active
language trailer. It calls the original Mini core with the original SH3
stack convention for nonmatching requests. Translated lines use the shared
7x7 font and eight-row viewport; the hidden ninth content row does not set
EOF prematurely. Native source parsing and key logic remain intact.

All eight builds compiled the same fourteen source-verified help documents
(five legacy variants), 354 line records and 97 auxiliary glyphs each.
The combined body/menu/raw/context/grid-mini/help image is exactly reversible.
The native CPU harness enters the actual post-clear viewer render loop,
seeding its frame and selected scroll offset; it stops before the key
handler. Across eight builds: 112 document instances, 2,720 viewports,
2,608 exact one-line frame shifts, 8,256 CPU executions including negative
cases, 5,457,408 glyph pixel comparisons, 2,668,544 row-gap pixels, all
English viewport comparisons and EOF flags equal to their expected values.
48 negative cases (unknown document, damaged trailer marker/length and
three unrelated Mini calls per build) preserve native rendering and returns.
No SH3 preview sensor names, other Mini labels or whole-machine boot are
claimed. No physical Flash qualification is implied.

Reproduce with the same unchanged Emu98 CPU executor:

    PYTHONPATH=python/src python tools/sh3-help-integration.py --harness /tmp/sh3-render local.bin

`firmware_matrix --compile-mini` now reports `mini_labels_scope: help-only`
for SH3 and retains a distinct catalog stage for SH4A. To run the opt-in
SH3 layout and corruption checks, set `CASIOWIN_TEST_SH3_ROM` to a locally
obtained archive or full ROM. None of these fixtures is a deployment image.
