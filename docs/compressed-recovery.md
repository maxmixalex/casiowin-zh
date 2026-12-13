# Experimental compressed recovery

This experiment keeps all original firmware bytes private. It is not linked to
ZHPORT or any physical writer and does not change device admission or the UI.
The isolated backup Add-in and RAM worker are emulator-only qualification tools.

## Storage model

* `ZHBACKUP.BIN` (`CSWSTK02`): local stock pages, deduplicated by exact equality,
  then independently encoded as raw or LZ4 blocks. Page indexes and block lengths
  support bounded random access without decompressing the entire archive.
* Forward payload (`CSWDIF02`): only forward replacement bytes, encoded as sparse
  runs or a 512-byte bitmap plus replacement bytes, whichever representation is
  smaller after optional block compression. Unchanged pages have no payload.
* Both endpoints can be reconstructed without a full expanded temporary file.
  The private `CSWOFF01` descriptor authenticates the reconstructed canonical
  legacy archive in the Python reference. The descriptor (`CSWSPL02`) binds the
  forward file, both complete OS endpoint digests, resources and sector order.
  The stock archive is authenticated by the reconstructed endpoint digests,
  not merely successful decompression. These are not signatures or device
  admission certificates.
* `ZH_PATCH.BIN`: a single device file, containing the bounded `CSWSPL02`
  descriptor immediately followed by its authenticated `CSWDIF02` payload.
  Neither is extracted into a second file. Old split-file fixtures must be
  regenerated; the unrelated legacy patch format is not accepted.

The backup generator measures the exact file size in a first pass, then emits
headers, maps and individual blocks to a bounded sink in a second pass. Input
must remain stable; insufficient sink capacity rejects before emission. Its
explicit buffers are 4096 + 2048 + 3464 bytes (about 9.38 KiB, excluding stack,
file system, code and other installer state). Reconstruction requires a 4096-byte
output page and up to 4608 bytes of delta scratch. Raw fallback avoids LZ4 block
expansion. Recovery still requires the complete original contents of every
potentially erased NOR sector, not just the bytes changed by localization.

## Local reproduction

With an existing private offline package and matching local original ROM:

```sh
PYTHONPATH=python/src python -m casiowin_zh.compressed_recovery \
    /path/to/private-package --rom /path/to/stock.bin --out /path/to/new-private-dir
cmake -S . -B build -DBUILD_TESTING=ON
cmake --build build
ctest --test-dir build --output-on-failure
PYTHONPATH=python/src python -m unittest discover -s python/tests
```

`compressed_recovery` rejects a mismatched stock OS digest and verifies exact
legacy archive reconstruction against the private plan. Output paths must be
new. Do not publish generated stock archives, firmware or ROM data. Forward
replacement payloads may also require copyright review before distribution.

The optional `emu98-compression-tests` target uses the existing external Emu98
CMake settings. Compile `installer/ram/compression_worker.cpp` with the codec
and split recovery source files as an isolated big-endian SH3/SH4A freestanding
worker, with the existing RAM worker linker script (no OS calls). Run the host
harness with worker binary, private corpus directory and matching emulator
profile. Corpus files are `stock.bin`, `host-plan.bin`, `ZHBACKUP.BIN`,
`ZH_PATCH.BIN`, `original-pages.bin`, and `localized-pages.bin`. The harness
creates the stock archive by reading virtual Flash, compares it to the Python
reference, and then decodes both endpoints. The RAM-backed sink is only a test
fixture; it is not the proposed production storage backend.

## Evidence and remaining work

2026-12-12: 14 independently identified original OS builds (8 SH3, 6 SH4A;
padded disposable virtual images, not full owned-device dumps). All 14 backups
match the reference byte for byte, and all 2,432 endpoint pages pass SH
instruction-level comparisons. No NOR program or erase, no unknown MMIO, and
Flash remains unchanged. Average combined archive size falls from 288.29 KiB
to 205.34 KiB (173.22 KiB stock + 32.12 KiB forward). Backup-generation cycle
counts range from 29,084,718 to 38,754,273 in Emu98; these are not hardware
latencies. These tests do not cover all 33 previous firmware samples.

## Native storage and compressed NOR qualification (2026-12-12)

