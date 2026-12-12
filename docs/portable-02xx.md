# Portable SH4A 02.xx port — 2026-12-10

Scope: 4 MiB SH7305 GII-era 02.xx only. No GIII / 03.xx work. Firmware bytes,
local images, patch packets and recovery data are intentionally not committed.

## Resource layer

The compiler recognizes the native resource header and count, then audits
only original entries that receive translations. Unrelated entries and
device metadata are preserved; full OS and full resource table digests
are not admission keys for this layer.

| OS | Independent tested images | Native G1N entries translated | Native G1L entries compiled |
| --- | ---: | ---: | ---: |
| 02.02 | 1 | 625 | 41 |
| 02.04 | 6 | 633 | 41 |
| 02.05 | 1 | 638 | 41 |
| 02.09 | 7 | 638 | 41 |
| 02.11 | 2 | 638 | 41 |

The 41 native message inputs compile with the correct per-version table
length and offsets, including the two wording changes in 02.02. This
does not mean the stock renderer can display those Chinese tokens.
The 02.05 native message output (without mini trailer) is byte-identical
to the existing compiler output.

02.04: downloaded the complete archived official updater from
https://www.planet-casio.com/Fr/logiciels/dl_logiciel.php?file=1&id=20 .
The six SH4A RCDATA resources 3080 through 3085 decode to 4 MiB images.
All six OS checksums pass. The decoder in tools/extract_sh4a_payload.py
also reproduces the seven 02.09 and two distinct 02.11 payloads exactly.
It validates the decoded size, complete stream consumption, signature,
and original OS checksum. These are extraction checks, not installer
compatibility checks. 02.03 and any other unevidenced SH4A 02.xx builds
remain unverified.

The six 02.04 donor OS regions were composed into copies of the user's
02.05 ROM and booted in Emu98 for 72 million cycles each: all reached
OSUpdate rather than the normal menu. The complete original 02.04
donor image 3080 behaves identically. The 02.09/02.11 boot blocker remains.
No arbitrary forced branch or firmware checksum bypass was used.

## Linker and local host transaction

The offline 02.05 code-family linker records actual SH assembler literal
locations and updates explicitly typed data-table pointers. It allocates a
4-byte-aligned contiguous block in an audited cave, not in arbitrary
unreferenced-looking FF bytes. It rejects insufficient contiguous capacity
and any difference outside the cave and checksum (boot/user storage
excluded). It still needs an audited local reference image for development;
this is not arbitrary-build ABI discovery and is not a physical installer.

    python -m casiowin_zh.relocation reference.bin local.bin --out new-directory
    cmake -S . -B build-local -DPROFILE_FILE=/absolute/path/new-directory/host-profile.json -DBUILD_TESTING=OFF
    cmake --build build-local
    build-local/casiowin-installer check local.bin new-directory
    build-local/casiowin-installer apply local.bin new-directory applied
    build-local/casiowin-installer undo applied/flash.bin new-directory undone

The local profile hashes are derived from the exact local transaction,
not a pre-registered target ROM. Generated profiles are host-only and
CMake rejects their use for cross compilation. Existing physical-device
installer admission is unchanged.

Observed regression: occupying 256 bytes at 0x223000 automatically moved
the 52388-byte payload to 0x223100 and relocated 123 pointer references.
The occupied bytes, bootcode and user storage were preserved. The
relocated OS was booted in Emu98 after resources were staged in a known
reference image; the calculator and Chinese system-manager LCD match
existing golden hashes, no CPU exceptions, no illegal instructions,
no Flash changes during the recorded interaction. C++ offline apply and
undo reproduced the Python result and the full original ROM byte-for-byte;
C++ recovery archive compaction reproduced the Python packed archive
(88/160 pages, 364544 bytes). A nonzero difference at the stock print
hook and a full cave were both rejected before patching.

Remaining work: real 02.02/02.04/02.09/02.11 renderer ABI and context call
site ports, normal boot of updater samples, code-family matching without
a full reference image, safe allocation across independently audited
sectors, on-device dynamic transactions, and physical-device qualification.
Do not distribute generated reference or local firmware data.


## 2026-12-10: native boot, menu and minimal message-renderer runtime matrix

The earlier OSUpdate diagnosis is superseded. Stock 02.04/02.09/02.11 boot
checks read SH7305 PQDR at 0xa405013a; Q0 must be high in the researched
virtual board configuration. No stock boot instruction or integrity check is
bypassed. tools/emu98-port-q-research.patch applies to the locally tested
Emu98 source snapshot e255cc0 (not the latest Emu98 main). It adds explicit
Q0/Q1/Q2 research profiles and a test-only native Bfile staging adapter;
normal firmware admission is unchanged. Physical strap levels have not been
measured. Donor OSes whose 64-byte board descriptor differs from the owned
02.05 image use the matching updater's original boot block in the emulator;
the owned storage tail is preserved. Eight of fifteen distinct newer images
boot directly to the main menu; seven first show the factory-test menu and
require a native EXIT key action. Factory-state persistence is not qualified.
All fifteen then execute 2+3=5 and return to the main menu, with zero illegal
instructions/exceptions and byte-identical complete virtual flash after replay.

portable_renderer.py locates two original rendering ABIs using unique
instruction anchors, exact local instruction sequence digests, decoded
PC-relative literals, corroborating VRAM/cursor addresses and native resource
entries. It does not require an OS digest allowlist, an owned reference ROM
in addition to the input, or Roadstar's modified boot checks. The 02.02 ABI
uses R11 for the string cursor and a distinct grid prologue; later tested
versions use R12. Both reuse the original grid/pixel renderer outside the
localized message path. The default 02.05 full build is unchanged.

The minimal experiment selects a 4-byte-aligned 8 KiB erased span in one
virtual sector, recompiles absolute addresses and the resource body offset,
and replaces only the grid entry, one native draw literal, the generated
payload ranges and OS checksum. All seventeen independent tested OSes build,
reverse exactly to the original 4 MiB input and render the same three Chinese
LCD goldens (System Manager, RESET view, Message Language). No reset action
is confirmed. With English selected, stock and ported LCDs match exactly;
selecting English again restores the same frames, and the full flash image
is unchanged throughout each UI replay. The native resources were imported
through real guest Bfile syscalls, with cold independent Protocol 7 catalog
and content readback. No generated images or proprietary ROMs are distributed.

