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

## Whole-machine downstream ownership (2026-12-11)

Emu98 `b6c3c1b` boots SH7337 classic and Slim without a local emulator patch.
On the original 02.00 archive prefixes, the full combined localization
image (32 patch ranges each) also boots normally with English active.
Four strict-MMIO cold boots and sixteen LCD checkpoint comparisons pass,
including native RUN-MAT 2+3=5; all virtual flash copies remain unchanged.
See [the opt-in downstream replay](build.md#sh3-downstream-boot-regression).
SH7355 GII boot and native SH3 language import are not yet qualified.
Continue to use the isolated CPU fixture below for exact Chinese glyph and
negative-path assertions not yet reachable via real native resource import.
Hardware-model fixes belong upstream in Emu98.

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
At that checkpoint no SH3 preview sensor names, other Mini labels or
whole-machine boot were claimed. No physical Flash qualification is implied.

Reproduce with the same unchanged Emu98 CPU executor:

    PYTHONPATH=python/src python tools/sh3-help-integration.py --harness /tmp/sh3-render local.bin

At that checkpoint `firmware_matrix --compile-mini` reported `mini_labels_scope: help-only`
for SH3 and retained a distinct catalog stage for SH4A. To run the opt-in
SH3 layout and corruption checks, set `CASIOWIN_TEST_SH3_ROM` to a locally
obtained archive or full ROM. None of these fixtures is a deployment image.

## Fixed Mini labels and preview follow-up

The SH3 Mini port now binds eleven fixed labels at ten native call sites,
including the two setup titles, field names, connection checklist and expert
mode. The early and later preview instruction layouts are verified separately;
PC-relative literals are decoded and each source is checked against the existing
catalog digest. No fixed row matches a RAM copy or a different caller/position.
The original Mini return column is preserved after Chinese pixel rendering.

The native preview's original sensor-name routine selects the first matching
48-byte record and follows subtype-2 entries back to their parent. Use the
actual group name, not a newer subtype translation: 59 selectors (58 native
built-in IDs and the no-sensor state), 26 distinct translated names. The early
preview truncates at ten bytes; the later preview formats ten native character
cells, pads with spaces and recognizes the original two-byte CO2/O2 token.
The hook requires the verified caller, coordinates, native SP+28 buffer,
SP+0 selector/SP+4 enabled state and the exact original formatted bytes.
Unrecognized IDs, custom names and changed buffers remain native.

All eight acquired SH3 builds compose 11 fixed Mini labels, 59 preview
selectors, 14 documents, 354 help lines and 101 auxiliary glyphs. The test
harness executes the original name formatter and the later copy formatter,
then seeds the audited Mini call frame: 560 positive cases, 7,510 CPU runs,
464 original name checks, 118 native padded-copy checks, 107,520 Chinese
glyph pixels, 4,404,168 outside-field pixel comparisons, and 2,624 negative
cases. Stock English and original Mini returns match; all images reverse
byte-for-byte. All 2,720 help viewports were independently rerun. Three
acquired SH4A builds produce exactly the same image and language SHA-256
as before this change. Dynamic interval units, other context labels, SH3
integral bounds, whole-machine boot/import and Flash qualification remain
open. The preview test seeds the call frame; it does not replay the entire
E-CON UI or native key dispatcher. No firmware or simulator source is shipped.

    PYTHONPATH=python/src python tools/sh3-preview-integration.py --harness /tmp/sh3-render local.bin

`firmware_matrix --compile-mini` reports `fixed-and-preview` for the SH3
label scope and separates fixed label and sensor selector counts. This is
not a claim of full SH4A catalog parity or of physical installation support.

## Dynamic preview time units

The native SH3 E-CON interval suffix routine has six time selectors: microseconds,
milliseconds, seconds, minutes, hours and days. Its early and later preview call
frames use SP+28 and SP+52 respectively. Discovery verifies the native routine,
suffix literal contents and draw-call setup independently of the sensor port.
The optional hook requires the original caller, coordinates, mode and exact
stack buffer, an unsigned decimal of one to seven characters, an exact stock
suffix and verified translated resource bytes. It first executes stock Mini,
checks the actual return against the audited advances, and then replaces only
the unit pixels, clearing residual columns where needed. The number, source
buffer and original return remain unchanged. `Hz`, `time`, custom strings and
nonmatching routes remain native. The additional `毫` glyph is help-scoped.

All eight acquired SH3 builds now report six preview time units in addition to
11 fixed labels, 59 sensor selectors, 14 documents and 354 help lines. The
interval fixture executes the actual stock suffix formatter on seeded numeric
strings and the native Mini path on seeded preview call frames: 624 positive
cases, 624 formatter runs, 2,968 CPU executions, 66,560 glyph pixel checks,
40,320 numerical pixel checks, 5,039,424 outside-field comparisons, 5,096
cleared residual pixels and 184 negative cases. English drawing, native return,
source buffers and exact inverse reconstruction all passed. This does not test
BCD conversion or replay the complete application. The previous help and
sensor fixtures pass again across all eight builds. Three SH4A samples retain
identical complete image and language SHA-256 values. The optional SH3 test
also checks that a changed formatter disables the unit hook independently.

    PYTHONPATH=python/src python tools/sh3-interval-integration.py --harness /tmp/sh3-render local.bin

`firmware_matrix --compile-mini` reports `mini_preview_time_units` independently.
Three pairs of native LOWER/UPPER drawing calls have been located in each of
these SH3 samples, but the integral-bound hook is not implemented or qualified
at this checkpoint. Other dynamic context, whole-machine boot/import and
physical Flash qualification remain open. No scope expansion or emulator
source changes.

## Native integral-bound display (2026-12-10)

The three SH3 integral-field drawing routes each provide a lower/upper
pair. All eight archived OS builds share the reviewed instruction spans,
but the three caller stack buffers differ (SP+76, SP+268 and SP+12). The
compiler checks the original drawing targets, source literal strings,
frame allocation and variable buffer offset separately from the local
instruction digests. An unknown layout retains the native bounds without
disabling the independent graph/status Mini labels. The matrix reports
`integral_bound_sites` for both the grid and complete Mini stages.

The SH3 GridMini wrapper uses exact native PR, source-buffer identity,
coordinates (1 or 17, row 7), mode 0x20 and the complete `LOWER=` or
`UPPER=` prefix. After the original draw it replaces only the 22/20-pixel
English word with the shared two-character Chinese glyphs at y=49..55.
The equals sign, numeric suffix, original return column, input buffer,
callee-save registers and all other display pixels are retained. In
particular the native full-size Print call clears an eighth spacing row;
the wrapper saves and restores those three bytes so row 56 is unchanged.

`tools/sh3-bounds-integration.py` tests every site with six seeded values
(including negative, fractional and exponent-form text) after executing
the original 16-cell padding formatter. The actual native argument loads,
JSR and delay slot execute before the patched entry. Per sample: 12
formatter cases, 36 translated fields, 42 negative cases, 204 CPU runs,
4,032 glyph pixels and 289,620 outside-field pixel checks (including
10,836 equals/value-region checks). Across eight builds: 288 translated
fields, 336 fallback cases, 1,632 CPU runs, 32,256 glyph pixels and
2,316,960 unchanged outside-field pixels. All complete Mini compositions
reverse byte-for-byte. These tests seed formatted values; they do not run
the graph application's integral computation, native key dispatcher, or
full system boot. No physical-device qualification is implied.

    PYTHONPATH=python/src python tools/sh3-bounds-integration.py --harness /tmp/sh3-render local.bin

## Shared SET UP context dispatcher (2026-12-10)

The eight SH3 archives share four native Grid calls for the normal/reverse
left and right fields of SET UP. Discovery checks the frame instructions,
SP+0x208 and SP+0x1d4 buffer literals, Grid targets and native copy routine.
The 110-entry ROM pointer table is identified by its initial string sequence
and final `Syntax Help` entry. No fixed whole-ROM digest is required.

Each sample admits 40 setting names and 44 distinct option strings in 73
explicit label/option pairs, adding 168 coordinate/mode rules to the existing
90 fixed rules. The runtime dispatches per caller, checks the original source
pointer or caller stack offset, and checks both label and value for the right
field. Arbitrary background names, filenames and generated numeric choices
remain native. Unrecognized layouts fail compilation instead of claiming
compatibility. English and unmatched requests follow the original wrapper.

`tools/sh3-setup-integration.py` runs the actual original copy routine and
Grid call instruction sequences with seeded native table pointers and frame
buffers. Across eight archives: 1,808 positive cases, 2,064 negative cases,
9,552 draw runs and 15,904 native copy runs (25,456 CPU executions), 241,024
glyph-pixel comparisons, and 14,050,048 unchanged outside-field pixels.
Original returns, buffers and exact reverse reconstruction pass. The prior
720 fixed-context coordinate cases also pass. These are seeded native
function-level tests, not a replay of selecting every setting in the full
application; the reviewed enumeration pairs are not a whole-UI coverage claim.
Three SH4A reference image/language hashes are unchanged. No physical Flash
or whole-machine qualification is implied.

    PYTHONPATH=python/src python tools/sh3-setup-integration.py --harness /tmp/sh3-render local.bin

## Shared E-CON row helpers (2026-12-11)

The two original SH3 E-CON row functions preserve R7's source pointer on
entry, call native Locate with column 1 or 3, select a normal/reverse Grid
wrapper and increment the original row counter. The exact local instruction
sequence and all six PC-relative function targets are verified. No whole-ROM
fingerprint is involved. Both functions share exact catalog rules across
normal/reverse modes where the translation is unambiguous. Only exact ROM
strings referenced by aligned OS pointer words are admitted; dynamic string
patterns, unknown ROM pointers and RAM copies stay native. Seven older
submenu rows retain their numeric prefixes and receive SH3-specific Chinese
labels. The pointer guard indexes per caller and supports a bounded list of
exact ROM source addresses without changing the SET UP pair representation.

Each of the eight observed builds admits 27 different source strings and 54
mode-specific rules across four Grid call sites. This increases SH3's fixed,
SET UP and E-CON rule count to 312, not 312 distinct strings. The matrix
reports the E-CON count separately from SH4A catalog groups and SET UP.

`tools/sh3-econ-integration.py` executes both complete native row functions
with seeded source pointers and row/selection state. Across eight archives:
432 positive cases, 896 fallback cases (RAM copies, wrong callers, unknown
ROM strings), 3,088 native CPU executions, 76,160 Chinese glyph-pixel checks,
and 3,222,528 unchanged outside-field pixels. English frames, native return
and cursor state, row increment, preserved registers, OS boundaries and exact
inverse all pass. These tests do not prove each ROM pointer's complete
upstream UI route or that all E-CON dynamic messages are localized. They are
not whole-machine or physical Flash acceptance.

    PYTHONPATH=python/src python tools/sh3-econ-integration.py --harness /tmp/sh3-render local.bin

## Multi-row native dialogs and dual-screen settings (2026-12-11)

Three original dialog groups reuse the callee-saved Locate and Grid
function pointers from their first row. The portable compiler now verifies
the complete reviewed row sequence, original function targets, exact ROM
source pointers, and row/column coordinates before admitting the new rules.
An unknown or incomplete group retains its native text. The startup
optimization-stopped dialog, E-CON photogate switch combinations, and
channel-selection choices gain 11 rows; native colon and F-key suffixes
remain in their original positions. A one-glyph SH3 context supplement
(`继`, from the existing OFL font source) leaves SH4A glyph banks unchanged.
Dual Screen gains the three native enumerated modes G+G, G to T and T+G.
The same SET UP source-pair guard applies to them.

On all eight SH3 archive prefixes the fixed context stage has 33 native
call sites and 101 coordinate rules; SET UP has 174 rules, 47 distinct
option strings and 76 reviewed setting/option pairs. With the existing
54 E-CON rules there are 329 context rules per sample. The existing
fixture checks 808 fixed-context and 1,856 SET UP positive cases, 3,776
negative cases, 32,120 CPU executions and exact image restoration. For
nine later dialog rows per sample the test seeds the native Grid caller
and arguments directly, rather than executing the original enclosing
dialog. This is not native Chinese language-selection acceptance.
The original classic/Slim 02.00 images and complete ported images also
pass the external Emu98 b6c3c1b cold-boot replay (four boots, 16 English
LCD checks, unchanged Flash). Three SH4A baseline image and resource
hashes remain identical. No emulator changes or hardware writes.

## Shared native exception dialogs (2026-12-11)

The original classic 02.00 RUN-MAT `1/0` and incomplete `1+` key routes
were traced in the external Emu98 CLI at the stock exception dispatcher.
The localization compiler checks the local dispatcher, native Locate/Grid
function targets, message getter instruction shape, and 50/52-entry error
number/message-ID table. It binds reviewed exact English message rows,
including the original padding tokens, and requires the native caller and
SP+0x20 message buffer. The native message getter, expression, error number,
key handling and return values remain unchanged. Four solver-error rows and
the EXIT prompt are also included. Unknown, blank, or unsupported rows
retain the original display.

Six early samples bind 56 additional coordinate rules at seven sites; the
02.04 and 02.08 samples bind 59 at eight sites. Together with the existing
101 fixed, 174 SET UP and 54 E-CON rules, the totals are 385 or 388 per SH3
sample. These are bound rendering rules, not unique strings or a percentage
of the original OS. `firmware_matrix --compile-mini` now reports each context
component, their combined `bound_context_rules`, raw and Grid Mini counts.

`tools/sh3-error-integration.py` executes the native message getter and the
original drawing call instructions with seeded native frame state. Across
eight archives: 454 positive, 966 fallback cases (including wrong buffer,
wrong caller and blank messages), 6,588 CPU executions, 100,464 glyph-pixel
comparisons and 3,354,464 unchanged outside-field pixels. Message buffers,
English frames, return/cursor state, preserved registers, and exact inverse
all pass. The 808 fixed-context, 1,856 SET UP and 432 E-CON positive cases
also pass again. Three SH4A reference image/language digests remain unchanged.
The two stock whole-machine traces establish the original error path, not
Chinese language import or native application acceptance. No physical writes
or Emu98 source changes.

    PYTHONPATH=python/src python tools/sh3-error-integration.py --harness /tmp/sh3-render local.bin

## Native STAT settings (2026-12-11)

The original classic 02.00 STAT app was exercised with Emu98 b6c3c1b
using GRAPH/SET, GRAPH/SEL, CALC/SET, the Pie and Bar graph choices, and
normal/reverse selection of the rows. Native Grid breakpoints identify
five independent functions and four original SP-relative row buffers
(0x44, 0x18, 0x64 and 0x3c). The compiler verifies the local frame setup,
all 30 original call instruction sequences and their native Grid targets,
plus the contiguous native graph-name tables. It does not match a whole
firmware digest. It reuses reviewed catalog rows for the graph names,
graph enable/disable, list assignments, frequency, mark type, outliers,
calculation settings, pie data/display/percent storage and bar data/style.
The Y-list call also handles the shifted frequency and mark rows of other
graph types. Exact enumerations precede prefix-only rules; untranslated
suffixes, list numbers and native symbols retain their original pixels.
The hooks check the native caller and the original stack buffer, leave the
formatting and calculation logic untouched, and fail compilation on an
unrecognized layout rather than claiming the STAT stage is supported.

Each of the eight samples binds 104 additional context rules at 30 sites.
The combined bound context count is 489 for six early samples and 492 for
02.04/02.08. `firmware_matrix --compile-mini` and the other context builds
report the STAT counts separately. `tools/sh3-stat-integration.py` executes
the actual native argument loads, call and delay slot with seeded row
strings. The 1,152 positive and 2,544 negative cases pass (8,544 CPU
executions), with 290,304 glyph checks and 8,562,432 unchanged outside-field
pixels. The original cursor/return state, registers, source buffer, and
complete image inverse are preserved. The fixture includes both observed
and synthetic alternate row values; not every catalog enum was selected in
the whole machine. The three regional SH4A image/resource hashes are
unchanged. All eleven local archive combinations build successfully.
Native Chinese resource import, complete STAT results/tests/distributions,
LINK, remaining UI coverage, and physical installation remain unqualified.
No changes were made to Emu98.

    PYTHONPATH=python/src python tools/sh3-stat-integration.py --harness /tmp/sh3-render local.bin

## Native STAT inference and distribution forms (2026-12-11)

The original TEST, INTR and DIST screens on classic 02.00 were traced by
native key input and Grid breakpoints in the unmodified Emu98 CLI. All eight
archives share the original 41-entry type/message-ID title table and two
normal/reverse form calls. The compiler verifies the complete title helper,
its native message getter and Grid targets, the form instruction sequence,
SP+0x98 halfword offsets and local label vocabulary. The title uses SP+0,
represented separately from exact ROM pointer lists in the source guard.
Existing reviewed translations cover all 41 titles and 31 form patterns;
six more numeric-field labels (Lower, Upper, numerator/denominator df,
Area and Pooled) are added. List/Freq prefix rules are narrowed to their
original padded field and colon. A SH3-only `母` bitmap from the existing
OFL source leaves SH4A glyph banks unchanged. Unknown titles/labels and
unmatched sources remain native. Unrecognized instruction layouts are not
admitted; no whole-ROM digest is required.

Each sample gains 115 rules at three sites, for 219 STAT rules at 33 sites
and 604–607 combined context rules. With `--inference-only`, the fixture
executes all 41 complete original title helpers and their message getters,
plus the two original row-call instruction sequences with seeded form
strings. Across eight samples: 1,352 positive cases (328 actual native title
helper runs per language/stock variant), 2,728 negative cases, 9,512 CPU
executions, 266,560 Chinese glyph pixels and 10,291,840 unchanged pixels
outside translated fields. Native title text, row buffers, cursor/return
state, preserved registers and exact inverse all match. Form fixtures include
synthetic alternate values; these are not actual statistical result or
whole-machine Chinese-language tests. Existing STAT, SET UP and fixed
context cases also pass on Slim. All eleven local archive combinations
build, and the three SH4A image/language hashes remain unchanged. No emulator
hardware changes or physical writes.

    PYTHONPATH=python/src python tools/sh3-stat-integration.py --inference-only --harness /tmp/sh3-render local.bin

## Native STAT result pages (2026-12-11)

The unmodified Emu98 CLI replay of classic 02.00 STAT with two numeric
lists reached single-variable, two-variable and linear regression results.
The shared result title function contains a native BRAF dispatch table;
its full reviewed instruction sequence and relative message loads are
verified, including the two-variable and Mode titles. Twelve separate
initial regression title calls use the original message getter and native
Grid wrapper with a verified SP+4 buffer. The single- and two-variable
row frames use SP+0x68 and SP+0x50 respectively. Eight reviewed numeric
prefixes translate median, mode and X/Y extrema without changing the
native equal sign, displayed number or statistical symbols. The existing
regression title translations are reused; Mode and LogisticReg gain two
reviewed labels. No whole-ROM fingerprint or emulator hardware changes.

All eight archives bind 35 new rules at 15 sites, for 254 STAT rules at
48 sites and 639–642 total SH3 context rules. With `--result-only`, the
fixture executes the 13 complete shared title variants, the original
message-getter/print tail for the two variants that depend on live result
objects (Mode and 1-Variable), all 12 first regression title sequences,
and both original result-row calls with four synthetic numeric suffixes.
Across eight archives: 472 positive cases, 1,064 negative cases, 3,544
CPU executions, 77,952 glyph pixels and 3,616,640 unchanged outside-field
pixels. English frames, native return/cursor state, source buffers and
exact inverse pass. This is not a complete Chinese-language STAT workflow
or statistical-calculation correctness test. SH4A code paths are unchanged.

    PYTHONPATH=python/src python tools/sh3-stat-integration.py --result-only --harness /tmp/sh3-render local.bin

## Native LINK and MEMORY context (2026-12-11)

The SH3 port now binds 37 LINK rules at three call sites and 20 MEMORY rules
at seven call sites. The LINK frame uses its original stack row buffer, message
IDs and native enumeration suffixes, translating cable type, wakeup, capture,
transfer selection, progress and completion/termination dialog fields. Its
completion panel uses a separately verified SP+0x10 buffer. MEMORY uses the
original message getter at six individually verified root menu calls. The
shared free-capacity formatter is checked across its native numeric branches,
message literals and display targets. Its seven numeric/space cells are never
repainted, and exact byte/KByte suffixes are translated. User filenames, sizes,
button prefixes, and native path strings are not rewritten. No additional
G1L/G1N resource bytes are required.

All eight known archive samples pass 568 positive and 1,216 negative native
Grid fixture cases (4,136 CPU executions), including wrong caller, wrong stack
buffer, unknown string, and alternate numeric-width/value tests. Glyph pixels,
all outside-field pixels, native cursor, return value, callee-saved registers
and source buffer are checked. These are renderer fixtures, not a simulation
of physical file transfers or capacity allocation. Total SH3 context rules are
now 696–699.

The opt-in Emu98 CLI test repeats the actual native language installation and
selection, then traverses 19 LINK/MEMORY checkpoints for each of the eight
archives. Native English, patched English and restored English frames match
exactly at every checkpoint. Chinese frames are checked against the 17 common
reviewed frame hashes; the MEMORY root/storage pages allow model-dependent SD
options and capacity. List data and seven capacity cells remain unchanged,
and complete virtual flash contents are preserved. This is navigation and
cancellation coverage, not a completed transfer, backup, optimization, or SD
write test. The dynamic storage-directory heading, empty-list/loading prompts,
and other app-specific dialogs remain for further localization.

All 30 unique virtual compositions (8 SH3, 22 SH4A) reverse byte-for-byte;
G1L/G1N hashes are unchanged for all 30. The 22 SH4A composed image hashes are
also unchanged. Slim G1L remains 65,130 bytes. No changes to Emu98, original
language token tables, installer admission, or physical hardware.

    PYTHONPATH=python/src python tools/sh3-app-context-integration.py --harness /tmp/sh3-render local.bin
    PYTHONPATH=python/src:python/tests python python/tests/sh3_emu98_apps_integration.py --emu98 /path/to/emu98-cli --rom local.bin --model fx-sh3-boot-experimental

## Shared terminology and native FINANCE context (2026-12-11)

SH3 and SH4A use a shared translation catalog, with architecture-specific
native call-site and buffer validation. The SH3 LINK/MEMORY Main Memory menu
label now derives its wording (主存) from the existing SH4A context entry;
F-key prefixes and original spacing constraints remain native. The new
FINANCE bindings directly reuse the existing SH4A context catalog, including
payment timing terminology. They cover both menu pages and the nine form
titles (simple and compound interest, cash flow, amortization, conversion,
cost/selling price/margin, day calculation, depreciation and bonds). The
native calendar formatter has a separately verified later 02.04/02.08 path.
Original numerical and date fields are not changed by this port; financial
result messages and localized date formatting still need parity work.

The 28 new rules at 17 callers bring the SH3 context totals to 724–727.
All eight SH3 archives pass the combined LINK/MEMORY/FINANCE native Grid
fixtures: 792 positive, 1,800 negative cases and 5,976 CPU executions.
Exact field glyphs, outside-field pixels, English fallback, original state
and wrong-source rejection are verified. Alternate title suffixes are tested
as isolated rendering fixtures, not every corresponding full-machine setting.

Using byte-identical previously imported and cold-read-back G1L/G1N files,
all eight archives pass 11 FINANCE navigation frames and the previous 19
LINK/MEMORY frames, with stock/patched/restored English equality, unchanged
financial data rows and no virtual flash mutation. The Chinese FINANCE
frames match the reviewed common digests across the eight samples. This
qualifies menus and input-form rendering, not every financial result or
calculation workflow. All 30 OS samples compose and reverse exactly; all
30 language and menu resource hashes, and all 22 SH4A composed image hashes,
match the preceding checkpoint. Slim remains at 65,130-byte G1L. No physical
installer, emulator, or firmware admission changes.

    PYTHONPATH=python/src python tools/sh3-app-context-integration.py --harness /tmp/sh3-render local.bin
    PYTHONPATH=python/src:python/tests python python/tests/sh3_emu98_finance_integration.py --emu98 /path/to/emu98-cli --rom local.bin --model fx-sh3-boot-experimental


## Shared native PRGM and directory contexts (2026-12-11)

The SH3 program manager now binds ten existing SH4A catalog translations
for the program list, empty list, name, search, rename, and delete dialogs.
Native frame anchors, decoded renderer/getter destinations, message IDs,
and audited stack buffers are verified before binding. MEMORY adds six
rules at five callers for directory headers, the empty-directory body,
search, and the wait prompt. The common directory-title caller admits
only its two verified SP-relative source layouts, not arbitrary RAM text.
The storage title translates its label without changing the directory path.
These 16 rules bring the SH3 context totals to 740–743; no G1L/G1N growth.

All eight SH3 archives pass the combined LINK/MEMORY/FINANCE/PRGM native
Grid fixtures: 936 positive cases, 2,208 wrong-source negative cases and
7,224 CPU executions, with exact field pixels, outside-field preservation,
English fallback, and original renderer state. All 30 unique OS samples
compose and reverse exactly; all 30 G1L/G1N hashes and all 22 SH4A image
hashes match the preceding checkpoint. Slim G1L remains 65,130 bytes.

The eight original SH3 samples also pass 13 program/directory navigation
checkpoints each (104 total), using the unchanged previously imported and
cold-read-back resources. A new BASIC program containing `2+3` returns 5
in the original, localized English, localized Chinese and restored English
runs; individual and all-program delete confirmations are canceled, and
the program list/name/size remain identical. English frames match exactly
except the original two-by-seven-pixel editor cursor's on/off phase; the
replay validates both uniform phases and normalizes those 14 pixels only.
No NOR write or erase occurs in this navigation replay. A separate replay
creates a temporary empty folder on each disposable stock/localized image:
all eight show the Chinese empty-directory label, preserve the path and
free-byte digits, and produce identical storage bytes, with 16 native NOR
word writes, no sector erase, and unchanged boot/OS bytes. The Slim original
archive also passes a fresh resource import/readback, language selection,
program and directory replay from scratch.

This qualifies the tested navigation, program creation/execution, canceled
deletion and virtual empty-folder creation, not actual program deletion or
rename, full backup/optimization workflows, physical flash safety, or all
remaining MEMORY prompts (the folder-name entry title still needs a port).
The short-lived wait prompt is covered by native rendering fixtures. The
financial result/date paths remain open. No emulator, installer or admission
policy changes.

    PYTHONPATH=python/src python tools/sh3-app-context-integration.py --harness /tmp/sh3-render local.bin
    PYTHONPATH=python/src:python/tests python python/tests/sh3_emu98_program_integration.py --emu98 /path/to/emu98-cli --rom local.bin --model fx-sh3-boot-experimental


## Shared FINANCE result and date rendering (2026-12-11)

The new SH3 bindings reuse the original SH4A context catalog for simple
interest result titles (365/360), SI/SFV result fields, cost/selling
price/margin fields and result title, and day calculation result titles
(365/360). All three calendar row paths (DAYS input, DAYS result, and
BOND input) reuse the existing 42 exact weekday/date rules and the common
native date renderer. Its relocated binding retains the reviewed source
caller as date-layout provenance; external catalog rows cannot set this
field. Native code anchors, decoded Grid and getter destinations, stack
buffer offsets and message IDs must match before admitting any binding.
The later calendar formatter's distinct instruction sequence is verified
separately. The original date buffers are not modified. The native
renderer rearranges ASCII month/day/year glyphs into 年/月/日(周X) form,
including the reverse-video selected input row. Non-digit or unmatched
rows fall back to the original rendering. The MEMORY folder-name entry
title now uses the existing shared translation (文件夹名称).

55 FINANCE rules and one MEMORY rule bring the SH3 totals to 796–799
(83 FINANCE rules at 24 callers, 27 MEMORY rules at 13 callers). Across
all eight SH3 samples the combined LINK/MEMORY/FINANCE/PRGM native Grid
fixtures pass 2,392 positive cases, including 1,344 date cases in normal
and reverse video, and 5,520 negative cases (18,216 CPU executions).
The tests verify digit pixels after date reordering, Chinese glyph pixels,
untranslated areas, original renderer state, wrong-source rejection and
malformed date rejection. Both title suffixes are covered by fixtures.

All eight original SH3 archive prefixes were independently initialized
and staged through the original Bfile import, cold readback and native
language selection. Strict-MMIO whole-machine replay in Emu98 6dca7bf
passes 20 menu/form/result/folder-name frames per sample (160 total), with
exact stock/patched/restored English LCD equality, reviewed Chinese LCD
hashes, original financial result digits and unaffected input data. The
calculation routes exercise SI, SFV, margin, day period, January 2, 1997
and the previous year's December 31, and the bond date input. No NOR
write, erase, rejected command, CPU exception or unknown MMIO occurs in
these navigation/calculation replays; complete virtual flash is unchanged.
The folder entry dialog is opened without committing a folder. These
checks do not qualify all finance result workflows (compound interest,
cash flow, amortization, conversion, depreciation, bond results), date
editing dialogs, or physical installation.

All 30 unique OS samples (8 SH3 and 22 SH4A) compose and reverse exactly.
All 30 G1L/G1N hashes and all 22 SH4A composed image hashes match the prior
checkpoint when comparing identical source images; Slim remains at
65,130 bytes. The local unit suite passes 141 tests with one skipped,
Ruff/mypy pass and CTest passes both installer suites. No changes to
Emu98 or the installer admission policy.

    PYTHONPATH=python/src python tools/sh3-app-context-integration.py --harness /tmp/sh3-render local.bin
    PYTHONPATH=python/src:python/tests python python/tests/sh3_emu98_finance_integration.py --emu98 /path/to/emu98-cli --rom local.bin --model fx-sh3-boot-experimental

### Native financial results and three-step date entry

The compound-interest, cash-flow, interest-conversion and depreciation
result views use separate native Grid calls from their input forms. Bind
these titles and the cash-flow list prefix to the existing SH4A catalog,
without translating established variable abbreviations or changing their
calculation routines. The DAYS/BOND three-step date editor reuses the
existing Input a Date, Month, Day and Year rules from the SH4A catalog.
Both early and later compiler layouts must pass native anchor, stack-frame,
message-ID and decoded getter/renderer checks before binding. The fixture
allows the newly observed 0x210-byte stack buffer. Date input bounds,
entered digits and the original field labels remain native.

11 additional FINANCE rules at 10 additional guarded call sites bring
FINANCE to 94 rules at 34 sites, and all SH3 context rules to 807–810.
The eight original SH3 samples pass 2,480 positive cases (1,344 date-layout
cases), 5,776 negative cases, and 18,992 CPU executions in the combined
application fixture. New negative tests damage a compound-result renderer
literal and a date-editor renderer literal to check rejection.

The strict-MMIO result regression reuses the prior independently imported
and verified language-file storage images after checking the original
archive prefix and both generated resources for byte equality. On all
eight SH3 samples in Emu98 6dca7bf, 25 checkpoints per image (200 total)
compare stock, localized-English, Chinese and restored-English LCDs.
Reviewed Chinese frame digests are identical for all eight images.
Routes execute FV/PV, BAL/INT/PRN, EFF/APR, SL/SYD/DB/FP, NPV/PBP/NFV/IRR
with an actual three-entry STAT list, three-stage date entry and bond
PRC/YLD. English frames and flash images remain identical; the tests
check numeric/body pixels, moved date digits and zero illegal instructions,
exceptions, unknown MMIO and NOR writes/erases/rejected commands.
The existing cash-form golden is updated to include the shared Csh label.
These routes do not exhaust every financial calculation or date-validation
error; they are not physical hardware qualification.

All 30 unique OS samples compose and reverse exactly. On identical source
images all 30 G1L/G1N hashes and all 22 SH4A composed-image hashes remain
unchanged; Slim's G1L stays at 65,130 bytes. No change to Emu98 or physical
installer admission policy.

    PYTHONPATH=python/src:python/tests python python/tests/sh3_emu98_finance_results_integration.py --emu98 /path/to/emu98-cli --rom local.bin --model fx-sh3-boot-experimental

### Native equation, graph, table and recurrence views

The SH3 math application binder maps 22 existing SH4A context rules to 17
native Grid call sites: the EQUA selection menu, simultaneous-equation and
polynomial selectors, GRAPH/TABLE shared function-list headers, TABLE setting
header and normal/reversed Start/End/Step fields, and RECUR function/type
headers. It verifies native instruction anchors, message IDs, decoded
getter/Grid/Locate targets and stack-relative buffers, including the distinct
GII graph and recurrence layouts. This brings the SH3 bound-rule count to
829–832 without adding locale entries or modifying the language resources.
The function-type suffix and all coefficient, formula and numeric cells
remain native. Incorrect renderer or getter literals are rejected.

The math-only Grid fixture checks original, localized-English and Chinese
raster and native state, including Y=/r=/Param suffixes, positive/negative
and fractional numeric suffixes, both row modes for table ranges, and
rejection of unknown strings and incorrect callers or source buffers.
The strict-MMIO whole-machine regression imports and reads back the actual
language files, compares stock/English/Chinese/restored-English LCDs, and
checks original flash preservation. Reviewed native body goldens cover
x+y=3 and x-y=1, x^2-3x+2=0, and graph and table generation of y=x.
Only reviewed label fields and native soft keys may change.

Previously stored EQUA data dialogs, other graph/table/recurrence workflows,
SSHT and physical installation remain to be qualified. No emulator or
physical installer changes.

    PYTHONPATH=python/src python tools/sh3-app-context-integration.py --math-only --harness /tmp/sh3-render local.bin
    PYTHONPATH=python/src:python/tests python python/tests/sh3_emu98_math_integration.py --emu98 /path/to/emu98-cli --rom local.bin --model fx-sh3-boot-experimental

### Native graph window, recurrence setup and spreadsheet dialogs

The mathematical application binder adds 18 shared rules at eight native Grid
sites (40 rules at 25 sites in this binder; 847–850 total bound rules on the
eight SH3 archives). GRAPH View Window now translates its title and X/Y
minimum, maximum, scale and dot labels in both normal and reversed row
modes. RECUR uses the same range labels as TABLE, retaining the original
n/n+1/n+2 suffix and all initial values. SSHT's original early `Spread Sheet`
and later `Spreadsheet` name/list messages bind to the same reviewed SH4A
translation. There are no new locale entries or G1L/G1N resource changes.

The binder checks original instruction frames, native getter, Grid, Locate and
append targets, message IDs, the ten-slot View Window row table, recurrence
suffix literals, and source-buffer offsets. Changed source literals are
rejected. Math-only native fixtures cover all 40 rules, positive, negative,
fractional numeric and recurrence-type suffixes, both row modes and incorrect
callers/buffers. Eight SH3 archives pass 1,168 positive and 2,536 rejection
cases, with 8,576 CPU render executions.

The opt-in strict-MMIO whole-machine regression scrolls the original View
Window through all ten fields, selects the original recurrence range and
initial-value rows, creates spreadsheet U, writes 2 to A1, opens the native
file list, and reopens U. It checks stock/English/Chinese/restored-English
LCD bodies, exact reviewed spreadsheet data goldens, byte-identical storage
across all four routes, and preservation of the boot and OS regions. The
native spreadsheet writes are to disposable emulated flash only.

    PYTHONPATH=python/src python tools/sh3-app-context-integration.py --math-only --harness /tmp/sh3-render local.bin
    PYTHONPATH=python/src:python/tests python python/tests/sh3_emu98_math_settings_integration.py --emu98 /path/to/emu98-cli --rom local.bin --model fx-sh3-boot-experimental

The solver-specific labels, graph-analysis result captions, remaining
spreadsheet operations and recurrence evaluation workflows are not covered
by this increment. No physical installation qualification or changes to
Emu98 or installer admission policy.

### Native spreadsheet sequence and statistical ranges

The native SSHT Sequence title and six input rows now bind to the existing
SH4A locale (13 rules at three new call sites). The earlier and late SH3
compiler layouts have separately checked instruction frames, getter/Grid
and Locate destinations, the sequence message ID and original prefix pool.
Only the labels are replaced; expressions, variables, range values and cell
addresses remain native. The shared STAT/SSHT calculation setup renderer
already owns two guarded call sites. Ten additional rules for the five
cell-specific prefixes are attached to those existing guards rather than
adding overlapping hooks. The original cell-range label pool is verified.
STAT now binds 264 rules at 48 sites; the math binder binds 53 rules at 28
sites. The overall SH3 bound count is 870–873. No locale data changes.

All eight original SH3 archives pass 279 positive and 588 rejection cases
per archive in the combined math/SSHT fixture (16,104 CPU executions).
The whole-machine regression imports the actual resources, selects Chinese,
fills A1:A5 with the original Sequence evaluator (X, X, 1, 5, 1), then runs
one-variable statistics: mean 3, sum 15, sum of squares 55, n=5. The
reviewed original result and populated-grid goldens, 15 checkpoints per
archive, nontranslated pixels, English restoration, exact inverse, and
byte-identical final storage are verified on all eight SH3 samples.
The 17 locally available distinct OS samples compose and reverse exactly;
all resource hashes and all nine same-input SH4A images are unchanged. Slim
retains its 65,130-byte G1L. The remaining 13 previously extracted updater
samples were not rebuilt in this increment. Physical installation and other
SSHT operations (fill, store/recall, graph configuration, deletion, etc.)
remain separate qualification work. No Emu98 or hardware installer change.

    PYTHONPATH=python/src:python/tests python python/tests/sh3_emu98_sheet_integration.py --emu98 /path/to/emu98-cli --rom local.bin --model fx-sh3-boot-experimental

### Native spreadsheet formula fill and memory transfers

The shared native SSHT Fill/Store/Recall frame now binds 32 additional
rules on early SH3 and 38 on the later compiler layout, at eight new call
sites. The math binder has 85 or 91 rules at 36 sites; total SH3 bindings
are 902 or 911. The binder verifies instruction frames, original Grid,
Locate and message getter targets, literal stack offsets, message IDs and
field strings. The common normal-row renderer alternates between the two
verified sources at SP+0x1b0 and SP+0x1e4, according to transfer direction.
Only this particular guard admits both sources. All translations reuse
existing shared vocabulary, including the Fill soft key, Formula label
and the composed Store In Vector title. No locale or resource changes.

The opt-in integration runs original formula fill 2+3 in A1, stores A1 to
variable A and List 1, recalls List 1 into A2, and independently reads A
in RUN-MAT. The five result frames match reviewed stock goldens. File and
matrix forms are visited but their data transfers are not executed. VCT
forms are visited when the original menu exposes them (02.04); the 02.08
archive has the later frame but no visible VCT entry. No feature is forced
on. Across eight archives, 172 LCD checkpoints, 973,888 outside-label pixel
comparisons, English fallback, storage equality and boot/OS preservation
pass. The combined transfer-specific native fixture passes 1,268 positive
and 2,600 rejection cases, with 9,004 CPU executions. All 17 available
independent firmware samples compose and invert exactly; G1L/G1N are
unchanged, as are all nine same-input SH4A images. Slim G1L stays at
65,130 bytes. The 13 other extracted updater samples were not rebuilt.

    PYTHONPATH=python/src python tools/sh3-app-context-integration.py --sheet-transfer-only --harness /tmp/sh3-render local.bin
    PYTHONPATH=python/src:python/tests python python/tests/sh3_emu98_sheet_transfer_integration.py --emu98 /path/to/emu98-cli --rom local.bin --model fx-sh3-boot-experimental

Cell jumping, actual list-file/matrix/vector transfers and graph analysis
remain to be qualified. No physical installation, emulator source changes
or expansion of hardware installer admission.

### Native spreadsheet navigation and graph configuration

The original SSHT graph setup reuses the existing guarded STAT sites. Add
38 bound rules for the shorter cell-range and graph option labels, including
nine exact graph-type values and Outliers On/Off. Exact options take priority
over either prefix fallback; unknown options retain the native value. The
STAT binder now contains 302 rules at 48 sites. Four additional rules at four
math sites cover the native Go to Cell title and the sheet deletion dialog
using separately verified earlier/later instruction frames, message IDs,
source stack offsets and original destination addresses. The math binder has
89 or 95 rules at 40 sites. Total SH3 bindings are 944 or 953. No locale data
or language resources change.

All eight SH3 archives passed the native sheet navigation integration:
jump to B3 and write 7; create a sheet, write 2, cancel deletion, reopen
and read 2, then confirm deletion; configure Scatter and xyLine; and store
and recall 5 via matrix A and list-file memory into a fresh A2. The 02.04
archive also exposes the original VCT menu and completes a vector A round
trip; other samples do not expose that menu. In total 329 LCD checkpoints,
1,815,104 outside-field pixel checks, English fallback, identical final
storage and unchanged boot/OS passed. The original file-list header differs
between revisions; the deletion result assertion verifies the exact file
rows separately while the header is still checked for translation and
English restoration. The native renderer fixture passed 1,088 positive
and 2,288 rejection cases (7,840 CPU executions). All 17 available samples
compose and invert exactly, resources stay byte-identical and nine same-input
SH4A images are unchanged. Slim G1L remains 65,130 bytes. The other 13
previously extracted updater samples were not rebuilt in this increment.
No physical installation or emulator source change. Secondary graph settings
(e.g. pie/bar-specific rows), deletion of all sheets, and graph analysis
remain separate qualification work.

    PYTHONPATH=python/src python tools/sh3-app-context-integration.py --sheet-navigation-only --harness /tmp/sh3-render local.bin
    PYTHONPATH=python/src:python/tests python python/tests/sh3_emu98_sheet_navigation_integration.py --emu98 /path/to/emu98-cli --rom local.bin --model fx-sh3-boot-experimental


### Native spreadsheet Pie/Bar setup, cell clearing and numerical workflows

The SSHT Pie and Bar layouts insert a category range before the original
STAT data fields. Reuse the existing guarded row calls, adding only the
four original tail calls for percent storage and bar orientation. Thirty
additional bound rules come from the shared catalog; the STAT binder now
has 332 rules at 52 sites. Verify exact original call instructions, native
Grid targets and all eight shorter field prefixes. Exact enum values
precede prefix-only fallbacks; arbitrary cell ranges and unknown values
stay native. The existing original STAT long-label forms remain supported.
Three additional math rules bind the SSHT Delete All? cell-clear dialog
and its Yes/No lines through two verified compiler layouts, at SP+0xb0
or SP+0xc8. This deletes cell contents, not a spreadsheet file. The math
binder has 92 or 98 rules at 43 sites; total SH3 bindings are 977 or 986.
No catalog, language resource, emulator or physical installer changes.

The opt-in native chart/solver regression populates A1:A5 with 1–5 and
B1:B5 with 2,4,6,8,10, selects Pie and Bar, visits all configuration rows,
changes display and bar orientation options, and draws each chart. It
cancels clear-all, verifies the original cell value 2, then confirms and
checks the empty grid. It also generates a_n=n+2, solves X−2=0 and locates
the root of y=x with the original applications. The existing Mini label
already renders the ROOT result as Chinese. The root cursor center pixel
(64,32) can blink between captures; only that pixel is normalized, with
full exact stock and Chinese frame digests, including both coordinate
values and all other pixels. All eight native replays completed. Initial
assertions at that final frame identified the blink and existing localized
label; the saved frames were revalidated with the exact corrected checks
and the 02.04 root replay was executed again. All 296 checkpoints,
1,434,360 outside-field comparisons, original resource readback, English
restoration, identical storage and boot/OS preservation passed.

The new native function fixtures passed 520 positive and 1,208 rejection
cases (3,976 CPU executions). All 17 locally available independent OS
samples compose and invert exactly; all resource hashes and nine same-input
SH4A images are unchanged. Slim G1L remains 65,130 bytes. Ordinary Python
unit tests: 122 passed and 21 skipped for missing configured ROMs; the
SH3-targeted PortableMini suite: three passed and two skipped (SH4A ROM
variables not set). Ruff, Mypy and both CTest cases pass. Thirteen other
previously extracted updater samples were not rebuilt. Physical-device
admission is unchanged. Solver variable abbreviations and untested graph
analysis paths are not claimed as newly translated.

    PYTHONPATH=python/src python tools/sh3-stat-integration.py --sheet-chart-only --harness /tmp/sh3-render local.bin
    PYTHONPATH=python/src python tools/sh3-app-context-integration.py --sheet-clear-only --harness /tmp/sh3-render local.bin
    PYTHONPATH=python/src:python/tests python python/tests/sh3_emu98_chart_solver_integration.py --emu98 /path/to/emu98-cli --rom local.bin --model fx-sh3-boot-experimental

## RUN-MAT matrix deletion dialogs (2026-12-13)

Bind seven native Grid calls in the original single-matrix and all-matrices
confirmation frames (two compiler layouts), checking original message IDs,
getter/Locate/Grid targets and the SP+4 buffer. Reuse the reviewed SH4A
matrix/Yes/No terminology. SH3 math bindings now total 99 or 105 rules at 50
sites. No language catalog, SH4A implementation or installer changes.

All eight available SH3 archive prefixes pass the original RUN-MAT route
in stock, patched English, Chinese and restored English: create a 2x2
matrix, enter 5, cancel single and all deletion, reopen and read 5, confirm
each deletion and verify the empty list. 104 checkpoints in each language
state and 700,928 outside-field pixel comparisons; bootcode/OS and final
storage equivalence, native resource readback and exact inverse pass.
Matrix data/result body goldens match in all four states. Matrix list
heading, None and dimension title remain open; the late vector branch
shares the Yes/No calls but its titles have not been qualified. Physical
admission remains unchanged.

    PYTHONPATH=python/src:python/tests python python/tests/sh3_emu98_matrix_integration.py --emu98 /path/to/emu98-cli --rom local.bin --model fx-sh3-boot-experimental


## RUN-MAT matrix list and dimension (2026-12-13)

Port the six existing SH4A matrix row rules to two verified SH3 Grid call
sites. The saved parent return address in the audited row-helper stack
frame must match a verified list, dimension or refresh call; arbitrary
matching user text elsewhere is not translated. Both compiler layouts
check the original helper instructions, indirect call targets and five
selection/scroll/delete refresh sequences. Preserve Mat A–Z and Mat Ans,
actual numerical dimensions, selection highlighting and m/n fields.
Chinese labels are 矩阵, 未定义 and 矩阵维数. No changes to language
resources, installer or physical admission.

All eight archived SH3 builds pass the isolated native CPU matrix-row
suite: 80 positive cases, 176 negative cases, 592 executions, 13,440 glyph
pixels and 618,880 outside-field pixel comparisons. The wrong-parent,
wrong-caller and unrelated-text cases remain native. The original fx-9860G
02.00 and SH3 GII 02.08 also pass 18 original key-driven checkpoints in each
of four language states (144 frames), including selection, scrolling to
Mat Ans, wraparound, editing, cancellation and both deletion refreshes.
The 214,992 outside-field comparisons, English fallback, unchanged OS and
final storage equivalence pass. Other six builds have not repeated the
expanded whole-machine sequence in this follow-up. The vector-specific
interface still needs original entry-path and title qualification.

    PYTHONPATH=python/src python tools/sh3-app-context-integration.py --matrix-rows-only --harness /tmp/sh3-render local.bin
    PYTHONPATH=python/src:python/tests python python/tests/sh3_emu98_matrix_integration.py --emu98 /path/to/emu98-cli --rom local.bin --model fx-sh3-boot-experimental


## RUN-MAT row operations (2026-12-13)

Translate the original Row Operation title and four fixed operation
explanations (swap, multiply, multiply-add and add). Both original compiler
layouts must match the complete instruction frame, Locate/Grid/getter
literals, title message ID A3, SP+0x94 and the four exact 43-byte-stride ROM
source addresses and text. No numerical or user-entered formula matching
is introduced. The guarded math table now has 54 callers, 110 or 116 rules
and 69 guards, including the existing matrix parent guards.

All eight previous archive builds plus newly obtained AU 02.00 passed
row-operation binding. Native Emu98 strict-MMIO replay on the first-gen
02.00 and GII 02.08 visited four dialogs and returned to the editor, with
7 pages per language state (56 frames total). Stock, patched-English,
and switched-back frames matched exactly. Across eight Chinese dialogs,
40,960 input-area pixels matched stock, and final storage matched across
all four states. The operation forms were opened/cancelled, not executed.
The opt-in matrix integration now includes this regression. Installer and
physical admission remain unchanged.

The original SH3 02.08 update removes vector functionality; absence of
that entry in 02.08 is not evidence of a localization failure. Earlier
vector-capable builds must be evaluated independently.

### Mixed-script spacing and executed row operations

The reviewed SH3 math context fields now insert a two-pixel advance at
Han/ASCII letter or digit boundaries, with the advance included in field
width validation. Native punctuation and explicitly spaced text are not
expanded. The reserved non-glyph token is accepted only from the scoped
context text pool; G1L/G1N payloads and non-SH3 renderer paths are unchanged.
This is opt-in for reviewed math fields, not a global spacing change.

Ten available SH3 images (the previous eight plus AU 02.00 and the
newly extracted 02.01 RC3073) pass 320 positive and 700 negative native
render cases, 2,360 CPU executions, 58,560 glyph-pixel comparisons and
2,475,520 outside-field pixel comparisons. Normal/inverse spacing,
wrong caller/source, unrelated input and stock fallback are checked.

Native strict-MMIO replay on first-gen 02.00, GII 02.08 and AU 02.00
executes swap, multiply, multiply-add and add, then exits and reopens
matrix A. All four language states reproduce the exact expected result
`[[14,16],[47,54]]`, starting from `[[5,6],[7,8]]`. Across 204 frames,
251,904 input-area and 5,310 mixed-spacing pixel checks pass; English
fallback and final storage equivalence remain intact. The new AU build
also passes original G1L/G1N import, cold readback, language selection,
SYSTEM, main menu, STAT and TEST page checks. The 02.01 RC3073 updater
image reaches OSUpdate rather than normal file-transfer idle in Emu98;
it remains pending whole-machine verification. No physical admission
changes.

    PYTHONPATH=python/src python tools/sh3-app-context-integration.py --mixed-spacing-only --harness /tmp/sh3-render local.bin
    PYTHONPATH=python/src:python/tests python python/tests/sh3_emu98_matrix_integration.py --help

### Vector mode and neutral dimension title (2026-12-13)

On original GII 02.04, F6 switches the RUN-MAT matrix list to vectors.
The later SH3 list helper now recognizes the verified switch-frame parents,
vector title and undefined rows, plus the native single/all delete messages.
The original menu and its feature availability are unchanged: 02.08 still
has no vector entry. The portable dimension title is now mode-neutral (维数);
the fixed recovery catalogue and its package identity are unchanged.

The 02.04 strict-MMIO vector replay verifies 21 checkpoints in four language
states (84 LCD frames), including scroll, Vct Ans, dimension entry, write and
reopen of [5,6], single/all deletion and cancellation, and the switch back
and forth. 14,896 glyph pixels and 124,176 outside-field pixels match;
stock/patched-English/switched-back frames and final storage are identical.
The 02.04 and 02.08 matrix replay also passes 72 frames per build. The four
late SH3 archives pass 76 positive and 160 negative shared-row instruction
cases. Full construction and inverse pass on 12 SH3 and 18 SH4A archives.

Additional 02.04 native renderer checks cover 14 Mini help documents (340
viewports), 54 E-CON positive cases and 284 STAT positive cases after global
spacing. These are renderer checks, not whole-application qualification.
The new SH4A dimension title is build-checked; full SH4A LCD replay remains
pending. The additional row-operation execution replay was not completed
in this run. No new physical admission.

    PYTHONPATH=python/src:python/tests python python/tests/sh3_emu98_vector_integration.py --help

### Shared STAT inference parameters and pooled-variance states

The portable STAT form catalogue now shares the previously SH3-only
Lower, Upper, numerator/denominator degrees of freedom, Area and Pooled
labels with SH4A. Both verified SH4A normal/reverse Grid callers use the
same rows. The SH3 binder imports the same portable-only additions using
its existing verified form table and SP+0x98 buffer. Exact On/Off values
render as 开/关 before the prefix-only Pooled rule; unrecognized values
retain their original bytes and rendering. The portable glyph extension
is shared across both CPUs (including 母); the fixed production catalogue
and glyph bank are untouched.

On eight SH3 archive prefixes the inference-only native harness passed
1,368 positive cases, 2,760 rejection cases and 9,624 CPU executions.
An additional strict-MMIO original GII 02.04 replay and a Graph 75 02.05
SH4A replay exercise the two-sample t-test and t-interval forms through
actual F1/F2 selection, normal/reverse rows and scrolling. Both pass 48
stock/patched-English/Chinese/restored-English checkpoints, 3,360 exact
Chinese glyph pixels per build, unchanged numeric values, colon and scroll
arrows, and byte-identical final flash. The SH4A replay uses the existing
experimental model with stock unknown-MMIO addresses; it is not strict-MMIO
qualification. All 12 available independent OS builds (eight SH3, four
SH4A) compose and reverse exactly with unchanged G1L/G1N bytes.

    PYTHONPATH=python/src:python/tests python python/tests/portable_stat_inference_integration.py --emu98 /path/to/emu98-cli --staged /path/to/usb-staged.bin

No installer or hardware admission change.

### Native list-number selector and ANOVA results

The shared list selector now uses the reviewed Chinese title and exact
1–26 list range on SH3. Its complete dialog frame, native message IDs,
format literals and SP+0x10 buffer are checked; other ranges and callers
retain their native text. Three additional normalized SH4A call sites
bind the same selector strings and the ANOVA result heading, uniquely
located in 02.03, 02.04, 02.05 and 02.07. Statistical symbols and numbers
remain native. The fixed catalogue and installer are unchanged.

Eight SH3 archives pass 16 positive and 48 rejection cases (144 native
CPU executions). GII 02.04 SH3 and Graph 75 02.05 SH4A each replay 13
checkpoints in stock, patched English, Chinese and restored English (104
frames total), including entering 27, rejecting it, retrying, cancelling,
selecting List 3 and calculating and navigating a balanced two-factor
ANOVA. For the test data, SS=(98,32,2,8), df=(1,1,1,4), MS=(98,32,2,2)
and F=(49,16,1); the native result table matches the reviewed pixel
golden on both builds. English fallback and final storage are identical;
5,376 Chinese glyph pixels and 75,376 preserved pixels pass. SH3 uses
strict MMIO; SH4A uses the experimental model, not strict qualification.
Twelve independent builds (8 SH3, 4 SH4A) compose and reverse exactly,
with unchanged G1L/G1N bytes. No new physical admission.

    PYTHONPATH=python/src:python/tests python python/tests/portable_stat_anova_integration.py --emu98 /path/to/emu98-cli --staged /path/to/usb-staged.bin

### Native numeric selection and display precision

The SH3 numeric selector now reuses the existing Chinese Fix/Sci prompts,
with native dialog-frame, caller, message and exact-range checks. Display
settings recognize only the verified native Display field and an exact
Fix/Sci prefix followed by one decimal digit and NUL. Other setting values
and arbitrary strings remain native.

Eight SH3 archives pass the selector regression (32 positive, 88 negative
cases; 272 CPU runs). The SET UP harness on 02.04 additionally passes 272
positive and 290 negative cases, including all ten digits in both modes
and both display directions. The whole-machine regression on SH3 02.04 and
SH4A 02.05 checks 72 LCD frames in four language states, cancellation,
precision 3, actual 1/3 calculation, English fallback and unchanged flash.
SH3 uses strict MMIO; SH4A introduces no unknown MMIO beyond stock.
All twelve sampled OS builds reverse exactly; G1L/G1N and the SH4A patched
images are unchanged. The coverage matrix retains its previous partial/full
categories: these are additional tests within existing SET UP coverage.

    PYTHONPATH=python/src:python/tests python python/tests/portable_setup_number_integration.py --emu98 /path/to/emu98-cli --staged /path/to/usb-staged.bin

### eActivity, conics and dynamic graph headings

The existing shared catalog now covers the SH3 eActivity directory, empty
state and file-name dialog, the CONICS equation selector, and GRAPH/TABLE/
DYNA headings including their exact Param suffix. Native caller and frame
checks are retained; original directory names, filenames, equations and
nontranslated values are preserved. No new glyphs or language resources
are needed.

Eight archived SH3 OS builds pass 200 positive and 448 negative native
rendering cases (1,496 CPU executions), including wrong caller and wrong
buffer rejection. Each also passes 21 whole-machine checkpoints in stock
English, patched English, Chinese and restored English (672 LCD frames):
GRAPH/TABLE/DYNA type changes, conic focus/vertex/radius, and eActivity
create/cancel/save/reopen with the exact result 2+3=5. All runs use strict
MMIO. The math paths leave flash unchanged; activity storage is identical
across languages, with the saved file present and boot/OS unchanged.
The eight runs check 28,672 translated glyph pixels and 1,105,472 preserved
pixels outside translated fields (excluding the softkeys and one native
save cursor column). All twelve available OS builds compose and reverse
exactly; G1L/G1N and the four SH4A patched images are unchanged.

The coverage matrix adds partial evidence for DYNA, CONICS and eACT on
these eight SH3 builds (24 application/build combinations). It does not
assert exhaustive text coverage, and physical installation admission
remains unchanged.

    PYTHONPATH=python/src:python/tests python python/tests/sh3_emu98_misc_integration.py --emu98 /path/to/emu98-cli --rom /path/to/archive.bin --model fx-sh3-gii-experimental

### E-CON sensor selection menus

SH3 formats sensor names into a native stack buffer rather than passing
an immutable ROM string to the shared row renderer. The new sensor binder
checks the complete row formatter, both original parent call sequences,
relocated native rendering/formatting calls, and the 74-record sensor
catalogue (names, tags and IDs). Only matching stack rows are localized.
The subtype title binder also recognizes the verified original table
pointers. There are 41 distinct sensor/subtype labels and 82 normal/reverse
rules, plus 20 additional title rules. The full E-CON context stage now
has 156 rules at six native rendering sites. Native units and selection
logic remain unchanged. Unknown formats and unrecognized callers stay native.

Eight archived SH3 builds pass the sensor-row and original E-CON header
harnesses: 1,280 positive, 2,608 negative, 9,056 CPU executions. The
combined 210,560 glyph and spacing pixels and 9,597,184 outside-field
pixels pass. Fifteen whole-machine checkpoints per sample exercise
CASIO/Vernier group lists, normal/reverse rows, scrolling, subtype selection,
cancellation, the setup wizard, and the selected sensor/range. All eight
pass in stock English, patched English, Chinese and restored English
(480 LCD frames), using strict MMIO. Flash is unchanged. All twelve
sampled OS builds compose and reverse exactly; G1L/G1N and all four SH4A
patched images are unchanged. No physical installation admission changes.

The matrix records additional E-CON evidence on its eight existing
partial entries. Channel setup, sampling and trigger bodies still have
untranslated dynamic text; actual sensor hardware is untested. These are
not full application qualification.

    PYTHONPATH=python/src:python/tests python python/tests/sh3_emu98_econ_sensor_integration.py --emu98 /path/to/emu98-cli --staged /path/to/staged.bin --model fx-sh3-gii-experimental --out /path/to/private-review

### E-CON dynamic setup forms

The SH3 form binder reuses the shared SH4A field catalogue for channel,
sample, trigger, graph setup and graph analysis. It verifies 22 native
parent call sites and the original stack source offsets for normal/reverse
rows, preserves the older ROM-pointer guards, and binds the two additional
fixed titles. The E-CON context stage now has 554 rules at eight rendering
sites, including sensor menus and repeated state/field rules; this is not a
count of independent translations. Native numeric fields, range, formatting,
selection and timing calculations remain unchanged. The existing mixed-script
spacing, unit-suffix and duration rules are reused.

All eight archived SH3 builds pass 70 positive and 184 negative form cases
per build (4,624 native CPU executions). The existing header harness passes
another 4,432 executions. Each build passes twenty key-driven checkpoints
in stock English, patched English, Chinese and restored English (640 LCD
frames total), including four sampling modes, interval/count/warm-up edits,
countdown/timer/channel trigger and graph toggles. All runs use strict MMIO;
Flash and English fallback are unchanged. The checks cover 113,792 glyph
pixels and 125,696 numeric/other pixels. The 02.04 sensor-menu regression
also passes 60 frames. All twelve reference builds compose and reverse
exactly, with unchanged G1L/G1N and unchanged SH4A patched images.

Setup-memory, custom probe and converter screens still require localization.
No physical sensor acquisition or installer admission is claimed. The matrix
adds evidence to the existing eight partial E-CON entries, not new cells.

    PYTHONPATH=python/src:python/tests python python/tests/sh3_emu98_econ_form_integration.py --help


### E-CON setup memory, custom probes and converter

The SH3 E-CON context stage now includes 583 rules at 22 rendering
sites. Setup memory and sample-data lists, custom-probe selection and
editing, memory-number and confirmation dialogs, and converter settings
reuse native UI text and shared translations. Numeric values, file names,
probe units and calculator model names remain native. Existing help glyphs
for zero adjustment are reused in the portable SH3 context only.

All eight archived SH3 builds pass 23 key-driven checkpoints in stock
English, patched English, Chinese and restored English (736 LCD frames).
Tests save and reopen a named configuration and a custom probe at slot 1,
enter probe editing and parameter pages, switch converter models and
check cancellation/confirmation screens. The 94,080 glyph pixels and
336,640 preserved pixels pass; storage is byte-identical across languages,
with no CPU exceptions or unknown MMIO. Twelve reference builds compose
and reverse exactly, with unchanged G1L/G1N and SH4A patched images.
142 unit tests pass and 20 skip; Ruff and Mypy pass.

This does not qualify actual sensor acquisition, calibration, zeroing or
program generation. The converter's missing-sensor error and the invalid
setup-name prompt still need localization. Coverage cells and physical
installation admission remain unchanged.

    PYTHONPATH=python/src:python/tests python python/tests/sh3_emu98_econ_storage_integration.py --help


### E-CON confirmations and connection diagnostics

Sixteen additional exact native message rules cover setup and probe deletion,
overwrite and start confirmations, empty setup/program names, the converter's
channel-sensor error, and EA-200 connection/cancel status. They reuse the
existing native confirmation and notification functions, checking their
unique instruction shapes, relocated display targets and exact source strings.
Shared second-row callers retain distinct source and column checks. The E-CON
context stage has 599 rules at 32 rendering sites. Existing initialization
and sampling-confirmation messages retain their translations.

Eight SH3 archives pass 28 checkpoints each in stock English, patched English,
Chinese and restored English (896 LCD frames), with strict MMIO and no CPU
exceptions. Checks include 34,944 translated glyph pixels and 57,344 help-scroll
pixels. Cancelled deletion, cancelled overwrite followed by reopening the list,
and confirmed deletion have the original native list behavior. The observed
E-CON records are session state: even stock Flash remains unchanged after these
operations and app exit. The tests therefore verify the actual list state and
compare Flash for unexpected writes, not as a proof of persistent record storage.
The earlier initialization dialog also passes a four-state replay on 02.04.
All twelve reference builds compose and reverse exactly, with identical G1L/G1N
and unchanged SH4A images. Actual hardware acquisition/calibration/zeroing,
program generation and unvisited status/error branches remain unqualified.
Coverage matrix cells and physical installation admission are unchanged.

    PYTHONPATH=python/src:python/tests python python/tests/sh3_emu98_econ_dialog_integration.py --help

### Centered interruption and EXIT dialogs (SH3 / SH4A)

The portable compiler now centers only the exact original padded `Break`
and `Press:[EXIT]` rows. It retains the two native padding cells, clears
the entire inner 17-cell field, and uses the existing two-pixel blank
token for alignment. The translation ink begins at x=56 and x=38;
`[EXIT]` remains the original ASCII glyph sequence. The old fixed
catalogue/recovery renderer is unchanged. Early SH4A also gains the
missing `Break` rule at the already verified legacy error-title site.

Native E-CON cancellation and RUN-MAT math/syntax and DYNA condition
errors, including EXIT dismissal, pass four-state replay on SH3 02.04
and SH4A 02.02/02.05 (96 frames, 15,264 checked pixels). A further
112-frame SH3 E-CON confirmation regression passes. English fallback,
dialog borders, native ASCII key glyphs and flash bytes are preserved.
All twelve reference builds compose and invert exactly with unchanged
G1L/G1N. The historical legacy LCD oracles retain exact non-prompt
pixels; only the validated prompt relocation is accounted for. No new
physical write admission or coverage-matrix cells.

    PYTHONPATH=python/src:python/tests python python/tests/portable_error_dialog_integration.py --help
