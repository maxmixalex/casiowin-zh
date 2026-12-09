# SH7305 / 4 MiB CASIOWIN compatibility research

Checkpoint: 2026-12-10. Emulator-only research; no new installer target is admitted.
The scope is the GII-era black-and-white SH4A platform, not all SH4A calculators.
GIII 03.xx requires a separate memory-map and device audit. This is not an
exhaustive historical firmware catalogue.

## Provenance

Local owner-provided complete ROMs: RDSTAR_ROM.BIN and RDSTAR_3_ROM.BIN
(same 02.02 OS digest); RDSTAR_3_2_05.BIN (02.05).

Downloaded 02.09 CASIO Russia ZIP SHA-256:
`2217f9ca13129379bca5307f0276463a8e115b611d63877bd0139b698606e17a`.

Downloaded 02.11 Planète Casio archived updater ZIP SHA-256:
`423bf8c894d138c7f65108f6fdbcda59949cd66eddaccfbdf67f2ddd6cc2eea6`.

The Russian 02.04 ZIP obtained during the investigation is incomplete (missing
ZIP end records; contained executable incomplete). Its hash is
`51bc85121999f61c5ee8c73bd3b67b005c7c47013f91761f3f0091d2db66c6c8`.
Do not treat it as a usable firmware sample.

The newer updaters contain seven SH4A PE RCDATA resources numbered 3080–3086.
Offline extraction proceeds via InstallShield overlay, embedded MSI compound
streams, PE resource directory and 4 KiB ring-buffer LZSS decompression.
Decoded payload size is 0x270000 bytes. The 02.11 archive repeats five
02.09 payloads byte-for-byte; only resources 3080 and 3083 are new OS builds.
No updater executable was run. No proprietary binaries are included here.

## OS identities and raw erased regions

OS offsets are [0x10000, 0x250000); original big-endian additive checksum
at 0x24fff8. All nine distinct extracted SH4A OS payloads passed the original
checksum. Hashes cover exactly the OS region, not the owner's boot or storage.
Version labels refer to the build family, not a verified System screen;
the 02.05 owner's image still has a 02.02 header field.

| Family | RCDATA | OS SHA-256 | Checksum | Largest FF run (bytes) |
|---|---|---|---|---:|
| 02.02 | owner | 36455f06a633bcc5eb87ffcc6c25971e811e05b0ae7a92f1b5bac8b53efaacee | 0e5fe647 | 75925 |
| 02.05 | owner | 21e8993c44dab771fe8eafe57792461f83f70471607e4485806bcb8b63cf91da | 0e39f0fb | 60103 |
| 02.09 | 3080 | 70f3667f451bd13568a0c38adc2768bab540419d9d7f626e61b419d0cc653bf8 | 0f2e15d4 | 168546 |
| 02.09 | 3081 | 844538347c91386d4cfd61380d5a1a7ca9347ab36e581846459d2c807db61529 | 0f2e14f7 | 168546 |
| 02.09 | 3082 | bdcb1bc8cae81c70e62163a9b9c753f4718a60b1de4ac7e2560b05ddbcc4a918 | 0f4d5a2d | 186278 |
| 02.09 | 3083 | 030998bde10bd968faebfadbcefdebfaa92d9a4d7ee909e072d5bc47e1354274 | 0f2e14cf | 168546 |
| 02.09 | 3084 | 0b94151dd7b58d69b33d899f28730c37bd67e83fa75be88cc8d44774e0ac924b | 0f2e1400 | 168546 |
| 02.09 | 3085 | 50bdda9b864ea1b0f70bf741b74b90800888941e855a6e67d42142cf285992f4 | 0f2e1454 | 168546 |
| 02.09 | 3086 | d1497561dfebdb76180ab324694c8bbfc025cc47e94cba32563484409a676667 | 0f319807 | 168958 |
| 02.11 | 3080 | 3643db302ada7cc971c3f0e71f8406618f590439b0490373834c35a59bbb6dcf | 0f220fd8 | 159921 |
| 02.11 | 3083 | e61c311119c4a7e3ea3033d9091a9d3c7ba275a24b03a3b6aca0e0e026afe737 | 0f220ede | 159921 |

Raw FF runs are NOT proof of unused executable space. References, reserved
regions, alignment, erase-sector ownership and runtime usage still require
per-build analysis. Current production installer checks exact supported OS
fingerprints, patch bounds/original bytes and the recovery-file placement;
unknown builds are rejected. No dynamic allocator has been admitted.

## Cross-boot regression

Use the owner-provided 02.05 full ROM as the baseline. Preserve [0,0x10000)
and [0x250000,0x400000); substitute only the checksum-verified OS.
The helper in tools/sh4a_matrix.py accepts a locally obtained decoded donor,
not a Windows updater. It refuses existing output paths and checksum errors.
Generated images are emulator-only.

Emu98 e255cc0-derived local research build, timed NOR. The baseline 02.02
and 02.05 each reached main menu, RUN-MAT, evaluated 2+3=5, and returned
to menu, no CPU exceptions or illegal instructions. Nine distinct 02.09 /
02.11 candidates all reached OSUpdate, not the normal menu, after 72 million
cycles; zero CPU exceptions or illegal instructions and unchanged complete
candidate images. Their initial LCD rasters share SHA-256 prefix
81812186a7a4b7a4. A representative 02.09 build still remained in OSUpdate
after 300 million cycles; clean storage, donor boot block, both combined,
and a secondary region initialization did not resolve the condition.
The RTC counter is implemented and advances; tracing showed the firmware
leaves RTC polling and repeatedly enters USB detection. Root cause of the
OSUpdate exit condition remains unverified. Do not bypass that condition
or declare a boot pass based on lack of CPU exceptions.

## Resource portability

All seven 02.09 builds share identical English native resource tables:
1150 messages (format 2.09), 1119 menus (format 2.07).
Table SHA-256:
6a191ffafc29061c800a4525660ad1ad4e49a3c571546c34953b7e897a86b060,
b1d911eb794bffdcf351828ae3754e7c68a16aeca2d9020bde44909503ef9e90.

Both distinct 02.11 builds share 1195 messages and 1151 menus (format 2.17).
Table SHA-256:
0e1fb34f84f5875c7706cf03449236d48c4423c4c0ea04ef595ed302f46f8649,
25e4a544fcacd23f51b02e3fabd2402c4e69814ee68620e35f6a0c624ac9188e.

Share translation resources by audited table identity, not OS version alone.
Code hooks, patch placement and recovery configuration remain per-build.
No new OS is yet admitted as a localization/installer target.

## Local helper verification

Reproduced all nine previously generated cross-boot candidate images
byte-for-byte using the helper; confirmed original boot and storage bytes
preserved. Four malformed input cases rejected (empty, short, missing
signature, modified OS checksum). These are local tests, not GitHub CI.
