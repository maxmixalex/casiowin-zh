# fx-9860G SH3/SH4A 02.xx firmware intake and localization

The [51-sample workflow replay](portable-workflows-20261216.md) supersedes the historical application counts below. See the [archive survey](portable-coverage-20261216.md) for sample identities, SH3 updater extraction and earlier tests. Physical installation remains unqualified.

## Current scope

The scope is exclusively Add-in-capable, PC-transfer-capable SH3/SH4A
02.xx firmware of the first and second fx-9860G generations, including
all regional variants. Track fx-9860G/SD/AU/Slim, fx-9860GII/SD/GIIs/AU PLUS
and their regional equivalents (such as Graph 85, Graph 75 and Graph 95
variants). Native reduced fx-9750G/Graph 35+ firmware without Add-in
support, fx-7400G variants without PC transfer, 01.xx, and 03.xx/GIII
are excluded. Converted devices are assessed by the installed full OS.
Verified SH3 version families: 02.00, 02.01, 02.04 and 02.08; 02.06
is historically reported but has no verified full-model ROM. Known full SH4A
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


## Public archive and original updater census (2026-12-13)

Rechecked the public archive directory for the full first/second-generation
families and downloaded the accessible additional 02.xx entries. The
`fx9860_g2/os/2.11.bin` directory entry returned HTTP 404; its filename
is not evidence of a SH3 02.11 build. The other six downloaded direct
entries are already represented by existing OS hashes.

The TI-Planet original updater archive IDs 4389, 4390, 4395, 4396, 4479,
4480 and 491300 yielded five distinct executables (4389=4390, 4396=4480).
The old 02.00 packages use uncompressed MSI streams; the 02.01 packages
contain smaller firmware-bearing PE streams. Static decoding recovered
an additional 02.01 build and seven 02.09 builds dated 2015.1201 (distinct
from the Russian 2015.1204 builds). The two recovered SH3 02.08 resources
are already pending. No updater was executed. The 4395 embedded raw
image identifies itself as 01.05.1000 and did not pass the 02.xx checksum;
no admission is claimed for it.

All ten newly obtained unique OS windows passed original checksum, CPU
ABI identification, full Mini/localization composition and byte-exact
inverse on disposable padded images. Bootcode and storage were unchanged.
They remain pending whole-machine and scope qualification. The corpus
now has 43 distinct validated OS windows: 30 existing matrix entries and
13 pending entries. This is not a claim of a complete historical catalogue.

