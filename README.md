# CASIOWIN zh-CN

Simplified Chinese localization for SH3/SH4A CASIOWIN 02.xx on the first two generations of monochrome fx-9860G calculators.

[简体中文](README.zh-CN.md) · [Coverage matrix](https://maxmixalex.github.io/casiowin-zh/)

## Compatibility

Two OS 02.05.0201 build profiles are maintained: the customized Roadstar build and a separate stock SH4A reference build. The compatibility SHA-256 covers only the OS (0x10000–0x24FFFF, 2304 KiB), not bootcode, per-device identity or user storage. The local boot sector is still compared before and after writing; only the five audited OS sectors may be written. The Python compiler detects the OS profile. CMake defaults to Roadstar; set `-DPROFILE_FILE=/absolute/path/to/python/src/casiowin_zh/data/targets/casio-02050201-installer.json` for the second build. Do not mix installers and archives for different profiles.
The locale includes 638 G1N menu labels, 34 native E-CON3 bitmap labels, 41 active system messages, 1696 contextual
translation rules, ten exact pixel-print label rules, 19 grid-mini label rules plus two guarded numeric-prefix labels, 118 auxiliary label entries, three guarded interval-unit labels, right-aligned sampling duration units,
and 14 E-CON3 help documents.
Body and help use the same unscaled 7x7 Fusion Pixel glyphs; help retains an eight-row scrolling viewport.
No input method, BASIC encoding extension or emulator is bundled.

**SDK installer candidate, not a hardware release.** The optional `ZHINST.G1A` restores the Chinese install/removal workflow. The default `ZHCHK.G1A` remains read-only. Writing tests run only on disposable Emu98 flash images; emulator results do not establish physical-device safety. Never flash generated virtual images onto hardware.

### Portable fx-9860G localization (generations I and II)

The scope is exclusively 02.xx on SH3 and SH4A, including all regional ROM
variants of the first two fx-9860G generations with Add-in support and PC
transfer. This includes SD, AU, Slim and their regional equivalents.
Native reduced fx-9750G/Graph 35+ OSes without Add-in support, fx-7400G
variants without PC transfer, 01.xx and 03.xx/GIII are excluded. A machine
already running a full compatible OS is judged by that OS, not its case label.

The [four-state workflow report](docs/portable-workflows-20261216.md) covers
21 SH3 and 30 SH4A samples, including one reconstructed 02.02 reference.
All **816/816 application workflows** and **255/255 foundation checks** passed
in Emu98. Each OS has 130 checkpoints in four language states. Both English
paths matched the original LCD byte for byte. The portable build now translates
the solver bounds and results, the failure dialog, DYNA's wait prompt and
the early 02.02 decimal-place dialog. The [earlier survey](docs/portable-coverage-20261216.md)
records the LINK and E-CON repairs.

The counts describe the listed workflows only. SH3 02.06 still lacks an
authenticated sample. Other screens and physical installation remain unverified.

Slim retains the full BASIC token inventory in a compact G1L below 64 KiB.
See the [SH3 evidence](docs/sh3-port-02xx.md) and [native language checks](docs/sh3-native-language-qualification.md).

The portable virtual-image compiler uses verified local instructions,
resource signatures and allocation checks rather than a complete OS
fingerprint allowlist. Existing hardware installer admission remains
restricted to the two profiles above. See [the firmware intake and porting
record](docs/firmware-intake-02xx.md) for individual build and runtime results.
No portable build is a hardware-qualified installation package.

The [portable UI audit](docs/portable-ui-audit.md) batches native screen comparisons and groups untranslated text by original drawing context.

An independent, emulator-only compressed manager candidate (`ZHCMP.G1A`, `CSW_BUILD_COMPRESSED_ADDIN=ON`) performs a quick read-only preflight, then generates or verifies its local LZ4 stock backup only after confirmation, with measured progress in the installation/removal screen. It uses the forward delta for page-level reconstruction. The existing physical candidate and its admission rules are unchanged. The complete integration and qualification boundaries are recorded in [compressed recovery](docs/compressed-recovery.md#compressed-manager-integration-virtual-candidate).

The compressed candidate takes four input files: `ZHCMP.G1A`, `ZH_PATCH.BIN`, `ZH_CN.G1L`, and `ZH_MENU.G1N`. It creates `ZHBACKUP.BIN` locally (8.3 naming). After verified restart, retain both language files; the manager, matching patch and exact backup may be copied to a computer or SD and the internal copies removed. Restore all three to the internal storage root before maintenance. Direct SD-backed transactions remain unqualified and are not offered.

## Installer candidate and local package

The optional SDK-built `ZHINST.G1A` is the fx-9860G Chinese localization manager.
HOME reports OS version, SH3/SH4A architecture and exact fingerprint-based patch
state. F1 starts installation/removal, F2 opens native language settings (both hidden for incompatible targets), and F6 opens four scrollable help topics. F1 starts
read-only preflight; a separate F1 on the successful preflight screen confirms
writing (F6/EXIT cancels). The five-segment bar uses a checkerboard for written
and read-back 4 KiB pages, then fills solid as the final SHA-256 processes the
firmware in 32 KiB display updates. A matching digest, not merely a full bar,
is required for success. The completion band requests the rear RESTART button.
The product disables automatic MENU and power-off dispatch. The narrow
Macronix CFI/JEDEC, sector-protection and watchdog policy is unchanged.
Physical-device admission is still pending: this candidate is not a release.
`ZHUI.G1A` is the harness-armed virtual UI variant, and the default `ZHCHK.G1A`
remains read-only.

After compiling audited resources, `casiowin-installer package ROM RESOURCES
ADDIN NEW_DIRECTORY` prepares four device files and a separate private full ROM
and sector backup. The product consumes `ZH_PAGE.BIN` directly, so it does not
need `ZH_PATCH.BIN` on the device. Keep `backup/` on the computer. Do not deploy
candidate builds to hardware until device-specific validation is completed.

For emulator testing, import the four files in `device/` together. F1 starts
read-only preflight; only a new F1 at the successful preflight screen confirms
writing. F6 or EXIT returns to HOME, and EXIT on HOME quits. Failed preflight
returns to HOME without writing. Cold-restart only after the verified success
screen; keep power and backups on a write failure. The original SYSTEM → LANG
menu still selects message language (Chinese-Z10 for the frozen installer package,
Chinese for new portable emulator candidates) and menu language (Chinese);
restore English before uninstalling. The uninstaller restores only the audited
firmware sectors and leaves `ZH_CN.G1L`, `ZH_MENU.G1N`, `ZH_PAGE.BIN` and all
other storage files intact. Remove the two language files manually after a
verified restore and restart if no longer wanted; keep the recovery archive
and off-device backup. The installer intentionally does not call native settings
or filesystem write APIs after altering the running OS. After restarting, reopen the manager. F2 reads native message/menu language selections, UP/DOWN selects the field, F1 selects Chinese (localized firmware and exact language resource required), and F2 selects English. The original selector API is called in the OS world and checked by reading back its selection; resource indices are enumerated and checked, not assumed. A write locks settings until restart. EXIT after success opens a locked HOME marked restart required, never the native OS. F6 help selects topics with F1–F4, scrolling with UP/DOWN.

## Compile localization and rehearse the installation

Requirements: Python 3.12+, Poetry 2, CMake 3.20+, a C++20 compiler, and a legally
obtained 4 MiB ROM of the supported calculator. No tool connects to a device.

```sh
poetry install
poetry run casiowin-zh /path/to/rom.bin --out local/zh-cn
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
./build/casiowin-installer check /path/to/rom.bin local/zh-cn
./build/casiowin-installer apply /path/to/rom.bin local/zh-cn local/installed
./build/casiowin-installer undo local/installed/flash.bin local/zh-cn local/restored
```

Resource compilation produces `ZH_CN.G1L`, `ZH_MENU.G1N`, `simulation-overlay.json`
and `ZH_PATCH.BIN`. The reversible patch contains only the necessary changed ranges
and is generated locally from the owned ROM. Generated files are not distributed.
The output directories must be new. `apply` and `undo` create offline `flash.bin`
images; the source remains unchanged. The output is for emulator testing only.

## Unified offline transactions

For portable SH3/SH4A builds, generate a local package and use the same host
binary for every firmware; the sector inventory and endpoint hashes are read
at runtime, not compiled into a new executable:

```sh
PYTHONPATH=python/src python -m casiowin_zh.portable_package /path/to/rom.bin --out local/portable
./build/casiowin-installer portable-check /path/to/rom.bin local/portable
./build/casiowin-installer portable-apply /path/to/rom.bin local/portable local/installed
./build/casiowin-installer portable-undo local/installed/flash.bin local/portable local/restored
```

`portable-recover-stock` and `portable-recover-localized` accept an interrupted
local image and the original matching package, with a new output directory.
The host checks both projected OS endpoints, checksums, protected ranges and
resource digests (when applying or restoring the localized OS). Bootcode and
storage are preserved. The private `host-plan.bin` is a local transaction
record, not a signature or device admission certificate. Keep the original
full ROM separately; never send the generated images or archive to hardware.
The device Add-in still uses its existing fixed admission policy.

The dynamic storage mapping and timed NOR recovery tests now cover the recovered corpus in Emu98’s host model. See the [qualification notes](docs/portable-02xx.md#dynamic-storage-mapping-and-timed-nor-recovery-2026-12-12). The page-level execution session also passes host NOR testing across all 33 recovered samples. An isolated, harness-armed `ZHPORT.G1A` test target now connects that session to the SH4A RAM worker and the existing manager UI. The heap-scratch revision now builds with the pinned fxSDK and completes native Add-in install on disposable 02.05 and 02.09 virtual ROMs, plus a separate native 02.05 uninstall preserving updated user storage. This is not physical qualification; the normal checker and the fixed physical candidate do not enable dynamic writes. See [current limits](docs/portable-02xx.md#portable-execution-session-and-ui-2026-12-12).

## Offline recovery

Before experiments on a virtual flash, create a locally verified recovery archive:

```sh
./build/casiowin-installer backup /path/to/rom.bin local/zh-cn local/backup
./build/casiowin-installer compact /path/to/rom.bin local/backup/recovery.bin local/compact
./build/casiowin-installer recover-stock local/interrupted/flash.bin local/backup/recovery.bin local/recovered
```

`recover-localized` restores the localized endpoint instead. The archive contains
both complete variants of the five affected sectors (640 KiB plus a 16-byte header).
The host tool verifies both known OS fingerprints, rejects OS damage outside
those sectors, and preserves the boot sector and current storage bytes. Keep this archive private:
it contains original firmware bytes. The optional `compact` command produces a
random-access deduplicated `ZH_PAGE.BIN` (336 KiB for the audited baseline). Both
archive formats can restore either endpoint. Keep the original backup off-device.
This is offline file recovery, not a physical
Bootcode recovery procedure or protection against actual hardware power loss.

## Build the calculator Add-in

Install [fxSDK](https://git.planet-casio.com/Lephenixnoir/fxsdk), SuperH GCC and
[gint](https://git.planet-casio.com/Lephenixnoir/gint) (2.9 or newer). Use the SDK's
CMake toolchain and G1A generator:

```sh
fxsdk build-fx
```

The result is `build-fx/ZHCHK.G1A`. The Add-in does not embed any ROM or locale
payload; place the three locally generated `ZH_*.G1L/G1N/BIN` resource files in
storage memory alongside it. F2 runs read-only checks. F3 additionally streams every target sector through a reusable 4 KiB RAM buffer and reports the number of required erases. F4 verifies a locally generated `ZH_PAGE.BIN` against both firmware
endpoints and requires a unique, exact contiguous copy in storage. F5 checks an ephemeral
source plan after closing the files and rehearses all five sectors using a
read-only on-chip RAM routine and dedicated stack. EXIT quits. There is no
Flash programming option. Hardware compatibility remains unverified.

See [build and locale guide](docs/build.md) for more details.

## Resource audit

The local [resource-first audit](docs/build.md#resource-first-localization-audit) indexes
stock message/bitmap tables and static string references, and optionally ranks native draw
trace candidates from the existing navigation corpus. No ROM or audit output is distributed.

## Development checks

```sh
poetry run poe check
ctest --test-dir build -C Release --output-on-failure
```

CI also checks C++ formatting and runs clang-tidy on host C++ sources, and
cross-compiles the Add-in with a pinned fxSDK image. Set `CASIOWIN_TEST_ROM` to run
the additional local ROM reproduction tests. Run the [opt-in Emu98 downstream
regression](docs/build.md#opt-in-emu98-downstream-regression) with your own ROM
and separately built Emu98 CLI. All machine, CPU and peripheral emulation is
owned by the separate [Emu98 project](https://github.com/maxmixalex/emu98).
Historical emulator research patches are frozen reproduction artifacts, not a
maintained fork. New SH3 whole-machine checks use the external CLI; the small
native renderer fixture remains a localization-specific unit test until the
full-machine routes cover its assertions. See [SH3 downstream boot regression](docs/build.md#sh3-downstream-boot-regression). A separate opt-in [NOR recovery and guest RAM test](docs/build.md#virtual-nor-recovery-and-ram-execution) verifies virtual transactions; it is not packaged in `ZHCHK.G1A`.

## License

Project code: [GPL-3.0-only](LICENSE). The Fusion Pixel Font glyph bitmaps
retain SIL OFL 1.1; see [third-party notices](licenses/README.md). CASIO firmware,
ROMs and trademarks are not licensed by this project.