| OS family | Distinct OS samples | Menu entries built | Native messages built | Three-page Chinese rendering |
| --- | ---: | ---: | ---: | --- |
| 02.02 | 1 | 625 | 41 | Pass |
| 02.04 | 6 | 633 | 41 | Pass |
| 02.05 | 1 | 638 | 41 | Pass |
| 02.09 | 7 | 638 | 41 | Pass |
| 02.11 | 2 | 638 | 41 | Pass |

Native G1N integration on all fifteen new donor OSes verified STAT, GRAPH,
and TABLE soft keys: Chinese differs only in the Fn area, English restores
exactly, and the full staged flash is unchanged. 02.02 retains its existing
native menu regression. These tests do not prove every compiled translation
has been displayed, or that the full 02.05 context/mini/home-menu localization
has been ported. 02.03 remains missing a verified SH4A sample.

Reproduction on a disposable compatible full ROM with the pinned emulator:

    cd /path/to/emu98-e255cc0
    git apply /path/to/casiowin-zh/tools/emu98-port-q-research.patch
    cmake -S . -B build -DEMU98_QT=OFF -DCMAKE_BUILD_TYPE=Release
    cmake --build build
    c++ -std=c++20 -Iinclude /path/to/casiowin-zh/tools/emu98-stage-research.cpp build/libemu98_core.a -o build/stage-research
    cd /path/to/casiowin-zh
    PYTHONPATH=python/src python python/tests/portable_renderer_integration.py --emu98 /path/to/emu98/build/emu98-cli --stage /path/to/emu98/build/stage-research --rom local.bin
    PYTHONPATH=python/src python python/tests/port_menu_integration.py --emu98 /path/to/emu98/build/emu98-cli --stage /path/to/emu98/build/stage-research --rom local.bin

Add --factory-exit only after observing the original factory-test screen.
Both tests default to temporary workspaces; --out creates a new local
evidence directory. No real-device transport is involved.

Remaining qualification: port additional context, mini, raw-menu and main
menu hooks; validate allocation using actual references and reserved-region
ownership, not just FF runs; integrate a per-device transaction and recovery
path with safe power-cut qualification. The virtual experiment must not be
converted directly to a hardware installer. No 03.xx work.

## Main-menu and contextual renderer port (2026-12-10)

The optional host-only `portable_menu.build_menu_experiment` and
`portable_context.build_context_experiment` compose the previously tested
message renderer with the stock main-menu drawing paths and context-scoped
translations. Neither changes the production installer nor Emu98.

The main menu resolves the two native draw sites, checks their instruction
shape, resolves their PC-relative pointers, and validates the original 68-byte
icon rasters individually (including the E-CON2/E-CON3 distinction). Only the
language-guarded display uses a new copy of the native table; application entry
and launch metadata remain unchanged. The original 02.05 full-build output
remains byte-identical.

The context catalog has 373 caller groups and 1,696 rules. A packaged catalog
of 372 normalized local instruction-window anchors is derived from the source
02.05 context catalog and tested on the available SH4A firmware families.
Anchors retain stable instructions, registers, immediate values and selected
PC-relative literal content, while accounting for relocated branches and ROM
and RAM pointers. The target is not selected using a complete OS digest.
Ambiguous or conflicting matches are omitted. The original context matcher
still checks source text, display position and bounds. These are **candidate
bindings**, not exhaustive proof of UI semantics.

| OS | Unique samples | Bound groups | Bound rules | Unbound rules |
| --- | ---: | ---: | ---: | ---: |
| 02.02 | 1 | 65 | 467 | 1229 |
| 02.04 | 6 | 342 | 1526 | 170 |
| 02.05 | 1 | 372 | 1695 | 1 |
| 02.09 | 7 | 357–358 | 1674–1675 | 21–22 |
| 02.11 | 2 | 357 | 1670 | 26 |

Whole-machine verification used all 17 unique local OS samples with the
existing Emu98 research build, unchanged during this work. Main-menu top and
bottom screens display Chinese on all samples; English before and after
switching is pixel-identical to stock, and launching RUN-MAT produces the
same calculation screen. Context regression covers 13 routes per sample
(221 stock-vs-ported English comparisons), including six common settings
routes with actual changed Chinese frames on every sample: dynamic graph,
TABLE, spreadsheet, STAT, finance and RUN-MAT. No CPU exceptions or illegal
instructions were observed; NOR program/erase counts did not change during
context navigation; all virtual ROM patches reverse byte-for-byte. The
02.02/02.04 exception strings, solver pages, Mini font/help and other special
bitmap paths are not fully ported. Changed screens are not synonymous with
fully translated screens. The context experiment does not select a translated
G1N when testing the context renderer alone. Its F-key labels remain native.

Opt-in QA (locally obtained ROM only; never distribute ROMs or patched images):

```sh
PYTHONPATH=python/src python python/tests/portable_menu_integration.py --emu98 /path/to/emu98-cli --stage /path/to/stage-research --rom /path/to/local.bin
PYTHONPATH=python/src python python/tests/portable_context_integration.py --emu98 /path/to/emu98-cli --stage /path/to/stage-research --rom /path/to/local.bin
```

Add `--factory-exit` for the previously verified factory-test-menu cases.
The additional context reservation varies from 10,520 to 36,364 bytes in this
matrix, on top of the 8 KiB message and 4 KiB menu reservations. These are
virtual erased-span candidates, not a physical flash allocation safety audit.
No new physical installer or release package is authorized by these tests.

## Shared context compatibility aliases (2026-12-12)

The portable SH4A context compiler now accepts independently matched local
instruction-window aliases that refer to existing shared context rules. The
28 new anchors cover the legacy GRAPH/TABLE/RECUR and PRGM titles/ranges,
LINK options, MEMORY backup labels, STAT plot settings and spreadsheet
sequence fields, plus the Mark Type renderer in later builds. Ambiguous
anchors are not bound; identical rules are deduplicated, conflicts fail the
build, and special-layout rules require explicitly reviewed layout metadata. No whole-OS digest
allowlist or duplicated translation catalog is introduced.

