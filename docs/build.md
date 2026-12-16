# Build and verify CASIOWIN-ZH

The distribution contains a local Python compiler and two fxSDK builds of the Manager. The compiler selects a target by SHA-256 over OS bytes `[0x10000, 0x250000)` of a 4 MiB backup. Bootcode, device IDs and storage never enter the published profiles.

| Manager build | Stock OS SHA-256 |
| --- | --- |
| CASIO | `918360b026a1a05f71bbecd7ad782d1125bd68a6552cd5e78c9643ea6c8feb7b` |
| Roadstar | `21e8993c44dab771fe8eafe57792461f83f70471607e4485806bcb8b63cf91da` |

The original fixed-layout profiles remain available for historical tests. Use the **manager** profiles below for 0.36. A generated `host-profile.json` is for offline testing only.

## Build a distribution

Start with `git clone https://github.com/maxmixalex/casiowin-zh.git` and run commands from the repository root with Python 3.12+, CMake, the fxSDK, sh-elf GCC and gint. The [CI configuration](https://github.com/maxmixalex/casiowin-zh/blob/main/.github/workflows/ci.yml) pins the toolchain image. Run the following inside the SDK environment in a writable checkout. Use an absolute source path without spaces if required by your SDK.

```sh
set -eu
targets="$PWD/python/src/casiowin_zh/data/targets"
for name in casio-02050201 roadstar-02050201
do
    dir="build-managers/$name"
    modules="$(dirname "$(command -v fxsdk)")/../lib/cmake/fxsdk"
    cmake -S . -B "$dir" -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_MODULE_PATH="$modules" -DFXSDK_CMAKE_MODULE_PATH="$modules" \
        -DCMAKE_TOOLCHAIN_FILE="$modules/FX9860G.cmake" \
        -DPROFILE_FILE="$targets/$name-manager.json" -DCSW_BUILD_INSTALLER_CANDIDATE=ON
    cmake --build "$dir" --target zhinst
    fxgxa -d "$dir/ZHINST.G1A"
    sh-elf-nm -n "$dir/zhinst" > "$dir/symbols.txt"
done
python3 tools/package_manager.py build-managers CASIOWIN-ZH-0.36.0-rc1.zip
```

The packager checks the configured target and the OS, archive and language digests compiled into each Add-in. It includes the corresponding sources and excludes local ROMs, generated language files, recovery pages and test images. Only share the original zip. Treat all four locally generated files as a matched set.

## Tests

```sh
export PYTHONPATH="$PWD/python/src:$PWD/python/tests"
python3 -m unittest discover -s python/tests
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build
ctest --test-dir build --output-on-failure
```

Private integration tests accept paths in `CASIOWIN_TEST_ROM`, `CASIOWIN_TEST_ALT_ROM`, `CASIOWIN_TEST_PORT_ROM` and `CASIOWIN_TEST_SH3_ROM`. Keep those files outside the repository. Locale strings and glyphs live in `python/src/casiowin_zh/data/locale/zh-CN`, source signatures and field origins in `data/targets`, and Manager display assets in `installer/assets`.

For the four-state replay use [Emu98](https://github.com/maxmixalex/emu98/tree/7839388751d8e90d6120147a3151fcce3e5db874) and `python3 python/tests/portable_workflow_integration.py --help`. The [workflow report](portable-workflows-20261216.json) identifies each OS, route set and localized endpoint. A full cell covers the named workflow and its checkpoints. It cannot establish that every possible screen, add-in or combination of inputs is translated.

For a Manager recording, configure a **separate host build** with the same `PROFILE_FILE`, `CSW_EMU98_CORE` and `CSW_EMU98_INCLUDE`. Build `emu98-sdk-tests`. Generate private test resources with `python3 -m casiowin_zh.portable_package --help`. In an isolated emulator, transfer the four files to a freshly initialized 16-app menu with no other Add-ins. Save a private flash snapshot, then run the following command with the relevant paths.

```sh
build-host/emu98-sdk-tests staged.bin private-resources ZHINST.G1A symbols.txt --record-staged lcd
```

The [Manager results](manager-0.36.0-rc1.json) include the exact file digests and LCD checksums for both targets. The test uses the supported NOR identification model, checks writes against a separate host reconstruction, records guest LCD frames and compares all 4 MiB after removal. The recording starts from the staged snapshot. The README also shows the preceding USB transfer. A second cold start at the verified installed endpoint isolates removal from any preferences changed during the demonstration. All power-cut tests use virtual flash. No physical device was qualified by these tests.
