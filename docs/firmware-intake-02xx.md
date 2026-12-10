# SH4A GII 02.xx firmware intake and localization

## Current scope

Full monochrome SH4A fx-9860GII-class OSes with native Add-in support are
the target, irrespective of the original hardware model. Stock reduced
fx-9750GII / Graph 35+ OS support and its dedicated menu mapping are removed.
Existing converted devices running a compatible full GII OS remain in scope.
Seven evidenced target version families: 02.02, 02.03, 02.04, 02.05, 02.07,
02.09, 02.11. The historical SH4A inventory additionally includes 02.10,
whose known stock Graph 35+E sample is outside the release scope. 02.06 and
02.08 belong to the SH3 line; SH3 and 03.xx/GIII are excluded. Version
labels are not an admission gate. A genuinely new Add-in-capable build
requires its own instruction and resource checks.

## Evidence and regressions

The 17 distinct ROM windows in the earlier full-GII corpus passed portable
body/menu/context/raw-menu/grid-mini composition and exact inverse checks.
Historical archives provided additional full-GII builds; do not count duplicate
OS windows as new builds. [Archive intake run](https://github.com/maxmixalex/casiowin-zh/actions/runs/48491430196).
The 02.05 reference and the owned Roadstar-derived sample have differing
provenance and header fields. The firmware matrix reports both header and
resource families independently.

Public archive root:
https://bible.planet-casio.com/common/casio/os_boot_setup/

The previous four-sample Mini archive regression passed:
https://github.com/maxmixalex/casiowin-zh/actions/runs/48510977959 .
Partial archive images were padded only for virtual compilation and reversal,
not actual-machine tests. No source ROM was uploaded.

| Target sample | Mini labels | Help documents | Line records | Older variants | Status |
| --- | ---: | ---: | ---: | ---: | --- |
| Owned 02.02 | 51 | 14 | 354 | 5 | Full composition and local viewport/preview tests |
| fx-9860GIIs 02.03 | 55 | 14 | 354 | 5 | Archive build and inverse |
| fx-9860GII 02.04 (2015-02-26) | 55 | 14 | 354 | 5 | Archive build and inverse |
| Owned 02.05 | 118 | 14 | 359 | 0 | Full composition and local viewport/preview tests |
| fx-9860GII 02.07 | 118 | 14 | 359 | 0 | Archive build and inverse |
| 02.09 / 02.11 | — | — | — | — | Portable Mini regression remains pending |

## Legacy Mini update

The 02.02 viewer stores the document base in the original stack frame
(SP+76), rather than modern R9. Its end-of-document flag and continuation
also differ. The old configuration preview uses a name buffer at SP+0
rather than SP+52. Both old code shapes are checked locally, with decoded
Mini call targets. An unmatched preview falls back to stock without
preventing an independently verified help port. Unknown resources remain
native. The modern renderer's default instruction sequence is unchanged.

Owned 02.02 local virtual-ROM tests with unmodified Emu98 e255cc0:
11 reachable complete help documents, 313 single-line scrolls, 568400
glyph-pixel comparisons, stable bottom and exact return to top; all tested
routes retained the complete flash. Five preview routes matched stock
English frames and passed 756 checks of native numeric and translated-unit
pixels. The old probe editor uses the native F2 route. The other three
documents are compiled but have not received complete viewport testing.
The previous owned 02.05 tests covered 11 documents, 318 scrolls and
592088 glyph pixels, plus seven inactive-language checks. This is not
evidence for all remaining untranslated labels or all region variants.

Re-run local regressions using legally acquired original ROMs:
```sh
CASIOWIN_TEST_ROM=/path/to/205.bin CASIOWIN_TEST_PORT_ROM=/path/to/202.bin \
  PYTHONPATH=python/src python -m unittest discover -s python/tests
```

`python/tests/mini_viewport_integration.py` supports the legacy routes
via `verify_viewports(..., legacy=True)` on a native-language-selected,
disposable virtual image and a matching main-menu snapshot.

The remaining full-GII work is 02.09/02.11 Mini regression, additional
legacy source/caller coverage and device-specific installer validation.
The generic halfword-aligned SH jumps remain shared by the full-GII
compiler; dedicated reduced-model logic is not maintained. No physical
writer check was relaxed and no Emu98 source was changed.
