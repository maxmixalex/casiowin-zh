# Build and localization guide

## Source layout

- `python/src/casiowin_zh/data/locale/zh-CN/`: source locale catalog.
- `menus.tsv`: native menu ID, original label and translated one- or two-character label.
- `messages.json`: message ID to translation. The target profile selects audited message IDs.
- `context.tsv`: caller, fixed-field coordinates, source match pattern and translation;
  optional secondary field. Match patterns and coordinates are target-specific.
- `glyphs.json`: character, assigned native code (or null for menu-only), scope and
  eight rows of MSB-first source glyph bits. Each glyph has a 7x7 visible raster.
  Context-only codes are never used in the general message resource.
- `help-text.json`: audited E-CON3 label and scrolling-help translations. The
  compiler derives their 7x7 rasters directly from `glyphs.json`.
- `main-menu.json`: main menu header, sixteen application labels and selection labels.
- `data/targets/roadstar-02050201.json`: audited ROM identity, target ranges and
  active native message IDs. Renderer address constants and slot limits are tied to this target.
- `catalog.py`, `bitmap.py`, `native.py`, `renderer.py`, `assembler.py`, `build.py`:
  validation, rendering, native resource packing, and target-specific code generation.
- `data/targets/roadstar-installer.json`: audited resource fingerprints and
  installer geometry. CMake generates the corresponding C++ constants from this file.
- `packet.py`: locally builds a reversible, digest-checked patch.
- `installer/`: C++20 shared validation and sector preparation, host-only image rehearsal and fxSDK Add-in.

## Editing translations

Copy the locale directory and edit the source files, not a generated G1N/G1L or
firmware patch. Existing glyphs can be reused; new glyphs require a reviewed bitmap
and, where needed, a validated target-specific code assignment. The compiler checks
field width, native bitmap bounds, code scope and overlay allocation. It does not
prove the semantic correctness of a new translation or code allocation.

```sh
poetry run casiowin-zh /path/to/rom.bin --catalog /path/to/locale \
  --preview --out local/preview
```

This generates editable-catalog resources and `preview-overlay.json` for offline
simulation. The manifest is marked preview-only. The installer rejects anything
other than the exact audited resource hashes; modified previews cannot be used to
build a NOR-writing installer. Do not bypass this check to test translations.

## Installer build and validation

The audited build generates a `ZH_PATCH.BIN` packet from the user's ROM. It
contains a versioned header, range count, and ordered offset/length records with
the original and replacement bytes. The packet is local-only. The exact audited
ROM identity, resource digests, non-overlapping range bounds and projected
firmware digest must all match before the transaction is accepted. The C++ checker
shares the same profile as the compiler.

The host command `casiowin-installer check` validates the files. `apply` and
`undo` operate on a disposable image and model NOR bit transitions and sector
erase requirements, checking the final firmware and every untouched sector.
These commands never access a physical device and are not a power-loss simulation.
Use the separate virtual NOR recovery tests below to exercise simulated interruptions.

The fxSDK Add-in `ZHCHK.G1A` is a read-only checker, compiled by SuperH GCC and
packaged using the SDK's `GenerateG1A` / `fxgxa`. It calls BFile in the OS world.
F3 also allocates a reusable 4 KiB buffer and streams every complete target sector, using the same planner as the host rehearsal. Allocation failure, changed source bytes, invalid ranges and I/O errors reject the plan. F4 verifies the compact recovery archive and its unique raw storage mapping without
retaining a physical address after returning to the UI. Missing, fragmented or
ambiguous sources are rejected. It contains no ROM-writing backend. Do not attempt physical flashing with an
image created by this project.

```sh
export CASIOWIN_TEST_ROM=/path/to/rom.bin
poetry run poe check
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
ctest --test-dir build -C Release --output-on-failure
fxsdk build-fx
```

Public CI requires no original ROM or generated resources. The host C++ sources
are checked by clang-format and clang-tidy; the calculator adapter is separately
compiled using the actual SDK toolchain and checked for warnings. On Windows
with a multi-config CMake generator the executable may be under `build/Release/`.

## Opt-in Emu98 downstream regression

Use the standalone Emu98 CLI (verified core baseline `7bdf990`) with the same
locally owned ROM and the optimized SDK build. This test stages the Add-in and
resources and a locally generated compact archive through CASIOWIN file services
and virtual USB. It executes F2, both directions of F3 and F4 on stock, localized
and deliberately corrupted virtual images, checks exact LCD frame digests,
exercises calculation and language selection, and compares full flash images
before and after preflight and offline undo. It never writes to a physical
calculator. The temporary working directory is deleted when the test exits.

```sh
poetry run python python/tests/emu98_integration.py \
  --emu98 /path/to/emu98-cli \
  --installer build/casiowin-installer \
  --rom /path/to/owned-rom.bin \
  --addin build-fx/ZHCHK.G1A
```

Add `--compact-only` to run just the F4 matrix and offline apply/undo checks.
The stock ROM must have no conflicting files in storage and enough free space
for the compact archive. The replay depends on
Emu98's deterministic Roadstar keyboard, Bfile, USB and timed NOR implementation;
new emulator builds can require reviewed replay updates. ROM files, generated
localization payloads and virtual flash images remain local, not public CI inputs.


## SH3 downstream boot regression

Emulator hardware and CPU behavior belong to Emu98, not CASIOWIN zh-CN.
Do not develop new emulator forks or hardware workarounds in this repository.
The historical `tools/emu98-*.patch` and staging adapter remain frozen for
reproducibility of older evidence. The isolated SH3 renderer fixture is a
localization test using Emu98's external CPU executor; keep it until equivalent
native UI and negative-path coverage is available in the whole-machine CLI.

With Emu98 commit `b6c3c1b549fcb65153f9912dac702290731bdde5` from
`codex/desktop-workspace`, build the unmodified external CLI and run:

```sh
PYTHONPATH=python/src python python/tests/sh3_emu98_boot_integration.py \
  --emu98 /path/to/emu98-cli --rom /path/to/classic-2.00.bin \
  --model fx-sh3-boot-experimental
PYTHONPATH=python/src python python/tests/sh3_emu98_boot_integration.py \
  --emu98 /path/to/emu98-cli --rom /path/to/slim-2.00.bin \
  --model fx-sh3-slim-experimental
```

Only supply locally obtained 0x250000-byte OS archive prefixes without user
storage. The test pads erased storage on a disposable copy, checks the original
OS checksum, composes the full portable localization patch and verifies its
exact inverse. Native key replay compares four stock and ported English LCD
checkpoints including MAIN MENU and RUN-MAT `2+3=5`. Both 02.00 samples pass:
four cold boots, sixteen exact LCD comparisons, no illegal instructions,
exceptions or unknown MMIO, and unchanged flash during each replay. These are
English fallback/boot checks, not native Chinese language selection. SH7355
GII still has an upstream USB initialization blocker; SH3 native language
resource import and physical installation remain unqualified. A failing
emulator hardware test must be investigated upstream rather than bypassed.

## Virtual NOR recovery and RAM execution

The `backup` command creates a private recovery archive containing both full
versions of each affected sector. Its immutable layout comes from the target
profile. `recover-stock` and `recover-localized` validate both projected firmware
SHA-256 fingerprints before writing a new offline image, even if an affected
sector is partially programmed or erased. They preserve the input's current
storage area. The CLI reads back the saved output. This is not physical device
recovery; the archive must remain on the host and is not a distributed asset.

With a separately built Emu98 core, configure the optional tests as follows.
The virtual worker is a freestanding C++ target that is deliberately excluded
from normal SDK builds and is never linked into `ZHCHK.G1A`.

```sh
fxsdk build-fx -c -DCSW_BUILD_VIRTUAL_WORKER=ON
fxsdk build-fx
cmake -S . -B build-recovery -DCMAKE_BUILD_TYPE=Release \
  -DCSW_EMU98_INCLUDE=/path/to/emu98/include \
  -DCSW_EMU98_CORE=/path/to/emu98/build/libemu98_core.a \
  -DCSW_TEST_RAM_WORKER="$PWD/build-fx/csw-ram-worker.bin" \
  -DCSW_TEST_ROM=/path/to/owned-rom.bin \
  -DCSW_TEST_RESOURCES="$PWD/local/zh-cn"
cmake --build build-recovery --config Release
ctest --test-dir build-recovery -C Release --output-on-failure
```

Omit `CSW_TEST_ROM` and `CSW_TEST_RESOURCES` for synthetic-only guest testing.
The owned-ROM tests use the exact same verified target and locally built resources.
The host recovery test drives Emu98's timed NOR model directly, while the guest
RAM test loads the SDK-built worker into isolated guest RAM, checks execution
bounds, and inspects NOR state, complete image equality and interruption recovery.
Neither test starts a real device or uses physical hardware access. A guest RAM
worker does not establish a usable physical RAM allocation, interrupt/cache
configuration or recovery path after actual power loss. Public CI uses only
synthetic data and the pinned external Emu98 source, never the original ROM.


### Compact storage source

`casiowin-installer compact ROM ARCHIVE NEW_DIRECTORY` verifies both projected
firmware hashes and creates `ZH_PAGE.BIN`. The format uses a fixed 4 KiB header,
160 logical 4 KiB page indices, and a bounded array of unique pages. The canonical
recovery stream is reconstructed on demand without allocating the full archive.
For the audited baseline, there are 83 distinct pages (344,064 bytes including the
header). Keep both private and preserve the full archive off-device.

