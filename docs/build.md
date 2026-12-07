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

The fxSDK Add-in `ZHCHK.G1A` is a read-only checker, compiled by SuperH GCC and
packaged using the SDK's `GenerateG1A` / `fxgxa`. It calls BFile in the OS world.
F3 also allocates a reusable 4 KiB buffer and streams every complete target sector, using the same planner as the host rehearsal. Allocation failure, changed source bytes, invalid ranges and I/O errors reject the plan. It contains no ROM-writing backend. Do not attempt physical flashing with an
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
resources through CASIOWIN file services and virtual USB, executes F2 and both
directions of F3, checks exact LCD frame digests, exercises calculation and
language selection in the localized firmware, and compares full flash images
before and after preflight and offline undo. It never writes to a physical
calculator. The temporary working directory is deleted when the test exits.

```sh
poetry run python python/tests/emu98_integration.py \
  --emu98 /path/to/emu98-cli \
  --installer build/casiowin-installer \
  --rom /path/to/owned-rom.bin \
  --addin build-fx/ZHCHK.G1A
```

The stock ROM must have no conflicting files in storage. The replay depends on
Emu98's deterministic Roadstar keyboard, Bfile, USB and timed NOR implementation;
new emulator builds can require reviewed replay updates. ROM files, generated
localization payloads and virtual flash images remain local, not public CI inputs.
