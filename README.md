# Dead Space Ignition PS3 Port (Archived)

> **状态：已封存。**
>
> 本仓库是 PS3 版 **Dead Space Ignition（导火索，NPUB30269）** 的静态重编译
> 归档。Xbox 360 版本的重编译难度更低，已成为当前继续推进的路线，因此 PS3
> 路线停止开发并封存，仅保留源码、脚本、技术记录和可复现元数据。
>
> 当前路线：[SomJsA/Dead-Space-Ignition-Port](https://github.com/SomJsA/Dead-Space-Ignition-Port)
> （Xbox 360）。

## 封存说明

| 项目 | 内容 |
|---|---|
| 平台 | PlayStation 3 |
| 游戏 ID | `NPUB30269` |
| 主移植底座 | `ps3recomp v0.18.0`，源码提交 `4e8f3ca` |
| 归档状态 | 开发停止，只读参考 |
| 停止原因 | Xbox 360 路线重编译难度更低，并已转入持续开发 |
| 仓库内容 | 移植源码、研究脚本、文档、测试夹具和小型元数据 |
| 不包含 | 游戏 PKG、RAP、`EBOOT`、解密资源、生成代码、VM、构建产物、用户存档 |

这是一份工作区快照，不是当前可玩版本。归档前已验证 Windows D3D12 启动、
RSX 绘制、输入、音频和 PS3 原生存档路径；Android 端仍有显示一致性、同步和
性能问题，未达到三玩法稳定 30 FPS 的验收门槛。

详细边界和沿用方式见 [ARCHIVE_NOTICE.md](ARCHIVE_NOTICE.md)，外部依赖版本见
[DEPENDENCIES.md](DEPENDENCIES.md)。

---

## 原工作区说明（历史）

这个工作区用于把 PS3 版 **Dead Space Ignition（中文包名“导火索”，
NPUB30269）** 从零售 PKG 推进到可分析、可重编译、最终可原生运行的项目。

已完成 RPCS3 headless 安装与解密、PPU/SPU lifting、`clang-cl` 构建和首次
native bring-up。当前程序能打开 1280x720 D3D12 窗口，并执行游戏自己的 RSX
clear/draw 与 shader pipeline，但**实际可玩性未通过**：正常启动仍是纯黑
窗口，主线程卡在 `cellSpursEventFlag(0x0052B580)`；无音频路径则进入
`draws: 0`，同样没有画面。原始游戏数据只保存在本机并默认被 Git 忽略。

下文保留的是早期 bring-up 阶段的记录，不代表归档时的最终状态。后续输入、
音频、原生绘制的进展以及失败实验，见 `HANDOFF.md`、`PROGRESS.md` 和
`docs/performance/`。

## 早期 Bring-up 状态（历史）

| 项目 | 状态 |
|---|---|
| 游戏包副本 | `game/PS3导火索.zip`，1,694,751,919 字节 |
| 游戏包 SHA-256 | `2A6CBF6085ECB783DCCB32FEA25E0F69B228E3C6D53DB7D634F87C8C5D9D2670` |
| PKG 安装 | RPCS3 headless 安装完成，312 个文件 |
| 游戏 ID | `NPUB30269` |
| Content ID | `UP0006-NPUB30269_00-IGNITION00000001` |
| 本体 PKG | `1游戏本体.pkg`，1,694,745,216 字节，328 个条目 |
| 补丁 PKG | `2游戏补丁.pkg`，6,080 字节 |
| RAP | `3游戏补丁许可证.RAP`，16 字节 |
| 解密 `EBOOT.ELF` | 已生成，2,714,456 字节 |
| Loader 分析 | 2467 个函数，278 个导入，21 个库 |
| PPU lifting | 7482 个 lifted 入口，7 个 C++ 分块，约 375.8 MiB |
| SPU 图像 | 3 个静态 ELF + 2 个运行时 raw job module |
| 构建 | `clang-cl 23.1.4` + Ninja 成功，Debug exe 约 104 MiB |
| 首次运行 | D3D12 窗口、RSX clear/draw、guest shader pipeline 已执行 |
| 实际可玩性 | **未通过**；客户区黑屏，菜单和输入尚不可用 |
| 主移植底座 | `ps3recomp v0.18.0`，源码提交 `4e8f3ca` |
| 项目骨架 | `port/ds-ignition/` |
| Python 环境 | `.venv/` 已安装 `ps3recomp` 依赖 |

## 目录

```text
.
├─ game/                 原始包与解包后的 PKG（不提交 Git）
├─ tools/ps3recomp/      固定版本的 ps3recomp 源码
├─ tools/ps3recomp-sdk/  官方 Windows SDK 运行时
├─ tools/pkg-tools/PyKG/ PKG 检查/解包 GUI
├─ tools/ps3dk/          可选 PS3DK host tools
├─ port/ds-ignition/     本项目从官方模板建立的移植工程
├─ analysis/             loader、imports、disassembly 等中间结果
├─ artifacts/            日志、截图、测试记录
└─ scripts/              可重复执行的提取、检查与流水线脚本
```

## 路线

1. 已完成：用 RPCS3 安装 PKG 并生成 `EBOOT.ELF`。
2. 已完成：用 `ppu_loader.py` 生成函数表、导入 NID、TOC 和段布局。
3. 已完成：提取并 lifting 3 个静态 SPU 图像。
4. 已完成：PPU lifting、HLE NID 表生成和首次构建。
5. 已完成：捕获并 lifting 2 个运行时 SPURS job module。
6. 已完成：首次启动到 D3D12 画面和 RSX guest draw。
7. 下一步：处理剩余 9 个 unresolved NID、SPURS event-flag 完成信号和菜单交互验证。

详细说明见：

- [开工状态与下一步](docs/00-status.md)
- [工具链与替代方案调研](docs/10-toolchain-research.md)
- [游戏包信息与移植风险](docs/20-game-notes.md)
- [执行流水线](docs/30-workflow.md)
- [Bring-up 记录与剩余问题](docs/40-bringup-log.md)

## 项目管理

- [项目状态](PROJECT_STATE.md)
- [待办](TODO.md)
- [进展日志](PROGRESS.md)
- [经验收获](LEARNINGS.md)
- [技术决策](DECISIONS.md)
- [VM 测试](docs/VM_TESTING.md)

## 快速检查

```powershell
.\scripts\preflight.ps1
.\scripts\run-port.ps1
```

## 法律与仓库边界

只处理你合法拥有的游戏副本。仓库不包含游戏解密密钥，也不应提交
`EBOOT.BIN`、解密后的 `EBOOT.ELF`、PKG、RAP、提取资源或由游戏二进制生成的
大段 C++。它们已被 `.gitignore` 排除，只在本机工作区使用。