The F4 checker opens the compact file via the original filesystem, verifies both
firmware endpoints, then compares the entire file against a unique contiguous raw
storage copy. It does not assume a fixed physical address, parse undocumented
filesystem metadata, or persist addresses across calls. Fragmented, corrupt or
ambiguous copies fail closed. A successful check is not authorization to program
physical Flash.

For virtual testing only, a guest RAM worker can use validated storage page
offsets rather than a 64 KiB sector buffer. All control data is in RAM. A virtual
NOR command must complete before the next source word is read. The optional
`CSW_TEST_COMPACT` CMake input requires `CSW_TEST_ROM` to be an emulator Flash copy
containing the matching compact archive staged through native file services.
The test verifies every mapped source byte and both full firmware transitions,
including interruption recovery and preservation of the current storage area.
The worker remains excluded from the calculator Add-in.


### Native SDK RAM handoff (virtual integration)

F5 uses an ephemeral `RuntimePlan`: validate the locale packet and both firmware
endpoints, locate the exact compact archive through BFile, construct the five
sector source maps, and close every file. After the world switch, verify the
live firmware and raw archive again. The read-only on-chip routine uses SDK
ILRAM code, XYRAM control data and a dedicated 1 KiB stack; the trampoline
restores SR, SP, PR and the SDK caller context. No mapping survives return to
the UI. F5 is not authorization to write physical NOR.

An optional **virtual test-only** Add-in builds the same worker into ILRAM. It
has a RAM-only arming token, initialized to zero and consumed before preparation;
there is no ordinary UI or file option to arm it. This is a test harness gate,
not proof of a hardware identity. Do not install or run `ZHVM.G1A` on real
hardware. The default `ZHCHK.G1A` does not link any NOR writer.

```sh
fxsdk build-fx -c -DCSW_BUILD_VIRTUAL_WORKER=ON -DCSW_BUILD_VIRTUAL_ADDIN=ON
fxsdk build-fx
sh-elf-nm -n build-fx/zhvm > build-fx/zhvm-symbols.txt
# Build the optional Emu98-linked tests as above; generate ZH_PAGE.BIN locally
# and place it alongside the audited locale files and patch.
./build-recovery/emu98-sdk-tests /path/to/owned-rom.bin local/zh-cn \
    build-fx/ZHVM.G1A build-fx/zhvm-symbols.txt
```

The test stages files using the native filesystem and virtual USB, exercises
the unarmed rejection path, observes the actual RAM bridge from the emulator,
checks caller register/stack restoration and verifies complete virtual flash
after each sector and after a cold restart in both directions. No physical
USB connection is involved. Cache behavior, physical NOR identification and
actual power-loss recovery are not certified by this test.

## Product installer candidate

The opt-in `CSW_BUILD_INSTALLER_CANDIDATE` target compiles `ZHINST.G1A`; it
is deliberately excluded from the default build and public binary artifacts.
It is a physical-device candidate, **not hardware-certified**. The old narrow
Macronix x16 bottom-boot policy is retained (CFI geometry, manufacturer/device
identity, per-sector protection, watchdog inactive); an uncached firmware
fingerprint guards return from identification mode. Actual Cache, watchdog,
NOR timing and recovery behavior must still be established on hardware.
The harness-only `ZHUI.G1A` exercises the same UI and compact-only plan without
opening physical devices. Use the existing `emu98-sdk-tests` command with
`ZHUI.G1A` and `zhui-symbols.txt` to exercise explicit confirmation, cancellation
and the full virtual install/uninstall round trip.

The `package` command requires a local audited stock ROM, complete compiler
outputs and an SDK-built Add-in. It creates a new directory with `device/`
containing the G1A, G1L, G1N, and compact archive; `backup/` contains stock.bin
and recovery.bin. Every output file is read back before success is reported.
The compact-only device plan verifies both firmware endpoints and resource
hashes before use, and maps only the matching storage copy. No separate patch
file is required on-device. Physical use is not a certified operation.

## Localized setup regression

Run the read-only host/emulator setup regression with the same owned stock ROM
and the rebuilt host installer. No G1A is needed:

```sh
poetry run python python/tests/setup_integration.py \
  --emu98 /path/to/emu98-cli --installer build/casiowin-installer \
  --rom /path/to/rom.bin
```

The 882 LCD-frame checks cover statistical inference and distribution fields,
financial and graph settings, equation solver labels and results, matrix/vector
A-Z and Ans states, option selection, and all ten digits in both Fix and Sci display modes, in selected and
unselected rows. The test stages native language files, rehearses the OS
overlay on a virtual copy, verifies full-image restoration, and never writes
the supplied ROM.

### Compact locale records

Context record v6 retains v5's 12-byte records with 16-bit offsets into the shared text
pool (zero is reserved for an absent second field). The sorted caller directory
uses eight-byte entries (caller, begin byte offset, exclusive end byte offset)
in the verified blank slot at 0x226000. Each caller retains its original
match precedence; interning exact byte substrings does not change that order.
The native scan is bounded to the selected caller range. Glyph record v3 retains ten-byte records: a
16-bit code, seven bitmap rows, and a scope flag in the blank eighth row. The
renderer masks that flag before drawing. The fixed slots permit 1,172 physical records, 511 caller groups,
and 560 coded glyphs across two independently terminated banks. The pool's
limit is 20 KiB within the existing sector; generated bytes must still match
blank stock ROM space and the audited target fingerprint. The current pool
uses 17,371 bytes, including pixel labels, within the verified blank reservation in the same NOR sector.
The previous 106 frames were checked against a compact-format-only build
before adding the new statistical translations; the extended suite covers
all 41 statistical headings and their submenus, dynamic graph, spreadsheet,
recurrence and table settings, list-file selection, and memory backup dialogs.
Context-only glyph codes may also use unused E6xx slots in the catalog; they
remain restricted to the immutable text pool by the native renderer. Native
list object names (e.g. List26) and the backup medium key numbers are preserved.
The context matcher also supports byte `03` as exactly one ASCII uppercase
letter (A-Z), distinct from the digit/space wildcard `01` and prefix terminator
`02`. It folds 52 matrix rows into two and reuses the same mechanism for vector
rows. `Ans` has separate exact rules; variable names and actual dimensions are
not rewritten. The common storage-list renderer intentionally preserves native
file/category names to prevent renaming user data in the UI.

`pixel-labels.tsv` describes exact pixel-print caller, position, source bytes,
translation and left/right alignment. The narrow native entry trampoline reproduces the six displaced
callee-save pushes and uses the original print body. It substitutes text only
when the Chinese language guard, caller, coordinates, mode and full source label
match. New code and table are in the verified blank region of the existing
localization sector. No additional erase sector is used. The test matrix covers
solver bounds, result, and unchanged arithmetic and matrix states.
Actual device writes are not covered by these host/emulator checks.

### Menu typography and label alignment

Open menu frames use compact six-row glyphs derived from the catalog and reserve one blank row below the solid top border and a blank column beside the left border. Filled (inverse) menu icons retain all seven glyph rows and may touch the bottom edge; the solid top, side padding and bevel remain protected. Only the narrow steep bevel requires horizontal glyph compression. All 638 translated native icons are checked when an owned ROM is supplied. The regression for 全删 checks every pixel of both seven-row glyphs. The pixel-label records remain 16 bytes and distinguish match coordinates from aligned draw coordinates; right-aligned solver labels keep the original punctuation and numeric positions. The matrix/vector switch is translated as 切换, and native inserted command tokens remain unchanged. The eight added LCD checks cover both switch directions and the four matrix/vector operation menus, including Identity and Dim token insertion.

### Spreadsheet, file transfer and reset dialogs

The contextual catalog now covers spreadsheet sequence fields, nine statistical graph types, calculation and graph settings, cell navigation, and store/recall dialogs. Matchers are restricted to the audited callers and field boundaries. Formula values, cell ranges, user file/folder names, variable names and native confirmation keys remain unchanged. Additional dialogs include eActivity folders, program rename/search, LINK transmission, and eight SYSTEM reset/format confirmation screens. Reset and formatting tests reach the confirmation screen without confirming the destructive action. The 83 new replay scenarios include a sequence fill producing 1, 2, 3. All 304 previous LCD goldens remain unchanged. The glyphs 当 and 首 are hand-authored seven-row bitmaps; the latter is menu-only. The previous v4 table reached 945 of its 959 available records; v5 has replaced that format with caller-indexed records. The existing five-sector erase scope remains unchanged. These are emulator and host-image checks, not real-device validation.

### Caller-indexed context records and deep application coverage

A format-only v5 image passed all 387 prior LCD goldens, including full-image
uninstall restoration. At the 945-rule baseline, the rule table drops from
15,136 to 11,352 bytes, plus a 1,816-byte caller directory. The directory is
compiled deterministically, checked independently for overflow, and bounded by
each caller's exclusive end offset. The new directory is within the same
verified NOR sector; the installer profile covers the exact additional range.

The expanded catalog contains 1,037 context rules, 277 callers, 601 menu
labels, and ten exact pixel labels. All thirteen command-catalog categories
are tested in selected and unselected states; command tokens remain native.
List sorting, graph and view-window memory, coordinate input, scaling factors,
statistical regression headings, finance results, password and character
selection dialogs are covered by 56 new replay cases. Higher math-expression
layouts use additional exact solver pixel-label matches. Coefficients,
formulas, numeric fields, variable identifiers and file names remain native.
The recurrence initial-value label is the only intentional change to the
previous 387 LCD baselines. The remaining budget is 242 context rules,
234 caller groups, 12 coded glyphs, and 5,888 bytes of shared text pool.


