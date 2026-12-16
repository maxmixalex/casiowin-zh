# Portable UI audit

The [51-sample workflow replay](portable-workflows-20261216.md) supersedes the historical application counts below. See the [archive survey](portable-coverage-20261216.md) for sample identities, SH3 updater extraction and earlier tests. Physical installation remains unqualified.

The previous fixed-profile scanner did not exercise the portable renderer.
The opt-in `tools/emu98-portable-ui-audit.patch` adds a host-only Grid/Mini observer
to the pinned Emu98 test source (7839388751d8e90d6120147a3151fcce3e5db874).
It reads original Grid arguments and the mapped LCD row on return; it does
not change guest instructions, device state, or physical installation policy.
Use a separate checkout of that source, apply the patch, and build the CLI:

```sh
cd /path/to/private/emu98-checkout
git apply /path/to/casiowin-zh/tools/emu98-portable-ui-audit.patch
cmake -S . -B build-audit -DCMAKE_BUILD_TYPE=Release -DEMU98_QT=OFF
cmake --build build-audit --target emu98-cli --parallel
```

From the localization repository, use a private disposable stock ROM with
matching G1L/G1N staged by the original language-resource USB workflow:

```sh
PYTHONPATH=python/src:python/tests python python/tests/portable_ui_audit.py \
  --emu98 /path/to/emu98/build-audit/emu98-cli \
  --staged /path/to/private/staged.bin --model fx-sh3-gii-experimental \
  --no-econ --out /path/to/private/audit-sh3
```

For SH4A use `--model gii-sh4a-experimental` and `--factory` if the fixture
requires EXIT from the original initialization screen. The default route
corpus includes the larger E-CON suite; `--no-econ` omits that dedicated
suite but retains ordinary E-CON application entry and survey routes.
`--filter 'catalog|sys-reset|backup'` selects named paths for incremental
verification; `--verify-english` additionally checks the patched English and
restored English screens against stock. Every path reloads a clean menu
snapshot. The default batch size is 64 routes per CLI process. Use
`--batch-size` to change it. The first batch saves the original menu state,
and all subsequent batches reload it for every route. The optimization
progress checkpoint preserves its original timing. The guest then gets
500 million more cycles to finish virtual flash activity before the final
NOR status check. The extra frame separates the trailing draw calls from
the next trace and does not count as another route. Reports and images
stay in the private output directory.

## How to use results

1. Run the common corpus for representative SH3 and SH4A builds. Deduplicate
   key sequences and count distinct stock frames separately.
2. Compare each recorded English word with the actual final stock and Chinese
   pixels at the same position. Do not count intermediate overwritten text.
3. Group by native caller and exact original source. Reuse the shared context
   catalog where possible; mathematical symbols, user data, and native tokens
   require separate review, not global string replacement.
4. Bind groups to verified native message frames, original getter targets,
   message IDs and native buffer origins. Recheck all affected key paths in
   four language states before expanding the set of verified builds.

This is an evidence-driven review queue, not a string translation percentage.
The original pass below traced Grid only. The extended audit now also observes
Mini and the verified Grid-Mini wrapper, and compares native softkey bitmaps.
Untraced graphical drawing and overwritten labels remain unqualified.
Pixel equality at one position can miss shifted or partially changed words.
Neither candidate counts nor the deduplicated route count prove all branches
were visited. Keep native files, command syntax and mathematical notation
unless their actual UI context is reviewed.

## First full-system pass (2026-12-13)

| | SH3 GII 02.04 | SH4A Graph 75 02.05 |
|---|---:|---:|
| Routes | 515 | 515 |
| Unique stock LCD frames (per fixture) | 483 | 480 |
| Grid observations (per route, deduplicated) | 5,833 | 5,809 |
| Word/source/caller candidates | 331 | 67 |
| Existing-catalog candidate words | 257 | 1 |
| Existing-catalog source/caller pairs | 178 | 1 |

