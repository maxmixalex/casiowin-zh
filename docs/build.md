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
- `installer/`: standalone Go generator for the native G1A installer.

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

Run the standard build without `--preview`, then run the Go installer generator
with the same ROM and the new resource directory. The builder verifies the exact
ROM, resource and overlay digests; reconstructs only the permitted OS sectors in
memory; checks the checksum and resulting digest; and emits the G1A exclusively
into a new file. It never writes a ROM image or touches a calculator.
The G1A includes a non-writing preflight (F2), explicit confirmation for install
or uninstall (F1), sector validation and final firmware verification. These
features are not a guarantee of recovery after power loss. The current artifact
is an emulator test candidate, not a validated physical-device release.

```sh
export CASIOWIN_TEST_ROM=/path/to/rom.bin
export CASIOWIN_TEST_RESOURCES="$PWD/local/zh-cn"
poetry run poe check
go test -v ./...
```

Local integration tests verify byte-for-byte compatibility with the audited
baseline. Public CI runs without firmware or generated resources.
