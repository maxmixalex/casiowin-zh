# SH4A 02.xx portable raw-menu and grid-mini components

2026-12-10. Extends the portable main-menu/context renderer from d602b40.
The new components are host-only virtual-image experiments. Neither the
physical installer nor Emu98 is modified. 03.xx is outside scope.

## Raw soft-key bitmaps

`portable_raw_menu.py` identifies the native bitmap copy loop with a unique
instruction window, validates the continuation and decodes the RAM literal.
The legacy 02.02 loop copies from a saved source on the stack; the modern loop
uses R1. Both leave the original native rasters unchanged. The Chinese-language
guard redirects only the 34 original 24-byte bitmaps individually audited in
`data/targets/raw-menu-sources.tsv`. Missing or ambiguous bitmaps reject the
experiment. No whole-ROM hash or pre-registered OS hash is required.

## Grid-mini

`portable_grid_mini.py` locates the legacy or modern PrintMini grid prologue,
then binds graph/stat/bound caller groups via unique normalized local
instruction anchors. Unbound groups remain native; the two integral-bound
callers are admitted as a pair. The original table retains the exact source
text, coordinates, drawing mode and field widths. The generated code uses
the target's actual Print and native grid-mini continuation. Context text is
expanded only into verified erased bytes in the same *virtual* sector. The
original fixed 02.05 builder continues to reproduce its established OS digest
`b38b50e827569d51f22c2723ac9615ae72cd3150144be68718323d190883c025`.

## Verification

All 17 distinct local OS samples were compiled and restored byte-for-byte,
including the prior native message, main menu and context components. Six
02.04, seven 02.09 and two 02.11 donor OSes were independently re-extracted
from the archived original updater packages, checksum checked, and combined
with the owner's ROM for static tests. No donor or owner ROM bytes are included.

| OS family | Samples | Raw menu entries | Grid-mini entries | Bound pair |
| --- | ---: | ---: | ---: | --- |
| 02.02 | 1 | 34 | 18 | Not bound |
| 02.04 | 6 | 34 | 19 | Bound |
| 02.05 | 1 | 34 | 19 | Bound |
| 02.09 | 7 | 34 | 19 | Bound |
| 02.11 | 2 | 34 | 19 | Bound |

The actual whole-machine regression in `python/tests/portable_special_integration.py`
passed all 11 selected pages on owned 02.02 and all 15 on owned 02.05 with
unmodified Emu98 e255cc0. This checks native Bfile resource staging, six E-CON
soft-key pages, five graph/conic labels, and (02.05 only) three integral bounds
and the statistics list subname. Original English LCDs are pixel-identical;
Chinese grid-mini glyphs are compared against the source 7x7 font; integral
numeric and graph pixels outside the two translated fields stay unchanged.
No illegal instructions, CPU exceptions, or NOR write activity during the
screen replays. Full image reverse and original file integrity are checked.
An additional 02.02 sweep checked 27 graph/conic routes: 26 actual glyph
comparisons passed, and the remaining route displays the stock `Not Found`
exception instead of the anticipated y-intercept result. That dialog is
still untranslated. All 27 English comparisons passed. Newer donor samples
have static build/rollback evidence only for these new components in this run.

    PYTHONPATH=python/src python python/tests/portable_special_integration.py --emu98 /path/to/emu98-cli --rom local.bin
    CASIOWIN_TEST_ROM=/path/to/0205.bin CASIOWIN_TEST_PORT_ROM=/path/to/0202.bin PYTHONPATH=python/src python -m unittest discover -s python/tests

Locally 104 Python tests ran, 103 passed and one was skipped. Physical NOR
admission, cross-version installer integration, general Mini/scrolling help
and pixel-label paths, legacy unbound callers, new help-document translations,
and exhaustive runtime verification remain unfinished. Of the 14 existing
help documents, 9 match byte-for-byte in the representative 02.02/02.04
samples; 14 match 02.09/02.11. This is an inventory only, not a help port.
Erased virtual bytes remain candidates rather than proven safe physical caves.