### Dual glyph banks and additional application dialogs

Glyph record v3 retains the seven visible rows and the context-only scope flag.
The 4 KiB primary slot holds up to 408 glyphs; the verified blank 1.5 KiB
extension at 0x224A00 holds up to 152 more. Each bank has its own zero sentinel.
The renderer checks the second bank only after reaching the first sentinel.
The format-only build retained all 443 previous LCD frames and restored the
entire original staged image on uninstall. The final catalog contains 403 coded
characters, 1,072 context rules in 305 caller groups, and 666 menu labels.
There are 40 additional replay frames covering date input, dynamic graph
settings, memory copy/delete/search, program control and text search menus, and
recurrence/table deletion confirmations. Existing native program tokens,
variable names, dates, formula values, and file identifiers remain native.
The two changed previous frames are intentional (finance menus and statistics
result labels). The opt-in setup integration additionally relocates 152 real
coded glyphs into the extension bank in a disposable emulator-only image and
checks 20 representative frames against the normal build. The production
catalog still fits in the primary bank. The remaining capacity is 207 rules,
206 caller groups, 157 coded glyphs, and 5,298 shared-text bytes. The erase
scope remains five sectors. No physical-device flash safety is inferred.


### Date fields and native BASIC command spelling

The weekday matcher is restricted to the two audited date rendering callers,
the four native row prefixes, the date field layout and the seven exact weekday
abbreviations. It changes only the three original weekday cells. The two
Chinese glyphs occupy 16 of the available 18 pixels, leaving every date digit,
separator and parenthesis untouched. All seven weekdays are tested in both date
rows and both selection states. The date entry subtitles erase the complete
source label including its ellipsis and share a right-aligned position. The
period-result label preserves the original equals and numeric result; the two
lines of the memory deletion prompt are centered within the existing frame.

Dedicated program command menu IDs are excluded from the localized catalog
and checked against the original ROM at build test time. The compiler rejects
translations for these IDs. This restores 28 previously translated native
command labels, including If/Then/Else/IEnd and loop, jump, and I/O commands.
Navigation categories remain localized, as do shared mathematical object
labels such as Mat and Vct. Actual inserted tokens remain byte-compatible.
The date-feedback baseline included 638 menus, 1,101 context rules, 307 caller groups,
405 coded glyphs, and ten pixel label rules. Of the prior 483 LCD goldens, 471
are unchanged and twelve have reviewed changes. Forty-five new cases cover
weekday selection, date entry, date arithmetic, leap-day input and native
program menus/tokens. All five original erase sectors are unchanged.


### Shared caller groups and data acquisition

The compiler now interns identical ordered context groups and aligned complete
subranges of already stored groups. The caller directory still limits every
native lookup to its own exact sequence of records, including precedence. No
new renderer format or instruction changes are needed. Round-trip tests check
each caller's reconstructed rule order, aligned bounds, shared subranges,
non-equivalent orders and physical capacity.

The 1,346 logical rules compile to 931 physical records (11,184 bytes including
the terminator), rather than 16,164 bytes without sharing. This leaves 348
physical records and 178 caller entries available. The 453 coded glyphs use
408 primary and 45 extension records; 107 glyph slots remain. The combined
text pool occupies 18,621 of 20,480 bytes. The five erase sectors are unchanged.

E-CON3 coverage includes channel, sampling, trigger, graph and custom probe
settings, seven sampling modes, built-in sensor lists, setup and data lists,
and configuration dialogs. The regression traverses all 62 entries of the
three manufacturer lists (43 distinct sensor types) and four acceleration
subtypes. Manufacturer names, identifiers, user-assigned probe names,
measurement values and units remain native. At this baseline, small-font help and preflight
checklist text and some E-CON3 dynamic softkeys were not yet localized.
The bond calculator's separate date rendering path is now covered for every
weekday in both rows and selection states, preserving date digits and
punctuation. The additional 133 replay frames include 29 bond-date frames
and 62 sensor-list frames. All 528 prior LCD goldens remain byte-identical.
These checks use an owned ROM in Emu98, not physical sensor hardware.

### Chinese financial dates and independent E-CON3 menus

The audited date rules identify 42 exact caller/prefix/weekday combinations.
The high bit of the first-field start byte selects a display-only date layout.
The native row is rendered first; the helper validates all eight date digits,
then renders the original year, month and day in `YYYY年MM月DD日(周X)` order.
It retains the native four-character prefix, highlight, punctuation and cursor,
uses a bounded ASCII stack buffer for digits and immutable context-pool Chinese
labels, and does not modify the source string or the date entry/calculation code.
Invalid or incomplete digit fields retain the stock rendering. Date input still
follows the original month/day/year prompts.

E-CON3 copies some 24-byte soft-key icons directly from the OS, independently of
G1N. `raw-menus.tsv` maps 34 audited stock icon offsets to translated labels.
The copy hook checks exact source pointers and the existing Chinese locale guard;
it leaves brand names, technical symbols, native BASIC command labels, and all
unlisted pointers unchanged. Each bitmap uses the same padded-frame renderer as
G1N. The original E-CON3 resource sectors are not modified. The new code and
bitmap records occupy previously blank bytes of the already audited localization
sector; the physical rule capacity is now 1,172, of which 957 are used. The date
helper occupies the unused upper half of the original pixel-painter slot. There
are 1,372 logical rules, 333 caller groups, 453 coded glyphs and 18,852 shared
text bytes. The five-sector erase scope is unchanged.

New exact channel-value rules cover Voltage, Temperature, Optical, Barometer
and Sound wave ahead of the generic field rules. They change display text only;
custom names that do not exactly match these strings remain native. The twelve
new LCD scenarios cover channel 2/3 selection, actual sensor changes, both sample
menu pages and the E-CON3 main/advanced menus. The 661-frame baseline comparison
found 99 expected changes confined to date or E-CON3 screens, and 562 identical
frames. An isolated Emu98 native-copy harness checked all 34 translated pointers
in three slots in Chinese and inactive-language modes, plus 18 unlisted-pointer
calls, for a total of 222 successful comparisons. These checks do not establish
physical-device safety or verify real external sensors.


### E-CON3 scrolling help and auxiliary language resources

The native message offset table is preserved. `ZH_CN.G1L` appends an aligned
`ZHM5` auxiliary trailer (8,908 bytes including alignment padding). The full
file is 30,426 bytes. The compiler verifies the native table round trip and
exact trailer; the normal reader rejects unexpected trailing bytes. The
installer binds the resource length and digest.

`help-text.json` specifies 118 audited mini-print label entries and fourteen
native help documents by offset and source SHA-256. The native viewer splits
on pipes or every 30 source bytes; the compiler preserves the source line
boundaries, order and navigation. The final padded-row call matches a terminal
record (0xffff), since the native viewer reuses its byte-index register for
padding. Sixteen model-name lines remain native. The shim validates the active
locale, trailer header, native caller/document pair, bounded line and text
offsets and NUL termination. Other native mini-print calls use the original
path. Old ZHM1/ZHM2/ZHM3/ZHM4 resources do not activate the new translation path.

All translated help and checklist text uses unscaled 7x7 Fusion Pixel glyphs
from the shared catalog, with the same eight-pixel CJK advance and native
six-pixel ASCII advance as normal body text. The independently maintained
small-font catalog and six-pixel CJK drawing branch have been removed. The
104 auxiliary glyph records cover only the help-exclusive characters that
cannot be encoded into ordinary messages or context strings. The other 272
auxiliary characters reuse the existing two firmware glyph banks after the
verified trailer and text-pointer checks; no bitmap is duplicated. The
separate help-only bank preserves pointer scope without consuming body slots. The compiler checks each mixed-width line
and label against the 128-pixel LCD. The expert-mode label is right-aligned.

The help viewer retains eight rows of eight pixels with a one-pixel separator.
On the ninth content row, the shim returns to the key loop before the native
end-of-document flag is set, so DOWN still reaches the final line. Native
padding retains its EOF state. Original model-name lines use the new row
coordinates without changing their text. All ranges remain in the existing
five NOR erase sectors. The body glyph tables, G1N menu resource, context
pool and G1L file length are unchanged by the font unification.

The 717-frame baseline comparison changes only 28 help viewports and five
expert/checklist frames (684 identical). The full scroll check traverses all
11 help documents reachable in the emulator, checks 318 DOWN transitions and
592,088 exact CJK raster pixels, row gaps, stable EOF and return to the top.
The remaining three hardware-dependent documents are compiler-validated, not
interactively traversed. No real-device installation or sensor collection has
been verified.

### eActivity editor dialogs

Six exact contextual rules translate Delete Line?, Total Data Size, Free Bytes,
the two Bytes units and the EXIT instruction. Both byte-unit rules start at
cell 12, leaving the independently rendered numeric fields intact. The 1,378
logical rules now occupy 961 physical records in 339 caller groups; the
combined context text allocation uses 18,982 of 20,480 bytes. No new glyphs,
language resources, menu bitmaps or NOR erase sectors are required.
Five new opt-in LCD goldens cover deletion confirmation and cancellation,
capacity with and without content, and return from the capacity dialog. All
five were replayed against the preceding and updated build; only the three
translated dialog frames changed. Eleven existing targeted LCD goldens also
matched. All 717 baseline frames were subsequently replayed during font unification.