| Source | CPU | Header | Build | Full OS SHA-256 |
| --- | --- | --- | --- | --- |
| [AU 2.00 archive](https://bible.planet-casio.com/common/casio/os_boot_setup/fx9860_au/os/2.00.bin) | SH3 | 02.00.0000 | 2009.0323.0941 | `406c4761ce8a7aab1a398523928cdb3e7827a62133b6fa6f98dea736dfd45377` |
| [TI-Planet 4389](https://tiplanet.org/forum/archives_voir.php?id=4389) RC3073 | SH3 | 02.01.0000 | 2010.1227.0935 | `e0c853f074a6d2d28fca710ea744488e1c0061e49e396573b75921722c21dcda` |
| [SH4A 2.02 archive](https://bible.planet-casio.com/common/casio/os_boot_setup/fx9860_g3/os/2.02.bin) | SH4A | 02.02.0000 | 2011.0801.1921 | `a2bdaf281c1b888b83e68852e1a252c12691b4cc55270ae0a21b267e389090d0` |
| [TI-Planet 491300](https://tiplanet.org/forum/archives_voir.php?id=491300) RC3080 | SH4A | 02.09.0000 | 2015.1201.1208 | `305e76aee66056d35c76932890290c0fb105f7b989667603c2fd927d40dd01f8` |
| [TI-Planet 491300](https://tiplanet.org/forum/archives_voir.php?id=491300) RC3081 | SH4A | 02.09.0000 | 2015.1201.1212 | `1a78aa9545948b1fb6748bb4daabf162e2dad42b5dbc0a37b4d85ce613b9aea3` |
| [TI-Planet 491300](https://tiplanet.org/forum/archives_voir.php?id=491300) RC3082 | SH4A | 02.09.0000 | 2015.1201.1216 | `ef4b55502d49e8b702552b35e164ac2fbd2baea1d248deb8d030bb6d6c548f5e` |
| [TI-Planet 491300](https://tiplanet.org/forum/archives_voir.php?id=491300) RC3083 | SH4A | 02.09.0000 | 2015.1201.1221 | `a4691f8c98e0036fd1bf2b70dac76f765c44a8aedb14589f2851da82b6de73b8` |
| [TI-Planet 491300](https://tiplanet.org/forum/archives_voir.php?id=491300) RC3084 | SH4A | 02.09.0000 | 2015.1201.1225 | `b91470229fc9f98ef0a1f9761e6e94c504ab27935c47a9b357cef1349b78ced7` |
| [TI-Planet 491300](https://tiplanet.org/forum/archives_voir.php?id=491300) RC3085 | SH4A | 02.09.0000 | 2015.1201.1229 | `975bc02d788aed08e287beaa55d3d212d0d3df9ad55474eb82eb9ac0afef1648` |
| [TI-Planet 491300](https://tiplanet.org/forum/archives_voir.php?id=491300) RC3086 | SH4A | 02.09.0000 | 2015.1201.1602 | `ec891a129a7c19664a5c7397f7f20258c2ba1d37b3bb3094a6f1d92fcf569f02` |

Open collection gaps:

- Four early 02.01 compressed resources (4389 RCDATA 3072/3074/3075
  and 4396 RCDATA 3041) fail the exact decompression and OS checksum checks.
  They are not counted as ROMs. The earlier decoder's known single-byte
  boot literal repair did not validate them.
- The [2016 02.08 analysis](https://tiplanet.org/forum/viewtopic.php?f=51&t=17836)
  reports five SH3 images in the historical updater; the current validated
  SH3 02.08 set contains three independent OS windows. Other package
  variants and regional device dumps therefore remain worth checking.
- The [2019 Ftune compatibility list](https://tiplanet.org/forum/newspage.php?archive=10_2019)
  mentions SH3 2.06, but the [2017 full Graph 75/95 OS census](https://tiplanet.org/forum/viewtopic.php?f=51&t=19610)
  lists 2.00, 2.01, 2.04 and 2.08. No authenticated 02.06 full-model ROM or
  updater was found. Do not infer eligibility or nonexistence from either
  list alone. Private dumps and unindexed or unavailable regional archives
  cannot be ruled out.

New ROM bytes and updater extractions are retained outside the public repo;
only provenance, hashes, and qualification evidence are recorded here.

### Follow-up: AU 02.00 native replay

The AU 02.00 image (`406c4761ce8a`) passes strict-MMIO native language
resource import and cold readback (55,724 bytes), SYSTEM language switching,
main menu, STAT and TEST, and four-language execution of the RUN-MAT row
operations. It enters the matrix with only the observed partial coverage
marked. The corpus remains 43 distinct OS windows, now 31 matrix entries
and 12 pending. This is not full application coverage or hardware admission.
The new 02.01 RC3073 (`e0c853f074a6`) passes isolated mixed-spacing native
render tests, but its original updater image reaches OSUpdate during the
whole-machine replay; native file transfer and normal boot remain pending.

## Shared mixed-script typography (SH3 and SH4A)

All portable display-text compilers use the same Han/ASCII-letter-or-digit
boundary policy, in both directions. The encoder inserts a reserved two-byte
spacing token at each boundary and counts its two-pixel advance against the
native field width. It does not add spacing within a script, around
punctuation, or where a space already exists. Normal G1L messages, scoped
context and pixel labels, grid-Mini labels and Mini help/preview text use
this policy; the existing G1N and raw-menu bitmap catalogs have no such joins.
Special numeric/date layouts retain their existing positioning. The painter
clears both columns in the correct normal/inverse background, then advances
by two pixels. The token is accepted only in an active localized resource,
immutable context pool or verified Mini trailer. Stock entries are checked
for collisions, and user strings and inactive English remain native.
The historical fixed Roadstar package retains its original encoding so its
known installation and recovery hashes remain valid.

Local final-tree validation: 30 distinct available OS windows (12 SH3,
18 SH4A) composed with exact inverse and preserved non-OS bytes. Native
SH CPU Print probes on six images (original 02.00, GII 02.08, Slim 02.00,
legacy SH4A 02.02, modern renderer build 2015.0207.1639, and Graph 75E
02.09 archive) exercise messages, context and Mini text in normal/inverse
modes, striped-background clearing, inactive English, and unscoped raw
spacing tokens. The harness is `tools/mixed-spacing-integration.py`; these
are native CPU rendering probes, not whole-machine application replays.
Slim's generated G1L is 65,250 bytes. The remaining archived OS windows
and complete application replays are not claimed requalified by this test.
No physical writer or admission changes.

The original fx-9860G 02.00 (2009.0323.0933) and AU 02.00 (2009.0323.0941)
are different OS builds: their respective OS-window SHA-256 values are
`45d83718d835814177a109933987233527b45e951a549b7dc4c8a1a6e02522af` and
`406c4761ce8a7aab1a398523928cdb3e7827a62133b6fa6f98dea736dfd45377`.
1,775,120 of 2,359,296 bytes differ at equal offsets; this does not imply the
same proportion of functional differences. Keep separate binary targets.

### Native qualification of the additional SH4A archives

The 2011.0801.1921 02.02 archive and all seven 2015.1201 02.09 updater
builds now complete original initialization, native USB transfer of the
matching G1L/G1N files, cold restart and byte-exact native USB readback.
The original Bootcode/OS is preserved. The 02.02 pair is 55,557 bytes;
each 02.09 pair is 61,567 bytes. All eight compose with exact inverse.
The workflow uses only disposable archive prefixes and does not write a
physical device or publish firmware bytes.

    PYTHONPATH=python/src:python/tests python python/tests/portable_sh4a_archive_integration.py --emu98 /path/to/emu98-cli --archive /path/to/local-archive.bin --out /path/to/private-work

The new 02.09 builds exposed missing ordinary-state STAT heading and
marker-label bindings. Six unique local instruction signatures cover the
three observed native layouts and reuse the exact existing `StatGraph1/2/3`
and `Mark Type` translations. The selected/inverse routes are retained.
After the fix, all seven builds match the current, independently replayed
02.05 STAT golden frames, including the global mixed-script spacing rule.
Each passes the existing 60-page survey in four language states: 1,680
LCD frames and 302,400 nontranslation pixel comparisons in total. Three
French-default builds are normalized through the original English selector.
Matrix storage matches in all four states; there are no new unknown MMIO
accesses or native CPU faults compared with stock. The 02.02 archive also
passes the 16-page shared body-language suite (64 frames, unchanged flash),
with exact stock/localized frame pairs for its distinct initialized layout.

All eight move from pending into the matrix, with only the observed
application-level coverage. Corpus: 43 independent OS windows; 39 in the
matrix, four pending. Three pending SH3 updater archives still reach
OSUpdate without normal application boot; the remaining SH3 02.04 variant
was not available in this run. No additional installer/NOR or physical
write admission is claimed. The missing SH3 02.06 sample is still missing.

### Early SH4A 02.02 full language and softkey follow-up

The early 2011.0801.1921 archive now uses the shared expert-mode Mini
label in the legacy advanced-setup screen. The native argument sequence,
relocated Mini target and exact `for EXPERT` source are checked; missing,
changed or ambiguous sites remain native. The selected source literal is
used even if an identical string exists elsewhere. The existing translation
and glyphs are reused, with no change to the fixed production catalogue.
The G1L grows by 45 bytes (26,875 to 26,920); the 28,682-byte G1N is unchanged.
Native USB transfer and cold readback of both new resources pass.

On this clean 02.02 archive, the native F3 matrix entry matches the clean
02.03 route, not the previously initialized full 02.02 dump. A 76-page
four-language survey passes 304 LCD frames, 70 checkpoints with changed
softkey pixels, 44,000 semantic pixel checks, and exact stock/English
fallback. Matrix creation, writing 5, reopening, deletion, sampling units
and help scrolling are checked; saved matrix storage is byte-identical
across languages. E-CON help scrolls by exactly one eight-pixel row. No
new unknown MMIO, CPU faults or changes to bootcode/OS occur. This is a
partial application survey; it does not exercise actual sensor hardware,
all help documents, or physical installation. No additional NOR admission.

    PYTHONPATH=python/src:python/tests python python/tests/portable_legacy_archive_integration.py --emu98 /path/to/emu98-cli --staged /path/to/private-staged.bin --out /path/to/private-review

The matrix adds partial evidence for RUN-MAT, DYNA, CONICS, eACT, SYSTEM
and E-CON on this build, plus both resource classes, shared setup and help.
The corpus remains 39 of 43 collected independent OS builds; application
coverage is now 539 of 624 combinations (86.4%). This is evidence coverage,
not a count of translated strings.

## Recovered Japanese 02.04 updater (2026-12-14)

Official download: https://support.casio.jp/download.php?cid=004&pid=1090

The complete 39,094,537-byte update ZIP passed ZIP CRC validation (SHA-256
`e38599fef9dfbe804acc16249cbd57d1f394022f32484bc887093a6460b5cd17`).
The existing offline extraction tool recovered eight checksum-valid OS windows
without executing the updater. Four previously unavailable SH4A 02.04
matrix identities were recovered exactly: 33e79493b696 (RC3081),
8ec1f5766463 (RC3083), 08e81eb21a18 (RC3084), and 241bde139b19 (RC3085).
SH3 RC3073 (a5119fe0e554) was also recovered, but is not runtime-qualified here.

The complete decoded archives were retained privately. Each SH4A test uses
an exact original Boot/OS prefix and disposable initialized emulator storage,
not a user flash dump. All four completed original native USB resource
transfer and cold readback, exact inverse, and unchanged Boot/OS checks.
The original message language was English on all four. On main c4996b4,
92 application/help paths (368 four-state LCD frames), 184/184 paired
layout fields, native Chinese help scrolling, and English fallback passed.
The newly exercised eight applications per build and help are partial
matrix evidence, not complete UI or physical-device admission. No ROM or
updater binaries are committed.

## Recovered 2015.1204 and 2020.0910 SH4A help evidence (2026-12-14)

The original CASIO Russia 02.09 and Planète Casio archived 02.11 update
ZIPs were reacquired and matched the historical SHA-256 values recorded
in `sh4a-matrix.md`. Five missing archive identities were restored exactly;
the previously incomplete SD archive fixture was also rebuilt from the
original prefix. All six passed native USB language/menu resource transfer,
cold readback, exact inverse, and unchanged Boot/OS checks.

| Version | RCDATA | OS digest prefix | Native resource bytes | Help paths |
|---|---:|---|---:|---:|
| 02.09 | 3080 (SD) | 70f3667f451b | 60,803 | 6 |
| 02.09 | 3081 | 844538347c91 | 60,803 | 6 |
| 02.09 | 3083 | 030998bde10b | 60,803 | 6 |
| 02.09 | 3084 | 0b94151dd7b5 | 60,803 | 6 |
| 02.11 | 3080 | 3643db302ada | 62,591 | 6 |
| 02.11 | 3083 | e61c311119c4 | 62,591 | 6 |

The stock-language selection was normalized through the original System
menu for RC3081 and RC3084 of the 02.09 package. The initial RC3084
unlocalized replay is excluded. The final six-build survey checks the
main, sampling and converter help pages, exit to the E-CON menu, and
single-line scroll on the first two help pages, in stock English,
Chinese, inactive English and restored English. All 36 paths (144 LCD
frames), 30/30 paired layout fields (22,680 pixels), and exact English
fallback pass. The stock help page rasters match the independent English
reference; no residual Mini candidate or layout review item remains in
these paths. The E-CON3 product identifier is intentionally retained.

The help column gains partial evidence for six established matrix entries
(38/39, previously 32/39). Application coverage remains 602/624. This
does not claim all help topics are exercised or expand physical-device
admission. The unavailable early 02.02 reference OS 8f42899d8752 and the
six Roadstar application gaps remain open. Firmware and updater binaries
are retained outside the public repository.
