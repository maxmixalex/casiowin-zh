# SH4A GII 02.xx firmware intake and remaining source coverage

2026-12-10. This is a research inventory, not a supported firmware or release
list. No GIII/03.xx, physical NOR writer, or Emu98 changes.

## Firmware family and remaining sample inventory

The eight currently evidenced SH4A 02.xx families are 02.02, 02.03, 02.04,
02.05, 02.07, 02.09, 02.10, and 02.11. This is not proof there are no more
OEM builds or private revisions.

| Family/model | Build date from public report | Acquisition status |
| --- | --- | --- |
| 02.03 fx-9860GIIs (Singapore) | 2013-03-22 | Obtained; combined virtual build/reverse passed |
| 02.04 fx-9750GII stock | 2014-01-21 | Obtained; base renderer/reverse passed |
| 02.04 fx-9750GII stock | 2015-02-26 | Missing |
| 02.04 fx-9750GII stock | 2015-10-29 | Missing |
| 02.04 fx-9860GII | 2015-02-26 | Obtained; combined virtual build/reverse passed |
| 02.07 fx-9860GII | 2015-09-29 | Obtained; combined virtual build/reverse passed |
| 02.10 Graph 35+E CY801B | 2016-10-12 | Obtained; base renderer/reverse and main-menu binding passed |

Original Graph 35+USB/E and fx-9750GII 02.02 and 02.04-family
firmware have now been inspected separately from converted 9860 OS builds. Low-tier
models without native add-in/storage services require a separate resource
delivery and deployment investigation. fx-7400GII is a separate geometry
candidate; do not assume this 4 MiB pipeline applies.

Public evidence:
- 02.03: https://tiplanet.org/forum/newspage.php?archive=03_2014&f=51
- 02.07: https://tiplanet.org/forum/viewtopic.php?f=51&t=20624
- 02.10: https://tiplanet.org/forum/viewtopic.php?f=51&t=20319
- 02.04 later builds: https://tiplanet.org/forum/viewtopic.php?f=51&t=20061
- Archive migration discussion: https://tiplanet.org/forum/viewtopic.php?f=22&start=10&t=27387
- Archive directory identified in that discussion:
  https://bible.planet-casio.com/common/casio/os_boot_setup/fx9860_g2/os/

The initial local archive attempt failed (browser bridge offline, container
DNS unavailable). Subsequent bounded read-only research runs on GitHub Actions
accessed the historical archive successfully. See the follow-up below. Do not
distribute ROMs or substitute synthetic version headers for missing evidence.

## Reproducible read-only intake

    PYTHONPATH=python/src python -m casiowin_zh.firmware_matrix --reference owned-205.bin sample1.bin sample2.bin
    PYTHONPATH=python/src python -m casiowin_zh.firmware_matrix --compile-virtual sample1.bin

The input may be a full 4 MiB image, a 0x270000 updater payload, a 0x250000
boot/OS prefix, or the exact 0x240000 OS window. The partial forms are only
inspected by the standard CLI; a full local image
is required for the optional combined build. No image files are written.
Checks include geometry, original checksum, raw header, build stamp, model
descriptor, observed startup instruction family, native English tables,
exact same-index and uniquely moved source entries, independent resource
compilation and renderer ABI discovery. Unknown startup sequences require
manual architecture analysis. These are local structural observations, not
general CPU proof. A combined pass requires all prerequisite components,
successful virtual composition, unchanged boot/storage, and exact reversal.
If any requested combined build fails, the CLI exits nonzero. No runtime
or physical safety claim is made by this tool.

Reaudit of 25 inputs: 23 SH4A-startup inputs (3 owned images and 20 updater
compositions), 17 distinct OS windows, two independently decoded SH3
comparison samples excluded. Of the 20 SH4A updater payloads, five are
duplicated between 02.09 and 02.11. The owned two 02.02 dumps also duplicate
the OS region. RCDATA 3071-3075 are the SH3-side entries, 3080-3086 the
SH4A-side entries (02.04 ends at 3085); 3078 and 3090 are smaller updater
auxiliary payloads. Two distinct SH3 02.04 images passed the generic decoder
and have the SAME G1N/G1L table counts as SH4A 02.04. They must not be
mistaken for SH4A based on table identity or version. Not every SH3
payload has been decoded; SH3 is outside the project scope.

| Audited menu resource family | Distinct OS windows | Combined virtual build/reverse |
| --- | ---: | ---: |
| 02.02 | 1 | 1/1 |
| 02.04 | 6 | 6/6 |
| 02.05 | 1 | 1/1 |
| 02.09 | 7 | 7/7 |
| 02.11 | 2 | 2/2 |

