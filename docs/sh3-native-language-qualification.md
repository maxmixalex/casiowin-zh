# SH3 native language import and selection — 2026-12-11

The [2026-12-16 coverage report](portable-coverage-20261216.md) supersedes
the historical sample counts and SH3 updater blockers below. It distinguishes
application entries, dedicated workflows and physical installation.

Using unmodified Emu98 `6dca7bff60beb0738de91c3a7479aac9ee860281` and the
portable Mini compiler, the native first-use initialization (F6, EXE, MENU)
precedes original Bfile import of both G1L and G1N on a disposable stock ROM.
Both resources are independently cold-exported and compared byte-for-byte.
Only then is the verified portable OS composed with the staged storage.
No hardware or emulator admission policy is changed.

Seven independent SH3 archives (classic 02.00/02.01, AU 02.01, GII
02.00/02.01/02.04/02.08) passed native Chinese message and menu selection
via SYSTEM > LANG. Four common LCD frames (System Manager, main menu, STAT
list and TEST soft keys) matched the visually reviewed Chinese goldens on
all seven. Stock English, localized English and restored English frames
matched exactly; STAT list data-grid pixels remained unchanged. All replay
runs reported zero illegal instructions, exceptions and unknown MMIO;
flash was unchanged during language selection and the OS patch reversed
exactly to the staged stock image. This is a four-page regression, not full
application qualification or a physical installation test.

The original Slim 02.00 build was blocked at Bfile_CreateEntry (0x434): G1N is
28,682 bytes and imports, but the full G1L is 84,410 bytes. On the initialized
stock Slim archive, synthetic G1L files of 32,768 and 65,535 bytes import;
65,536, 65,537 and 84,000 bytes are rejected despite 1,572,864 bytes free.
This is a reproducible limit of the tested native Bfile path, not yet proof
of a limit for all native transfer paths or physical Slim hardware. Do not
remove any BASIC token entries, bypass file checks, or split the resource
without validating the original language-loader semantics. Straight string
pool deduplication alone would save 16,661 bytes in the stock Slim pool,
less than the 18,875 bytes needed to bring the full G1L under 65,536 bytes.

## Slim resource compaction (2026-12-11)

An 84,000-byte ordinary BIN file creates and cold-exports byte-identically
through the same native Bfile interface; the observed ceiling is specific
to G1L, not total free storage. The compiler preserves the full 6,025-slot
native Slim table (2,495 populated, 3,530 absent) and shares only identical
complete untranslated strings. The language name and the 41 translated
message offsets are kept distinct; no aliases into token bytes or partial
strings are emitted. Strict canonical parsing remains the default for stock
resource discovery and all other layouts. The opt-in compact reader accepts
only backward references to previously parsed complete entries.

The native table plus resource header shrinks from 76,448 to 59,831 bytes.
The 2,672-byte immutable Mini label/group/line index is placed beside the
relocated SH3 Mini wrapper in one checked virtual sector reservation.
All 70 labels/selectors, 14 documents, 354 line records and 102 auxiliary
glyphs remain. The new ZHM6 trailer has a 64-bit build-pairing tag, checked
by both Mini and pixel wrappers, so mismatched index/resource versions fall
back to the native path. It is a generated-asset pairing tag, not an OS
admission key or runtime checksum of every resource byte. The complete
G1L is 65,130 bytes; oversize builds fail before any virtual composition.

Using unchanged native instructions, the isolated getter inventory compares
stock, canonical translated and compact resources at every slot: 18,075
calls, identical output for all 6,025 canonical/compact slots and all 5,983
untranslated stock/compact slots. The full Mini fixture verifies 340
viewports, 326 one-line shifts, 682,176 glyph pixels and eight fallback
checks including both pairing-tag words. The preview suite verifies 11
fixed labels and 59 sensor selectors; the interval suite verifies six
units, 78 cases, numeric and outside-field preservation. The full original
language import, cold readback, four Chinese pages and English fallback
also pass on Slim with unmodified Emu98 6dca7bf. In the native BASIC editor,
2+3, If insertion and the original command hint match stock outside the
localized menu; a separately created 2+3 program executes to 5 in both
languages. All eight previously qualified SH3 archives now pass the
four-page whole-machine regression. Other application paths remain open.

Local before/after builds cover 29 distinct OS windows (8 SH3, 21 SH4A),
including recovered 02.05 reference and Roadstar resources. All reverse
exactly; the other 28 image/G1L/G1N hash triples are unchanged. Both fixed
02.05 installer package tests reproduce their original manifests. No
physical writer admission is relaxed, no emulator changes or real Flash
writes are involved.

    PYTHONPATH=python/src python tools/sh3-slim-message-integration.py --harness /tmp/sh3-render local-slim.bin

Run the opt-in regression with an original local archive prefix:

    PYTHONPATH=python/src python python/tests/sh3_emu98_language_integration.py --emu98 /path/to/emu98-cli --rom local.bin --model fx-sh3-boot-experimental

Use `fx-sh3-gii-experimental` for the four GII archives and
`fx-sh3-slim-experimental` for Slim. Temporary images and
resource files are deleted at the end; no proprietary firmware is published.
