# CASIOWIN zh-CN

Simplified Chinese localization for the CASIOWIN operating system on SH4A Casio graphing calculators.

[简体中文](README.zh-CN.md)

## Status

The 0.35 migration restores the pre-IME 0.26 localization baseline: 317 reviewed menu labels, 41 active translated native messages (80 in the catalog), 627 contextual rules and 321 scoped system glyphs. ZHIME, ZHCFG and the legacy emulator are not part of the maintained package. The only supported ROM is the verified 4 MiB fx-9860GII SD SH4A Roadstar OS 02.05.0201 baseline. This is a **research migration, not a device release**.

## Build

```sh
poetry install
poetry run casiowin-zh /path/to/owned/rom.bin --out local/026
poetry run poe check
```

The output directory must not exist. The build accepts only the audited Bootcode and OS SHA-256 fingerprints and produces language resources and an offline simulation manifest, never a complete ROM or G1A installer. No physical-device access is performed. All three outputs reproduce 0.26 byte for byte. Set `CASIOWIN_TEST_ROM` to your own ROM to enable the private integration test. See [migration notes](docs/migration.md).

Emu98 is the intended external full-system integration test runner. Its CLI contract has not yet been finalized; the current tests do not require it.

## Acknowledgements

- [Fusion Pixel Font](https://github.com/TakWolf/fusion-pixel-font), by TakWolf and contributors, under SIL OFL 1.1. The migrated delta recipes preserve prior rasterization results; see `licenses/Fusion-Pixel-OFL.txt`.

CASIOWIN and Casio are trademarks of their respective owners. No original ROM, proprietary font file, personal calculator storage, or modified firmware image is distributed. Device installation remains unverified.
