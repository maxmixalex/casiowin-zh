# CASIOWIN-ZH

[English](README.md) · **简体中文** · [兼容性矩阵](https://maxmixalex.github.io/casiowin-zh/)

[![CI](https://github.com/maxmixalex/casiowin-zh/actions/workflows/ci.yml/badge.svg)](https://github.com/maxmixalex/casiowin-zh/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-GPL--3.0-blue)](LICENSE)

让 fx-9860G 系列用简体中文显示主菜单、功能键、系统消息和帮助。公式、变量和程序命令保留原有写法。可随时切回英文，也可以卸载。

<table>
<tr><th>主菜单</th><th>方程求解</th><th>图形分析</th></tr>
<tr><td><img src="assets/menu.png" width="100%" alt="中文主菜单"></td><td><img src="assets/solver.png" width="100%" alt="求解 X−2=0，左式与右式均为零"></td><td><img src="assets/graph.png" width="100%" alt="直线图与中文图形分析功能键"></td></tr>
<tr><th>计算设置</th><th>错误提示</th><th>内置帮助</th></tr>
<tr><td><img src="assets/setup.png" width="100%" alt="计算设置选项"></td><td><img src="assets/error.png" width="100%" alt="除以零的数学错误提示"></td><td><img src="assets/help.png" width="100%" alt="E-CON3 使用方法"></td></tr>
</table>

## 我的计算器能用吗？

**0.36.0 RC1 是测试版。** 安装器支持两份特定的 SH4A 02.05 系统。准备工具会读取你的完整备份，自动匹配系统指纹。仅凭型号或版本号无法确定兼容性。其他 02.xx 系统的模拟器测试结果见上方矩阵。

> [!WARNING]
> 安装和卸载会改写系统闪存。目前仅在 Emu98 验证，实机断电可能导致无法启动。建议先在模拟器中试用。保留完整原始备份，无法恢复系统时请勿在实机上安装。

## 准备文件

1. 解压 **CASIOWIN-ZH-0.36.0-rc1.zip**，准备 Python 3.12 或更新版本，以及自己计算器的 **4 MiB 原始 ROM 备份**。GitHub 的源码压缩包需要[自行编译](docs/build.md)。
2. Windows 下把备份拖到 `prepare.cmd` 上。其他系统在解压目录运行 `python3 prepare.py "/路径/备份.bin"`。处理过程完全离线，可能需要几分钟。
3. 将生成的 `CASIOWIN-ZH` 文件夹内的 **四个文件** 一起传到计算器存储区根目录。请保留原文件名，勿混用不同备份生成的文件。

| 文件 | 作用 |
| --- | --- |
| `ZHINST.G1A` | 安装、切换语言和卸载 |
| `ZH_CN.G1L` | 消息、字形和帮助 |
| `ZH_MENU.G1N` | 屏幕下方的功能键菜单 |
| `ZH_PAGE.BIN` | 安装和恢复系统所需的本机数据 |

## 安装与切换

<p align="center"><img src="assets/install.gif" width="512" alt="从 USB 传入文件，启动安装器，等待校验，重启后选择两项中文语言并展示求解器和帮助"></p>

*Emu98 录屏，等待时间已缩短。屏幕下方标出按键。*

1. 在主菜单打开 **ZH Install**。按 **F1** 预检，再按 **F1** 确认。确认前可按 **F6** 取消。若预检失败或没有安装选项，请停止。
2. 写入和校验期间不要断电或重启。仅在出现 **安装完成** 和 **系统校验通过** 后按机背 **RESTART**。
3. 打开 **SYSTEM → F3**，选择消息语言 **Chinese**，再按 **F6** 选择菜单语言 **Chinese**。也可重新进入管理器，按 **F2**，分别在两行按 **F1**。使用中文时请保留两个语言文件。

## 切回英文或卸载

进入管理器按 **F2**，在消息语言和菜单语言两行分别按 **F2** 即可恢复英文。若要移除补丁，保留四个文件，返回管理器首页按 **F1** 预检并确认卸载。校验通过并重启后再删除文件。

代码采用 [GPL-3.0](LICENSE)。中文字形来自 [缝合像素字体](https://github.com/TakWolf/fusion-pixel-font)，采用 [SIL OFL 1.1](licenses/Fusion-Pixel-OFL.txt)。分发包不含原厂固件，请勿分享备份或本地生成的文件。
