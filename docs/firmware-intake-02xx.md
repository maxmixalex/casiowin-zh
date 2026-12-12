# fx-9860G SH3/SH4A 02.xx firmware intake and localization

## Current scope

The scope is exclusively Add-in-capable, PC-transfer-capable SH3/SH4A
02.xx firmware of the first and second fx-9860G generations, including
all regional variants. Track fx-9860G/SD/AU/Slim, fx-9860GII/SD/GIIs/AU PLUS
and their regional equivalents (such as Graph 85, Graph 75 and Graph 95
variants). Native reduced fx-9750G/Graph 35+ firmware without Add-in
support, fx-7400G variants without PC transfer, 01.xx, and 03.xx/GIII
are excluded. Converted devices are assessed by the installed full OS.
Known SH3 families: 02.00, 02.01, 02.04, 02.06 and 02.08; known full SH4A
families: 02.02, 02.03, 02.04, 02.05, 02.07, 02.09 and 02.11. The known
02.10 sample is reduced stock firmware, not evidence that every 02.10
build is out of scope. Version labels and archive directory names are
not admission gates. An unknown 02.xx header remains inventory evidence,
not an eligible release target until the original OS capabilities are
verified. See [SH3 evidence](sh3-port-02xx.md) for separate qualification.

## Evidence and regressions

