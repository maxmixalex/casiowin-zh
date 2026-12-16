# CASIOWIN-ZH

[English](README.md) · **简体中文**

为 fx-9860G 系列加入简体中文。主菜单、功能键、系统消息和内置帮助都能用中文显示，公式、变量和程序命令保留原来的写法。

**[下载 ZHINST.G1A](https://github.com/maxmixalex/casiowin-zh/raw/refs/heads/main/download/ZHINST.G1A)** · 0.37.0 · 479 KiB

<table>
<tr><th>主菜单</th><th>方程求解</th><th>图形分析</th></tr>
<tr><td><img src="assets/menu.png" width="100%" alt="中文主菜单"></td><td><img src="assets/solver.png" width="100%" alt="求解 X−2=0，左式与右式均为零"></td><td><img src="assets/graph.png" width="100%" alt="直线图与中文图形分析功能键"></td></tr>
<tr><th>计算设置</th><th>错误提示</th><th>内置帮助</th></tr>
<tr><td><img src="assets/setup.png" width="100%" alt="计算设置选项"></td><td><img src="assets/error.png" width="100%" alt="除以零的数学错误提示"></td><td><img src="assets/help.png" width="100%" alt="E-CON3 使用方法"></td></tr>
</table>

## 安装

一个安装器覆盖 fx-9860G、Slim 和 GII 系列的 51 种 02.xx 系统。安装器自动识别系统，在计算器上生成中文资源和卸载备份。

1. 将 **ZHINST.G1A** 传到计算器存储区根目录。传入前建议留出 **1 MiB** 空间。
2. 在主菜单打开 **ZH Install**，按 **F1** 检查，再按 **F1** 确认安装。确认前可按 **F6** 取消。
3. 安装会写入系统闪存，请保持供电。看到 **安装完成** 和 **系统校验通过** 后，按机背的 **RESTART**。
4. 打开 **SYSTEM → F3**，选中 **Chinese**，按 **F1**，再按 **EXIT**。按 **F6** 切到菜单语言，同样选中 **Chinese** 并按 **F1**。

<p align="center"><img src="assets/install.gif" width="512" alt="传入安装器、安装、重启、选择中文，随后使用方程求解器并查看帮助"></p>

## 切回英文与卸载

在 **SYSTEM → F3** 将消息和菜单语言都改回 **English**。随时可以再切回中文。

如需卸载，先切回英文，再打开 **ZH Install**，按 **F1** 检查，再按 **F1** 确认卸载。校验通过并重启后，即可删除安装器和它生成的三个文件。请在此之前保留 **ZH_CN.G1L**、**ZH_MENU.G1N** 和 **ZHBACKUP.BIN**。

## 许可

代码采用 [GPL-3.0](LICENSE)。中文字形来自[缝合像素字体](https://github.com/TakWolf/fusion-pixel-font)，采用 [SIL OFL 1.1](licenses/Fusion-Pixel-OFL.txt)。