Two legacy 02.02 OS builds now bind 107 additional shared rules, on top of
467 modern and 106 legacy rules (680 combined). The 02.03 archive binds two
additional rules (1,504 combined); six other SH4A builds bind one additional
rule. All 17 currently available independent OS samples build and reverse
exactly; G1L/G1N hashes remain unchanged, as do the eight SH3 output images.
The fixed production installer is not extended or admitted to new targets.

Native replay on one 02.02 and one 02.03 initialized disposable archive
covers 16 pages each in stock English, localized English, Chinese and
restored English. Chinese page goldens match, including actual GRAPH,
TABLE, RECUR, PRGM, MEMORY, LINK, STAT and SSHT dialogs. Only the two exact
states of the blinking program-name alpha indicator are normalized. Neither
replay changes flash or introduces a CPU exception/illegal instruction.
The unmodified Emu98 CLI's permissive MMIO mode is required for these legacy
SH4A peripherals; the test requires no new unknown MMIO addresses relative
to stock and is not strict-MMIO qualification. Resources were staged using
the original guest USB protocol, not a physical installer. Soft keys retain
the stock G1N selection. The remaining 13 updater samples have not been
rebuilt in this pass; the additional aliases in other SH4A builds have
static composition evidence only.

```sh
PYTHONPATH=python/src python python/tests/portable_shared_alias_integration.py --emu98 /path/to/emu98-cli --staged /path/to/initialized-stock-with-language-resources.bin
```

Use only a disposable local ROM; the test fixture is the stock English
02.02 or 02.03 archive initialized by the native OS and staged with both
portable-build language files. No ROM or modified image is distributed.

## Legacy finance and date layout aliases (2026-12-12)

Twelve additional uniquely matched native call sites bind 42 shared finance
rules on both available legacy 02.02 OS builds (149 compatibility rules,
722 combined). Two explicitly marked aliases preserve the original reviewed
date-rule identity, including all 28 existing date-layout rules. Duration
and numeric-unit-gap layouts remain excluded. These aliases reuse the
modern catalog; no translation copies or complete-OS fingerprints are added.

Native replay with Emu98 6dca7bf on a disposable initialized 02.02 full ROM
with both resources staged through guest USB checks 18 pages in four language
states. Single interest, cost/sale/margin, day-count and date arithmetic,
three-step bond date entry, existing statistics inference and error dialogs
all match reviewed Chinese frame goldens. 6,624 numeric pixel positions
match, including relocated date digits. Only the exact 2-by-7 blinking
month-input cursor is normalized. English fallback and complete flash
identity pass; no CPU exceptions, illegal instructions or rejected NOR
commands occur. The archival image without established USB storage was not
used for this native replay.

Permissive MMIO remains necessary: address A4D80000 is additionally
observed in the localized replay relative to the matching stock replay.
This is recorded as an unresolved peripheral difference, not strict-MMIO
qualification or physical safety evidence. The regression rejects any
other new unknown address. Both legacy builds have exact inverse evidence,
but only one has this new whole-machine replay evidence.

```sh
PYTHONPATH=python/src python python/tests/portable_legacy_finance_integration.py --emu98 /path/to/emu98-cli --staged /path/to/local-staged-stock.bin
```

All 17 available independent OS samples build and reverse exactly; all
G1L/G1N resources and the other 15 complete output images remain identical
to the prior build. The missing 13 updater samples and physical installer
qualification are still outstanding. No physical admission is widened.

## Legacy finance result headings and USB replay (2026-12-12)

Three independently observed legacy 02.02 result-rendering callers now reuse
only the existing Cash Flow, Conversion and Depreciation heading rules.
The initialized 2011.0801.1932 full ROM binds 152 compatibility rules
(725 combined). The input forms already render correctly and are not changed.
Native calculation routes cover NPV/PBP/NFV/IRR, EFF/APR and SL/SYD/DB/FP.
All ten reviewed Chinese result goldens match, and all 71,680 pixels outside
those ten title rows are identical to stock, including numerical results and
soft keys. All 18 earlier page goldens remain identical; English fallback,
exact inverse and whole-flash identity pass.

The replay now enables the existing disconnected USB controller model for
both stock and localized runs. This removes A4D80000 from the additional
unknown-MMIO set without a whitelist. No additional unknown address is
accepted. Six stock unknown MMIO addresses remain, so this is still
permissive-MMIO evidence, not strict-MMIO or physical qualification.
Only one independent ROM was requalified in this pass; the broader sample
matrix and physical installer remain outstanding. No physical admission is widened.

## Full message and soft-key language selection (2026-12-12)

The previous legacy finance and application replays intentionally retained
English soft keys to isolate message rendering. Native SYSTEM > LANG has
separate message (G1L) and function-key menu (G1N) selections. REPT, GRPH
and TABL already have shared Chinese bitmaps; they need no duplicate rules.

The portable menu extension adds MEMO (native ID 1054) as 明细: pressing
F5 on the bond result opens the original calculation detail diagram. The
addition is selected only by the reviewed complete stock bitmap at that ID,
not by a whole-OS digest. A different or missing bitmap stays native. The
fixed audited production catalog and builder remain unchanged. The tested
02.02 portable G1N changes only that one bitmap (626 translated slots of
1102, still 28682 bytes); G1L and the composed OS are unchanged.

On the initialized 2011.0801.1932 full ROM, native replay with Emu98 6dca7bf
covers 60 distinct pages in five states: stock, localized English, Chinese
messages only, both Chinese resources selected, and restored English.
All 300 frames pass. The full-menu comparison confirms 143 translated
visible slot occurrences and 14 retained ones. Two unmatched rectangles in
the bond detail screen are diagram fragments, not menu labels, and remain
identical. Actual Fn actions cover cash-flow repeat/graph, depreciation table
and bond details. English fallback, exact inverse, whole-flash identity and
no new unknown MMIO addresses pass. Six pre-existing peripheral gaps remain.

