# 开工状态与下一步

更新时间：2026-10-31

## 已经完成

- 已把 `Z:\...\PS3导火索.zip` 复制到 `game/PS3导火索.zip`。
- 源文件与项目副本 SHA-256 一致：
  `2A6CBF6085ECB783DCCB32FEA25E0F69B228E3C6D53DB7D634F87C8C5D9D2670`。
- 已用可重复脚本提取 ZIP，解决原始 GBK 文件名乱码问题。
- 已从 PKG 头确认游戏 ID `NPUB30269`、Content ID
  `UP0006-NPUB30269_00-IGNITION00000001` 和 328 个包内条目。
- 已取得 `ps3recomp v0.18.0` 官方 Windows SDK，哈希与上游
  `SHA256SUMS.txt` 一致。
- 已克隆 `ps3recomp` 源码并固定到提交
  `4e8f3ca87a3e1d87bb83b8b7e9348fe2685cd514`。
- 已建立 Python 3.10 虚拟环境并安装分析依赖。
- 已下载并校验 `PyKG v0.0.6`，用于检查和提取 PS3 PKG。
- 已下载并校验 `PS3DK v0.27.0` host tools，仅作为 PS3 侧开发备选。
- 已从官方模板建立 `port/ds-ignition` 移植工程骨架。
- 已验证 CMake 能识别 VS 2022 Build Tools；已安装 LLVM 23.1.4
  `clang-cl`（用户级目录）。
- 已用 RPCS3 `--headless --installpkg` 安装本体，312 个文件均写入
  `D:\DS2HLE\host\rpcs3-latest\dev_hdd0\game\NPUB30269`。
- 已用 RPCS3 `--decrypt` 生成 `game/work/NPUB30269/EBOOT.ELF`，ELF 头为
  PowerPC64 big-endian。
- 已运行 `ppu_loader.py`：3033 个 OPD 描述符、2467 个唯一函数、278 个导入、
  21 个固件库。
- 已提取 3 个 SPU ELF 图像，共 117,980 字节。
- 已完成 PPU 全量 lifting：7482 个入口、7 个分块、约 375.8 MiB。
- 已用 LLVM 23.1.4 `clang-cl` + Ninja 构建成功。
- 已补齐 `_cellSpursLFQueuePushBody` 的 BE 队列实现，并修正
  `_cellSpursLFQueueInitialize` 的 ABI 布局。
- 已用 IWL 映射唤醒 `cellSpurs` task；SPURS task 从死等变为约 16 ms 的循环执行。
- 已捕获并 lifting 2 个运行时 raw SPURS job module，`dispatch MISS` 已消失。
- 已完成首次 smoke run：D3D12 窗口打开，RSX clear/draw 和 guest shader
  pipeline 已实际执行。
- 已进行实际窗口验收：正常路径为纯黑窗口；无音频路径为 `FPS≈156, draws=0`
  的纯黑窗口。当前**不可玩**。

## 当前阻塞

当前没有编译阻塞，但存在明确的启动死锁，实际不可玩。主要剩余项：

- 9 个 unresolved NID；
- `cellSpursEventFlag` 的部分 SPU 完成信号仍未返回；
- 需要人工确认菜单画面、输入与后续场景切换；
- 需要处理 `radialblurparams.dat` 对应的可选资源/参数逻辑；
- Debug 构建可运行，但后续应切到 Release 验证性能。

## 常用命令

```powershell
.\scripts\pipeline.ps1 -Action Load -Elf .\game\work\NPUB30269\EBOOT.ELF
.\scripts\pipeline.ps1 -Action Lift -Elf .\game\work\NPUB30269\EBOOT.ELF
.\scripts\build-port.ps1 -Parallel 4
.\scripts\smoke-run.ps1 -TimeoutSeconds 15
```

## 里程碑

- [x] 游戏包复制并校验
- [x] PKG 包头识别
- [x] 工具链与项目骨架
- [x] 取得解密 `EBOOT.ELF`
- [x] loader 分析通过
- [x] SPU/SPURS 图像盘点
- [x] 安装 `clang-cl`
- [x] PPU 全量 lifting
- [x] 静态 SPU 图像 lifting
- [x] 运行时 job module 捕获与 lifting
- [x] `ppu_hle_nids.cpp` 与运行库链接
- [x] 首次启动到窗口/日志（窗口为黑屏）
- [x] RSX guest draw / shader pipeline（仅证明渲染链路）
- [ ] 人工确认菜单可交互
- [ ] 首关可进入
- [ ] 渲染、音频、输入、存档稳定

