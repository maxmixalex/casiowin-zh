# CASIOWIN zh-CN

Simplified Chinese localization for CASIOWIN on monochrome SH4A graphing calculators.

[简体中文](README.zh-CN.md)

## Compatibility

The supported target is the verified Roadstar fx-9860GII SD SH4A, OS 02.05.0201.
The locale currently includes 317 menu labels, 41 active system messages and
627 contextual translation rules. No input method, BASIC encoding extension,
or emulator is bundled.

**Not a hardware release.** The installer has prior emulator coverage, but
full power-interruption recovery and physical-device validation are incomplete.
Do not execute the NOR write operation on hardware. Use the simulator for
installation and removal tests; F2 is the non-writing preflight.

## Build

Requirements: Python 3.12+, Poetry 2, Go 1.23+, and a locally obtained exact
4 MiB ROM of the supported calculator. The build validates the ROM and does
not access any physical device.

```sh
poetry install
poetry run casiowin-zh /path/to/rom.bin --out local/zh-cn
go run ./installer -rom /path/to/rom.bin -resources local/zh-cn
```

The first command after installation generates `ZH_CN.G1L`, `ZH_MENU.G1N`
and `simulation-overlay.json`; the second generates `ZHINST.G1A`. The output
directory must be new. The G1A contains ROM-specific sector data, so it is
built locally, not included in this repository or redistributed as a binary.
See [build and locale guide](docs/build.md) for editing translations and previewing them.

## Development checks

```sh
poetry run poe check
go vet ./...
go test ./...
test -z "$(gofmt -l installer)"
```

The default CI requires no proprietary ROM. Set `CASIOWIN_TEST_ROM` and,
for Go, `CASIOWIN_TEST_RESOURCES` to run local byte-for-byte reproduction tests.
Full system testing belongs in the separate Emu98 emulator.

## License

Project code: [GPL-3.0-only](LICENSE). The Fusion Pixel Font-derived glyph
bitmaps retain SIL OFL 1.1; see [third-party notices](licenses/README.md).
CASIO firmware, ROMs and trademarks are not licensed by this project.
