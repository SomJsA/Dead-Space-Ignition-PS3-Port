# Vendored Tools

这些目录已在本机准备好，但二进制与克隆默认由 `.gitignore` 排除。

| 目录 | 版本/来源 | 用途 |
|---|---|---|
| `ps3recomp/` | v0.18.0, commit `4e8f3ca` | 源码、分析工具、lifter |
| `ps3recomp-sdk/ps3recomp-v0.18.0-win-x64/` | 官方 Windows SDK | 预构建 runtime、headers、pipeline |
| `pkg-tools/PyKG/` | PyKG v0.0.6 | PS3 PKG 检查/提取 |
| `ps3dk/ps3-sdk-tools-v0.27.0-windows-x86_64/` | PS3DK v0.27.0 host tools | 可选 PS3 侧工具 |
| `rpcs3-source/` | RPCS3 源码快照 | ABI / HLE 行为对照，不参与构建 |
| `downloads/` | 原始下载包与校验文件 | 可重复安装 |

LLVM 23.1.4 安装在用户级目录：
`C:\Users\somjs\AppData\Local\Programs\LLVM\bin\clang-cl.exe`。

## 校验值

```text
ebe7ac55dfc663c843a5a787f8e047f384f02738e5674038e78dda5eca81ef64  ps3recomp-v0.18.0-win-x64.zip
6b6b0ddc9a250962de4adc268a93ef916508231c8e47cc342a4880d1ac5106e8  PyKG_Windows-v0.0.6.zip
5a5489ab4cbcd42386482c6e78a7c0c0aa84add12ef6c3a53701b718a6038ec5  ps3-sdk-tools-v0.27.0-windows-x86_64.zip
15e49aca3540991a6f28a0e57babab67da82155c4f73f79dd5e8666a851f9127  LLVM-23.1.4-win64.msi
```

PS3DK 完整 SDK 约 1.77 GB，当前没有下载。静态重编译主路线不需要它；只有
需要构建 PS3 目标 PRX 或最小复现程序时再安装。

本机 RPCS3 便携实例：

```text
D:\DS2HLE\host\rpcs3-latest\rpcs3.exe
```

GUI 的 `--installpkg` 路径曾卡在 “Loading games 0%”；自动化安装使用
`--headless --installpkg`，解密使用 `--decrypt`。