### Recurrence and sensor chooser audit

The recurrence editor uses different callers from the TABLE formula deletion
confirmation. Three exact rules reuse the existing TABLE translations and
preserve F1 confirmation and F6 cancellation. Four new LCD goldens cover the
empty editor, confirmation with a populated formula, cancellation retaining
that formula, and deletion of the formula.

Six further exact rules translate the E-CON3 temperature and barometer
sub-dialog titles and the pressure-unit names in both selection states.
Standard unit symbols (atm, mbar, in.Hg, mm.Hg) and sensor model identifiers
remain recognizable; no data values or sensor-selection behavior are changed.
Five new LCD goldens cover the CASIO/CMA temperature-unit choosers and the
Vernier pressure chooser in three selection states. These are emulator
navigation tests, not external sensor communication tests.

The combined locale contains 1,387 logical context rules, 965 physical
records and 342 caller groups. The combined context text allocation uses
19,036 of 20,480 bytes. The 717 font-unified LCD baseline frames remain
pixel-identical, and nine new frames bring the setup regression to 726.


### Picture memory and file-operation audit

Seven exact rules translate the picture-memory store, recall, and background
selection dialogs. Both native numeric prompts retain their original input
field and 1–20 range; Pict1 and other native object identifiers are unchanged.
The existing menu-only Fusion Pixel glyph for 片 is promoted to a context-only
code (E670), without changing its bitmap or either language resource. Two rules
translate the program delete-all confirmation; another translates the filename
prompt for a main-memory-to-storage copy. Actual user names remain untouched.

Seventeen new LCD goldens cover picture selection, entry, invalid input,
cancellation, storage and recall, program deletion confirmation/cancellation,
and filename entry/cancellation. Saving a parabola, drawing a different line,
and recalling the saved image verifies actual graph overlay behavior. The
preceding and updated localization overlay results are pixel-identical. The complete
743-frame inventory includes 724 unchanged prior frames and two expected
translations of the background chooser. The eleven reachable help documents
retain all 318 scroll transitions. Combined context text uses 19,170 of
20,480 bytes, with 1,397 logical rules in 972 records and 350 caller groups.
The existing five-sector erase scope and complete virtual image restoration
remain verified. These are emulator tests, not hardware installation tests.


### E-CON3 configuration and storage dialog audit

Six additional exact native mini-print entries localize the current/saved
configuration preview headers and four fixed field labels. All six use the
shared full-size Fusion Pixel catalog, without changing the right-hand values,
user names or numeric sampling fields. The right-hand value region was compared
pixel for pixel in four preview scenarios. Thirteen additional contextual rules
cover saved configuration deletion, loading and overwrite prompts, probe
parameter input titles, spreadsheet clear-all confirmation and memory errors
(Invalid Type and No Data). The existing glyphs 覆 and 盖 are promoted from
help-only to context scope; their source bitmaps are unchanged. Calibration
prompts and dynamic preview values still need further work; the sensor-free
calibration trace does not establish a complete translated calibration screen.

The locale now contains 1,410 logical contextual rules, 985 physical records,
357 caller groups, 456 coded body glyphs and 104 help-only glyphs. The combined
context text allocation is 19,470 of 20,480 bytes. G1L grows by 136 bytes to
30,889 bytes; G1N, the five-sector erase scope and the shared font source are
unchanged. Twenty-one new LCD goldens bring the setup replay to 764 frames.
Of the previous 743 frames, 733 are identical; the ten storage-related
changes are limited to available-capacity numbers due to the G1L growth.
All eleven emulator-accessible help documents retain their 318 scroll
transitions. These results do not constitute real-device or sensor validation.


### Configuration preview decorations and built-in sensor identity

Both preview headers retain the native equals-sign decorations and are centered
using the actual mixed-width text: `= 当前配置 =` and `= 存储配置 =`.
Nine additional auxiliary entries translate verified built-in sensor IDs at
one audited preview caller. The shim checks that the source is the native
stack name buffer; it uses the native enabled-sensor count and selected sensor
ID rather than matching the displayed string. The compiler checks the stock
source hashes, ID/offset pairs and field bounds. Unknown IDs and custom probe
IDs (2001–2099) retain the native rendering, even when a user name resembles a
stock sensor name. The editable configuration name remains native as well.

Fifteen preview scenarios include current and saved configurations, channels
1–3, Celsius/Fahrenheit, optical, pressure, microphone, no sensor, an unlisted
sensor and a saved custom probe. The other fields remain pixel-identical.
The complete 775-frame replay adds eleven goldens; of 764 prior frames, 748
are identical, four have expected preview changes and twelve have only
language-file size or available-capacity changes. All eleven reachable help
documents retain 318 scroll transitions and 592,088 verified CJK pixels.
The cross-bank replay passes 31 frames and the complete image restores exactly.

The nineteen auxiliary entries use 352 shared-source glyph records. G1L grows
by 204 bytes to 31,093 bytes; the context pool remains 19,470/20,480 bytes,
body glyph count remains 456, G1N is unchanged, and no erase sector is added.
Calibration and other unlisted sensor screens remain outside this verified
coverage. No physical-device or external-sensor testing was performed.


### Expanded E-CON3 built-in preview names

A disposable Emu98 trace audit visited 434 native sensor and unit-selection
paths across the CASIO, Vernier and CMA channel menus. Ninety-eight additional
observed IDs are bound to the corresponding fingerprinted native records.
The preview uses the same category names as the translated chooser, without
changing the selected unit, scale, calibration, sampling interval, count or
editable names. The ID table now covers 106 built-in sensor IDs plus the
no-enabled-sensor case. Unlisted IDs, custom probe IDs and other callers still
use native rendering. The original fixed 7x7 shared glyph catalog is unchanged.

The regression now includes one new interactive LCD golden for each of the 98
added IDs. Against the preceding localized firmware, every new preview matches
outside the sensor-name rectangle (55..114, 25..32). The downstream replay also
checks the exact CJK raster and blank right-hand tail for all 107 mapped cases.
Of the previous 775 frames, 762 remain identical; one previously untranslated
sensor field and twelve storage-capacity displays change as expected. The
873-frame replay, eleven complete help documents (318 scroll transitions),
31 cross-bank frames, and complete image restoration pass. The G1L resource is
33,143 bytes, with an 11,625-byte auxiliary trailer; the body context pool and
five-sector erase scope remain unchanged. The checks are emulator-only.


### Mixed-script sensor labels and examination confirmation

The native six-pixel Latin and eight-pixel CJK cells can touch when an
abbreviation directly precedes a Han character. The chooser and preview
translations for UVA, UVB and pH now include an explicit native space.
The three brand headings and low-G/25G chooser labels receive the same
separation. No renderer, font, sensor-ID or custom-probe behavior changes.
The downstream checks require six background columns between Latin and
CJK in the affected previews and in both normal and inverse CMA UV rows.
The previous mypy failure was caused by reusing a dictionary variable as
a raster-row integer; the raster loop now uses a distinct name.

A 70-route application audit also identified the untranslated native
examination-mode reset confirmation. Five exact context rules localize its
question, two explanation rows and confirmation/cancellation labels. The
regression visits the menu, opens the confirmation and cancels back to the
identical menu; it does not execute the reset or change exam-mode behavior.

The complete 876-frame replay includes three new exam-dialog goldens. Of
873 prior frames, 795 remain identical; 73 change only in the intended
spacing regions and five only in storage-file size/capacity digits. All
107 sensor previews pass 19,134 glyph and spacing pixel checks, eleven
reachable help documents pass 318 scroll transitions, and 31 cross-bank
frames pass. Host installation and full restoration remain byte-identical.
The 59 Python tests with an owned ROM and C++ installer tests pass locally.
There are now 1,415 context rules, 989 physical records and 362 caller
groups. The combined context text pool uses 19,536 of 20,480 bytes; the
G1L file uses 33,146 bytes (11,628-byte auxiliary trailer). G1N and both
font catalogs remain unchanged. The same five NOR erase sectors are used.
No physical-device, actual exam-mode reset, or sensor hardware test was
performed.

### Lossless context-pattern run encoding and parametric mode titles

V6 retains the V5 caller directory, ordered 12-byte records and exact matching
semantics. The compiler encodes runs of three or more ASCII spaces and two or
more stock F9 C9 padding pairs using pattern-only opcodes 04 and 05 followed by
an unsigned, nonzero count (maximum 255). Raw source patterns containing these
reserved bytes fail compilation; the SH4A matcher compares every original
byte, including both bytes of each stock padding pair. Digit and uppercase
wildcards, prefix/exact terminators, first-match precedence and translation
encoding are unchanged. Host tests independently expand every compiled source
pattern, check short/long run boundaries and reject reserved source opcodes.
The format-only build reduces the combined text allocation from 19,536 to
17,314 bytes, with all 876 previous LCD frames pixel-identical. The renderer
increases from 584 to 644 bytes, still within its existing 1 KiB slot.