`CSW_BUILD_BACKUP_TEST=ON` builds the harness-armed `ZHBK.G1A` for private
emulator testing only. Stage ZHBK, ZH_PATCH.BIN and the two
language resources through the native storage interface; do not stage a
stock backup. The app authenticates the original OS and forward file, then
measures and creates the fixed-size BFile allocation. Odd logical sizes are
padded with one 0xff byte. It writes bounded 1 KiB chunks, closes, reopens,
locates both files uniquely in raw storage, and authenticates both complete
OS projections. An existing complete backup is reused without writes; a
corrupt or incomplete existing file is rejected, not overwritten. Allocation
failure stops before data writes. This uses the native allocator rather than
claiming that total reported free space proves contiguous allocation.

On disposable original OS prefixes with initialized virtual storage:

| Sample | Native backup file bytes | SH Add-in completion cycles |
|---|---:|---:|
| Slim 02.00 SH3 | 172036 | 1738344211 |
| Graph 75 02.05 SH4A | 175346 | 1764063456 |
| Graph 95 02.09 SH4A | 185010 | 1780695071 |

Cold-start native file exports match the reference bytes (one padding byte
where needed) and all staged resource files. Measured Graph 75/95 filesystem
allocation overhead is 14 bytes in these clean-storage examples. On Graph 75,
a full-storage scenario (114704 free bytes) rejected allocation before any
backup bytes were written. A deliberately persisted truncated-content backup
was rejected without writes; an interruption after the first 1024 bytes of
an unclosed new backup allowed fresh generation after restart. The complete
backup was reused without additional writes. Bootcode and OS were unchanged
in all tested backup-only scenarios. Cycle counts are emulator measurements,
not a physical performance claim.

The experimental SplitSession authenticates both projections, checks unique
non-overlapping storage mappings, and snapshots the boot/OS/storage digests
before confirmation. It rejects changes after confirmation and validates all
sixteen pages before allowing a sector erase, then independently reads back
each page. Uninstallation needs no language resources. Explicit recovery
can select either endpoint, but must reject unrelated OS damage. The
isolated SH RAM worker reconstructs the requested page from compressed data
while NOR is in array mode, and does not decode/read those sources while NOR
is busy. No full expanded file is created. Projection workspace is 12800 B;
worker output + delta scratch is 8704 B, excluding stack and code. The native
backup app reuses heap space for generation and projection; this does not
prove that the full product UI and writer fit together.

The 14 private firmware samples pass timed NOR install/uninstall (2432 pages),
42 sampled interruption cases / 84 two-way recoveries, and 84 negative cases.
Additional deep sweeps on Slim 02.00 and native-backed Graph 75 02.05 pass
120 interruption cases / 240 two-way recoveries, including interrupted erase
and program with partial, unchanged and complete outcomes. These sweeps can
overlap the sampled scenarios. All full-Flash comparisons pass. Isolated
SH3/SH4A worker tests on the three native BFile-backed images pass 544 pages
(total of the three roundtrips), with exact restored full Flash. The host
harness coordinates the transaction; the full product Add-in does not yet
execute this path. The native backup binaries used earlier SH4A token
placement before switching the harness-only guard to ordinary RAM for SH3;
the final build uses ordinary RAM for both. No physical NOR admission changes.

With the pinned fxSDK and `CSW_BUILD_VIRTUAL_WORKER=ON`, the CMake targets
`csw-split-m3-worker` and `csw-split-m4-nofpu-worker` produce the isolated
workers. The external Emu98 host targets are `emu98-backup-tests` (usage shown
by running without args), `emu98-split-tests CORPUS [--deep] [NATIVE_BACKED_ROM]`
and `emu98-split-guest-tests WORKER CORPUS PROFILE [NATIVE_BACKED_ROM]`.
Corpus includes `simulation.bin` in addition to the files
above. `split-session-tests` is a synthetic CTest requiring no ROM.

## Integration boundary

This evidence supports continuing with the bounded LZ4 format rather than
spending more time on codec selection. Do not ship the experimental Add-in
or worker as an installer. Remaining work: integrate into the existing UI
and guarded RAM execution path, check end-to-end memory and timing, handle
fragmented storage safely (including two disjoint contiguous allocations
or explicit refusal), keep old archive compatibility, and qualify complete
native installation/restart/uninstallation and independent damaged-OS
recovery. Only 14 of the earlier 33 firmware samples were exercised here.
Physical qualification and copyright review of distributable forward data
remain necessary. No automatic deletion or defragmentation is introduced.

## Compressed manager integration (virtual candidate)