```sh
PYTHONPATH=python/src python python/tests/portable_full_language_integration.py --emu98 /path/to/emu98-cli --staged /path/to/local-staged-stock.bin
```

The staged disposable ROM must contain the newly built G1L and G1N loaded
by the original guest USB protocol. This evidence covers one SH4A ROM;
SH3 and other SH4A builds have not received this expanded replay yet.
No strict-MMIO or physical-installer admission is implied.

## Early SH4A math headings and parameter labels (2026-12-12)

The legacy GRAPH/TABLE/DYNA caller previously recognized Param only. Reuse
three additional shared heading rules at that exact call site, and bind
one shared RECUR heading at its independently observed caller. Four legacy
EQUA call sites cover the existing-memory prompt, Unknowns and Degree.
Six portable-only rows extend the two bound V-Window parameter callers:
T-theta min, max and pitch. Retain the original variable, colon, type suffix,
values and cursor behavior. The fixed production context catalog is unchanged.
The two available legacy 02.02 samples bind 473 shared, 156 compatibility and
110 legacy rules (739 total, up from 725).

Native Emu98 6dca7bf replay on the initialized 2011.0801.1932 full ROM tests
59 math pages in four language states (236 frames). Both Chinese resources
are selected together. Seven numerical routes cover simultaneous/polynomial
solutions, graph drawing/root finding, function and recurrence tables, the
solver and window settings. The 356,768 non-translation pixels, reviewed
Chinese goldens, English fallback, exact inverse and per-route flash identity
all pass; no additional unknown MMIO addresses. The previous full-language
60-page finance/application suite also passes all 300 frames.

The archive-based 02.03 modern ABI fixture already translates the function
headings. Its new T-theta labels pass a separate 16-page context replay, as
does the initialized 02.02 fixture (64 frames each, message selection only).
The original 02.03 archive remains untouched; only its disposable padded
copy was initialized through the original firmware and USB. Six independent
SH4A OS samples (two 02.02 and four modern archives) build and reverse exactly,
with identical G1L/G1N hashes before and after. No SH3 replay or physical
installer admission is added. The full historical matrix is not requalified;
permissive MMIO only, with pre-existing peripheral gaps.

```sh
PYTHONPATH=python/src python python/tests/portable_legacy_math_integration.py --emu98 /path/to/emu98-cli --staged /path/to/local-staged-stock.bin
```

## Legacy STAT and spreadsheet settings (2026-12-12)

Sixteen independently observed native callers reuse 50 existing shared
STAT/SSHT rules: one- and two-variable and regression result titles, list
and cell-range calculation settings, and pie/bar category, data, display
and orientation fields. The legacy 02.02 fixture now binds 473 shared,
206 compatibility and 110 legacy context rules (789 total). The fixed
production catalog and G1L/G1N resources are unchanged.

Native replay with Emu98 6dca7bf on the initialized 2011.0801.1932 full ROM
covers 49 pages in stock English, localized English, both Chinese resources
selected, and restored English. Actual STAT input lists 1..5 and 2..10
exercise one/two-variable statistics and median-median regression (a=2,
b=0). SSHT fills A1:A5 with 1..5, calculates mean 3 and sum 15, and draws
native pie/bar graphs from actual cell values. All 196 frames pass; 122,880
pixels outside the result headings and in unchanged data bodies match.
Per-route storage is byte-identical across language states, Bootcode and
OS remain unchanged during replay, and the composition reverses exactly.
No additional unknown MMIO appears (six stock peripheral gaps remain).
The 13 common title patterns are bound, but not every regression type has
been replayed. This is permissive-MMIO evidence on one full ROM, not a
physical installer qualification.

```sh
PYTHONPATH=python/src python python/tests/portable_legacy_stat_sheet_integration.py --emu98 /path/to/emu98-cli --staged /path/to/local-staged-stock.bin
```

## Legacy spreadsheet transfers, program and storage management (2026-12-12)

Eighteen observed native callers bind 37 additional shared compatibility
rules, covering spreadsheet formula and transfer fields, old spelling of
sheet names/lists, storage-directory headers and search, program search and
rename, complete delete confirmation, and LINK completion/termination
messages. One portable Fill heading and one legacy formula input rule also
bind, for 474 shared, 243 compatibility and 111 legacy rules (828 total) on
the two legacy 02.02 samples. The portable catalog adds reviewed early
spellings and exact field patterns, preserving colons and native data.
The fixed production translation catalog, G1L and G1N are unchanged.

On the initialized 2011.0801.1932 full ROM, native Emu98 replay covers 94
pages in four language states, including actual formula fill, variable
readback, list/list-file/matrix round trips, cell jump and deletion,
program creation/run and cancelled deletion, storage folder creation and
LINK receive/cancel. All 376 frames and 259,840 non-translation pixels pass.
Five explicitly reviewed blinking cursor/alpha-indicator phases are
normalized for English fallback comparison only. Numeric fields, original
file names, program tokens and per-route storage remain unchanged between
languages. Bootcode/OS identity during replay and exact inverse pass. No
new unknown MMIO is observed; the six stock peripheral gaps remain.
LINK transport between two physical devices is not qualified. Physical
installer admission remains unchanged.

```sh
PYTHONPATH=python/src python python/tests/portable_legacy_transfer_integration.py --emu98 /path/to/emu98-cli --staged /path/to/local-staged-stock.bin
```

Fourteen recovered independent OS samples (eight SH3 and six SH4A)
compile and reverse exactly. The six SH4A G1L/G1N pairs are identical to
the preceding build; the modern portable context gains the same reviewed
field rules where the native caller is already bound. A separate exploratory
02.03 replay of the 94 pages confirms program/storage management display,
but transfer titles and selected field rows still contain English; this
is not a completed 02.03 transfer qualification.

## Modern 02.03 spreadsheet transfer parity (2026-12-12)

Three independently observed native call sites reuse 15 existing shared
SSHT rules for transfer headings, the first selected row and the second
unselected row. The initialized 2013.0322.1115 sample now binds 1,514 shared
and 17 compatibility context rules. The other already mapped row paths
remain unchanged. No new translation, firmware digest allowlist or runtime
hook is required.