The next 144-route audit found that GRAPH, TABLE and DYNA still displayed
Param in the function editor. Three complete-source rules precede the generic
heading prefixes and localize only the two native text fields; the colon,
coordinates, selection and mathematical identifiers remain untouched. Six
new LCD goldens cover all three modes and moving to the following row. Each
new frame differs from the preceding unlocalized mode only inside the top
row's Param field. The complete 882-frame replay keeps all 876 prior goldens
identical. The eleven accessible help documents pass 318 scroll transitions,
107 sensor previews pass 19,134 glyph and spacing pixel checks, and 31
cross-bank frames pass. The 61 Python tests (including the owned-ROM checks),
C++ installer tests and byte-identical virtual image restoration pass.

The resulting 1,418 logical rules use 992 physical records, 362 caller groups
and 17,371 of 20,480 bytes of combined context storage, leaving 3,109 bytes.
Both native language files are byte-identical to the preceding revision; no
new glyphs, NOR erase sectors, or write paths are introduced. The public CI
checks remain separate from these local emulator and host-image tests, which
are not physical-device certification.


### Shared glyph banks and statistical graph selection

ZHM5 removes 272 redundant ten-byte auxiliary glyph records, retaining only
104 help-exclusive characters. After the active locale, trailer marker and
auxiliary text range are validated, the pixel painter can fall back to the
shared firmware banks, including context-scoped glyphs. Native-resource and
context-pointer paths retain their existing restrictions. The painter still
fits its original 512-byte slot. The two firmware glyph banks and G1N remain
byte-identical. The compiler independently verifies every auxiliary glyph
record and rejects old resource formats at the native shim. G1L shrinks from
33,146 to 30,426 bytes; its trailer shrinks from 11,628 to 8,908 bytes, leaving
3,380 bytes of the existing 12 KiB trailer allocation. Of 882 old LCD frames,
870 are identical and twelve differ only in storage-file size/free-space
numbers. The complete eleven-document, 318-scroll, 592,088-pixel help test and
107 sensor preview checks pass. Five additional auxiliary scenarios also
pass with the shared glyph records relocated across the two firmware banks,
bringing the cross-bank regression to 36 frames. Disposable old-ZHM4 resource
images retain native rendering in the tested help and preview text regions.

The 133-route audit also found the untranslated STAT graph-selection list.
Twelve exact contextual rules cover StatGraph1/2/3 and DrawOn/DrawOff at both
audited callers. Two-field replacements preserve the original colon, selected
row and function keys. Twelve new LCD goldens exercise both states and cursor
movement for all three graphs. The resulting 894-frame suite, 62 owned-ROM
Python tests, C++ installer tests and full virtual-image restoration pass.
There are now 1,430 logical rules, 998 physical records, 364 caller groups and
17,494 of 20,480 bytes of combined context storage. No erase sector is added.
These tests do not constitute physical-device admission. Graph-analysis result
abbreviations at the distinct native small-text entry and the list SUB header
remain outside this revision's coverage.


### Graph-analysis status labels and statistics subname column

The independent native four-pixel grid-mini entry at 0x14C408 is now scoped
to the two traced callers 0x8013592A and 0x8018687E. Eight source-exact
rules include seven graph-analysis states (ROOT, MAX, MIN, Y-ICPT, ISECT,
Y-CAL and X-CAL) and the STAT SUB header. The matcher verifies the locale,
caller, grid coordinates, drawing mode and complete NUL-terminated source,
including native leading spaces. Unmatched calls reconstruct the original
six-instruction prologue and resume the original routine. Matched calls
use the same unscaled 7x7 glyphs and the native grid return conversion.
The graph labels occupy the last 16 pixels; the one-character subname
header is right-aligned in its 12-pixel field and lifted one pixel above
the divider at y=16, which otherwise clips its final raster row. Graphs,
values, formulas, list names and the divider remain unchanged.

The new code, support routines and table occupy three verified blank gaps
in the existing 0x220000 erase sector, and the entry hook is in 0x140000.
No existing glyph or rule allocation is reduced. Eight new labels consume
88 bytes of context text storage (17,582 of 20,480 bytes total). G1L and G1N
are byte-identical; the patch now has 34 ranges within the same five erase
sectors. The complete replay covers 908 LCD frames: 872 of the preceding
894 frames are identical, and 22 differ only in the audited SUB field.
Fourteen new frames include seven successful graph states, three unchanged
error/menu states and four subname selections. The 1,008-pixel exact raster
check and eleven inactive-locale stock/patched comparisons pass; the full
318-scroll help suite, 107 sensor previews, 38 relocated-bank frames, 65
owned-ROM Python tests, C++ installer tests and byte-identical virtual
image restoration pass. Physical-device safety remains unverified.


### Conic-analysis labels and integral bound selection

The same 0x8013592A grid-mini caller emits eleven additional exact status
strings at their observed native columns, including LOWER/UPPER, FOCUS,
SYMMETRY, DIRECTRIX, VERTEX, LENGTH, ECCENTRICITY, CENTER, RADIUS and X-ICPT.
The Y-ICPT translation is now explicit (vertical intercept). The native
numeric fields and equation/curve areas outside the status field remain
unchanged. The final integral result uses a different dynamic text path and
retains the native LOWER= and UPPER= numeric fields in this revision.

The table is now placed after the context strings at a word-aligned address
inside the existing context allocation, with its table bytes excluded from
the painter's text-pointer bounds. The 320-byte table includes its terminator;
the old 144-byte fixed table slot is no longer patched. Combined text, table
and alignment occupy 18,052 of 20,480 bytes, with 2,428 bytes remaining. Four
menu-only glyphs and one help-only glyph are promoted to context scope using
unchanged Fusion Pixel rasters; the 461 coded body glyphs include 53 in the
extension bank. The G1L trailer shrinks by ten bytes to 8,898 and the file to
30,416; G1N is byte-identical. The patch has 33 ranges in the original five
NOR sectors.

The 931-frame LCD regression adds 23 scenarios. Of the 908 prior frames,
895 remain identical, one changes the Y-ICPT label and twelve change only
storage size/capacity numbers. All 33 inactive-locale fallback comparisons,
3,976 grid-mini raster pixels, 107 sensor previews, 318 help scroll transitions,
42 relocated-bank frames, 66 Python tests with the owned ROM, C++ installer
tests and full virtual image restoration pass. No physical-device tests were
performed. The preceding CI formatting issues in coverage_navigation and
test_grid_mini were also corrected.

### Resource-first localization audit

The read-only `casiowin_zh.audit` module indexes the verified stock ROM instead
of requiring manual navigation to find English labels. It inventories native
message IDs, menu bitmap IDs and hashes, and printable string pointers found
through SH4 PC-relative literals, bounded indirect pointer tables and local
register tracking (including call delay slots). It associates sources with the
existing translation catalogs, without modifying them.

```sh
mkdir -p private/audit
poetry run python -m casiowin_zh.audit /path/to/stock.bin \
    --out private/audit/static.json
```

For runtime evidence, apply `tools/emu98-audit-trace.patch` to a disposable copy
of the compatible Emu98 source used for the integration tests. Build its CLI
normally. This opt-in patch records NUL-terminated native draw arguments before
translation, including the caller, coordinates, mode, original bytes, and
applicable help/sensor selectors. It does not change the emulated state. Use
that CLI and the offline installer to stage a fresh private virtual image and
collect the existing navigation corpus automatically (no LCD image review):

```sh
poetry run python python/tests/audit_replay.py \
    --emu98-trace /path/to/trace-build/emu98-cli \
    --installer ./build/casiowin-installer --rom /path/to/stock.bin \
    --out private/audit/run-01 --workers 6
```

Alternatively pass `--image` and `--snapshots` instead of `--installer` to reuse
an image and its matching `main-menu.snap` and `stats-menu.snap`. The firmware
fingerprint must match the current audited catalog. Use `--filter` with a route
name regex for focused replay. Reclassify already captured traces against a
new catalog without replaying the emulator:

```sh
poetry run python -m casiowin_zh.audit /path/to/stock.bin \
    --out private/audit/reclassified.json --trace private/audit/run-01/*.trace
```

Inspect `native_messages`, `native_menus`, `static_strings`, `observations`
and the prioritized `review_queue` in the report. Static references are
hypotheses; the linear instruction scan may include literal pools and cannot
resolve arbitrary indirect control flow. The ASCII projection is a triage
heuristic (short labels, non-ASCII-only text and bitmap-drawn labels may not
appear in the text queue). Runtime observations are deduplicated by the
matching-relevant arguments rather than by English text alone. `known-source-new-site`
means that another site may have a reusable translation, not that the observed
site is localized. `active-message-source` similarly does not prove the native
runtime guard. Exact rule matches are catalog evidence, not proof of final
visible pixels. Classify user names, mathematical symbols, BASIC tokens, units
and hardware model names separately; never translate every unmatched string.
Review new candidates using the shortest appropriate route and verify the LCD
only after choosing an exact, scoped rule. The scanner never emits patches or
automatically promotes a candidate into the locale. The report, traces, ROM,
resources and virtual images must remain private local artifacts.

On the owned reference ROM, the final scan indexed 1,050 native message slots
(1,030 populated, 732 with English-word candidates), 1,118 menu bitmap entries,
1,563 candidate ROM string offsets and 2,724 static references, including 22
locally resolved rendering-call candidates and 38 pointer-table references.
Six-worker batch collection of 741 routes took approximately 60 seconds in the
reference environment. It produced 63,468 deduplicated per-process draw records,
3,027 matching-relevant candidate instances and 197 review candidates. These
are not counts of untranslated screens. Reclassification and targeted replay
replace blind manual searching; final LCD and rollback regression remain
mandatory.

