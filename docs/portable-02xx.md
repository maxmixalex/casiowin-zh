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