The 02.03 fixture uses the same native sheet operations and reviewed Chinese
LCD goldens as the legacy replay, except for the original RUN-MAT cursor
following variable readback. All 59 sheet pages in four language states
(236 frames) pass, including formula fill, list/list-file/matrix round trips,
variable readback, cell jump, sheet deletion and clearing cells. 173,824
nontranslation pixels, per-route storage identity, restored English, exact
inverse and unchanged Bootcode/OS pass. No additional unknown MMIO occurs;
six stock peripheral gaps remain. The 02.03 sheet chart/statistics and
other application workflows still need further qualification.

```sh
PYTHONPATH=python/src python python/tests/portable_legacy_transfer_integration.py --modern-203 --emu98 /path/to/emu98-cli --staged /path/to/local-0203-staged-stock.bin
```

All 14 currently recovered independent OS samples build and reverse exactly.
Only the targeted 02.03 composition changes; the other 13 output images
and all 14 G1L/G1N pairs are byte-identical to the preceding build. No physical
installer admission is widened.

## Early SH4A statistics and graph-heading parity (2026-12-12)

Three observed native graph-heading callers reuse the shared StatGraph1–3
rules. Legacy 02.02 binds four more compatibility rules (247, 832 combined);
modern 02.03 binds three (20, 1,534 combined). The original fixed catalogs
and menu/resource format are untouched. STAT graph titles are checked in
both selected and unselected states for all three graph numbers.

The initialized 02.02 and 02.03 fixtures each pass 65 pages in four language
states (520 frames total) with both Chinese resources selected. This covers
one/two-variable statistics, median-median regression, all three graph
headings, spreadsheet sequence filling, pie/bar charts, one-sample Z and t
tests, one-sample Z confidence interval and list-based normal density.
The reviewed 02.03 frame variants preserve numeric fields, localize the
SUB and minX/Med/maxX labels and share the remaining Chinese LCD goldens.
315,200 nontranslation pixels, per-route storage identity, English fallback,
exact inverse and Bootcode/OS identity pass. No additional unknown MMIO occurs;
the six stock peripheral gaps remain. This is not an exhaustive inference
or regression-type audit or physical installer qualification.

```sh
PYTHONPATH=python/src python python/tests/portable_legacy_stat_sheet_integration.py --emu98 /path/to/emu98-cli --staged /path/to/initialized-0202.bin
PYTHONPATH=python/src python python/tests/portable_legacy_stat_sheet_integration.py --modern-203 --emu98 /path/to/emu98-cli --staged /path/to/initialized-0203.bin
```

The 02.04 and 02.07 archive compositions also build and reverse exactly with
unchanged complete output and G1L/G1N hashes. The attempted full 14-sample
rebuild timed out; uncompleted samples are not counted as requalified.

## Legacy eACT, CONICS, DYNA and SYSTEM (2026-12-12)

Sixteen observed native call-site aliases and one extended alias reuse 17
shared rules (264 compatibility rules, 849 combined). They cover activity
list/name, delete-line confirmation, data/free capacity, contrast, reset
menu page two and the dynamic graph condition error. Existing CONICS result
labels are verified without new hooks.

The portable menu builder now preserves native bitmap 994 (numeric 60),
which the frozen catalog had mistaken for GO. The actual GO bitmap 965
remains translated. All 14 recovered independent SH3/SH4A samples produce
valid round-tripped G1N resources of unchanged size, with exactly slot 994
changed relative to the previous portable build. Fixed production packages
remain unchanged pending their own requalification.

The initialized 02.02 fixture passes 18 pages in four language states
(72 frames), including eACT save/cancel and capacity dialogs, conic focus,
vertex and radius, DYNA settings/error, and SYSTEM power/contrast/reset menu.
24,952 nontranslation pixels, per-route storage equality, unchanged Bootcode
and OS, exact inverse and restored English all pass. No additional unknown
MMIO occurs. The reset menu is inspected without executing a reset; dynamic
animation, other eACT workflows, strict MMIO, other ROM compositions and
physical installer qualification remain outstanding.

```sh
PYTHONPATH=python/src python python/tests/portable_legacy_misc_integration.py --emu98 /path/to/emu98-cli --staged /path/to/initialized-0202.bin
```

## Native RESET layout and legacy E-CON2 (2026-12-12)

Portable message 334 preserves the two original five-star ornaments and the
centered heading. `*****    重置    *****` occupies 124 of 126 native pixels;
the right ornament is shifted two pixels left. The exact original RESET
string is checked before the layout-specific replacement. All 14 recovered
SH3/SH4A images build and reverse exactly. Message-table round trips confirm
that only slot 334 changes and every G1N is unchanged. The Slim combined G1L
is 65,146 bytes (389 bytes below the 65,535-byte native limit). Frozen fixed
production packages keep their previous resources pending requalification.

Legacy 02.02 adds 29 observed E-CON2 caller aliases and two exact local
rows (665 compatibility and 113 legacy rules, 1,252 combined). Two aliases
explicitly select ordinary rows only, without enabling the original
caller's special numeric-unit, duration or date layout contracts. E-CON2
main/advanced setup, preview, channel and sensor selectors, sampling modes,
trigger, graph setup, custom-probe list and setup dialogs are exercised.
Sample numbers and units remain native; physical acquisition and remaining
wizard/measurement prompts still require qualification.

The expanded native 02.02 replay passes 42 pages in four language states
(168 frames), including both RESET pages and cancel, 19 E-CON2 checkpoints,
and RUN-MAT setup/math/syntax errors. 34,328 nontranslation pixels, restored
English, per-route storage identity, unchanged Bootcode/OS and exact inverse
pass; no additional unknown MMIO occurs. No reset is executed. The separate
message-only RESET golden is updated using real old/new renders. Slim also
passes native resource import and readback, language switching, BASIC editor
and result checks under strict MMIO, plus both RESET pages in four language
states with the original ornaments and complete flash identity. The 02.03
resource builds successfully; its separate RESET replay could not complete
USB staging in this run. These are scoped emulator regressions,
not physical admission or exhaustive sensor coverage.