The 02.05-family owner image has a raw 02.02.0000 header but 2015.0207.1639
build stamp and 02.05 native resource identities. Therefore the unmodified
02.05 header variant is not established by this particular ROM. The CLI
intentionally counts headers and audited resource families separately.
Hashes deduplicate OS windows, never authorize installation. A checksum-
valid sample is not necessarily stock, compatible, or safe to flash.

17/17 combined in-memory builds and inverse checks were rerun locally.
No additional runtime tests or new firmware ports are claimed by this
checkpoint. General Mini help rendering and the complete physical-device
installer remain incomplete.

## Historical archive follow-up (2026-12-10)

All eight currently evidenced 02.xx SH4A families now have real archived or
previously acquired firmware evidence. This is family coverage, not proof of
exhaustive regional/model/build coverage or release readiness. In particular,
the archive directory name `fx9860_g3` is historical and does not determine
the OS family; only the actual 02.xx headers and audited startup sequences
were accepted. No 03.xx firmware was ported.

Research runs: [initial discovery](https://github.com/maxmixalex/casiowin-zh/actions/runs/48490152201),
[02.07 archive recovery](https://github.com/maxmixalex/casiowin-zh/actions/runs/48490698386),
[02.03 and additional stock builds](https://github.com/maxmixalex/casiowin-zh/actions/runs/48490967526),
[ten-sample build/reversal regression](https://github.com/maxmixalex/casiowin-zh/actions/runs/48491430196).
The isolated research branch is `research/02xx-archive-intake`. The downloaded
firmware was inspected in runner memory; raw ROMs were not committed, emitted
as logs, or uploaded as artifacts. Archive aliases are deduplicated by OS
window digest. Partial images were padded with an erased synthetic tail
only for isolated virtual composition and inverse checks, not a device flash
image or a runtime test.

Actual sources below are relative to
`https://bible.planet-casio.com/common/casio/os_boot_setup/`.

| Source | Build stamp | G1N translated | G1L translated | Base renderer/reverse | Combined build/reverse |
| --- | --- | ---: | ---: | --- | --- |
| fx9860_g3s/os/2.03.bin | 2013.0322.1115 | 625 | 41 | pass | pass: 1502 context rules |
| fx9860_g3/os/2.07[2015.0929.1110]+boot[2011.0525.1010].bin | 2015.0929.1110 | 638 | 41 | pass | pass: 1675 context rules |
| g35e/os/2.02.bin | 2011.0801.1255 | 625 | 41 | pass | blocked: main-menu ABI |
| g35e/os/2.04.bin | 2014.0121.1635 | 633 | 41 | pass | blocked: main-menu ABI |
| g35e/os/2.05.bin | 2015.0207.1555 | 638 | 41 | pass | blocked: raw-menu copy-loop ABI |
| g35e/os/2.10.bin | 2016.1012.1142 | 638 | 41 | pass | blocked: raw-menu copy-loop ABI |
| fx9750/os/2.02.bin | 2011.0801.1251 | 625 | 41 | pass | blocked: main-menu ABI |
| fx9750/os/2.04.bin | 2014.0121.1627 | 633 | 41 | pass | blocked: main-menu ABI |
| fx9860_g3/os/2.04[2015.0226.1149]+boot[2011.0525.1010].bin | 2015.0226.1149 | 633 | 41 | pass | pass: 1526 context rules |
| g75e/os/2.05.bin | 2015.0207.1639 | 638 | 41 | pass | pass: 1695 context rules |

The final regression passed base compilation and exact inverse checks for all
10 distinct listed samples. Four combined builds passed, each with 34 raw-menu
special bitmaps, 19 grid-mini labels and integral-bound support. The older
17-window corpus remains a separate historical regression; do not add 10 to
17 without cross-corpus deduplication. For the 02.07 message format, all 41
selected native source entries match the existing audited inventory; its
PowerUSB 2.7 / 1150-entry table is now handled directly. Its renderer is
modern despite sharing soft-key resources with 02.09. In contrast, the
02.10 low-tier renderer uses the legacy ABI.

Reduced-model menu binding now reads the original bounded application count
and preserves original application metadata. Graph 35+E 02.05 has 14 bound
icons and 02.10 has 15; both pass menu binding but not the combined build.
Four earlier low-tier samples still fail a separate main-menu ABI check.
No check was removed to force those samples to pass. No application was
unlocked or added; actual on-device resource loading on low-tier models
remains an independent design problem.

Remaining: missing later fx-9750GII 02.04 builds, additional model/region
variants, the two low-tier ABI gaps, general Mini help rendering, runtime
qualification of newly acquired samples, and a safe physical-device
installer. Emu98 was not changed.


## Reduced-model hook alignment follow-up (2026-12-10)

The earlier reduced-model main-menu and raw-menu ABI blockers above are now
resolved for the six acquired low-tier images. The native main-menu header
copy loop has the same checked instructions at both SH halfword alignments.
The legacy raw-menu copy loop likewise has two alignments, with the same
displaced instructions and independently decoded RAM literal. Emit each
absolute jump through the assembler so its PC-relative literal is correctly
aligned; the native continuation remains determined by the original
displaced instruction count, not the emitted jump length. The modern raw
loop still requires its previously verified alignment.

Research runs:
[first diagnostic and header fix](https://github.com/maxmixalex/casiowin-zh/actions/runs/48506278777)
and [combined nine-image verification](https://github.com/maxmixalex/casiowin-zh/actions/runs/48506669101).
Only public archive sources were read in memory. Partial images were padded
only for virtual composition. No ROM files were committed or emitted as
artifacts. These tests are static build and exact inverse checks, not
whole-machine runtime or physical NOR qualification.

| Source model/version | Main menu labels | Context rules | Raw menu | Grid mini | Exact reverse |
| --- | ---: | ---: | ---: | ---: | --- |
| Graph 35+E 02.02 | 14/14 | 451 | 34 | 18 | pass |
| Graph 35+E 02.04 | 14/14 | 452 | 34 | 18 | pass |
| Graph 35+E 02.05 | 14/14 | 452 | 34 | 18 | pass |
| Graph 35+E 02.10 | 15/15 | 452 | 34 | 18 | pass |
| fx-9750GII 02.02 | 14/14 | 451 | 34 | 18 | pass |
| fx-9750GII 02.04 | 14/14 | 452 | 34 | 18 | pass |
| Graph 75+E 02.05 (control) | 16/16 | 1695 | 34 | 19 | pass |
| fx-9860GIIs 02.03 (control) | 16/16 | 1502 | 34 | 19 | pass |
| fx-9860GII 02.07 (control) | 16/16 | 1675 | 34 | 19 | pass |

All six low-tier icon inventories are recognized without unknown rasters.
The native application counts and launch metadata are preserved. Their
integral-bound pair is not bound; the original drawing path remains active.
Context counts are static binding counts, not proof of displayed
translations; a low-tier feature may not exist or may be unreachable, and
missing rules require semantic review. Resource delivery on devices lacking
native file or add-in services, complete context/mini/help coverage, other
regional/build variants, runtime verification and a safe physical installer
remain open. No Emu98 or physical installer source was modified.


## Release scope adjustment and portable Mini follow-up (2026-12-10)

Stock fx-9750GII-specific firmware without native Add-in support is no longer
a release target. Previously acquired stock low-tier research remains for
comparison only. Machines already running compatible 9860GII firmware
are evaluated by their actual OS capabilities, not by their original
model label. No unlock or model conversion is part of localization.
GIII/03.xx remains outside scope.

The portable Mini extension independently resolves the native wrapper,
15 call sites, exact help-source documents, and built-in sensor selectors.
It reuses the audited renderer ABI, adds the language-resource trailer,
and recompiles the pixel painter within the checked virtual allocation.
Five older E-CON help variants were reviewed against the actual old
source, including old soft-key assignments and EA-200 descriptions.
Unknown source records retain the native rendering path. No full OS
hash is an installation admission key for this virtual experiment.

The owned 02.05 ROM completed a full local portable Mini build and exact
inverse; all 118 labels, 14 help documents, 359 line records and 101
auxiliary glyphs matched the expected inventory. Eleven reachable help
documents passed 318 one-line scroll transitions and 592088 glyph-pixel
checks in unmodified Emu98 e255cc0. Seven help/preview routes preserved
the stock English LCD exactly, and virtual flash was unchanged during
replay. All 122 local Python tests ran: 121 passed and one skipped.

The four-sample archive build/reversal regression is recorded in
https://github.com/maxmixalex/casiowin-zh/actions/runs/48510977959 .

| Actual stock sample | Mini labels | Help documents | Line records | Older document variants | Exact inverse |
| --- | ---: | ---: | ---: | ---: | --- |
| fx-9860GIIs 02.03 | 55 | 14 | 354 | 5 | pass |
| fx-9860GII 02.04 (2015-02-26) | 55 | 14 | 354 | 5 | pass |
| Graph 75+E 02.05 | 118 | 14 | 359 | 0 | pass |
| fx-9860GII 02.07 | 118 | 14 | 359 | 0 | pass |

The archive tests use padded virtual copies and are not runtime tests.
The older 02.02 source documents are all identifiable (nine original
variants plus five reviewed older variants), but its general Mini
caller ABI is not yet admitted. The new portable Mini layer still needs
02.09/02.11 and other model/build regressions, independent runtime
verification beyond the owned 02.05, remaining legacy and sensor
translation coverage, portable pixel-label paths and physical installer
qualification. No Emu98 or physical installer source was changed.