The reviewed batch covers 13 command-catalog categories in normal/reverse
mode, reset options and confirmations, backup menus, memory destination and
notification rows, E-CON homepage instructions and SH4A storage optimization
completion. Earlier SH3 plural reset wording is checked against the exact
original message ID. All eight SH3 archives bind 71 additional message-frame
rules and five immutable E-CON rows; these are caller/state rules, not 76
independent translated strings. The four SH4A reference builds compose with
the additional scoped alias.

Four-language replay on the same 45 SH3 paths reduces existing-catalog
source/caller candidates from 78 to 5 and word-route hits from 254 to 23
(includes tokens and other review candidates). On the one SH4A optimization
path, the remaining candidate disappears. Across these 46 paths, all 184
LCD frames pass; stock and restored English are byte-identical. The SH3
run uses strict MMIO; SH4A has no new unknown accesses compared with stock.
All twelve reference builds compose and reverse exactly. No physical
installer admission is changed. The other scanned paths are not marked
resolved without a subsequent replay.

## Bulk layout pass (2026-12-13)

The portable catalogue now preserves native alignment for complete dialog
rows with explicit symmetric ASCII margins or strongly indented right
alignment. The original 17-cell interior, trailing blank, and mixed-script
pixel width determine placement. Split fields, native values, unmatched
layouts and the fixed catalogue retain their existing behavior. This is
not a blanket centering rule for all UI strings.

The same Grid observer now records both stock and Chinese draws. The
`layout` report checks actual mapped rules for width, bounds and overlap;
paired rows must survive in both final LCD frames before their Han glyphs,
spacing, cleared field pixels, alignment and dialog edges are checked.
Overwritten/unpaired draws and special date/duration layouts have separate
counters. Native ASCII glyph interiors, Mini, graphics and softkeys are
not independently raster-verified by this checker.

| Evidence | SH3 02.04 | SH4A 02.05 |
|---|---:|---:|
| Full two-state pass, center normalization | 515 routes | 515 routes |
| Paired translated fields passing raster checks | 1,647 | 1,814 |
| Final center/right four-state replay | 69 routes | 96 routes |
| Final paired fields passing | 128 | 216 |
| Centered rows passing | 35 | 42 |
| Right-aligned fields passing | 6 | 17 |
| Final layout candidates | 0 | 0 |

The first pass flagged a translated background beside a dialog as an edge
change; the final checker limits that comparison to the native border.
The final replay checks 660 LCD frames, 210,630 field pixels and 4,928
border pixels, with exact English fallback and no new unknown MMIO. It
covers affected paths selected from the full trace, not a second full
1,030-path pass. Both ANOVA fixtures, SH3 E-CON dialogs, and the clean
legacy SH4A 76-page survey also pass their reviewed layout checks. All
12 reference builds compose and reverse exactly, with unchanged language
resources. Other historical opt-in full-screen fixture goldens have not
all been requalified; this is not complete UI or physical-device admission.

Final visual review identified a false alignment inference in the reset
confirmation list: `Storage Memory` has symmetric-looking margins but
shares the left alignment of `Main Memory` or `Add-In`. Group members,
selector labels and known sentence fragments are now excluded from isolated
centering. Eight affected reset routes (32 frames) were replayed after
this refinement; all 28 paired fields pass and the list alignment is
preserved. Counts in the preceding table describe the preceding scan stages.

## Follow-up: grouped headings, short choices and high-priority Grid coverage

Storage/recall headings for graph, V-Window and picture memory are a reviewed
multiline group: both complete heading rows use the same dialog center, while
native number entry is unchanged. The eight verified SH3 reset-confirmation
frames now include the adjacent native `No :[F6]` message, not just `Yes`.
The host observer retains two-letter candidates and an optional native source
origin; the parser still accepts older trace records. Unknown short tokens are
reviewed separately instead of treated as independent translation defects.

