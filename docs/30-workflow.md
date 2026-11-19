# 执行流水线

## 0. 环境

```powershell
.\scripts\preflight.ps1
```

如果虚拟环境丢失：

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r .\tools\ps3recomp\requirements.txt
```

## 1. 取得解密 ELF

目标路径建议：

```text
game/work/NPUB30269/EBOOT.ELF
```

来源应是合法持有的游戏副本。RPCS3 的 Dump Executable 是最低摩擦的参照
流程。不要提交该文件。

## 2. Loader

```powershell
.\scripts\pipeline.ps1 -Action Load -Elf .\game\work\NPUB30269\EBOOT.ELF
```

产物会写到 `analysis/`。其中最重要的是：

- `EBOOT.functions.json`
- `EBOOT.imports.json`
- `EBOOT.image.json`
- `EBOOT.loader.json`

## 3. 可读导入与覆盖

```powershell
.\.venv\Scripts\python .\tools\ps3recomp\tools\gen_imports.py `
  .\game\work\NPUB30269\EBOOT.ELF `
  -o .\analysis\imports_named.json
```

## 4. PPU lifting

```powershell
.\scripts\pipeline.ps1 -Action Lift -Elf .\game\work\NPUB30269\EBOOT.ELF
```

这会生成 `port/ds-ignition/recompiled/ppu_recomp.h` 和分块 C++。大型标题可能有
数百个文件、100 MB 以上，必须留在本机生成目录，不能提交。

## 5. SPU

先探测：

```powershell
.\.venv\Scripts\python .\tools\ps3recomp\tools\extract_spu_images.py `
  .\game\work\NPUB30269\EBOOT.ELF `
  --output .\port\ds-ignition\spu\images
```

CMake 模板也可在 configure 时通过 `PORT_SPU_INPUTS` 自动发现和 lifting。
运行期才 DMA 进来的 job module 需要开启诊断后导出，再单独处理。

## 6. Configure/Build

必须先有 `ppu_recomp.h`。当前的一键构建脚本会自动加载 VS 环境、使用
用户级 `clang-cl`，并把编译日志写到 `artifacts/ds-ignition-build.log`：

```powershell
.\scripts\build-port.ps1 -Parallel 4 -Reconfigure
```

## 7. VFS 布局

`main.cpp` 从 ELF 路径反推 VFS 根，或由 `PS3_VFS_ROOT` 覆盖。当前布局：

```text
game/work/NPUB30269/
├─ EBOOT.ELF
└─ PS3_GAME/
   ├─ PARAM.SFO
   ├─ USRDIR  -> RPCS3 安装目录/NPUB30269/USRDIR
   └─ TROPDIR -> RPCS3 安装目录/NPUB30269/TROPDIR
```

同时设置：

- `PS3_HDD0_ROOT=D:\DS2HLE\host\rpcs3-latest\dev_hdd0`
- `PS3_HDD1_ROOT=<workspace>\game\work\hdd1`
- `PS3_DEV_FLASH=D:\DS2HLE\host\rpcs3-latest\dev_flash`

## 8. Smoke run

```powershell
.\scripts\smoke-run.ps1 -TimeoutSeconds 15
```

脚本会设置 `PS3_VERBOSE=0`、`SPU_DUMP_MISS`，运行 15 秒后自动结束并输出
stderr 尾部。

交互式运行：

```powershell
.\scripts\run-port.ps1
```

## 9. 调试顺序

1. 先让 loader/HLE 初始化完成，处理缺失 NID。
2. 再处理文件路径与 `PARAM.SFO`。
3. 再让 PPU 线程和 SPURS 启动，避免把同步死锁误判为图形问题。
4. 最后处理 RSX 命令、着色器和帧同步。
5. 每次修复只保留一个可验证假设，并记录到 `artifacts/`。

