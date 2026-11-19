# PS3 静态重编译工具链调研

更新时间：2026-10-31

## 结论

主路线应使用 `sp00nznet/ps3recomp`。它是目前少数把 PS3 静态重编译所需环节
放在同一棵树里的活跃开源项目：ELF/PRX 分析、PPU/SPU lifter、HLE 模块、
LV2 syscall、Cell runtime 和 D3D12/Vulkan/Metal 后端都已具备。

`PS3DK` 不应替代 `ps3recomp`。它是面向 PS3 原生程序的现代交叉编译 SDK，
适合:

- 写 PS3 homebrew；
- 构建/验证 PRX/SPRX；
- 生成测试用 PS3 可执行文件；
- 研究 Cell 平台 API 与 ABI。

它不能把零售游戏的 PowerPC 二进制自动转换为 x86-64 原生程序。

## 主工具链

| 工具 | 用途 | 本项目选择 |
|---|---|---|
| [ps3recomp](https://github.com/sp00nznet/ps3recomp) | PPU/SPU lifting、runtime、HLE | 主底座，固定 v0.18.0 |
| [RPCS3](https://github.com/RPCS3/rpcs3) | 动态模拟、日志、正确性参照、导出解密 ELF | 仅作参照和取 ELF |
| [Ghidra](https://github.com/NationalSecurityAgency/ghidra) | PowerPC 手工逆向、调用图、伪 C | 补分析，不替代 lifter |
| [PyKG](https://github.com/AphelionWasTaken/PyKG) | PS3 PKG 检查/提取 | 已下载 |
| [PkgToolBox](https://github.com/seregonwar/PkgToolBox) | PS3/PS4/PS5 PKG GUI 工具 | 备选 |
| [pkgrip](https://github.com/qwikrazor87/pkgrip) | 快速 PKG 提取，Linux 优先 | 备选 |
| [PS3Dec](https://github.com/Redrrx/ps3dec) | Redump ISO 解密 | 当前包是 PKG，不是 ISO |
| [RenderDoc](https://renderdoc.org/) | D3D12/Vulkan 帧分析 | 后期图形调试 |

`ps3recomp` 当前 v0.18.0 的 Windows 状态是“可构建并运行已重编译标题，
使用 D3D12”；Linux 的 Vulkan 后端仍在推进，macOS 使用 Metal。当前项目
优先 Windows。

## 参考移植工程

| 工程 | 价值 |
|---|---|
| [sp00nznet/flow](https://github.com/sp00nznet/flow) | 最简单的完整案例，适合学习工程结构和分析产物 |
| [sp00nznet/twistedmetal](https://github.com/sp00nznet/twistedmetal) | 零售规模的 Windows/D3D12 实战 |
| [sp00nznet/shadowofthecolossus](https://github.com/sp00nznet/shadowofthecolossus) | 零售 PS3 标题与 CMake 组织 |
| [undecuple/project-helghast](https://github.com/undecuple/project-helghast) | Killzone 3、Vulkan/Proton 方向 |
| [arnaldolima1/gow-ascension-pc](https://github.com/arnaldolima1/gow-ascension-pc) | 复杂零售标题的探索性流程 |

这些项目适合学习结构，不应直接复制其中的游戏数据、密钥或版本相关地址。

## PS3DK

当前上游是
[FirebirdTA01/PS3DK](https://github.com/FirebirdTA01/PS3DK)。截至
2026-10-31，最新 release 为 v0.27.0，当前文档写的是 PPU/SPU GCC 16.1.0；
SPU 后端从 GCC 9.5 前移。你提到的 GCC 12.4/9.5 应视为较早版本。

它的价值是给 PS3 目标编译代码，而不是把 PS3 目标代码反编译到 PC。除非
后续需要：

- 给 Dead Space Ignition 写一个 PS3 侧探针 PRX；
- 验证某个 Cell API 的行为；
- 构造最小复现程序；

否则不应当把主工程构建切到 PS3DK。

## 不建议纳入主路线

- 闭源 Sony SDK、泄露的开发套件或来源不明的密钥；
- 只有 PKG 下载/安装功能、没有提取能力的下载器；
- 只支持 PS Vita 的 `pkg2zip`；
- 只能处理 disc ISO 的 `PS3Dec` 直接用于当前数字 PKG；
- 直接使用未审查的“一键 PS3 to PC”脚本承诺。

## 环境判断

| 需求 | 当前状态 |
|---|---|
| Python 3.10+ | 有，3.10.11 |
| ps3recomp Python deps | 已有独立 `.venv` |
| CMake | 4.3.4 |
| Visual Studio 2022 Build Tools | 已安装 |
| Ninja | 随 VS Build Tools 提供 |
| clang-cl | LLVM 23.1.4，已安装 |
| 游戏包 | 已复制并解包 |
| 解密 ELF | 缺失 |