## Legacy E-CON2 units and RUN-MAT matrices (2026-12-12)

The two previously ordinary-only E-CON2 aliases now explicitly retain their
reviewed numeric-unit and duration origins. The 02.02 native traces confirm
both normal and inverse interval rows and the complete right-aligned duration
format. This enables 78 existing numeric-unit rules and 59 duration rules;
the original guard still rejects an unreviewed layout or conflicting modes.
No duplicate translation catalog or new renderer is introduced. Nine observed
matrix-list/dimension/confirmation aliases add 17 distinct shared bindings.
The legacy sample now has 819 compatibility rules (1,406 combined).

The expanded native 02.02 regression passes 58 pages in four language states
(232 frames), including decimal seconds, microseconds, minutes, selected rows,
countdown, right-aligned total time and native matrix creation, editing,
reopening, cancellation and deletion. 66,552 pixel checks cover preserved
numbers, delimiters, alignment, unit spacing and unaffected regions. Storage
contents, Bootcode/OS identity, exact inverse and restored English pass;
no new unknown MMIO addresses occur. The matrix editor retains its native
variable names, row/column coordinates and values. The common LCD pixel
helper now lives in the Emu98 test module to remove the circular import
between legacy finance and SH3 language integration tests. This remains
scoped emulator evidence; physical acquisition, remaining RUN-MAT paths,
strict MMIO for this legacy SH4A sample and physical admission are outstanding.


All 14 recovered firmware compositions build and reverse exactly, with G1L
and G1N unchanged. Eleven complete outputs are unchanged; both 02.02 images
and the 02.03 image gain reviewed bindings. The 02.03 initialized disposable
fixture now stages resources through native USB and passes six scoped pages
in four language states (24 frames): both RESET banners, the matrix list,
dimension dialog and single/all-delete confirmations. The three additional
02.03 rules correctly translate confirmation rows; English restoration,
960 ornament pixels, storage identity and exact inverse pass, with no new
unknown MMIO. Page-two RESET choices and delete-dialog titles remain English
and are not counted as completed translations. No reset is executed.

```sh
PYTHONPATH=python/src python python/tests/portable_legacy_misc_integration.py --emu98 /path/to/emu98-cli --staged /path/to/initialized-0203.bin --modern-203
```


## 02.03 matrix, reset, errors and E-CON2 parity (2026-12-12)

Twelve observed native call sites extend the 02.03 portable context: ten
shared aliases and two local EA-200 heading rows with the same translations
as the reviewed legacy rows. The new bindings add 58 alias rules and two
ordinary rows on the initialized 2013.0322.1115 sample (81 compatibility,
1,516 shared context rules). The second RESET page preserves its original
banner and soft-key layout. Single/all matrix deletion titles, E-CON2 main
and sampling headings, and the common error renderer use existing terminology.
The error aliases recognize only exact catalog patterns at the matched native
callers; only math, syntax and condition errors have new native replay evidence.

The 02.03 miscellaneous replay expands to 52 pages (208 frames), covering
both RESET pages and cancellation, native 2x2 matrix creation, editing,
reopening, cancellation and deletion, CONICS results, DYNA, E-CON2 setup
and time units. The empty eACT list is verified; activity editing remains
outstanding on this fixture. All 64,888 nontranslation pixel checks, English
fallback, per-route storage identity, protected Bootcode/OS and exact inverse
pass. No additional unknown MMIO occurs; no physical reset or acquisition
is executed. This is permissive-MMIO evidence, not strict hardware approval.

All 14 recovered firmware samples build and reverse exactly. G1L/G1N and
all eight SH3 plus both legacy 02.02 output images remain identical to the
prior qualification record. The 02.04, 02.05 reference and 02.07 samples
also match some new local instruction anchors; their new images have static
build/inverse evidence only. The complete owned 02.05 fixed-package fixture
was not recovered for this run. No physical admission changes.

## Later SH4A native survey (2026-12-12)

The initialized 02.04 (2015.0226.1149), Graph 75 02.05 reference
(2015.0207.1639, header 02.02.0000), and 02.07 (2015.0929.1110)
archive fixtures booted the original OS and imported both resources via
native USB. The Graph 75 factory self-check requires the original EXIT
before entering the main menu. Four independently traced ordinary STAT
callers in 02.04 and 02.07 reuse eight shared rules for Mark Type and
StatGraph1–3; selected rows already had valid translations. No fixed
production catalog or full-OS admission gate changes.

Each fixture passed 60 native pages in four language states (720 frames),
including both main-menu viewports, all 16 application entrances,
STAT titles and marker rows, two reset banners, matrix creation/editing/
reopening/cancellation/deletion, native error dialogs, and selected E-CON
sampling and setup routes. Seven shared STAT goldens and both menu
viewports are checked; 43,200 nontranslation pixel checks per sample
passed. Matrix storage matches byte-for-byte across language states.
No extra unknown MMIO addresses were observed, but original peripheral
model gaps remain. This is a scoped native survey, not complete
application coverage or physical admission. All 14 recovered firmware
samples build and reverse exactly; only the two targeted images change,
and every language resource remains byte-identical. The 02.09/02.11
updater payloads still require recovery and native qualification.

```sh
PYTHONPATH=python/src:python/tests python python/tests/portable_modern_survey_integration.py \
  --emu98 /path/to/emu98-cli --staged /path/to/local-staged-stock.bin --out /path/to/new-output-dir
# Optional Pillow, only raw LCD frames (no ROM files):
python tools/render_lcd_evidence.py --stock out/stock --localized out/zh \
  --output comparison.png --scale 2 stat-graph-1 stat-mark-1 system-reset-next
```

LCD evidence must use positive integer scaling and nearest-neighbor
sampling; fractional resize or display interpolation distorts pixel fonts.

## Late SH4A native survey and complete recovered corpus (2026-12-12)