`CSW_BUILD_COMPRESSED_ADDIN=ON` builds `ZHCMP.G1A`, an explicitly
harness-armed SH4A-only variant of the existing manager. The ordinary checker,
legacy portable Add-in, and opt-in fixed device candidate retain their previous
write paths. SH3 backup generation and isolated SH3 compressed NOR execution
are qualified separately; SH3 does not yet have an integrated SDK RAM bridge.

For private virtual fixtures only, use the existing private package compiler,
then `python -m casiowin_zh.compressed_recovery PRIVATE --rom LOCAL_ROM --out DEVICE --device-only`.
The output contains `ZH_PATCH.BIN`, `ZH_CN.G1L`, and `ZH_MENU.G1N`, with language sizes and digests checked. Transfer these and the
matching ZHCMP Add-in; do not transfer a prebuilt `ZHBACKUP.BIN`. This is a
private developer preparation flow, not a distribution/license clearance.

The existing HOME and F1/confirmation/progress/final-verification screens are
retained. The initial integrated prototype created and validated the backup
before confirmation. The updated quick preflight instead reuses HOME's
already authenticated OS identity, reads the small descriptor, and checks
required file presence. No storage write, compression, full OS scan, or
archive validation is performed here. Cancel returns to HOME without creating
a backup. The confirmation text says that preflight, not complete backup
verification, has passed.

After a fresh F1 confirmation and virtual authorization, the manager reopens
and checks the descriptor digest. For a missing backup, it authenticates
live OS and inputs before measuring and allocating storage. An existing
backup requires no persistent preparation writes, so the separate system and
input scan is skipped; the authenticated projection below checks the live OS
and inputs instead. The existing installation/removal page displays the
applicable system scan, measurement of original pages, actual BFile-accepted
byte counts, and backup verification progress.
Normal verification counts one scan of Bootcode and storage plus the logical
OS projection (4096 KiB of live data). The projection authenticates both full
OS endpoints and identifies the exact current endpoint, so its digest is
reused. Explicit recovery additionally hashes the potentially damaged live OS
(6400 KiB total) to bind its actual bytes. There is no redundant snapshot
between projection and execution. Progress never authorizes writes; close,
mapping, endpoint/checksum, the final pre-write full Flash snapshot recheck
and final post-write integrity checks remain mandatory. BFile operations run only in the OS world; the
progress renderer runs in the ordinary gint world between calls. Exact
allocation and full-space refusal occur after confirmation and before OS
writes. No invalid existing file is overwritten or silently optimized.
There is no expanded temporary archive. Allocation precedes final mapping,
archive mapping handles close before resource readers open, and all BFile
handles close before the final live-snapshot recheck and NOR execution.

The existing manager's confirmation token is consumed before execution. The
compressed callback decodes each page in mapped heap while the NOR is in array
mode, copies the complete 4 KiB page into on-chip XYRAM, then calls an ILRAM
worker using the existing isolated stack bridge. No decoder, file operation,
external code or mapped heap read occurs during NOR busy intervals. Every
page is read back independently before progressing; final OS, boot and storage
digests are mandatory. A failure before the first worker invocation safely
returns to the rejection UI; failure after write starts retains the locked
restart warning. The legacy physical target does not link this worker.

The pinned SDK cross-link fits the 6 KiB static RAM, 4 KiB ILRAM and 16 KiB
XYRAM regions. The scratch allocation is shared across backup generation and
projection/execution, and released on cancel/failure/completion. This does not
qualify physical timing or heap high-water usage. The first native 02.05
integration run revealed resource rejection after opening five files; this
was fixed by closing archive mapping handles before opening other resources.
The corrected historical build reached the native confirmation screen with an exact
175346-byte local backup and unchanged Bootcode/OS. The revised UI below defers this
work until after confirmation.

Opt-in test target `emu98-compressed-sdk-tests` accepts a disposable initialized
USB-staged ROM, reference corpus, SDK symbol list, new output ROM, and `install`
or `uninstall`, optionally `cancel`, `reject` (quick preflight), or
`reject-after-confirm` (full preparation). It checks the actual UI mode,
virtual token, zero Flash writes before confirmation, real progress checkpoints,
native backup content, every isolated RAM handoff and page, and full final Flash equality. The host synthetic tests also reject a fragmented
logical archive and stale snapshot before the first write, and check progress
monotonicity. Native replay evidence remains distinct from isolated SH tests;
never treat this test build as a physical installation package.