The first pass found two integral-bound input dialogs and fourteen E-CON3
secondary sensor titles at previously uncovered call sites. Sixteen exact
context rules localize those titles, without changing units, names, numeric
fields, glyphs or the menu and language resources. The final integral result's
LOWER= and UPPER= dynamic numeric fields remain native pending a separate
verified solution. There are now 1,446 contextual rules, 1,014 physical
records and 18,240/20,480 bytes used in the combined text allocation. All 931
previous LCD goldens remain identical; sixteen additional frames give 947.

### Batch field audit and sensor-range localization

Reclassifying the existing 741 trace files now masks the translated grid
cells (both fields when applicable), with complete financial-date rewrites
excluded. The schema-2 report exposes `context-partial-review`,
`uncovered_source` and `uncovered_source_hex` for remaining English-like
words. This is intentionally conservative: a sensor name after a translated
channel label, a filename, a native list reference or a unit may be reported.
It is not proof of a translation omission and must never authorize replacing
user data. Exact source and caller matching in the firmware is unchanged.
The two guarded integral-prefix sites have their own `grid-bound-rule` state.

The same 63,468 captured records give 3,027 observed instances, including
385 partial-field review instances and 556 total review candidates under the
updated catalog. Twenty-four new context rules cover eleven exact sensor
range/mode strings in both selected and unselected drawing paths and two
channel hints. Original +/- signs, voltage ranges and unit abbreviations are
retained. The two integral result labels use caller, coordinate, rendering
mode, prefix and locale guards; stock still draws the original numeric
fields. The lower prefix is 22 pixels wide because native W is six pixels;
the upper prefix is 20 pixels. The translated labels use rows 49..55 so the
following integral value does not erase a glyph row. The original equals,
numbers, integral value and plot pixels remain identical in integer, negative
and fractional bound comparisons. Unsupported sites keep the stock path.

The new 196-byte guarded numeric-prefix renderer occupies an audited blank
slot within the existing five NOR sectors. The combined context allocation
uses 18,552/20,480 bytes (1,928 free); 1,470 contextual rules occupy 1,087
physical records. G1L, G1N and the glyph inventory are unchanged. All 963 LCD
frames pass, including sixteen new frames. Of the 947 previous frames, 944
are identical and three change only in the targeted areas. The opt-in check
compares 36 inactive-locale fallback frames and 4,648 grid-mini raster pixels,
including 672 integral-bound glyph pixels and the untouched numerical/plot
regions. All 107 sensor previews, 318 help-scroll transitions, 42 relocated-bank
frames, 73 owned-ROM Python tests and complete virtual image restoration pass.
No physical-device tests were performed. Prior audit-module lint, formatting
and strict typing diagnostics were addressed without changing the original
static-reference matching semantics. The final CI outcome must be checked
separately.

### Context-aware channel summaries and terminology

The 757-route trace corpus yielded 556 review candidates, not 556 proven missing
translations. The channel-summary callers now share 37 exact NUL-terminated
built-in sensor names across CH1, CH2 and CH3, in both drawing states. The original
channel number and colon are retained; padded custom-probe names keep the original
value through the existing prefix fallback. The immutable TRIGGER preview label
is translated only at its audited ROM pointer and caller. Financial margin,
inverse-normal region, sensor range and photogate open-to-open timing terminology
are corrected in their respective contexts.

The catalog now has 1,544 logical rules and 1,161 of 1,172 physical records.
The combined context reservation uses 19,076/20,480 bytes. G1L is 30,439 bytes;
G1N, the glyph inventory and the five permitted erase sectors are unchanged.
The 1,053-frame regression corpus includes 90 channel-summary frames. Of the
previous 963 frames, 894 are byte-identical; the other 69 reflect label changes
or the language-file capacity change. No physical calculator was flashed.

### Context group sharing, sensor variants and time units

Four audited caller groups had identical rules in different orders or a
contained subset in a different order. Reordering only rules with disjoint
matching domains makes the existing V6 group interning reuse their physical
records. The original group-pair reordering was checked for precedence
inversions: no inverted pair could match the same source at the same fixed
coordinates (including wildcard and prefix semantics). The optimization-only
build reproduced all 1,053 previous LCD hashes exactly; 203 physical records
were freed without any logical-rule removal or renderer ABI change.

Sensor previews now retain C/F, model, range, orientation and accessory
variants instead of replacing every variant with its broad sensor category.
Model and numeric units remain native-compatible ASCII where necessary to fit
the 60-pixel preview field. The existing menu glyph for 轮 is promoted to a
context-only code; its 7x7 raster and the menu resources are unchanged. The
photogate's rotating-wheel option is distinct from its gate option. Fixed
sampling, timer and warm-up fields translate exact numeric-shape + unit
patterns, retaining the original numeric pixels; unrecognized forms fall back
to the prior prefix-only rule. Custom probe names are not reinterpreted.

The catalog contains 1,603 logical rules and 988 of 1,172 physical records.
The 1,053-frame regression inventory is unchanged: 955 frames remain identical
and 98 reflect intended sensor, time-unit, graph-label or storage-capacity
changes. No new erase sector, renderer, or physical-device write was added.


### V7 suffix sharing and financial terminology

The V7 pattern compiler stores drawing strings verbatim in a separate first
portion of the context pool. Packed match strings can reuse a complete suffix
at a token boundary, or use a three-byte terminal opcode 06 and a big-endian
16-bit pool-relative offset. References point backward to an unlinked pattern;
there are no chains or cycles. Run counts cannot be referenced as opcodes.
The 12-byte record, caller directory, matching precedence and drawing-string
ABI are unchanged. An independent decoder verifies every logical record and
both translations; synthetic tests cover reserved bytes and invalid links.
The renderer is 668 bytes in its existing 1 KiB slot. The compression-only
build reproduces all 1,053 earlier LCD frames byte-for-byte and reduces the
combined context allocation from 19,644 to 18,280 bytes.

The cost/margin calculation result caller now translates Cst= and Mrg= as
well as Sel=, preserving the original equals sign and result pixels. Seventeen
existing rules improve confidence level, amortization, annual payment frequency,
function-expression visibility, axis zoom factors and fixed decimal entry.
The 7x7 raster for 倍 is promoted from help-only to context scope and reused by
both renderers. The final catalog has 1,605 logical rules, 991 physical records,
463 coded glyphs, 18,300/20,480 bytes of combined context data and a 9,388-byte
auxiliary trailer. The 11 new finance navigation routes extend the LCD corpus
to 1,064 frames. Of the original 1,053, 964 remain unchanged and 89 differ in
reviewed terminology or the language-file size/storage capacity. The original
five erase sectors and G1N bytes remain unchanged. No physical calculator
was flashed; dynamic small-font preview units are not addressed by V7.


### Dynamic mini interval units

The audited configuration preview call at 0x800CE900 uses the native formatter's
caller-owned stack buffer, not the title or sensor-name field. The mini hook
requires the active Chinese resource/trailer and that exact return address and
buffer relationship. It accepts a bounded digit/dot prefix followed by a full
NUL-terminated `sec`, `min`, or native `E64B` + `sec` suffix. `E64B` is the
micro sign, not padding. The numeric prefix is copied to private stack space
and drawn by stock PrintMini; its returned pixel position locates the translated
unit. The existing bounded auxiliary-string drawing path is reused. The caller
buffer and user data remain untouched. Unsupported formats, inactive languages,
and the original static TRIGGER label retain their existing paths.

The two native grid callers also gain 22 logical microsecond rules (11 shared
physical records) for numeric prefixes fitting the 21-cell row. The micro sign
occupies one display cell despite its two-byte encoding. Selected and unselected
rows preserve the original digits. The existing Fusion Pixel 微 glyph is promoted
from help-only to context scope; no font raster or NOR sector is added. Trace
reports show µ explicitly and record the proven interval scratch-buffer selector
rather than classifying an arbitrary RAM string as translated.

The final catalog contains 1,627 logical rules, 1,002 physical records,
464 coded glyphs, 18,512/20,480 bytes of combined context data, and a
9,391-byte auxiliary trailer. The mini hook occupies 760/768 bytes; future
features need a new allocation or further code-size optimization. All 79
Python tests (with the owned ROM), the host installer test, and 1,073 LCD
frames pass. The nine added navigation routes bring the corpus to 867 routes.
Of the 1,064 previous frames, 948 are identical, 111 change only the audited
unit field, and five reflect the language-file size/storage capacity. The
13 interval field checks compare native digit pixels and the complete
inactive-language LCD. Full image restoration passes; the owned ROM is
unchanged. No physical calculator was flashed.

### V8 dynamic sampling duration rows

The E-CON3 sampling settings formatter emits a right-aligned 21-cell row
with a bracketed duration, optionally including days and fractional seconds.
The V8 record keeps the 12-byte size and uses bit 6 of the first-field start
byte to select the duration layout. The 59 bounded patterns match complete
rows with one or two hour digits, optional one-to-five day digits and optional
one-to-six fractional second digits, only when the translated row fits.
These are grammar bounds, not claims about the limits of physical sampling.
The renderer checks the normal grid mode and sampling row, rejects internal
spaces, and clears/repositions only that row. It preserves native digit,
decimal-point and bracket rasters, using the existing immutable glyph pool for
天/时/分/秒. The original sampling settings and source buffer are not modified.
The native default configuration title remains unchanged because the copied
preview buffer does not distinguish it from a user-entered title.

