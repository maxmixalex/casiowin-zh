# SH4A GII 02.xx firmware intake and remaining source coverage

2026-12-10. This is a research inventory, not a supported firmware or release
list. No GIII/03.xx, physical NOR writer, or Emu98 changes.

## Missing actual samples

The eight currently evidenced SH4A 02.xx families are 02.02, 02.03, 02.04,
02.05, 02.07, 02.09, 02.10, and 02.11. This is not proof there are no more
OEM builds or private revisions.

| Family/model | Build date from public report | Acquisition status |
| --- | --- | --- |
| 02.03 fx-9860GIIs (Singapore) | 2013-03-22 | Historical dump reported; not obtained |
| 02.04 fx-9750GII stock | 2014-01-21 | Missing |
| 02.04 fx-9750GII stock | 2015-02-26 | Missing |
| 02.04 fx-9750GII stock | 2015-10-29 | Missing |
| 02.04 fx-9860GII | 2015-02-26 | Missing later build |
| 02.07 fx-9860GII | 2015-09-29 | Archive posting identified; not obtained |
| 02.10 Graph 35+E CY801B | 2016-10-12 | Hardware/build report identified; not obtained |

Also collect original Graph 35+USB/E, fx-9750GII 02.02 and 02.04-family
firmware, rather than counting a converted 9860 OS as stock. Low-tier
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

The external archive could not be downloaded in this run (browser bridge
offline, container DNS unavailable). No new firmware is claimed. Do not
distribute ROMs or substitute synthetic version headers for missing evidence.

## Reproducible read-only intake

    PYTHONPATH=python/src python -m casiowin_zh.firmware_matrix --reference owned-205.bin sample1.bin sample2.bin
    PYTHONPATH=python/src python -m casiowin_zh.firmware_matrix --compile-virtual sample1.bin

The input may be a full 4 MiB image, a 0x270000 updater payload, or the exact
0x240000 OS window. The last two forms are only inspected; a full local image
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
