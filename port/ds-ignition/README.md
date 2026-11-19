# Dead Space Ignition Recompilation Project

这是 `NPUB30269`（Dead Space Ignition / 导火索）的项目骨架，基于 `ps3recomp v0.18.0`
官方模板。

当前目录已完成首次构建，`build/DSIgnitionRecomp.exe` 可启动到 D3D12 窗口
并执行游戏 draw，但实际画面仍为黑屏。工程处于 bring-up 阶段，不是可玩版本，
主阻塞是 SPURS event-flag 完成信号。

## 输入

期望文件：

```text
game/work/NPUB30269/EBOOT.ELF
game/work/NPUB30269/PARAM.SFO
game/work/NPUB30269/vfs/...
```

`config.toml` 只是参考配置，当前 `ps3recomp` 工具不会自动读取它；路径仍需
由命令或 CMake 参数显式传入。

## 生成

```powershell
..\..\scripts\pipeline.ps1 -Action Load -Elf ..\..\game\work\NPUB30269\EBOOT.ELF
..\..\scripts\pipeline.ps1 -Action Lift -Elf ..\..\game\work\NPUB30269\EBOOT.ELF
```

## 构建

```powershell
cmake -S . -B build -G Ninja `
  -DCMAKE_C_COMPILER=clang-cl `
  -DCMAKE_CXX_COMPILER=clang-cl
cmake --build build
```

也可以从仓库根目录运行：

```powershell
..\..\scripts\build-port.ps1 -Parallel 4 -Reconfigure
..\..\scripts\smoke-run.ps1 -TimeoutSeconds 15
..\..\scripts\run-port.ps1
```

默认 `PS3RECOMP_DIR` 已指向本工作区的 `tools/ps3recomp`。

## 工程文件

| 文件 | 用途 |
|---|---|
| `main.cpp` | 启动 runtime 与 ELF entry point |
| `stubs.cpp` | 游戏特定 NID override、PRX hook、补丁 |
| `recompiled/` | `ppu_lifter.py` 生成物 |
| `spu/` | SPU/SPURS lifting 与注册表 |
| `TEMPLATE_README.md` | 上游模板原说明 |