The final catalog has 1,686 logical rules and 1,061 physical records. The
context renderer occupies 860/1,024 bytes and the combined context data
19,492/20,480 bytes. The mini renderer, G1L, G1N, glyph inventory and five
erase sectors are unchanged. The four added routes extend the LCD corpus to
1,077 frames (871 routes). Of 1,073 earlier frames, 1,060 are byte-identical;
the remaining 13 differ only in the sampling duration row. All 80 Python
tests including owned-ROM reproduction and the host installer test pass.
No physical calculator was flashed; real-device performance is unmeasured.


### Numeric-unit spacing and installer UI

The V8 record retains its 12-byte size. Bit 7 of the secondary start byte
marks audited E-CON3 interval, timer and warm-up unit fields. The compiler
only sets this bit where the native field has room for two blank pixels and
the full translation. The renderer masks the flag before clearing the field.
Preview intervals use the native numeric advance plus two pixels. Duration
rows prefer two blank pixels before each CJK unit; if that width does not fit,
all units use a one-pixel gap. The complete native digit and punctuation rasters,
right alignment, selection inversion and inactive-locale fallback are retained.
No catalog rules, language resource, menu resource or erase sectors are added.

The product installer UI uses a standalone, 128x64 monochrome layout with
step/status headers, icons, high-contrast primary and outlined secondary
softkeys, separate file/rehearsal/recheck screens, verified-sector progress,
and a final whole-firmware verification screen. Failed checks require a
successful F2 retry before F1 can start, and rejected hardware only allows
exit. The flash worker, immutable profile, explicit confirmation, repeated
validation, and virtual token policy remain unchanged. UI updates are only
performed outside busy NOR operations. Failure after possible writes does
not offer a normal return to the OS.

The host `installer-ui-tests` compiles the actual UI source with a monochrome
display shim, checks bounds, font coverage, one update per screen, all sector
progress states, and the absence of action buttons during a write. It covers
38 layouts; optional PBM output is useful for reviewing real raster spacing:

```sh
cmake --build build --target installer-ui-tests
./build/installer-ui-tests local/ui-preview
```

This is host-rendered UI evidence, not an SH4 execution or hardware test.
The virtual SDK integration test also covers ignoring F1 on the retry page
and returning to ready by F2. The calculator candidate still requires
cross-compiled and virtual full-machine verification, and physical admission
remains unchanged.

### Native-style installer and sampling input dialogs

The product UI now follows the measured stock bottom-menu geometry (19×8 pixels,
21-pixel pitch, x=2, y=56). Unused slots are blank. Concise status screens replace
repeated instructions; confirmation and failed-write warnings remain explicit.
The host pixel tests exercise all 38 states, including active key geometry, blank
slots and verified-only progress. The write state machine and hardware guards are
unchanged. MSVC uses UTF-8 source decoding; glyph array indices are unsigned.
Host raster tests are not physical-device qualification.

The follow-up audit captured 85,240 draw events across 871 stock navigation
routes; 531 review candidates include partial matches and intentional native
text, not 531 confirmed omissions. Nine exact-site rules cover single-interest
results (SI/SFV), E-CON3 sample-interval/count dialog titles, and five observed
range suffixes (seconds, microseconds, minutes). The numeric range and result
pixels stay native. Twelve additional navigation cases exercise all seven
sampling modes. The zoom factor menu terminology is consistent with the window
settings. Default/user-defined names and mathematical variables remain native.


### Headerless installer redesign

The 128x64 product UI no longer uses a common top banner or icon-plus-heading
layout. The home screen has a centered, doubled bitmap title and target OS
version. The read-only check result shows the source and destination as two
cards connected by an arrow; the destination is inverted. Confirmation has its
own bounded warning panel. The verified sector counter is doubled, and the
five-segment progress bar still advances only after verified writes. A separate
final hash-verification screen retains the completed segments without claiming
success. Completed transactions show a full-width reverse-video cold-restart
instruction; failed writes instead show an explicit no-power-off/no-restart
instruction. These bands are passive, not softkeys. Backup, battery and power
warnings remain present at their relevant states.

The production raster is exercised at all 38 host UI states. Tests assert a
blank top edge, exact native softkey geometry, source/destination contrast and
arrow, actual CJK footer pixels, verified-only progress, and no active key
labels on terminal or writing screens. Only the installer UI and its tests and
documentation change; the device state machine, firmware profile, recovery
archives, installer resources, erase order and localization are unchanged.


### Compact maintenance UI

The superseding layout uses native-size bitmap glyphs only. Its chip identity
screen identifies the *target* profile rather than claiming the running OS is
verified. The read-only checked and confirmation pages display the sum of the
actual changed bytes and the count of sectors requiring an erase (ERASE).
Only these scalar observations survive the discard of the ephemeral plan; no
physical page mappings are cached across interaction. The complete plan is
still independently prepared and revalidated after explicit confirmation.
The phase rail distinguishes preparation, writing and final hash verification.
Progress is measured in verified sectors, not bytes or elapsed time. The
full-width restart/warning bands are retained. Host tests verify 40 screen
states, exact numerical raster and alignment, phase markers, softkey bounds,
and zero/maximum diagnostic fields. The guest harness tracks the new checked
screen signature. No firmware payload, write algorithm, admission policy or
localization resource is changed.


### Detected device status and verified page-level progress

The home screen is a device status panel, not a target-profile splash screen.
After the existing hardware gate confirms the supported SH7305/CASIOWIN model,
startup hashes the running firmware read-only. Exact stock and localized
fingerprints identify the OS and installed state; unknown firmware displays
unknown and only offers check/exit. The full resource, mapping, hardware and
confirmation gates still run independently before writing. The redundant
NOR/SHA-256 badges and erase-count field are removed. The final passive band
explicitly names the rear RESTART button.

Product writes now use a cursor advanced by the RAM worker after successful
readback of each 4 KiB page. A non-erasing sector is checked in full before its
first write, and any necessary erase is issued once, at page zero. Subsequent
pages never erase again and verify their bit transitions before programming.
The last page rechecks the entire sector; the final firmware hash is unchanged.
The CPU remains interrupt-masked over the complete transaction; only after a
successful RAM bridge return in array mode does the UI redraw, with no new
filesystem calls or OS-world switches. There is no LCD call in a busy NOR
operation. A preparing state is shown before an erase; there is no estimated
erase-byte progress. The numerator counts processed and verified address-space
bytes (including unchanged bytes), not the number of programmed bytes. Sector
number and block byte position fit on the same line. Each of the five segments
fills in 16 page increments. The freestanding worker ABI appends a 32-bit
next-page cursor; the whole-sector sentinel is retained for legacy test paths
but rejected by the product target. Rebuild workers and harnesses together.

Host pixel tests cover all 211 screen states, including both known and unknown
home identities, all page boundaries in both directions, actual mixed-script
restart pixels, and no phantom softkeys. The synthetic SH RAM tests exercise
paged program/erase, full-image equality after each page, once-only erase, an
invalid terminal cursor, full-sector precheck and final verification. The
owned-ROM product harness checks the detected mode, every page handoff, restored
CPU and NOR context and actual LCD changes. The UI candidate still requires
fresh cross-compilation, guest testing, and separate physical-device admission.


### Status-first installer workflow

HOME uses a read-only GlibGetOSVersionInfo (syscall 0x15) query in the original
OS world on recognized CASIOWIN calculator families. The version fields are
BCD digits; failed or malformed queries display unknown, while exact known
firmware fingerprints can supply the audited version. The OS compatibility
mark is derived from the complete digest, not the displayed version. CPU
status reports SH3/SH4A with the existing narrow hardware admission gate.
The product uses EXE to start preflight; the read-only check result is the
only confirmation screen, and F1 confirms while F6/EXIT cancels. Failure
returns to HOME, where a fresh EXE is required. The product input path uses
getkey_opt(GETKEY_NONE, nullptr), not the default OS MENU/feature handlers;
queued events are cleared before the confirmation screen. The animated
ellipsis advances at safe preflight checkpoints (including RAM probes), not
inside a NOR operation or a blocking OS-world file call. Progress counts
verified bytes across all five sectors and keeps the five-segment bar.
The immutable profile, repeated preflight, guard, NOR worker, post-write full
firmware digest, and fail-stop semantics remain unchanged.

No post-write native setting mutation or BFile deletion is introduced. G1L/G1N
remain on storage after uninstall, and the message/menu language selections
remain separate native settings. Restore English before uninstall and keep
the backup; cleanup is manual after verified restore and RESTART.

The new host raster tests cover HOME status/compatibility icons (including a
matching version with an unknown digest), four preflight animation frames,
confirmation and failure screens, cumulative page progress, and restart
footer. The external SDK harness now exercises EXE, MENU rejection, cancel,
failed-preflight gating, and both complete paged transitions. Host compilation
of the harness is not proof of SH4 execution.


### Localization manager: settings, help and two-phase progress

The HOME screen restores native-style F1 installation/removal, F2 settings
and F6 help. Installation is hidden for unadmitted hardware or an unknown
firmware digest. F2 selects the desired language instructions, and F5 enters
the native main menu through `gint_osmenu()` before any preflight or write.
SYSTEM → F3/LANG selects the G1L message language; F6/MENU within LANG selects
the G1N function-menu language. The Add-in does not directly mutate either
setting. English remains the required selection before uninstall. Help
describes G1L (messages and auxiliary glyph/help data), G1N (function-menu
labels), and the firmware patch (main menu, built-in strings and rendering).

