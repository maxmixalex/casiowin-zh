# SH3 native language import and selection — 2026-12-11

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

Slim 02.00 remains blocked at original Bfile_CreateEntry (0x434): G1N is
28,682 bytes and imports, but the full G1L is 84,410 bytes. On the initialized
stock Slim archive, synthetic G1L files of 32,768 and 65,535 bytes import;
65,536, 65,537 and 84,000 bytes are rejected despite 1,572,864 bytes free.
This is a reproducible limit of the tested native Bfile path, not yet proof
of a limit for all native transfer paths or physical Slim hardware. Do not
remove any BASIC token entries, bypass file checks, or split the resource
without validating the original language-loader semantics. Straight string
pool deduplication alone would save 16,661 bytes in the stock Slim pool,
less than the 18,875 bytes needed to bring the full G1L under 65,536 bytes.

Run the opt-in regression with an original local archive prefix:

    PYTHONPATH=python/src python python/tests/sh3_emu98_language_integration.py --emu98 /path/to/emu98-cli --rom local.bin --model fx-sh3-boot-experimental

Use `fx-sh3-gii-experimental` for the four GII archives. Temporary images and
resource files are deleted at the end; no proprietary firmware is published.