The 17 distinct ROM windows in the earlier full-GII corpus passed portable
body/menu/context/raw-menu/grid-mini composition and exact inverse checks.
Historical archives provided additional full-GII builds; do not count duplicate
OS windows as new builds. [Archive intake run](https://github.com/maxmixalex/casiowin-zh/actions/runs/48491430196).
The 02.05 reference and the owned Roadstar-derived sample have differing
provenance and header fields. The firmware matrix reports both header and
resource families independently.

Public archive root:
https://bible.planet-casio.com/common/casio/os_boot_setup/

The previous four-sample Mini archive regression passed:
https://github.com/maxmixalex/casiowin-zh/actions/runs/48510977959 .
Partial archive images were padded only for virtual compilation and reversal,
not actual-machine tests. No source ROM was uploaded.

| Target sample | Mini labels | Help documents | Line records | Older variants | Status |
| --- | ---: | ---: | ---: | ---: | --- |
| Owned 02.02 | 51 | 14 | 354 | 5 | Full composition and local viewport/preview tests |
| fx-9860GIIs 02.03 | 55 | 14 | 354 | 5 | Archive build and inverse |
| fx-9860GII 02.04 (2015-02-26) | 55 | 14 | 354 | 5 | Archive build and inverse |
| Owned 02.05 | 118 | 14 | 359 | 0 | Full composition and local viewport/preview tests |
| fx-9860GII 02.07 | 118 | 14 | 359 | 0 | Archive build and inverse |
| 02.09 (7 distinct OS builds) | 118 | 14 | 359 | 0 | Updater build and inverse |
| 02.11 (2 distinct OS builds) | 118 | 14 | 359 | 0 | Updater build and inverse |

## Legacy Mini update

The 02.02 viewer stores the document base in the original stack frame
(SP+76), rather than modern R9. Its end-of-document flag and continuation
also differ. The old configuration preview uses a name buffer at SP+0
rather than SP+52. Both old code shapes are checked locally, with decoded
Mini call targets. An unmatched preview falls back to stock without
preventing an independently verified help port. Unknown resources remain
native. The modern renderer's default instruction sequence is unchanged.

Owned 02.02 local virtual-ROM tests with unmodified Emu98 e255cc0:
11 reachable complete help documents, 313 single-line scrolls, 568400
glyph-pixel comparisons, stable bottom and exact return to top; all tested
routes retained the complete flash. Five preview routes matched stock
English frames and passed 756 checks of native numeric and translated-unit
pixels. The old probe editor uses the native F2 route. The other three
documents are compiled but have not received complete viewport testing.
The previous owned 02.05 tests covered 11 documents, 318 scrolls and
592088 glyph pixels, plus seven inactive-language checks. This is not
evidence for all remaining untranslated labels or all region variants.

Re-run local regressions using legally acquired original ROMs:
```sh
CASIOWIN_TEST_ROM=/path/to/205.bin CASIOWIN_TEST_PORT_ROM=/path/to/202.bin \
  PYTHONPATH=python/src python -m unittest discover -s python/tests
```

`python/tests/mini_viewport_integration.py` supports the legacy routes
via `verify_viewports(..., legacy=True)` on a native-language-selected,
disposable virtual image and a matching main-menu snapshot.

The remaining full-GII work is runtime verification of additional models,
legacy source/caller coverage and device-specific installer validation.
The generic halfword-aligned SH jumps remain shared by the full-GII
compiler; dedicated reduced-model logic is not maintained. No physical
writer check was relaxed and no Emu98 source was changed.


## Full Mini and portable solver-pixel follow-up

Independently re-extracted the original 02.04, 02.09 and 02.11 updater
RCDATA payloads. All six 02.04, seven 02.09 and two unique 02.11 OS
windows passed full Mini composition, stock and new OS checksum checks,
preservation of input Bootcode and storage, and exact reverse ranges.
Five repeated 02.09 images in the 02.11 updater were not counted again.
The six 02.04 builds have 55 Mini labels, 14 documents (five older
variants), and 354 line records; the nine later builds have 118 labels,
14 documents and 359 line records. All have 101 auxiliary glyphs.
Partial updater images were padded with erased synthetic storage only
for this static test, not used as physical images or runtime evidence.

The existing ten exact solver pixel rules are now compiled into the
portable context allocation for the modern native Print ABI. Independently
verify normalized unique caller windows, exact argument/register
instructions, decoded native Print target and its six displaced
callee-save pushes. Only the original full string, caller, coordinates
and normal mode match; the shared pointer-scoped painter handles the
relocated text. Missing, ambiguous, or legacy call shapes remain native.
All fifteen updater OS builds bound ten pixel rules. No change to the
fixed 02.05 output. The owned 02.05 staged-ROM replay used unmodified
Emu98 e255cc0: four solver routes (input, bounds, selected bound and
solution), 896 glyph pixels, every nonlabel LCD pixel matched the
stock frame, inactive English pixel-identical, no CPU exception or
illegal instruction, no NOR writes and exact inverse. The old 02.02
solver uses a different drawing route and is not claimed localized.

Reproduce full composition/reversal on a locally obtained complete ROM:
```sh
PYTHONPATH=python/src python -m casiowin_zh.firmware_matrix --compile-mini local.bin
PYTHONPATH=python/src:python/tests python python/tests/portable_pixel_integration.py --emu98 /path/to/emu98-cli --rom local-205.bin
```

Local generic unittest run: 124 tests, 106 passed, 18 opt-in tests
skipped. Separately, 53 owned-ROM build, Mini and pixel tests all passed.
These are static and virtual-machine qualifications only. No installer
admission, emulator source, low-tier support or physical device changes.

## Old GII context and host transaction follow-up (2026-12-10)

Used unmodified Emu98 e255cc0 as a local library to observe native Grid/Print
entries in 207 paired old/new application routes on two owned ROMs. Each
route started from the same main-menu snapshot; all 414 runs completed with
zero CPU exceptions and illegal instructions. Compared actual old and new
caller, row, column, mode, bound and complete original resource text. Of 97
additional exact stock rows, 96 received unique normalized local call-site
anchors; one ambiguous caller was excluded. Added ten independently observed
legacy solver rules, scoped to exact native caller, coordinate and fixed
label (a prefix only for a label followed by variable formula/value data).
No old solver Print entry hook is installed. The original shared catalog
remains unchanged; the 106 additional old-only rows use 71 source anchors.
Ambiguous keys, callers, or overlap with independently bound shared groups
are rejected. Modern builds never load the legacy supplement.

On the owned 02.02 ROM, the original 467 shared rules plus 106 supplemental
rules were bound. The combined Mini build reversed byte-for-byte. The
opt-in `portable_legacy_context_integration.py` replay passed all 22 original
English frame comparisons, with 19 changed Chinese frames, zero CPU faults
and no NOR program or erase activity during replay. Five solver routes
(including both selected bounds) passed 1176 glyph-pixel comparisons and
all pixels outside the translated label fields exactly matched stock. This
also closes the observed Not Found, Math ERROR and Syntax ERROR dialogs.
Three final comparison pages remained unchanged and other old context
coverage is still incomplete. Trace data from the owner's ROM is not
committed. No Emu98 source changes.

The host-only `portable_package` command now composes the complete portable
build and G1N into the existing reversible C++ packet and deduplicated
recovery format. It independently validates both endpoint checksums, exact
ranges, protected-region and erase-sector boundaries, and derives the
sector inventory from the actual local transaction. The host C++ recovery
header and page map no longer require exactly five sectors; the physical
worker still does. Host-only profiles cannot cross-compile or execute the
Add-in packaging command. The planned order is only for offline composition,
not a qualified physical write/recovery sequence. Whole-OS digests here
verify the local transaction endpoints, not a pre-registered firmware list.

On owned 02.02 and 02.05, native C++ check/apply/undo/backup/compact/recover-stock
matched the Python result and original 4 MiB image exactly. Both touched five
sectors, but had 29 versus 32 patch ranges and 316 KiB versus 352 KiB compact
archives. An independent synthetic 10-sector/320-page transaction also
passed C++ check/apply/undo/backup/compact; this is a format-boundary test,
not a firmware compatibility sample. The generic Python suite ran 129 tests
(109 passed, 20 optional ROM tests skipped); owned full-suite runs hit a
local execution time limit, so only completed cases are reported. No actual
physical installation is admitted. The original audited writer remains
unchanged and safe physical cave validation, on-device transaction creation,
and crash/power-loss qualification remain required.

Reproduce with a locally obtained full ROM, retaining all outputs privately:

    PYTHONPATH=python/src python -m casiowin_zh.portable_package local.bin --out local-qa
    cmake -S . -B host-qa -DPROFILE_FILE="$PWD/local-qa/host-profile.json" -DBUILD_TESTING=OFF
    cmake --build host-qa
    host-qa/casiowin-installer check local.bin local-qa
    host-qa/casiowin-installer apply local.bin local-qa applied
    host-qa/casiowin-installer undo applied/flash.bin local-qa undone

    PYTHONPATH=python/src:python/tests python python/tests/portable_legacy_context_integration.py --emu98 /path/to/emu98-cli --rom local-202.bin

## Regional archive follow-up (2026-12-10)

The following archive entries passed native and full Mini composition on
padded disposable ROMs, with byte-exact inverse restoration. All three are
observed SH4A, irrespective of the directory's model label. Each yielded
638 G1N, 41 G1L, 34 raw soft-key labels, 118 Mini labels, 14 help documents,
359 help line records, 101 auxiliary glyphs and 10 pixel labels.

| Archive entry | Header | Build stamp | OS SHA-256 prefix |
| --- | --- | --- | --- |
| g75e/os/2.05.bin | 02.02.0000 | 2015.0207.1639 | `918360b026a1` |
| g95_sd/os/2.09.bin | 02.09.0000 | 2015.1202.1718 | `d1497561dfeb` |
| fx9860_g_sd/os/2.09.bin | 02.09.0000 | 2015.1204.1158 | `70f3667f451b` |

The g75e/os/2.09.bin download resolved to the same file as the Graph 95 SD
sample; do not count this as a fourth independent OS window. The archive
is not a complete regional catalogue, and the labels do not prove the
original device generation or factory provenance. No whole-machine boot,
resource import or physical writer qualification is claimed by these tests.

## Recovered updater corpus (2026-12-12)

Use the local-only InstallShield/MSI reader on the EXE extracted from each
owned official updater ZIP; do not run the updater. It decodes the embedded
MSI, reads PE RCDATA streams and checks the original OS checksum using the
existing payload decoder. No proprietary payloads are included in this repo.

    python tools/extract_casiowin_updater.py local-updater.exe private-output

The PC 02.04, RU 02.09 and PC 02.11 packages yield 8, 9 and 9 validated
payloads respectively (19 distinct OS windows). Together with the existing
archive/owned samples, all 30 established matrix entries and three pending
SH3 candidates now have fresh build and inverse evidence. Those three
candidates remain outside the admitted matrix; checksum validity alone does
not establish device capabilities. All nine 02.09/02.11 entries also passed
the scoped native survey described in `portable-02xx.md`.
