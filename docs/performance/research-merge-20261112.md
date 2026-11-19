# 性能研究合并（2026-11-12）

来源会话：[研究性能优化与原生C重编码](codex://threads/01a1caf7-4aa0-7421-915a-2fb847596d27)。
该会话与本项目共用工作目录，包含未提交的主仓库及 `tools/ps3recomp` SDK 改动。
本次合并通过独立构建预设、冻结二进制和可运行入口完成，不重复 cherry-pick 已在工作区中的源码。

## 分辨率勘误

本次直接检查研究 EXE `37e5813424ec...` 与 workload EXE `1f7535ec5063...` 的原始会话及 stderr：
所查记录实际均为 `output=1280x720 scale=1`。因此下表及原研究的约 **51.78 FPS 是 720p 的局部实验结果**，
不能作为 4K 基线、4K 收益或 4K120 工期的依据。已保留原始实验数据；检查明细见
`research-resolution-audit-20261112.json`。测量工具此前依赖外部环境变量设置分辨率，容易静默回到 720p。
本次为 stress cohort 增加 `-RenderScale`（默认 3），并核对实际 `[NATIVE-RES]` 输出；720p 实验须显式传 1。

## 采用的部分

| 研究项 | 证据 | 合并处理 |
|---|---|---|
| workload 精确字节比较缓存 | 720p 20 秒 ABBA：HC 39.16 → 46.25 FPS；并发、修改失效及 OOM 回退测试通过 | 固定开启，与既有缓存一致 |
| float/half 顶点解码内联 | 720p 20 秒 ABBA：HC 47.50 → 51.78 FPS；24,576,000 分量 oracle 通过 | 使用现有内联源码，禁用旧 SSSE3 顶点路径 |
| direct staging、job env cache、精确等待 | 既有全状态组合校验 | 继承并重新校验 |
| 未完成的小索引集合原型 | 源会话在编译后中断，无完整 A/B 或正确性结论 | 新增 `PORT_RSX_SMALL_INDEX_SET=OFF` 编译隔离，默认不产生该分支或表 |
| 可复现测量方法 | 短窗口收益在较长 ABBA 中多次消失 | 固定 EXE/PDB、独立存档、相邻交替；保留全部轮次和离群 |

表中的 FPS 属于各项研究的原始对照，不能相加，也不能用作本次合并版的 FPS。
原研究最后的候选同时用了 `-march=native` 和关闭完成 LS 快照；本次 AVX2 预览保留快照，配置不同。

## 保持实验或排除的部分

- **关闭完成 LS 快照**：HC 原始对照约 +17.9%，但 chain-handle `sys_spu_thread_read_ls` 变为不支持。
  三段短测没有调用该接口，不足以证明全流程都不需要。普通合并版保留原语义；只允许构建脚本显式
  `-ResearchNoLsSnapshot -Name <新实验名>` 研究，交互入口拒绝该配置。
- **context/LS 复用**：最新 ABBA 约 -68%，保持关闭。
- **PGO、native ISA、37DB0 fast-copy**：PGO 回退；后两者未通过较长窗口晋升门槛。
  普通合并版只使用 AVX2/FMA，并扫描实际链接 EXE。
- **顶点持久缓存、跨 draw run、整 draw 缓存、index decode 缓存、SRV 缓存、prepared plan、VBMI**：
  失败、回退或收益未达门槛，不启用。
- **RZ hoist**：均值有改善，但尾部出现约 50ms 离群，维持关闭。

原始证据见 [SPU/RSX 研究记录](hc-spu-rsx-fastpaths-20261112.md)、
[workload ABBA](workload-compare-fresh-abba-20261112.md)、
[索引 run 复用勘误](indexed-run-reuse-20261112.md)。

## 构建与使用

```powershell
# 构建并冻结 EXE/PDB、CMake 选项、源码摘要和实际链接 ISA 审计；已有冻结目录拒绝覆盖。
./scripts/build-merged-performance-preview.ps1

# 仅检查身份、CPU 支持和配置，不启动游戏、不创建游玩存档。
./scripts/start-merged-performance-preview.ps1 -PrepareOnly

# 独立存档，原生 4K、1x、60 上限；可用 trace/personal/lighting/hostage 选择起点。
./scripts/start-merged-performance-preview.ps1 -Checkpoint lighting
```

双击入口：项目根目录 `Play-Ignition-Merged-Performance-Preview.cmd`。
默认窗口大小为 1280×720（Windows 逻辑尺寸），内部渲染独立固定为 3840×2160。
不要用内部渲染分辨率直接决定窗口尺寸，系统 DPI 缩放可能将窗口再次放大。
需要时使用 `-WindowWidth` / `-WindowHeight`，或 `-WindowMode borderless` 适配显示器。
冻结目录：`artifacts/merged-performance-avx2-20261112/`。
正式 `launcher/release.json` 与已有预览选择保持原值。

## 120 Hz 口径与下一步

原研究区分“120 Hz 输出（可能重复或插值）”和“120 个独立游戏模拟帧”。
本次不将重复帧、外部解除 cap 或 2x 游戏时钟计为达到用户的 4K120 目标。
当前仍需解决 HC CPU/RSX 瓶颈、TR/SO 内部帧节奏及完整流程/音频验收。

更值得继续的结构性方向是 GPU 顶点解码、紧凑 shader 输入布局、有界 CPU/GPU 流水线，
以及有完整入口/出口和全状态 oracle 的 SPU 原生函数。继续叠加逐顶点哈希缓存的路线已有足够反例。

## 本次验证结果

机器可读报告：[research-merge-validation-20261112.json](research-merge-validation-20261112.json)。

- 冻结 EXE SHA-256：`e4bf623556276c2be3f16296965d3e221f548c8c74dce76ca0c1628fb84f315f`。
- 实际链接 ISA：13,382,232 条指令，0 个 AVX-512 候选。
- 顶点转换：normal / `VP_NOFREQ` 两轮均通过；每轮 384,000 顶点、24,576,000 分量。
- workload cache：全字节变化、复用、淘汰、OOM、保护尾页和 8192 次并发读取通过。
- SPURS：四种 staging/cache 组合全 LS/GPR 一致，192,000 次并发读取通过。
- 入口：PowerShell 7 `PrepareOnly`、Windows PowerShell 5→7 链通过；关闭快照和错误 EXE 身份负例均拒绝。
- HC/TR/SO 均完成 10 秒真实 Gameplay 输入/暂停回归，三个 stderr 均核对为 **3840×2160、scale=3**，帧样本为 1x。
  HC/SO 私有 profile 前后 SHA 相同；TR 报告不包含该哈希字段，不据此声称其私有 profile 前后相同。
- 正式版本选择、两个已有发布 EXE 和原始玩家 PROFILE 的四项身份保持一致；检查结束后没有遗留游戏进程。

本次主机空闲门槛失败（平均忙碌约 57.52%）。三段短测约为 HC **41.65**、TR **60.00**、
SO **59.99 FPS**，仅用于运行记录，**不作为优化收益对比或稳定 60/120 验收**。
测量工具修正前的两个 720p 烟测及首次路径受限的失败记录仍保留，没有替换成 4K 证据。