The new bar distinguishes written/read-back pages (checkerboard) from final
SHA-256 processing (solid). During final verification the bar represents
progress through the entire 2368 KiB firmware rather than five separate
sector checks. The reader publishes the count of previously processed bytes
at each 32 KiB boundary. Only a complete matching endpoint digest allows the
last solid frame and success screen. This is not incremental authentication
of individual segments. No OS settings writes or NOR changes are introduced
by the progress display.

Firmware identity is a digest of the first 0x250000 bytes including boot code
and OS; the remaining user-storage bytes are outside this identity. The
profile is not serialized per calculator. The supported binary/hardware
variant remains deliberately narrow; additional variants need their own
verified original/patched digests, hook sites, sector plans and recovery tests.


### Device-independent compatibility and native language controls

The compatibility digest now normalizes exactly the eight-byte per-device
Product ID at ROM offset 0xFFD0; only the hash input is changed. The old
identity included this field and could incorrectly reject another device
with the same OS. The remaining boot code and OS are still checked; resource,
packet, and recovery-archive hashes remain byte-exact. The raw boot sector
is independently compared before and after physical transaction execution.
The recovery path retains the current ROM's unmodified bytes, including ID
and user storage. The normalized original and localized digest definitions
are shared by resource compilation, packet construction, preflight, projected
recovery and final verification. The packet and resource payloads are unchanged.

The manager title is fx-9860G series. Incompatible hardware or firmware hides
both installation/removal and settings. The audited target's original native
language APIs are invoked only before writes, via the OS world: message setter
0x261, current 0x262, count 0x26b, table 0x26f; function-menu setter 0x266,
current 0x267, count 0x26c, table 0x270. The settings screen enumerates actual
resource slots; English is matched to the known built-in table and Chinese to
the complete wrapped G1L/G1N SHA-256. Only validated options are offered;
setter success and native readback are required. No guessed writes to selection
indices, native data structures, or user settings storage are used. A write
locks settings until the next execution after RESTART. Host/virtual evidence
is not physical-device persistence or safety evidence. English is still the
recommended selection before uninstall. Help now has four fixed topic softkeys
and line scrolling, with the topic name and a scrollbar.

CMake accepts an audited installer profile through `-DPROFILE_FILE=...`.
Additional versions require their own verified resource compiler configuration,
hook addresses, native setting ABI, NOR geometry/sector plan and recovery
validation. The current executable and localization compiler still target the
single audited Roadstar 02.05.0201 code layout; selecting a JSON file alone
cannot port a new OS or remove those constraints.

## OS-only compatibility and second 2.05 build

The installer and compiler identify the OS region (0x10000–0x24FFFF), not
bootcode or device identification. The raw local boot sector is compared
before/after the write. The canonical compact archive is checked against a
profile-specific digest generated offline after validating both endpoints.
The confirmation handler retains its validated plan only across key-only
interaction; cancel or OS-world switches invalidate it. Revalidate the live
OS, archive and page map immediately before writing. Page readback and the
final full OS digest remain mandatory. The installer progress total is 2304
KiB (OS only); EXIT after success shows a restart-required HOME with no keys.

The compiler's target registry chooses either `roadstar-02050201` or
`casio-02050201` from OS content. Both share the 2.05 rendering addresses and
catalog. Their code/resource overlay source bytes match across 33 ranges;
the checksum word differs. The second target has its own source, result,
manifest, packet and canonical archive digests. Use the matching profile with
CMake (`-DPROFILE_FILE=/absolute/path/to/.../casio-02050201-installer.json`)
and the matching locally generated resources. The Add-in is still built for
one profile at a time; no automatic multi-profile NOR writer is claimed.
The alternative reference was tested on a disposable full-size image made
from its OS region and the baseline boot/storage regions. Emu98 native import
needed its exact reference OS digest in the test allowlist; the syscall table
and native code were compared before staging. Do not distribute the ROM.

The previously dumped Roadstar 02.02.0201 images have identical OS bytes and
valid native checksums. Their system region boundaries match 2.05, but only
24 of the 34 patch source spans match at the same addresses. The 2.02 menu
resource header at 0x5D28C is version 2.0 with 1102 slots (versus 1119 in 2.05);
its four non-English message tables have 900 slots and version 2.1. A separate
resource-index and hook-address mapping is required; 2.02 is not installable
with either of the two 2.05 profiles. The ROM-independent tests cover native
ROOT versus user directory names; the added ROOT rule applies only to the
fixed pseudo-root call site, not the adjacent folder-name call site.


## Legacy resource porting

The standalone inventory separates resource compatibility from full firmware
compatibility. It accepts a local legacy image with `CASIOWIN` at 0x10000,
or a raw OS beginning with that signature. It analyzes the legacy 4 MiB
OS window, locates canonical English native resources, records their own
headers, counts and digests, and compares byte-identical entries with a
reference. It never creates a firmware patch or claims a new installer target.

```sh
poetry run python -m casiowin_zh.porting /path/to/0202-rom.bin \
  --reference /path/to/0205-rom.bin
poetry run python -m casiowin_zh.porting /path/to/0202-rom.bin \
  --menu-only /new/path/ZH_MENU.G1N
```

The 2.02.0201 reference has the following verified differences:

| Resource | 2.02 | 2.05 |
|---|---|---|
| English messages | 0x2A394, 900 slots, GY363 format 2.1 | 0x2A82C, 1050 slots, PowerUSB format 2.5 |
| English menus | 0x5D28C, 1102 slots, PowerUSB format 2.0 | 0x5F650, 1119 slots, PowerUSB format 2.5 |
| Native syscall dispatcher | 0x801CDD84 | 0x801CDCA4 |

All 1102 corresponding menu entries match the later table byte-for-byte,
including absent entries. 625 of the existing 638 translated menu IDs apply.
The separate menu compiler checks the native English menu table, not the
whole OS or device identity. Unknown or ambiguous tables fail closed; it
produces only G1N and refuses to overwrite an existing output. The generated
2.05 G1N remains byte-identical to the regular compiler output.

For a formatted Emu98 source tree matching `tools/emu98-legacy-menu-import.patch`,
apply that patch instead of `emu98-casio-205-import.patch`. It extends only
local native file import to the two 2.05 references and the audited 2.02 OS,
with two explicit dispatcher addresses. Run the opt-in test with a locally
owned, clean-storage 2.02 Roadstar image:

```sh
poetry run python python/tests/port_menu_integration.py \
  --emu98 /path/to/emu98-cli --rom /path/to/0202-rom.bin
CASIOWIN_TEST_PORT_ROM=/path/to/0202-rom.bin poetry run poe python-test
```

The guest uses SYSTEM → LANG → MENU to choose Chinese, then English. Seven
application/menu routes change only the Fn menu raster; one recurrence-formula
route remains entirely native. All eight restore the English LCD exactly and
leave the staged Flash image unchanged. Native import preserves Bootcode and
OS. This is a resource-only emulator result, not a tested physical release.

For a full port, relocate and independently verify message IDs, font encoding,
renderer hooks, calling conventions, language syscalls, flash geometry, source
bytes and reversible sector plans. For example, the 2.02 grid-text function
has a different register-save prologue from 2.05; a matching address sequence
is not sufficient to justify transplanting the hook. Keep Roadstar's existing
font and authorization data untouched. The 2.04/2.09/2.11 updater binaries were
not obtained in this run; no support is claimed for them. The existing full
installer's OS-only digest still detects differences within OS, including any
customized or per-device data stored there, rather than just a displayed
version number. Bootcode and user-storage differences are not compared across
machines. Only an independently audited OS build can enter the full writer.

### Legacy G1L message-resource verification

Two owned 4 MiB 2.02 dumps with different storage contents share the same OS
and native message-table digests. Of the 41 active 2.05 message IDs, 39 are
byte-identical at the same index; IDs 336 and 338 retain their meaning but use
the older plural wording. No active ID requires relocation. Across the entire
900-slot older table, 867 non-absent entries match 2.05 at the same index.
The inventory reports exact and separately reviewed wording IDs under
`message_port` only for the two audited message-table digests; it never marks
a renderer or installer verified.

An opt-in test builds a 900-slot GY363 format 2.1 G1L with five harmless ASCII
markers at these existing message IDs. It uses Emu98 native Bfile staging and
selects the diagnostic language through the original OS. System Manager,
Message Language and RESET pages are checked against LCD goldens; after
selecting English, all three match their original rasters byte-for-byte.
No RESET action is confirmed. Both dumps passed all three routes, with zero
CPU exceptions or illegal instructions. The staged firmware is unchanged;
selecting languages leaves the entire staged Flash unchanged. The diagnostic
resource is generated only locally and is not Chinese localization or a
physical-device installer. The original ROM stays unchanged.

```sh
CASIOWIN_TEST_ROM=/path/to/0205-rom.bin CASIOWIN_TEST_PORT_ROM=/path/to/0202-rom.bin poetry run poe python-test
poetry run python python/tests/port_message_integration.py \
  --emu98 /path/to/emu98-cli --rom /path/to/0202-rom.bin
```

The G1L container and the five message call paths are now verified in Emu98.
The Chinese glyph encoding, grid and pixel renderer hooks, context call-site
relocation, memory bounds and reversible NOR writer are still separate
requirements for a complete 2.02 port.
