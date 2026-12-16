# CASIOWIN zh-CN

面向第一、第二世代 fx-9860G 系列黑白图形计算器 SH3／SH4A 02.xx 原厂系统的简体中文本地化项目。

[English](README.md) · [汉化覆盖矩阵](https://maxmixalex.github.io/casiowin-zh/)

## 支持范围

当前维护两个 OS 02.05.0201 目标配置：Roadstar 定制构建与另一份原厂 SH4A 参考构建。兼容性 SHA-256 仅覆盖 OS 区域 0x10000–0x24FFFF（2304 KiB），不比较 Bootcode、设备识别码或用户存储。安装／卸载前后另核对本机整个 Bootcode，写入范围仍限定在五个系统扇区。Python 编译器自动识别 OS；CMake 默认 Roadstar，另一构建使用 `-DPROFILE_FILE=python/src/casiowin_zh/data/targets/casio-02050201-installer.json`（建议使用绝对路径）。两个构建须使用对应的安装器及归档，不能混用。
包含 638 项 G1N 菜单、34 项独立 E-CON3 位图菜单、41 项已启用的系统消息、1696 条上下文翻译规则、10 条精确像素文本规则、19 条网格小字号标签规则、2 个动态数值前缀标签、118 项特殊绘制标签、3 项动态采样间隔单位、动态总采样时长及 14 份 E-CON3 帮助文档。
正文与帮助统一采用完整 7×7 缝合像素字体，帮助保留八行滚动布局。
不包含输入法、BASIC 编码扩展或内嵌仿真器。

**SDK 安装器候选，尚未发布实机安装版。** `ZHINST.G1A` 是可选构建的中文安装／卸载程序；默认 `ZHCHK.G1A` 仍为只读检查器。所有写入验收均在独立的 Emu98 虚拟 Flash 中进行，尚不能作为实体设备安全证明。不得将仿真镜像刷入实体机。

### 第一、第二世代 SH3／SH4A 跨版本汉化

正式目标仅包含具备原厂 Add-in 支持及电脑传输能力的 fx-9860G 系列第一、第二世代 SH3／SH4A 02.xx 系统，涵盖 SD、AU、Slim 和各地区 ROM 变体。
排除无法安装 Add-in 的原生 fx-9750G／Graph 35+ 低配系统、无法连接电脑的 fx-7400G 系列，以及 01.xx、03.xx／GIII。
已运行兼容完整 9860 系统的机器按实际 OS 判定，不按机器原有型号限制。

[四状态回放记录](docs/portable-workflows-20261216.md)涵盖 21 份 SH3 和 30 份 SH4A 样本，含 1 份重建的 02.02 参考。**816/816 项应用专项和 255/255 项基础专项均在 Emu98 通过。** 每份系统在四种语言状态下各回放 130 个检查点。未启用中文和切回英文时，全部画面与原厂英文逐字节一致。

跨版本构建补齐了求解器的上下限、左右式、求解失败提示、动态绘图等待提示及早期 02.02 小数位弹窗。LINK 和 E-CON 的修复见[前次验证记录](docs/portable-coverage-20261216.md)。统计范围限于列明的仿真操作。SH3 02.06 仍缺可核验样本，全系统文案与实机安装尚未完成验收。

Slim 使用小于 64 KiB 的无损紧凑 G1L，保留完整 BASIC Token 表。详见 [SH3 验证记录](docs/sh3-port-02xx.md)和[原厂语言测试](docs/sh3-native-language-qualification.md)。

跨版本虚拟镜像编译器使用局部指令、资源及空间检查，而非完整 OS 指纹白名单。
实体机安装器准入仍仅限上述两个配置。各固件的构建与运行验证见
[固件采集及移植记录](docs/firmware-intake-02xx.md)；虚拟构建通过不代表实机安装合格。

独立的仿真专用压缩管理器候选（`ZHCMP.G1A`，`CSW_BUILD_COMPRESSED_ADDIN=ON`）先进行快速只读预检，确认后才生成或校验本机原厂 OS 的 LZ4 备份，在安装／卸载进度页显示实际进度，并用增量补丁逐页重建。现有实机候选及其准入条件不变。详见[压缩恢复与集成验证](docs/compressed-recovery.md#compressed-manager-integration-virtual-candidate)。

压缩候选四个输入文件为 `ZHCMP.G1A`、`ZH_PATCH.BIN`、`ZH_CN.G1L`、`ZH_MENU.G1N`；原厂备份 `ZHBACKUP.BIN` 由计算器生成（8.3 文件名限制）。安装完成并重启确认正常后，可将管理器、对应补丁和本机备份完整复制至电脑或 SD，再移除内部副本；两份语言资源仍须保留原位置。维护前将三个文件传回内部存储根目录。直接使用 SD 作为恢复数据源尚未验收，不提供该选项。

## 安装器候选与本地打包

可选 SDK 构建 `ZHINST.G1A` 是「fx-9860G 系列简体中文汉化管理器」。HOME 显示实际 OS 版本、SH3／SH4A 架构与固件指纹识别的安装状态。F1 安装／卸载，F2 设置（不兼容时两项均隐藏），F6 帮助。F1 进入只读预检，预检通过即为唯一确认页（F1 确认、F6／EXIT 取消）。写入时五段进度条以点阵显示已完成的 4 KiB 回读，最终校验时逐渐填黑，每读取 32 KiB 固件更新一次；全部摘要匹配才表示成功。完成后反白提示按机背 RESTART 键。安装器屏蔽 gint 自动 MENU／关机等快捷操作，保留原有 Macronix CFI/JEDEC、扇区保护及看门狗检查条件。**此候选尚未完成实体设备准入，不是发行版。** `ZHUI.G1A` 为仿真器授权的界面测试版，默认 `ZHCHK.G1A` 仍为只读版。

```sh
fxsdk build-fx -c -DCSW_BUILD_INSTALLER_CANDIDATE=ON
fxsdk build-fx
./build/casiowin-installer package /path/to/rom.bin local/zh-cn build-fx/ZHINST.G1A local/package
```

打包命令仅生成本地文件。`device/` 有四个文件：Add-in、G1L、G1N 及 `ZH_PAGE.BIN`；不需要设备端 `ZH_PATCH.BIN`。`backup/` 保存完整原始 ROM 及恢复归档，必须留在电脑上。候选不得当作已验收的实机安装包使用。

在虚拟机中，直接从 `device/` 一次导入四个文件即可。按 F1 预检，只有预检通过页重新按 F1 才会写入；F6 或 EXIT 返回 HOME，HOME 按 EXIT 退出。预检失败不写入固件。完成界面出现且校验通过后才进行冷启动；写入失败时保留电源和备份，不要复位。安装后仍沿用原厂 SYSTEM → LANG 的消息语言（固定安装包为 Chinese-Z10，新版可移植模拟器候选为 Chinese）和菜单语言（Chinese）设置，卸载前先恢复为 English。卸载只恢复审计过的固件扇区，不删除 `ZH_CN.G1L`、`ZH_MENU.G1N`、`ZH_PAGE.BIN` 或其他用户文件；恢复成功且 RESTART 后可按需手动删除两个语言文件，保留恢复归档与电脑端备份。安装器不会在修改运行中的 OS 后调用原厂设置或文件写入接口。重启后重新打开管理器，在 F2 设置中使用上下键分别选择「消息语言」和「菜单语言」，F1 中文、F2 英文；显示原厂接口实际读取的当前选择。中文仅在已安装且原厂返回的语言资源与审计资源逐字节摘要匹配时可选，不依赖列表固定索引。F6 帮助的 F1–F4 分别选择消息、菜单、补丁、使用指南，上下键滚动。写入开始即锁定设置；完成后按 EXIT 仅返回显示「需要重启」的锁定 HOME，必须按机背 RESTART 后重新进入。

## 编译资源及离线安装演练

需要 Python 3.12+、Poetry 2、CMake 3.20+、C++20 编译器，以及自行合法取得的
受支持设备原始 4 MiB ROM。所有工具均不连接实体设备。

```sh
poetry install
poetry run casiowin-zh /path/to/rom.bin --out local/zh-cn
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --config Release
./build/casiowin-installer check /path/to/rom.bin local/zh-cn
./build/casiowin-installer apply /path/to/rom.bin local/zh-cn local/installed
./build/casiowin-installer undo local/installed/flash.bin local/zh-cn local/restored
```

资源编译生成 `ZH_CN.G1L`、`ZH_MENU.G1N`、`simulation-overlay.json` 及
`ZH_PATCH.BIN`。可逆补丁仅含必须修改的范围，由用户自己的 ROM 在本地生成，
不直接分发生成数据。输出目录必须为新目录。安装、卸载演练产生离线 `flash.bin`
副本，原文件保持不变。生成镜像只用于仿真测试。

## 统一离线事务

跨版本 SH3/SH4A 汉化现可共用同一个主机程序，不必针对每种固件重新编译：

```sh
PYTHONPATH=python/src python -m casiowin_zh.portable_package /path/to/rom.bin --out local/portable
./build/casiowin-installer portable-check /path/to/rom.bin local/portable
./build/casiowin-installer portable-apply /path/to/rom.bin local/portable local/installed
./build/casiowin-installer portable-undo local/installed/flash.bin local/portable local/restored
```

`portable-recover-stock` 和 `portable-recover-localized` 可用原先匹配的本地包恢复中断镜像，输出至新目录。验证包含完整双端 OS 摘要、原厂校验和、保护范围及安装汉化时的资源摘要；保留 Bootcode 和用户存储。`host-plan.bin` 仅为私有离线事务描述，不是签名或实机准入凭据。保留独立的原始 ROM 备份，不得将这些镜像或归档刷入实机。计算器端 Add-in 仍使用原有固定准入策略。

动态存储映射和 NOR 擦写、中断恢复已在 Emu98 主机侧模型中完成跨固件验收，详见[验证记录](docs/portable-02xx.md#dynamic-storage-mapping-and-timed-nor-recovery-2026-12-12)。逐页执行会话也已通过全部 33 份样本的主机 NOR 测试。新增独立、仅由仿真测试框架解锁的 `ZHPORT.G1A` 测试目标，将会话接入 SH4A RAM 写入程序及现有管理器 UI；临时堆内存方案已通过固定版本 fxSDK 交叉构建，并在 02.05、02.09 虚拟固件上完成原生 Add-in 安装，以及独立的 02.05 原生卸载（保留新增用户数据）。这不是实机验收。普通检查器和原有固定实机候选均未启用动态写入。详见[当前限制](docs/portable-02xx.md#portable-execution-session-and-ui-2026-12-12)。

## 离线恢复

开展虚拟 Flash 实验前，可创建本地恢复归档：

```sh
./build/casiowin-installer backup /path/to/rom.bin local/zh-cn local/backup
./build/casiowin-installer compact /path/to/rom.bin local/backup/recovery.bin local/compact
./build/casiowin-installer recover-stock local/interrupted/flash.bin local/backup/recovery.bin local/recovered
```

`recover-localized` 则恢复到已验证的汉化版。归档保存五个受影响扇区的完整原版与汉化版（640 KiB 加 16 字节头），恢复时校验两个 OS 摘要，拒绝其他 OS 区域损坏，并保留当前引导区和用户存储。归档含原厂固件字节，只在本地保存。`compact` 将重复的 4 KiB 页面去重，
生成可随机访问的 `ZH_PAGE.BIN`（已验证基线为 336 KiB），两种归档均可供离线恢复。
完整备份仍必须保存在设备之外。此功能是离线镜像恢复，不代表实体机 Bootcode 恢复或断电安全已经验证。

## 编译计算器端 Add-in

安装 [fxSDK](https://git.planet-casio.com/Lephenixnoir/fxsdk)、SuperH GCC 和
[gint](https://git.planet-casio.com/Lephenixnoir/gint)（2.9 或以上版本），使用 SDK
提供的 CMake 工具链和 G1A 生成工具：

```sh
fxsdk build-fx
```

输出 `build-fx/ZHCHK.G1A`。程序不内嵌原厂 ROM 或本地化数据；将本地生成的
G1L、G1N 和 BIN 三个文件放入存储内存根目录。F2 执行只读预检，F3 额外使用一块 4 KiB RAM 分页构造每个目标扇区并统计所需擦除次数。F4 验证本地生成的 `ZH_PAGE.BIN` 的双向固件指纹，
并检查存储区中是否存在唯一、连续且逐字节一致的副本；F5 在关闭文件和切换运行环境后
再次核验数据源，使用片上 RAM 和专用栈执行五个扇区的只读交接演练；EXIT 退出。
该 Add-in 不提供 Flash 写入功能，实机兼容性尚未验证。

译文编辑、预览、构建及验证方式见[构建及本地化指南](docs/build.md)。

## 代码检查

```sh
poetry run poe check
ctest --test-dir build -C Release --output-on-failure
```

CI 还包含 C++ 格式检查、主机端 clang-tidy 以及固定版本 fxSDK 交叉编译。
设置 `CASIOWIN_TEST_ROM` 可运行额外的本地逐字节资源复现测试。
整机仿真由独立的 Emu98 项目负责。使用自己的 ROM 与独立编译的 Emu98 CLI，
运行[整机下游回归测试](docs/build.md#opt-in-emu98-downstream-regression)。CPU、硬件外设及整机兼容问题由 [Emu98](https://github.com/maxmixalex/emu98) 统一维护；本仓库内历史仿真研究补丁仅用于复现旧证据，不再维护仿真器分支。SH3 整机回归使用外部 CLI；原生绘制夹具暂保留，用于整机尚未覆盖的汉化函数级断言。参见 [SH3 整机引导回归](docs/build.md#sh3-downstream-boot-regression)。
独立的[虚拟 NOR 恢复与 RAM 执行测试](docs/build.md#virtual-nor-recovery-and-ram-execution)不链接到 `ZHCHK.G1A`。

## 许可

项目源代码采用 [GPL-3.0-only](LICENSE)。缝合像素字体字模保留 SIL OFL 1.1，
参见[第三方许可](licenses/README.md)。CASIO 原厂固件、ROM 与商标不属于本项目的授权范围。

## 字符串资源审计

[资源优先审计](docs/build.md#resource-first-localization-audit)可在本地索引原厂消息、菜单位图与静态字符串引用，并通过自动采集绘制调用筛选待核查文本。不会发布 ROM 或审计数据。