The reviewed scan manifest, `data/targets/sh3-audit-extra.tsv`, adds 72 exact
catalogue bindings at 66 local drawing sites (70/64 on Slim). Each local frame
must match uniquely, retain the native call instruction, and pass its original
stack-source or exact immutable literal guard. This reuses the existing
catalogue rather than rewriting all matching strings. The additional guarded
SET UP rows include `None` and generated File1 through File6, and the math
binder covers native list/file/picture-number prompts, T-window limits and
recurrence initial-term fields. On GII 02.04 the total increases by 108
caller/state rules (1,656 to 1,764); this is not a count of new translations.

The same 118 selected SH3 routes were scanned after the first layout/reset
fix, then replayed after the additional binding batch. SH4A replay covers 50
selected routes and its final image is identical to the replayed image.

| Evidence | SH3 02.04 | SH4A 02.05 |
|---|---:|---:|
| Selected paths | 118 | 50 |
| Final four-language frames | 472 | 200 |
| Existing-catalog source/caller candidates before binding batch | 107 | 0 |
| Remaining existing-catalog source/caller candidates | 12 | 0 |
| Final paired translated fields passing raster checks | 614 | 168 |
| Final field pixels checked | 280,518 | 93,744 |
| Final border pixels checked | 704 | 640 |
| Final static/layout candidates | 0 | 0 |

English fallback and original staged images are byte-identical. The SH3 replay
reports no unknown MMIO; the SH4A replay introduces no new unknown accesses.
All 12 reference builds compose and reverse exactly; G1L/G1N are unchanged.
On GII 02.04, the native SET UP harness passes 288 positive and 378 negative
cases (4,508 CPU runs, including copy checks), and the numeric selector
harness passes 10 positive and 23 negative cases (76 CPU runs). The 173-test
Python suite with the private SH3 fixture reports 153 passes and 20 skips;
Ruff and Mypy pass. Other historical opt-in full-screen goldens have not all
been requalified. This incremental scan does not assert that every route from
the prior 1,030-route corpus is free of defects, nor does it cover Mini and
softkey text exhaustively. Physical installer admission and the application
coverage matrix are unchanged.

## Extended batch sweep (2026-12-13)

The route corpus now includes the existing deeper math, inference, E-CON
sensor/form/storage/dialog regressions. It deduplicates 979 paths per
representative build. The full stock/Chinese Grid and first Mini-return
sweep has these results (before the following repairs):

| Evidence | SH3 GII 02.04 | SH4A Graph 75 02.05 |
|---|---:|---:|
| Paths | 979 | 979 |
| Distinct stock frames | 755 | 833 |
| Native Grid observations | 20,855 | 29,808 |
| Paired translated fields passing layout checks | 3,177 | 3,539 |
| Existing-catalog caller/source candidates | 28 | 2 |
| Native table-matched softkeys with exact expected bitmap | 2,034 | 2,053 |
| Native table-matched softkey discrepancies | 0 | 0 |
| Initial Mini return-column observations | 1,604 | 1,604 |

The native Mini observer now distinguishes a returned pixel column from
an observed changed-pixel extent. The latter is a lower bound, used for
zero-return help calls and the four-pixel Grid-Mini graph wrapper, not a
claimed complete glyph width. In the subsequent 206-path SH3 subset,
2,917 observations include 1,594 Mini delta and 48 Grid-Mini delta calls.
1,204 observations survive in the final stock raster. The default
`No Title` is retained in 118 preview paths; this originates in a formatted
editable name buffer. It is a review candidate, not permission to rewrite
user names or blindly translate all matching bytes. Brand identifiers and
numeric graph readouts are likewise preserved. A separate small SH4A
replay checks the new observer on help, previews and graph routes.

The softkey census extracts the visible 19 columns of each native 24-bit
row in all six slots, matches the original menu table and compares the
corresponding generated G1N raster. Multiple indistinguishable source
entries with differing output bitmaps are ambiguous. Unmatched bitmaps
include self-drawn softkeys and plot readouts; no blanket translation or
full coverage claim is made. The 4,087 table-matched slots pass on the
full two-state sweep. All paired Grid fields pass; this excludes occluded,
unpaired and special rows and is not a general aesthetic proof.

