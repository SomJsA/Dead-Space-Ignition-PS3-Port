# Scoped RZ 复核与研究基线对齐（2026-11-13）

真实 4K、1x、稳定 120 个唯一游戏帧目标仍 active，未达成。本轮验证已有 scoped RZ 路径，**没有新游戏构建或新的 native C 算法改动**，不宣称 FPS 收益。

## 先纠正基线的含义

普通 merged 试玩入口调用 `start-interactive-ball.ps1`，后者本来就设置 `SPU_FLOAT_RZ=1`。此前研究 cohort 默认使用 0；本轮是把该研究配置对齐到已有试玩路径，不应把打开此开关当成一项新的代码优化。

历史 2026-11-03 scoped RZ 已有正确性与局部/玩法记录，但当前 helper SHA 已改变，旧数据不能直接充当当前验证，也不能沿用旧 FPS。重新复核当前源码是必要前置。相关试玩入口的源码在 `scoped-rz-baseline-alignment-20261113-01/source-initial` 冻结。

研究 CLI 保持兼容默认 `-SpuFloatRz 0`；显式传 1 时要求编译支持，拒绝 FORCE 构建，归档 request、实际环境、`requested=1 active=1 mxcsr=0000FFC0` 标记及 stderr 哈希。**未来比较 r8/r9 或新 C 候选时，两端都应固定 RZ=1**，再隔离其他差异。普通入口没有改变。

## 当前源码与编译参数验证

复用已有测试，未重写浮点或 scope 实现。CL `/O2` 配方下复核通过：

- 4 套 AVX2/FMA 算术测试；exact suite 共 **446,840,832 lanes** 零差异。另有 400 万随机、200 万边界、200 万零操作数向量测试，以及 helper/estimate 覆盖。
- 实际 runtime scope：mode0 的 483 项、mode1 的 531 项，共 **1,014 项**。覆盖 8 种调用者 MXCSR、普通返回/halt/nested、常量 FMA、双精度与 3 个独立线程，恢复 caller 控制位、sticky flags 和 TLS active。
- 双精度隔离：400 万组、**5,200 万次操作**，13 个操作及 2 个定向 FRDS 案例，零差异并恢复 scope 状态。
- 原生 HC8770 entry/return：所有 128 GPR、完整 256 KiB LS、9 个控制字段零差异；IRQ、nested、diagnostic 三个附加完整状态/调度对照通过，host FP 状态恢复，任何未捕获外部 channel 均拒绝。

上一轮按参数名称把 CL `/O2` 与显式 `/clang:-O3` 当成两个优化级别，因此补跑当前相同输入的 **7 个显式 O3 EXE**（scope 同 EXE 两种 mode，共 8 次运行）。该说法不准确：随后在 r10 工作中用保存的确切参数检查实际 cc1，确认本机 clang-cl 的两种配方都选择 LLVM `-O3`，r9/r10 几何单元也均为 `-O3`。这是两个参数配方的复核，不是 LLVM O2/O3 两级覆盖。原始记录和旧 JSON 标签保持；其中 `per_optimization` 应按配方分组理解，不能据此声称不同实际优化级别。

显式配方的每个实际 cc1 frontend 均检查为 `-O3`，保留 compiler-driver.log。全部算术 lane、1,014 scope 检查、5,200 万 double 操作及 native return/附加状态同样通过。EXE/PDB、编译参数、对象、原始输出冻结；没有把 oracle 参数说成每个游戏 TU 参数完全相同。纠正证据见 [r10 记录](GEOMETRY_RZ_HOIST.md)。

记录包与实际材料：

| 范围 | 材料 |
| --- | --- |
| O2 math / runtime scope / double | artifacts/scoped-rz-math-20261113-01、scoped-rz-runtime-scope-20261113-01、scoped-rz-double-20261113-01 |
| native 8770 | artifacts/scoped-rz-native-8770-20261113-01 |
| O3 7 EXE | artifacts/scoped-rz-o3-20261113-01 |
| selected source closure | artifacts/scoped-rz-source-20261113-01 |

