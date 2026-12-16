# Portable coverage · 2026-12-16

For the latest application counts and build digests, see the [51-sample workflow replay](portable-workflows-20261216.md). The results below describe earlier runs.

[Matrix](index.html) · [Machine-readable results](portable-coverage-20261216.json) · [Archive history](firmware-intake-02xx.md) · [UI audit](portable-ui-audit.md)

## What the numbers mean

An application cell represents one OS digest and one application. A partial
cell can be supported by an entry screen, a softkey or a specific operation.
A full cell requires the previously documented dedicated workflow. Even a
full cell says nothing about other screens, unusual errors or physical I/O.
The matrix includes earlier evidence. It does not measure how many source
strings were translated.

| Architecture | Samples | Dedicated workflow | Partial | Without evidence |
| --- | ---: | ---: | ---: | ---: |
| SH3 | 21 | 64 | 272 | 0 |
| SH4A | 30 | 11 | 469 | 0 |
| Total | 51 | 75 | 741 | 0 |

The previous 39 × 16 matrix had 602 populated cells. The reconstructed
02.02 reference supplies the missing 16. Roadstar supplies eActivity,
CONICS, RECUR, PRGM, LINK and MEMORY. Twelve further SH3 windows add 192
cells. Entry checks only add partial evidence. The AU 02.00 SET UP screen
and the GIIs 02.03 menu also close two separate resource gaps.

The unverified SH3 02.06 lead remains visible with a question mark.
It has no image, digest or replay and cannot be included as a tested OS.
The physical installer allowlist and fixed production packets are unchanged.

## Archive provenance and identity

The InstallShield reader now finds the smaller PE streams in the early
02.01 packages. Four original updaters yielded 30 checksum-valid payloads.
Duplicates count once by SHA-256 over the OS interval [0x10000, 0x250000).
RCDATA numbers identify resources within one installer. They are not
device model names.

