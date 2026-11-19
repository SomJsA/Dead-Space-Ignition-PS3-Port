# Dead Space Ignition 游戏包与移植风险

## 已确认信息

| 字段 | 值 |
|---|---|
| 中文包名 | 导火索 |
| 英文名 | Dead Space Ignition |
| 平台 | PlayStation 3 |
| 类型 | PSN 下载游戏 |
| 开发商 | Eurocom |
| 发行商 | EA |
| 游戏 ID | `NPUB30269` |
| Content ID | `UP0006-NPUB30269_00-IGNITION00000001` |
| PKG 条目数 | 328 |
| 本体 PKG 大小 | 1,694,745,216 字节 |
| 安装后文件 | 312 个，约 1.694 GB |
| 补丁 PKG 大小 | 6,080 字节 |
| RAP 大小 | 16 字节 |

原始 ZIP 只有四个条目：

```text
PS3导火索/
PS3导火索/1游戏本体.pkg
PS3导火索/2游戏补丁.pkg
PS3导火索/3游戏补丁许可证.RAP
```

## 已完成安装与解密

RPCS3 headless 安装日志确认包内游戏是 **Dead Space™ Ignition**。GUI 路径曾
卡在 “Loading games 0%”，headless 安装不受影响：

```powershell
rpcs3.exe --headless --installpkg <1游戏本体.pkg>
```

游戏当前安装于：

```text
D:\DS2HLE\host\rpcs3-latest\dev_hdd0\game\NPUB30269
```

随后执行：

```powershell
rpcs3.exe --decrypt game\work\NPUB30269\EBOOT.BIN
```

RPCS3 生成 `EBOOT.elf`，文件头为 `7F 45 4C 46 02 02 01 66`，即 64 位
PowerPC big-endian ELF。已移动到：

```text
game/work/NPUB30269/EBOOT.ELF
```

## 已得到的第一轮分析

`ppu_loader.py` 结果：

| 指标 | 数值 |
|---|---:|
| Entry OPD | `0x275ee0` |
| entry code | `0x10230` |
| module TOC | `0x283d98` |
| OPD 描述符 | 3033 |
| 唯一函数 | 2467 |
| PT_LOAD 段 | 2 |
| 固件导入 | 278 |
| 固件库 | 21 |

导入最多的库：

| 库 | 函数数 |
|---|---:|
| `sceNp` | 60 |
| `cellSpurs` | 41 |
| `sceNp2` | 27 |
| `cellGcmSys` | 23 |
| `cellSysutil` | 16 |
| `sysPrxForUser` | 16 |
| `cellVoice` | 14 |
| `sys_fs` | 11 |
| `sceNpTus` | 11 |
| `sceNpTrophy` | 9 |

静态 SPU 扫描发现 3 个 ELF 图像，共 117,980 字节：

| 偏移 | 大小 |
|---|---:|
| `0x0023BB00` | 17,508 |
| `0x0023FF80` | 65,684 |
| `0x00250080` | 34,788 |

首次运行后又通过 `SPU_DUMP_MISS` 捕获 2 个运行时 raw SPURS job module：

| fingerprint | 大小 |
|---|---:|
| `0x92894C6E6A67B429` | 784 B |
| `0xEBB69DFE67342B90` | 1,024 B |

## 技术评估

这是 2010 年的 PSN 小体量游戏，但不是简单的纯 2D 应用。安装内容大量是
`.bik` 影片、交互漫画资源和 `audio.xpac`；可执行文件本身约 2.7 MB。

- **SPU/SPURS**：存在 3 个静态 SPU ELF 和 41 个 `cellSpurs` 导入，必须
  lifting 或验证解释器路径。
- **RSX/GCM**：包内含 shader cache 与 `.rtsc`，图形路径仍需由 GCM/RSX
  运行时承接。
- **媒体播放**：大量 Bink 影片和音频资源；需要确认游戏使用的是
  `cellVdec/cellPamf`、内置播放器还是自研容器。
- **网络导入**：`sceNp*` 数量很多。单机启动阶段可能可以 stub/offline；
  需要从 RPCS3 调用日志判断是否阻塞。
- **文件系统**：资源路径固定，VFS 根应指向
  `D:\...\dev_hdd0\game\NPUB30269` 或复制后的同构目录。
- **版本匹配**：所有函数地址、NID 和 SPU 指纹必须固定到 `NPUB30269`
  本体的同一版本。
- **补丁包**：当前补丁只有 6,080 字节，是否改变本体还需比较安装清单。

## 当前运行状态

- PPU lifting 生成 7482 个入口和 7 个 C++ 分块。
- `clang-cl 23.1.4` + Ninja 构建成功，Debug 可执行文件约 104 MiB。
- 启动后能打开 1280x720 D3D12 窗口。
- RSX clear、5 组 draw、offscreen render target、guest vertex/fragment
  shader pipeline 均已执行。
- 3 个静态 SPU workload 和 2 个 raw SPURS job module 均能进入并返回。
- 仍存在 9 个 unresolved NID，以及部分 `cellSpursEventFlag` 完成信号等待。
- 实际窗口验收仍是纯黑画面，不能进入菜单。日志确认正常路径主线程反复等待
  `cellSpursEventFlag(EA=0x0052B580, pattern=0x0001)`。

## 下一步

1. 解析并补齐 9 个 unresolved NID。
2. 对照 RPCS3 日志确认当前菜单阶段和输入路径。
3. 查清 `cellSpursEventFlag(0x0052B580)` 的完成信号链。
4. 验证进入游戏关卡后的媒体、音频与存档。
5. 切换 Release 构建并测量帧率和内存。