Seven distinct 02.09 and two distinct 02.11 updater OS images were restored
from the locally obtained official packages. Eight independently traced
ordinary STAT call sites (four native code layouts) reuse existing rules
for Mark Type and StatGraph1–3; every target gains four compatibility rules.
All 30 established matrix entries plus three pending-admission SH3 samples
build and reverse exactly. The nine target OS compositions change; the
other 24 compositions and all 33 G1L/G1N resources are byte-identical to
4194f46. No physical admission change.

All nine late SH4A samples passed the scoped 60-page survey in four
language states (2,160 frames, 388,800 nontranslation pixel checks),
with seven STAT goldens per sample and byte-identical matrix storage.
Three French-default samples require `--initial-message-index 3` to select
English via native LANG before the survey. On those samples only the
reviewed RUN-MAT blinking cursor at x=0, y=0–6 is normalized; both exact
observed phases are checked. Native USB import and original self-check
exit use disposable local ROMs. Peripheral model gaps remain; this is
permissive-MMIO evidence, not full application or physical qualification.


## Unified offline installer transaction core (2026-12-12)

The host now reads the local binary `CSWOFF01` plan generated by
`portable_package`, together with the existing compact page archive. It uses
one executable for all local builds. This is not an on-device write plan.
The descriptor carries a bounded sector inventory, the protection boundary,
resource/archive sizes and digests, and both complete OS endpoint digests.
The compact decoder is shared with the existing fixed-profile implementation.
The host requires exact stock/localized states for apply/undo; explicit
recovery accepts damaged affected sectors only if both reconstructed OS
endpoints and their original-format checksums verify. Both directions
preserve current Bootcode and user storage. A self-generated plan is not a
signature or physical compatibility proof.

All 33 recovered unique OS samples (30 in scope plus three pending admission)
pass exact apply/undo, interrupted-sector recovery to either endpoint and
preservation of non-OS data. Nine negative cases per sample (297 total) reject
unrelated damage, incorrect states, damaged plans, archives or resources.
The samples touch five or six OS sectors; compact archives are 264–416 KiB.
Archived OS prefixes are padded only on disposable local copies. No ROM,
resource payload or generated transaction is distributed.

```sh
PYTHONPATH=python/src python python/tests/portable_transaction_integration.py \
  --installer build/casiowin-installer --deep --out local/transactions.json /path/to/local/roms/*.bin
```

Physical NOR programming, runtime RAM layout, contiguous source mapping and
power-loss recovery on hardware remain unqualified. The existing physical
admission profiles and on-device write guards are unchanged.


## Dynamic storage mapping and timed NOR recovery (2026-12-12)

The portable transaction now retains both validated sector orders and
prepares a read-only mapped plan: unique even-aligned contiguous archive,
complete live digest and map recheck, per-sector destination pages, changed
bytes and erase requirements. Reopening and rechecking the archive rejects
mutation after parsing; a missing, fragmented, damaged, ambiguous or
misaligned raw source is rejected before any write. The plan is computed
again immediately before execution, including source state and resources.
Normal install/undo require the intact opposite endpoint; explicit recovery
permits damaged affected sectors, but still verifies both projected OS
endpoints and never admits unrelated damage.

`emu98-portable-tests` executes this plan against the existing host-side
Emu98 TimedNor x16 / 64 KiB model. It issues erase/program commands and
checks completion, readback and full-image equality rather than copying an
offline result over damaged sectors. Each cut starts a fresh NOR instance,
reopens the original local transaction, and actually programs either endpoint
through the model. The 33 recovered unique OS samples pass install, uninstall,
and six cut cases each (198 cases, 396 recovery runs). Deeper tests cover
Slim SH3, Roadstar 02.05, and two SH4A 02.04/02.11 samples at erase and
first/middle/last program points of every affected sector (513 further cases,
1,026 recovery runs). The latter two samples stage their recovery archive
using original guest USB and locate the actual contiguous file after cold
restart. Other samples stage the archive in an erased span of a disposable
host vector; this is not a native filesystem allocator. A synthetic six-sector
fixture adds 57 cases independently of private ROMs. All completed endpoints
are byte-identical, including Bootcode, user storage and the recovery archive.

```sh
cmake -S . -B build-nor -DCMAKE_BUILD_TYPE=Release \
  -DCSW_EMU98_INCLUDE=/path/to/emu98/include \
  -DCSW_EMU98_CORE=/path/to/libemu98_core.a
cmake --build build-nor
ctest --test-dir build-nor -R emu98-portable-synthetic --output-on-failure
PYTHONPATH=python/src python python/tests/portable_transaction_integration.py \
  --installer build-nor/casiowin-installer --nor build-nor/emu98-portable-tests \
  --out local/nor.json /path/to/local/roms/*.bin
# Use --nor-deep for selected ROMs; the native USB case requires a previously
# initialized stock SH4A ROM with both matching language files staged.
PYTHONPATH=python/src:python/tests python python/tests/portable_nor_storage_integration.py \
  --emu98 /path/to/emu98-cli --nor build-nor/emu98-portable-tests \
  --staged /path/to/initialized-stock.bin
```

No guest RAM worker or physical write guard has changed. The model does not
establish physical NOR identity, hardware timing, native recovery entry after
OS damage, storage allocation under arbitrary fragmentation, or on-device RAM
and execution safety. No physical device admission is expanded. The coverage
matrix records NOR model verification separately from offline image validation
and physical admission.


## Portable execution session and UI (2026-12-12)

The shared portable `Session` consumes the existing locally generated
transaction descriptor, compact recovery archive, and language resources.
Preparation selects the opposite intact endpoint, hashes the full live
Bootcode, OS and storage, and resolves every source page. No open file
handle survives preflight. Confirmation rechecks the live flash before any
write callback. The session is single-use: cancellation or failure discards
its mapped plan. A callback may advance the UI only after independent
4 KiB readback; final verification hashes the entire OS and checks that
Bootcode and storage are unchanged. These are integrity checks, not device
admission or a signature scheme.

All 33 recovered firmware samples pass host TimedNor normal install/undo
through this session (5,952 verified 4 KiB pages total), including the existing
198 interrupted-transaction cases and 396 host-model recovery runs. The
native USB-staged 02.04/02.11 archives also pass session install/undo and
readback. These are host-model writes, not execution of a G1A. Unit tests
reject cancellation, stale confirmed images, failed page readback, and
unexpected changes outside the OS. Recovery after a partially written OS
continues to use the previously tested host-side recovery path.

