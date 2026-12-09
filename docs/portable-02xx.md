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