| Source | SH3 RCDATA newly represented in the matrix | Already represented |
| --- | --- | --- |
| [TI-Planet 4389](https://tiplanet.org/forum/archives_voir.php?id=4389) | 3072, 3073, 3074, 3075 | 3071 |
| [TI-Planet 4396](https://tiplanet.org/forum/archives_voir.php?id=4396) | None | 3040, 3041 |
| [CASIO Japan](https://support.casio.jp/download.php?cid=004&pid=1090) | 3072, 3073, 3074, 3075 | 3071 |
| [TI-Planet 491300](https://tiplanet.org/forum/archives_voir.php?id=491300) | 3071, 3072, 3073, 3075 | 3074 |

The old unconditional byte insertion at compressed offset 0x3000 could
corrupt an SH3 instruction near 0x43ba while leaving the OS checksum valid.
The affected byte can encode a literal, a reference or control bits. The
reader now recognizes five exact compressed contexts, then checks the
decoded 256-byte window against a separately verified page. An unrecognized
stream must decode unchanged. The decoder also checks full input consumption,
output length, OS marker and checksum. This fixes the stock OSUpdate loop on
`e0c853f074a6`, `a5119fe0e554`, `d3a697ae4019` and `6cec3a098dc7`.
The emulator and boot conditions remain unchanged.

The historical reference was recorded under the prefix `8f42899d8752`.
The reconstruction uses the owner's 2011.0801.1932 image and the
[2011.0801.1921 archive](https://bible.planet-casio.com/common/casio/os_boot_setup/fx9860_g3/os/2.02.bin).
The two exact source OS hashes, donor regions, checksum update and full
result hash are in [the reconstruction tool](../tools/recover_0202_reference.py).
Only the 12-character prefix was recorded historically. The full hash in
this report identifies the reconstructed test fixture. This is not a second
independently sourced factory dump.

## Native screens and language fallback

Seventeen samples ran 26 checkpoints each in four independently booted states,
giving 1,768 LCD captures. The unmodified OS with the same staged resources,
inactive English and English restored through SYSTEM must agree across
all 1,024 bytes at every checkpoint. Chinese entry screens must be distinct.
The test checks reviewed Chinese title or softkey pixels on all 16 apps,
plus the menu, SET UP, E-CON help, LINK send and backup. It also checks
help scrolling and the return paths. The RUN history and editable names
are excluded from the reference regions.

LINK appends a native value to message IDs 553–555. The temporary string
loses the original resource pointer. Translating those prefixes in G1L
caused the labels to disappear and prevented the complete row rules from
matching. Preserving the exact native prefixes lets the existing row rules
draw both the label and the value. The test checks each Han glyph directly,
including the different field offsets on SH3 and SH4A.

Two samples, RC3072 02.01 and Roadstar 02.05, also ran 12 LINK checkpoints
in four states for another 96 captures and a total of 1,864. The sequence covers USB and 3pin,
wake on and off, and the four capture destinations. It finishes on the
initial screen. No cable transfer or external probe is simulated by this test.
Application names, program tokens, variable identifiers, user data and
native file or resource names retain their original identity.

## Early SH4A dialogs and E-CON2

The [deep replay log](portable-deep-20261216.json) separates the discovery
build from the build with the new translations. The two 02.02 rows share
code. Only the 2011.0801.1921 archive is an independently obtained original.

On the discovery build, the reconstructed 02.02 and Roadstar 02.05 each ran
1,034 paths. Those paths yielded 776 and 885 distinct stock LCD images.
Both English states matched the stock LCD on every path. The eActivity
optimization screen intentionally shows work in progress. On Roadstar,
the initial English status check sampled a busy NOR chip. Both English
passes were repeated in batches from the same menu snapshots with a wait
after the capture. All four states were also checked separately on that
operation. The screenshot was unchanged and the NOR became idle.
These split runs establish LCD equality. The focused runs below also check
the union of observed MMIO addresses against stock in a single audit.

The early release uses different display calls for regression headings,
delete prompts, program search, spreadsheet graph selection and reset
dialogs. The portable catalog adds 47 caller aliases, eight new sites and
eleven text rules. The selected spreadsheet rows now use the same translated
labels as the unselected rows while retaining native field widths. E-CON2 reuses three verified Mini
translations for sampling and checks the native record groups for six
conductivity and two photogate subtypes. An ambiguous or altered group
does not qualify for the legacy mapping. The fixed installer is unchanged.

| Patched OS | Paths | Paired Grid fields | Pixels checked | Matched softkeys |
| --- | ---: | ---: | ---: | ---: |
| 02.02 reconstructed | 96 + 32 | 434/434 | 239,904 | 336/336 |
| 02.02 original archive | 96 | 355/355 | 185,304 | 260/260 |
| 02.05 Roadstar | 90 | 356/356 | 190,806 | 234/234 |
| Total | 314 | 1,145/1,145 | 616,014 | 830/830 |

All 1,256 focused captures passed the four-state replay checks. Both English
states matched stock byte for byte. On the same 128 reconstructed reference
paths, visible words with a matching translation in the existing catalog
fell from 86 distinct caller/source/word combinations to zero. A word can
be a review hint even if the final rendering is intentional. The paired field
total excludes 33 unpaired or obscured draws and native ASCII glyphs.
Only softkeys with an exact table match enter the softkey total. Editable names such as the preview
title, sensor names entered by users, model names, mathematical identifiers
and program tokens are retained. No global text replacements are used.

The additional 02.02 check reads final LCD pixels independently of the
drawing trace. Each sample passed 21 fields on 16 pages, or 4,200 checked
pixels, including every sensor variant. The check rejected the prior reset
dialog and the intermediate untranslated conductivity preview. The general
layout audit also reports a copied message prefix that loses its Chinese
glyphs, even if string pairing fails. The old LINK capture produced three
such findings. Each corrected LINK capture passed all three rows.

## Offline recovery

Twenty-one additional OS windows passed host installation, uninstall,
both recovery directions and rejection of unrelated damage. The TimedNor
test interrupts the first operation of installation and removal with three
possible outcomes each, then tests recovery to both endpoints. This gives
126 interruptions and 252 recoveries. The corresponding two matrix rows
now have evidence for 51 of 51 samples including 30 prior results. No
physical flash or compressed device installer was exercised.

A separate extended TimedNor run covered three OS windows. The test
interrupts each erase and the first, middle and last program operations
when present in each sector. Every interruption is tried with three
outcomes and recovery to both endpoints. The two 02.02 samples each
passed 108 interruptions and 216 recoveries. Roadstar passed 138 and
276 respectively. In total, 354 interruptions and 708 recoveries
passed with blank virtual storage. Nine negative checks per sample
also passed. These are separate from the basic 21-sample run.

The reconstructed initialized image had insufficient contiguous erased
space for the virtual NOR fixture. Its actual storage was left intact.
Host install, uninstall and both recoveries succeeded on complete copies
of both initialized images. The deep NOR run on a fully initialized
Roadstar copy also passed after increasing the time allowance for
extended runs. Its repeated cases are excluded from the totals.

## Reproduce privately

Use the [pinned Emu98 source](portable-ui-audit.md) and a fresh output
directory for each run. The matrix survey itself uses the normal CLI.
Keep every image, resource, raw trace and screenshot with personal data
private. The archive reader never executes the installer.

```sh
export PYTHONPATH=python/src:python/tests
python tools/extract_casiowin_updater.py "$UPDATER" "$PRIVATE/decoded"

python python/tests/portable_matrix_integration.py --emu98 "$EMU" \
  --model fx-sh3-gii-experimental --archive "$GII_ARCHIVE" --out "$PRIVATE/gii"
python python/tests/portable_matrix_integration.py --emu98 "$EMU" \
  --model fx-sh3-boot-experimental --archive "$AU_ARCHIVE" --out "$PRIVATE/au"
python python/tests/portable_matrix_integration.py --emu98 "$EMU" \
  --model gii-sh4a-experimental --archive "$GIIS_ARCHIVE" --out "$PRIVATE/giis"
python python/tests/portable_matrix_integration.py --emu98 "$EMU" \
  --model gii-sh4a-experimental --initialized "$ROADSTAR" --out "$PRIVATE/road"
python python/tests/portable_matrix_integration.py --emu98 "$EMU" \
  --paired "$PRIVATE/road/paired" --link-options --out "$PRIVATE/road-options"

python tools/recover_0202_reference.py "$OWNER_0202" "$ARCHIVE_0202" "$PRIVATE/reference.bin"
python python/tests/portable_transaction_integration.py --installer "$INSTALLER" \
  --nor "$TIMED_NOR" --out "$PRIVATE/transactions.json" "$GII_ARCHIVE"
```

The SH3 UI survey keeps the Boot/OS prefix, supplies empty virtual storage
and runs the native first-use sequence, import and cold readback. This also
applies to full Japanese updater images with bundled factory storage.
The separate transaction test retains the complete input, including storage. An
initialized SH4A test copy uses native USB, cold restart and retrieval of
both resources. For the reconstructed fixture, keep the owner's initialized
virtual storage after 0x250000. The reconstruction tool emits only a prefix.
Each public LCD digest is SHA-256 of the per-page `lcd_sha256` object encoded
as sorted, compact UTF-8 JSON without a trailing newline. Different user
storage or settings may produce a different full-screen hash.

The route names in the deep replay log are inputs to the existing
`--filter` option. Use a clean directory and stage the current resources
again after a Mini catalog change. Run the following from the project root
with the observer build. Set `PAIR` to the 02.02 archive's `paired`
directory from the matrix survey.

```sh
export PYTHONPATH=python/src:python/tests
selection=$(python - <<'PY'
import json
from pathlib import Path
log = json.loads(Path('docs/portable-deep-20261216.json').read_text())
groups = log['route_groups']
print('^(' + '|'.join(groups['common'] + groups['sensor_variants']) + ')$')
PY
)
python python/tests/portable_ui_audit.py --emu98 "$EMU" \
  --staged "$PAIR/staged.bin" --model gii-sh4a-experimental --factory \
  --filter "$selection" --verify-english --out "$PRIVATE/early"
python python/tests/portable_0202_pixels.py "$PRIVATE/early"
```

For an initialized reference, omit `--factory`. Its second run uses only
the `related` group. Roadstar uses only `common`. Each focused pair digest
is SHA-256 of sorted, compact JSON mapping the route name to the stock
and Chinese LCD hashes in that order. The underlying firmware, snapshots
and traces stay private.