Reviewed repairs: seven SH3 groups (activity capacity and total-byte
suffix, free-space label, EXIT prompt, activity name, list deletion,
and root directory) at 13 local frame variants. Actual stock routes on
all eight SH3 archives locate the same seven groups. The native SP+0x5c
activity-name buffer is explicitly admitted only through the verified
caller/source rule. Three SH4A portable context rules fix the name prompt
and the complete run-configuration confirmation. The shared suppressed
second line stays suppressed, as with the original delete/read/overwrite
translations. The representative focused replay checks stock, Chinese,
patched English and restored English. All twelve reference builds reverse
exactly and retain their G1L/G1N bytes. No fixed-production catalogue or
physical installer admission changes. The full baseline report remains
separate from the focused post-fix report.

## Remaining Grid and sequence-editor batch

A scoped replay of 48 representative stock/Chinese routes and an additional
six sequence-editor routes on each architecture identified the missing SH3
sampling limits, converter completion, sensor hints and native sequence
editor labels. Five editor labels share the reviewed original immutable
table and two compiler layouts. The SH4A converter diagnostic requires a
longer unique local window; no ambiguous anchors are accepted.

The SH3 E-CON replay covers 24 paths in four language states; SH4A covers
21 paths and the final SH3 sequence-editor replay covers six paths. The six
sequence routes have zero remaining Grid candidates. On the same 21 SH4A
routes, word-route hits fall from 15 to 7. The residual review queue includes
scientific unit abbreviations, brands, editable names and a remaining
photogate hint. The native program syntax and editable names are preserved.
All eight SH3 archives and four SH4A reference builds compose and reverse
exactly. Physical-device admission and fixed-production catalogue are not
changed.

## Cross-generation application replay (2026-12-14)

Against b0bfb4c, four independently identified SH4A archives completed
a focused application sweep in stock English, Chinese, inactive English
and restored English. The corpus includes spreadsheet graph/recall/store
operations, finance dates and results, memory errors, eActivity file
optimization and save prompts, program completion, equation solver,
and power-setting states. The two later archives additionally cover
the native System version list and scrolling.

| OS digest prefix | Version | Paths | Paired fields passed | Pixels checked |
|---|---|---:|---:|---:|
| a2bdaf281c1b | 02.02 | 45 | 127/127 | 59,934 |
| 6aadf8bc18bb | 02.03 | 45 | 127/127 | 59,934 |
| 70f3667f451b | 02.09 SD | 51 | 130/130 | 61,656 |
| 3643db302ada | 02.11 | 51 | 130/130 | 61,656 |
| Total | | 192 | 514/514 | 243,180 |

All 768 LCD checkpoints retain exact English fallback and unchanged
original inputs. No residual existing-catalog Grid candidate, Mini
candidate or layout review item was reported in this scope. Review
of the remaining Grid hits identifies native language self-names,
financial variable identifiers (including PV, FV, PMT, CPN, PRC,
RDV and YLD), and user-visible resource filenames. They are intentionally
not rewritten. This is focused runtime evidence, not an assertion that
every application or UI string has been covered.

The remaining 22 application matrix gaps are attached to the unavailable
reference OS 8f42899d8752 (16) and Roadstar OS 21e8993c44da (6).
Neither is replaced by another OS with a similar version label.
Separately, an original-stock boot replay with a recent Emu98 0.2.1
acceptance CLI build and the SH3 GII experimental model found that
the known reference 62aab32111ef reaches the menu and RUN-MAT,
while a5119fe0e554, d3a697ae4019, 6cec3a098dc7 and e0c853f074a6
retain the same OSUpdate LCD across the attempted normal menu
navigation. No CPU exception or illegal instruction is reported;
that is not a boot pass. All four remain pending. No firmware
or emulator boot condition was changed, and no installer admission
or matrix status is expanded by this replay.
