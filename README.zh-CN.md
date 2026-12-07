# CASIOWIN zh-CN

面向 CASIO SH4A 黑白图形计算器的原厂操作系统简体中文本地化项目。

[English](README.md)

## 支持范围

目前支持已验证指纹的道路之星 fx-9860GII SD SH4A、OS 02.05.0201。
包含 317 项菜单、41 项已启用的系统消息、627 条上下文翻译规则。
不包含输入法、BASIC 编码扩展或内嵌仿真器。

**尚未正式发布实机安装版。** 安装器已有仿真测试基础，但完整断电恢复和
实体机验收尚未完成。请勿在实机执行 NOR 写入；安装、卸载测试应在仿真器中
进行，F2 为无写入预检。

## 构建

需要 Python 3.12+、Poetry 2、Go 1.23+，以及自行合法取得的受支持设备原始
4 MiB ROM。构建工具检查 ROM 指纹，不连接设备，不写入实体 Flash。

```sh
poetry install
poetry run casiowin-zh /path/to/rom.bin --out local/zh-cn
go run ./installer -rom /path/to/rom.bin -resources local/zh-cn
```

资源编译生成 `ZH_CN.G1L`、`ZH_MENU.G1N` 和 `simulation-overlay.json`；
独立安装器构建器生成 `ZHINST.G1A`。输出目录必须是新目录。
G1A 包含针对指定 ROM 的扇区数据，故在本地生成，不在本仓库直接分发二进制。
译文编辑、预览与验证方式见[构建及本地化指南](docs/build.md)。

## 代码检查

```sh
poetry run poe check
go vet ./...
go test ./...
test -z "$(gofmt -l installer)"
```

默认 CI 无需原厂 ROM。设置 `CASIOWIN_TEST_ROM`，以及 Go 测试所需的
`CASIOWIN_TEST_RESOURCES`，即可运行本地逐字节复现验证。
整机仿真测试由独立的 Emu98 项目负责。

## 许可

项目源代码采用 [GPL-3.0-only](LICENSE)。融合像素字体衍生字模保留 SIL OFL 1.1，
参见[第三方许可](licenses/README.md)。CASIO 原厂固件、ROM 与商标不属于本项目的授权范围。