Historical native manager replay on the 02.05 Graph 75 virtual image from an original
OS prefix (padded virtual storage, not a full physical ROM dump) has passed
USB staging without a stock backup, unarmed refusal, generation of the exact
175346-byte backup, F1 confirmation, 96 decoded SH page writes across six
sectors, independent readback and final whole-Flash comparison. The first
confirmation-key replay stalled without OS writes; a released key followed
by a new press after the keyboard scan settled fixed the harness timing.
The historical 02.09 Graph 95 replay produced a 185010-byte padded stock backup and
passed cancellation with the complete preflight Flash unchanged. This cancellation
behavior is superseded by the new zero-write quick preflight.
The integrated compressed mode still needs native fragmented-storage and
low-space refusal tests, full SH3 integration, independent recovery after
OS corruption, and actual hardware qualification.

In the earlier integrated build, the same installed 02.05 Flash was cold-started in a fresh emulator instance.
The manager identified the localized OS, rejected unarmed execution, reused
the existing backup with zero backup allocation/writes, and restored 96
pages with final verification. The complete 4 MiB image after uninstallation
matches the first confirmation checkpoint exactly, including Bootcode and
storage; a further 25 million-cycle cold boot has no CPU exceptions or
illegal instructions. This is a continuous emulator-only lifecycle, not a
physical qualification. Eight host CTest groups and 155 Python tests (21
skipped) passed; all seven G1A cross-build targets and Clang-format 18.1.8
passed. Ruff/Mypy were not run. The virtual Add-in uses 2880 bytes of static
RAM, 464 bytes of ILRAM and 5152 bytes of XYRAM; shared heap scratch is
12800 bytes, excluding other allocator/stack usage.

### Quick preflight and post-confirmation progress

The updated 02.05 Graph 75 virtual replay reaches confirmation in 451699
simulated cycles after HOME (431114 cycles for uninstall). HOME itself still
performs the initial full OS authentication. Cancellation preserves the entire
4 MiB preflight image, without creating a backup. After confirmation the actual
LCD shows the OS scan, measurement, backup write, and verification stages. The
native backup is 175346 bytes; all 96 pages are written and independently read
back. A fresh emulator instance cold-starts the installed image, reuses the
backup without allocating or writing a new one, restores all 96 pages, and
produces the exact pre-OS-write backup checkpoint image. A corrupted delta passes
quick file-presence preflight but is refused during confirmed preparation with
the entire Flash unchanged. Initial harness timing was corrected by using the
existing virtual authorization sequence; no write gate is relaxed. The seven
G1A targets, eight CTest groups, 155 Python tests (21 skipped), and Clang-format
18.1.8 pass. The new build has 2976 bytes of static RAM, 464 bytes of ILRAM,
5152 bytes of XYRAM, and 12800 bytes of shared heap scratch (not total peak RAM).
Physical admission and the outstanding integration tests remain unchanged.


## Device file retention and SD boundary

The compressed candidate now takes exactly four device input files: ZHCMP.G1A,
ZH_PATCH.BIN, ZH_CN.G1L and ZH_MENU.G1N. The device creates ZHBACKUP.BIN
locally; the name deliberately fits native 8.3 paths (ZH_BACKUP has nine
characters before the extension). The descriptor and forward payload occupy
the same number of logical bytes as before; one separate filesystem entry
is eliminated. No change to the old physical candidate's format or admission.

After a verified successful install and cold restart, keep both language
files in their original locations while using localization. The manager,
matching combined patch and exact local backup are maintenance inputs, not
active language resources. They may be copied to the computer or SD and then
removed from internal storage, if the copies are verified and kept intact.
The current manager looks in the internal storage root: copy the three files
back there before maintenance; switch to English before uninstall. Do not
delete or relocate inputs during installation/removal, after a failed write,
or before the required restart. Retain a separate off-device original ROM
backup during testing.

Direct creation and use of a recovery archive on SD is not qualified by this
change. The present NOR session requires unique immutable contiguous maps in
internal Flash and forbids native BFile calls once OS writing begins. SD
capacity alone does not establish this property. A future selectable SD
backend must establish card presence/writability, actual allocation capacity,
durable close/reopen verification, and a bounded read path independent of the
partially rewritten OS; qualify card removal and power cuts without allowing
unsafe fallback. No SD option is exposed until that path is safe. Merely
copying a completed backup to SD is supported as an off-device retention
workflow, not direct SD-backed installation/recovery.
