# CASIOWIN-ZH

**English** · [简体中文](README.zh-CN.md) · [Compatibility matrix](https://maxmixalex.github.io/casiowin-zh/)

[![CI](https://github.com/maxmixalex/casiowin-zh/actions/workflows/ci.yml/badge.svg)](https://github.com/maxmixalex/casiowin-zh/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-GPL--3.0-blue)](LICENSE)

Simplified Chinese menus, soft keys, messages and help for the fx-9860G family. Formulas, variables and program commands keep their original syntax. Switch back to English or remove the patch at any time.

<table>
<tr><th>Main menu</th><th>Equation solver</th><th>Graph analysis</th></tr>
<tr><td><img src="assets/menu.png" width="100%" alt="Chinese main menu"></td><td><img src="assets/solver.png" width="100%" alt="Both sides of X−2=0 evaluated at X=2"></td><td><img src="assets/graph.png" width="100%" alt="Line plot and translated soft keys"></td></tr>
<tr><th>Setup</th><th>Error dialog</th><th>Built-in help</th></tr>
<tr><td><img src="assets/setup.png" width="100%" alt="Calculation settings"></td><td><img src="assets/error.png" width="100%" alt="Division by zero"></td><td><img src="assets/help.png" width="100%" alt="E-CON3 instructions"></td></tr>
</table>

## Compatibility

**0.36.0 RC1 is a test build.** The installer accepts two specific SH4A 02.05 systems. The preparation tool checks your backup against their exact OS fingerprints. Model and version labels alone cannot establish compatibility. The matrix above covers additional 02.xx systems tested in emulation.

> [!WARNING]
> Installation and removal write system flash. Both have been tested only in Emu98. A power loss on hardware can leave your calculator unable to boot. Try an emulator first, keep a complete backup and avoid hardware installation unless you can recover the OS.

## Prepare the files

1. Extract **CASIOWIN-ZH-0.36.0-rc1.zip**. You need Python 3.12 or newer and your own **4 MiB original ROM backup**. If you downloaded the GitHub source archive, follow the [build instructions](docs/build.md).
2. On Windows, drop your backup onto `prepare.cmd`. Otherwise run `python3 prepare.py "/path/to/backup.bin"` from the extracted directory. This runs offline and may take a few minutes.
3. Transfer all four files inside the generated `CASIOWIN-ZH` folder to the calculator's storage root. Keep the filenames unchanged and use files generated together.

| File | Purpose |
| --- | --- |
| `ZHINST.G1A` | Installation, language settings and removal |
| `ZH_CN.G1L` | Messages, glyphs and help |
| `ZH_MENU.G1N` | Soft-key menus |
| `ZH_PAGE.BIN` | Local installation and recovery data |

## Install and select Chinese

<p align="center"><img src="assets/install.gif" width="512" alt="USB transfer, Manager launch, installation, verification, restart, language selection, solver and help"></p>

*Recorded in Emu98 with waiting periods shortened. Key presses appear below the LCD.*

1. Open **ZH Install** from the main menu. Press **F1** to check compatibility, then **F1** to confirm or **F6** to cancel. Stop if the check fails or installation is unavailable.
2. Do not power off or restart during writing or verification. Press the rear **RESTART** button only after **安装完成** and **系统校验通过** appear.
3. Open **SYSTEM → F3**, select **Chinese** for messages, then press **F6** and select **Chinese** for menus. Alternatively, open the Manager, press **F2** and choose **F1** on each row. Keep both language files in place while using Chinese.

## Restore English or uninstall

Open the Manager, press **F2** and select **F2** on each language row to restore English. To remove the patch, keep all four files in place, return to the Manager home screen and press **F1** to check and confirm removal. Delete the files only after successful verification and restart.

Code is licensed under [GPL-3.0](LICENSE). Chinese glyphs come from [Fusion Pixel Font](https://github.com/TakWolf/fusion-pixel-font) under [SIL OFL 1.1](licenses/Fusion-Pixel-OFL.txt). The distribution contains no stock firmware. Keep your backup and locally generated files private.