源码冻结 174 项，包括 SDK include/SPU/platform 的 C/header、所选 fixtures/scripts、生成 geometry 与相关头。SDK tracked HEAD/diff 与 r9 构建结束记录逐 SHA 一致。这是测试及相关 runtime 输入冻结，未声称完整游戏源码发行包。

## 同一 r9 的实际玩法

仍为 EXE `54503b78a094664d40b28a7b9a105629ff6b5d44524ebd1cd0f55ed6c2f46160`，使用独立冻结副本。仅研究运行时设置 RZ=1；FORCE 关闭，SPURS memset reuse 和完整完成 LS 快照保留。compute=0、validate=0、D3D12 debug=0、IQ 缺席，geometry244、dynamic2，内部 3840×2160、1x、120 cap、测量各 10 秒。

| Case | Profile | 验证 |
| --- | --- | --- |
| HC | hc-stress-120-vra-20261113 | 固定六反射板、运行旋转、前后暂停、私有 PROFILE 不变，另采集栈 |
| TR | tr-stress-120-vra-20261113 | 原生 course 前进、前后暂停及 stress input |
| SO | so-stress-120-vra-20261113 | clock、active phase、unit counts、前后暂停、私有 PROFILE 不变 |

三款均通过，所有窗口 speed 样本为 1，无 guest memory 写入，实际 backbuffer 尺寸检查通过。TR 没有 HC/SO 那种成对 PROFILE 哈希声明；原玩家 PROFILE 由独立保护清单校验。归档 `artifacts/scoped-rz-{hc,tr,so}-20261113-01/session`。

HC SPU TID38348：CPU9171.875ms / 平均0.9055核，654壁钟栈样本，最大暂停1.4927ms。leaf：LS acquire52、RZ active48、geometry reference46、LS read44、shufb40、jg_wait33、run job31；x8_trunc0 和 x8_narrow 均0个叶样本。

Renderer TID85648：CPU7593.75ms / 平均0.7497核，646样本，fetch193、GPUwait76、frame_clock72；其余 PPU 平均约0.3825/0.0231核。只是热点和等待分布，不是函数 CPU 百分比。不能把它与上一轮不同时间/主机窗口的 RZ0 数据换算为收益。

三组 host screen 都 failed；仍缺稳定主机交替 A/B、前台唯一游戏帧来源和全流程/听音验收，因此不晋升。现有试玩已经 RZ1，当前结果更适合用作下一项新 C 候选的基线。

## 独立复核与下一步

[最终机器证据](scoped-rz-recheck-20261113-final.json)：**1,031 项文件哈希**复核通过，记录 `scoped-rz-evidence-20261113-01/runs/verify-final` 退出0，无源码漂移。包括 O2/O3、174源码、actual native 状态、compiler frontend、进程/EXE/PDB/采样器及原始栈身份、三组实际 RZ 标记和保护清单。旧第一版派生报告保留；最终版补充“试玩原本已启用RZ1”的关键背景。

正式/v2/v5/merged/原 PROFILE 身份不变；两仓暂存空，全部本轮 Probe/采样器结束，无新图读入上下文。

下一步应是实际 C 候选。已复查 `geometry-rz-leaf-prototype-20261105.md`：封闭 leaf8318 的 known-active 原型已有39处同算法浮点调用替换、80组状态对照和固定输入周期筛选，仍默认OFF、未被证明提升整游戏。当前 RZ1 采样仍有48个 active getter、46个 geometry reference 样本，可据此重验当前源码/O3 的入口 hoist 候选。

保留 r9/RZ1 作为基线，先复核现有 `prototype-geometry-rz-leaf.py`、known-active header 与 scope/callback 审计，重跑当前 O3 数值与80组完整状态及 native8770 oracle，再构建默认OFF的隔离候选。builder 目前强制排除 `PORT_GEOMETRY_LEAF_RZ_HOIST`，需显式研究开关而非偷偷改默认。未来两端 RZ1、相同 snapshot/compute/debug 配置对照，不开全局 FORCE，不把旧约-6.86%局部周期或指令条数当成 FPS。