The new `ZHPORT.G1A` target is an **emulator test prototype only**. It uses
the same product HOME, confirmation, help and progress UI and requires the
existing volatile test-harness arm token. The private generated package
includes `ZH_PLAN.BIN`, a byte-identical short filename for `host-plan.bin`.
The new target passes the mapped sector/page jobs to an isolated SH4A RAM
worker. The read-only checker and original fixed physical candidate keep
their existing admission and write restrictions. Dynamic F2 language
selection is hidden when the original audited selector ABI is not available;
the emulator test help points to the native language settings after restart.
The original 395 UI raster frames remain byte-identical; 298 additional
frames cover dynamic sector counts 1–36, byte counters, verification and
simulation help. Large counters switch to exact KiB, with the same layout.

CI builds a separate virtual RAM worker and tests a six-sector transaction
through the SH CPU in isolated Emu98 memory. At 224d6f9 the fxSDK cross-build and isolated SH worker test passed in CI
(run 48977610274). The 33-sample host-model results do not certify the
new guest target. SH3 guest execution, a recovery
entry independent of a damaged OS, update-in-place, physical flash identity,
RAM layout and device-specific timing still need qualification. Do not run
the prototype or generated archives on a physical calculator.


## Native ZHPORT preflight and stack budget (2026-12-12)

The exact CI-built `ZHPORT.G1A` from 224d6f9 was transferred with its
matching descriptor via native USB onto initialized stock 02.04 and 02.11
virtual ROMs with the previously USB-staged compact archives. Both reached
HOME as stock. The host reference plans contained six sectors. F1 preflight
then raised the native Gint stack-overflow screen on both, before the
confirmation screen or any erase/program command (NOR counters all zero).
The fixture images were preserved. A successful isolated SH worker test is
not sufficient evidence for whole-application execution.

The fix retains the parsing object in the existing static device session,
constructs the plan in the caller-owned object and invalidates incomplete
plans and borrowed readers on failure. It avoids a second large map array;
the complete live archive digest binds the originally validated map to the
mapped source. No flash write guard, page verification, or UI layout is
relaxed. Host GCC `-O2 -fstack-usage` measurements of the individual
`Session::prepare` and `Transaction::prepare_impl` frames decreased from
3008/5744 B to 176/576 B respectively; these are not measured SH stack
high-water marks. Session storage increases by 2800 B. Tests include a source
page read failure after mapping and a subsequent successful preparation.

The opt-in native regression now checks the actual application from HOME,
unarmed refusal, preflight RAM probes, confirmation, every page written by
the SH worker, final hashes and a cold restart / uninstall. Supply a
**disposable, initialized virtual ROM** with exactly one Add-in (ZHPORT) and
the corresponding files already transferred through native USB:

```sh
build-nor/emu98-sdk-tests /path/to/staged.bin /path/to/generated-resources \
  /path/to/ZHPORT.G1A /path/to/zhport-symbols.txt --portable-staged
```

The resource directory must contain ZH_PLAN.BIN, ZH_PAGE.BIN, ZH_CN.G1L
and ZH_MENU.G1N matching the staged image. The historical static-session
revision (3b07c6d) exceeded the SH static RAM region by 1824 bytes. The
subsequent heap-scratch revision instead allocates temporary parsing storage
before the OS callback and releases it after preparation. It authenticates
the live OS in a single scan and reuses that authenticated digest for HOME,
without relaxing the fixed settings gate or confirmation recheck.

The pinned fxSDK build of 626299f succeeds for all five Add-ins, with
5184 of 6144 bytes of static RAM used by ZHPORT. SH GCC 14.1.0 reports
individual stack frames of 116 B for Session::prepare and 460 B for
Transaction::prepare_impl (not stack high-water marks). Six local CTest
groups pass, including isolated SH worker tests. The fixed physical
candidate and read-only checker retain their symbol and write restrictions.

Native USB staging and native ZHPORT installation now pass on disposable
02.05 (Graph 75) and 02.09 (Graph 95) virtual images assembled from
original OS prefixes, not full owned ROM dumps. Each passes unarmed refusal,
read-only RAM probes, cancellation/re-preflight without writes, 96 page
readbacks and exact full-Flash endpoint comparison. The individual install
passes do not certify the complete same-run cold-restart/uninstall sequence.
No physical admission is expanded.


### Uninstall and later user data

The compact archive contains deduplicated 4 KiB pages of both OS endpoints,
not a snapshot of user storage. A stock restoration never requires the G1L or
G1N files. A missing, fragmented or ambiguous recovery archive must still
reject before any write. The descriptor and archive are both needed for the
portable path. Restore English before uninstalling, then keep the archive and
separate ROM backup until verified restart. No automatic file deletion is
performed while the patched OS is running.

A disposable SH4A 02.05 virtual ROM was localized, booted, and a new user file
was imported using native USB. `portable-undo` using only the descriptor and
compact archive restored the original OS digest, while preserving the entire
updated storage and Bootcode byte for byte. After stock restart, native USB
readback of the new file matched the original. The isolated SH worker also
passed a 192-page install/undo roundtrip on that updated-storage image. The
session unit regression denies language reads during uninstall, tests missing
archive rejection with zero writes, and rejects reinstall without translations.
A separate `--portable-uninstall-staged` replay then starts the actual
ZHPORT Add-in on a localized 02.05 virtual image with the new USB-imported
user file and matching current resources. The unarmed action issues no
writes; the six read-only probes and all 96 SH-worker page readbacks pass.
Final verification and a full-image comparison confirm stock OS bytes,
unchanged current Bootcode and user storage, and an unchanged input file.
The native test is separate from the stock-start installation replay; the
no-language-files check is a session/isolated-worker regression rather than
a native Add-in replay with those files removed.

These are emulator results, not physical-device qualification. SH3 native
writes, real-device timing and a recovery entry independent of a damaged OS
remain outstanding.
