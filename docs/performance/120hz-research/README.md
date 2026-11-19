# Dead Space Ignition 120 Hz 性能研究线

日期：2026-11-11

2026-11-12 持续授权：无预算上限推进性能和重编码。主机不稳时继续可独立开展的研发，
性能 A/B 可延后；充分保留原始日志和未验证状态。见 [持续研究协议](CONTINUOUS_RESEARCH.md)。

2026-11-12 合并记录：[已采用项、排除项与独立 AVX2 预览入口](../research-merge-20261112.md)。
本页下方保留研究计划；最新实测以各实验记录为准，不以早期预期收益作为结果。

2026-11-13 最新：[r19严格FP归一化整数SIMD：异常语义、真实陷阱与三游戏回归](PACKED_NORMALIZED_VERTEX.md)。默认OFF、正确性通过、收益待测；[r18 float/half记录](SELECTIVE_VERTEX_SIMD.md)保留。

这是一条独立的性能研究线，目标是让 Dead Space Ignition 的全部可玩内容在
120 Hz 输出下稳定运行且不出现可感知掉帧。它不替换正式入口，也不把现有
cap60 预览候选直接称为 120 Hz 成果。

## 目标口径

### 120 Hz 输出

以下是早期研究定义；当前持续目标要求分别记录真实帧与重复/插值输出。
单独达到此显示策略，不构成完成 4K120 性能目标。

主目标采用以下定义：

- 游戏仍按原始 1x 时钟运行，不通过 2x 速度、跳过 guest tick 或修改游戏逻辑伪装帧率。
- 输出端请求 120 Hz，目标帧预算为 8.333 ms。
- 画面可以重复或插值 guest 原本的 60 Hz 帧，但输入、物理、计时、音频和存档语义
  必须保持原版。
- 验收同时检查真实 Gameplay、音频路径、输入、完整流程和 4K 原生渲染。
- 影视内容保留源帧节奏；120 Hz 只要求 Present 不产生额外卡顿，不要求把 24/30 fps
  素材生成为新的画面信息。

### 120 Hz 模拟

若要求每秒产生 120 个唯一模拟帧，则必须修改 guest 的 60 Hz VBlank、游戏计时和
物理步进。这会改变游戏速度、动画、物理、存档和成就语义，作为后续独立决策处理。
在本研究线中，它不属于默认 120 Hz 目标，也不能与输出端 120 Hz 混为一谈。

## 参考环境

首个参考环境固定为当前开发机：

- AMD Ryzen 9 9950X
- NVIDIA RTX 4090 D
- Windows，窗口化或无边框 120 Hz 输出
- 原生 3840x2160 内部渲染
- 1x guest 时钟
- 主机平均忙碌度不高于 20%，采样标准差和范围满足现有 host gate

低配硬件不在当前验收承诺内。以后可增加第二档硬件目标，但不得用 720p 或软件后端
结果替代 4K 参考环境。

## 验收门槛

| 阶段 | 目的 | 通过条件 |
|---|---|---|
| G0 正确性 | 证明优化没有改变语义 | 冻结二进制身份；全状态 oracle、输入、存档、音频和画面对照通过 |
| G1 全场景 60 | 消除当前最低帧短板 | HC/TR/SO 均连续 10 分钟平均不低于 59.5，1% low 不低于 55，无 >=50 ms 帧 |
| G2 120 输出就绪 | 证明 CPU 路径有 120 Hz 预算 | 单次至少 60 秒，平均不低于 119.5，p99 <= 8.34 ms，最差 1 秒不低于 117，无 >=16.67 ms 帧 |
| G3 完整验收 | 覆盖全部内容 | 三个小游戏、章节流程、菜单、影片、音频和存档均通过 G2；严格档 p99.9 <= 8.34 ms，零漏 vblank |

所有统计必须来自同一冻结 EXE、同一配置文件、同一下载/音频设置和相邻交替的
reference/candidate 轮次。任何异常样本都保留，不允许只报告较好一轮。

## 当前基线

2026-11-09 的 v27 私有预览在 4K、1x、cap60 下：

| 场景 | 当前 FPS | 到 120 Hz 所需吞吐倍数 | 主要限制 |
|---|---:|---:|---|
| HardwareCrack | 43.7-45.0 | 约 2.7x | RSX 顶点获取/转换、SPU 解释和调度 |
| TraceRoute | 59.6-59.75 | 约 2.0x | CPU 帧路径与偶发长帧 |
| SystemOverride | 60.0 | 约 2.0x | cap60 下已饱和，尚无 120 余量数据 |

HC 在单独把 `D3D12_MAX_FPS` 提到 120 后仍约 44.05 FPS，pacing `waited=0`，
说明它不是被 60 Hz cap 锁住。GPU batch 和 Present API 通常在亚毫秒级，当前主瓶颈
在 guest/CPU/SPU 路径，不在 GPU 光栅化吞吐。

关键热点证据：

- HC 20 秒窗口约 20.6M index references/s、8.6M distinct vertices/s、
  8.1M conversions/s；indexed upload 约 412.7 ms/s。
- 渲染线程热栈集中在 `rsx_fetch_attrib`、`upload_tris_vp_ix`、
  `cellGcmResolveIO`、`vp_record_cb` 和 GPU fence 等待。
- SPU 热栈集中在 `spu_lifted_lookup`、`spu_interp_run_until`、
  `spu_run_spurs_job`、`jg_wait` 和 `spu_context_init`。
- 当前 SPU image-2 只原生化了已证明返回边界的 `0x33348`、`0x36498`、
  `0x36E58`；`0x37DB0` 仍走解释路径。

## 可行优化组合

单靠继续手工重写几个 SPU 函数，无法补上 HC 的 2.7x 缺口。现实路线需要同时获得：

1. 10-25% 的编译器和通用热点收益。
2. 20-40% 的 RSX 顶点路径收益。
3. 20-50% 的 SPU/任务调度收益。
4. 1.2-1.5x 的 CPU/GPU 流水线并行收益。

这些是研究排序用的量级估计，不是承诺值。

### P0：可解释的分阶段计时

先补低开销 phase telemetry，而不是继续依赖含等待的随机栈：

- PPU guest 执行、HLE、文件/输入。
- SPU 原生执行、解释执行、lookup、MFC、job context、等待和唤醒。
- RSX FIFO drain、索引读取、属性解析、顶点转换、命令记录和 fence。
- D3D12 submit、GPU sync、Present、pacing 和主线程等待。

计数器按秒聚合并输出 p50/p95/p99/max。默认关闭，避免改变热路径。

淘汰条件：不能稳定区分 CPU time、wall wait 和 GPU time 的实现不进入 A/B。

### P1：PGO 和代码布局

优先做 profile-guided optimization，而不是重复完整 LTO：

- 用 HC/TR/SO 三段真实 Gameplay 生成统一 profile。
- 分别评估 `-O3`、ThinLTO、PGO、函数排序和热/冷分区。
- 检查 lifted PPU 与 runtime 是否都使用同一套 profile 和优化等级。
- 以冻结 EXE 的边界差异为第一门槛，再做三场景相邻交替。

预期：5-20%。风险：低到中。首次实验成本较低，应排在结构性重写之前。

淘汰条件：任一场景平均 FPS 回退超过 3%，或 1% low 回退超过 5%。

### P2：RSX 顶点路径数据化

当前每个 uniquer vertex 仍写入 256-byte `VPSlot`，多数 shader 只读取少数属性。
建议把路径改成按 shader 实际输入生成稀疏 layout：

- 直接生成目标输入槽，不先填充全部 16 个属性。
- 将 index decode、frequency/divisor 判断和 IO 解析移到 draw 级预计算。
- 一次缓存 draw 的 attribute descriptor、resolver 和 decode function。
- 复用 prepared path 的正确性检查，但避免逐顶点 memcpy 和 indirect call。
- 研究跨 draw、跨帧的只读顶点缓存，必须带可证明的 guest 写入失效机制。

预期：15-35%，对 HC 最关键。风险：中。现有 prepared vertex path 因额外调用和
复制降到约 42 FPS，不能原样重开；需要改成直接写目标缓冲的专用快路径。

### P3：GPU 顶点解码和转换

GPU 在 HC 中基本空闲，CPU 却每秒处理约 8.6M 个顶点。可研究：

- 上传紧凑原始 guest 顶点切片，由 HLSL 解码 float/half/UB/CMP 格式。
- 对索引 draw 只上传 distinct vertices，GPU 使用 index buffer。
- 将 skinning、频率 divisor 和常用于顶点的矩阵组合放到 compute 或 vertex shader。
- 使用 persistent GPU buffers 和 fence ring，减少每帧 upload/resource barrier。
- 保留 CPU reference 路径做逐 draw A/B 和异常输入回退。

预期：1.2-2.0x HC，风险高。它是最有可能跨过 2x 门槛的单一路线，但需要正确的
guest 内存可见性、端序、压缩格式和 shader constant 生命周期。

### P4：CPU/GPU 流水线

把 RSX 命令构建、顶点准备、D3D12 提交和 Present 从单线程串行改成有界流水线：

- command recording 与 GPU 执行双缓冲。
- vertex prepare 使用小 worker pool，按 draw 边界合并。
- 保持 guest flip 和 fence 顺序，只重叠可以证明独立的 CPU 工作。
- 用 ring buffer 和固定容量队列，禁止无界延迟。

预期：1.2-1.5x，风险中到高。先做 phase telemetry，确认帧内确实有可重叠区间。

### P5：SPU 原生边界扩展

继续原生 C 重编码时必须先证明完整入口/返回边界：

- 完成 `0x37DB0` 的真实 SPURS job 边界和全状态 oracle。
- 对 image 202 的 `0x8770` 先捕获条件 mailbox、间接回调和正常返回。
- 把长函数按真实外部 channel 边界拆分，不能为了性能切断未证明的调用。
- 将任务上下文初始化、直接 staging 和 snapshot 复用分开测量；v23-v26 的组合
  已证明真实 HC 可能严重回退。

预期：单函数 1.1-1.5x，局部总收益 5-25%。风险中到高。

### P6：SPU hot-block JIT 或 AOT 缓存

如果 `0x37DB0` 一类代码无法安全长边界重写，可评估只针对热 basic block 的
block cache：

- 以已验证 SPU 指令语义生成基本块，保留动态代码失效和 DMA 边界。
- 只编译达到阈值的 PC 和 image，解释器继续作为正确性回退。
- 每个块保存 guest code hash、入口状态约束和外部 channel 出口。
- 先覆盖 image-2 高页热块，再扩展 image-202。

预期：1.3-2.5x SPU 局部吞吐，风险高。只有在边界 oracle 和失效测试成熟后启动。

### P7：PPU 热函数重编码

先用 phase/profile 数据证明 PPU 占比，再只重写封闭语义热点：

- 优先纯计算、无回调、无 guest 写入重排的函数。
- 保持所有浮点、异常、内存顺序和 VM 可观察副作用。
- 每个函数必须有真实入口/返回的 GPR、VM 状态和副作用 oracle。
- 不把随机栈命中当作 CPU 时间，不用单个函数微基准代替游戏 FPS。

PPU 重编码是补充手段，当前证据还不足以把它列为第一优先。

### P8：120 Hz 呈现与帧重复

在吞吐接近 120 后，再实现独立的 120 Hz Present 策略：

- guest 仍按 60 Hz tick，输出层按 120 Hz 节奏提交。
- 对无新 guest 帧的 refresh，使用最近完整帧或双缓冲插值。
- 保持输入采样、音频时钟和物理时间一致。
- 禁止用 2x `PS3_SPEED` 制造 120 个游戏帧。

这一层不能弥补 CPU 吞吐不足，只能在 G2 帧预算已满足时改善观感。

## 原生 C 重编码规范

任何新增原生函数必须同时具备：

1. 真实运行路径入口和返回捕获，而不是离线猜测边界。
2. 128 GPR、完整 256 KiB LS、PC、状态、中断、host depth 和 trampoline 对照。
3. MFC、channel、callback 和嵌套路径的显式建模或安全回退。
4. 输入全部字节校验；代码变化时立即回退解释器。
5. 晋级到可玩默认入口前补齐隐藏窗口 A/B 和可见画面/输入/存档验收；主机不稳时可延后 A/B，
   继续正确性与实现工作，并明确标记性能待测。
6. 冻结 EXE、PDB、生成源码、manifest 和样本哈希。

建议优先级：

| 目标 | 原因 | 当前状态 |
|---|---|---|
| image-2 `0x37DB0` 边界 | 剩余稳定解释热点 | v21 oracle 通过，但性能与完整边界未验收 |
| image-202 `0x8770` 条件边界 | Geometry caller 热点 | 正常路径 oracle 已通过，外部路径仍需建模 |
| image-202 `0x8318` 寄存器局部化 | 小型 SIMD leaf | 已验证，真实场景约 +2.4% |
| RSX `rsx_fetch_attrib` 专用路径 | 数百万次/秒调用 | 当前最明确的 CPU 热点 |
| SPU lookup/dispatch | 解释器和 return rejoin 共用 | 已有缓存路径，仍频繁出现在采样中 |

## 不要重复的路线

以下路线已有真实回退或边界失败，除非出现新的根因证据，否则不重开：

- image-2 wide native kernel 和 v6/v7 `0x37DB0` 替换。
- v23-v26 SPURS context/snapshot 复用组合；真实 HC 出现严重回退。
- page resolve cache v28 和当前 prepared vertex path 的直接启用。
- 仅把未启用顶点属性排除出 draw 掩码的候选。2026-11-11 同 EXE 的 HC cap120
  10 秒烟测为关闭 36.765 FPS、开启 35.568 FPS，约 -3.25%；源码候选已撤回。
- 把 16 个属性合并为单次跨文件批量填充的候选。2026-11-11 同 EXE 的 HC cap120
  10 秒烟测为关闭 38.852 FPS、开启 36.780 FPS，约 -5.33%；源码候选已撤回。
- LLVM PGO-use。三场景采集的合并 profile 已成功生成，但 HC 从 39.845 降到
  30.504 FPS，约 -23.44%；TR/SO 无收益。PGO-generate 基础设施保留为诊断工具，
  PGO-use 不进入性能候选。
- 仅对 lifted PPU 应用 PGO-use。相同 native+v5 选项下 HC 37.912 ->
  35.074 FPS，约 -7.49%；runtime 代码布局并非唯一回退来源，PGO-use 继续关闭。
- PPU 函数查找 TLS 缓存。同 EXE HC cap120 10 秒烟测为关闭 36.944 FPS、开启
  37.518 FPS，均值约 +1.55%，但 p99 从 34.846 ms 变差到 36.401 ms；未达晋升线，
  源码已撤回。
- `-march=native` 在 9950X 参考机上对 HC 两轮 A/B 均约 +5.6%，TR 持平，SO 两轮中
  一轮出现 84.9 ms 长帧。仅保留为参考机私有候选，不进入分发版本。
- `-march=x86-64-v3` 在同一 HC 对照下约 -5.66%，未保留 native 收益，拒绝。
- D3D12 mask + selected-only sparse vertex 写入。逐位 fetch 测试通过；同 EXE HC
  cap120 10 秒为 38.142 -> 39.223 FPS（约 +2.83%），但 p99 从 35.324 ms 变差到
  37.884 ms，未达晋升线并已撤回。
- 未启用采样时跳过 `ppu_prof_resolve_host`/profiler stamp。ABBA 两轮合计约
  40.969 -> 39.048 FPS（约 -4.69%），拒绝并恢复原路径。
- CPU raw-hash 驱动的持久顶点缓存。索引相邻帧复用约 96%-100%，raw hash 命中
  约 64.5%，但同 EXE HC 为 40.564 -> 24.831 FPS（约 -38.8%）。全量 raw hash
  与同步成本远高于解码节省，原型已撤回；复用率诊断保留在 `VTX_STATS`。
- 跨批次 indexed vertex-run 复用。hash-key 原型 HC 10 秒 ABBA 约 +26.97%，
  但 TR 约 -2.07%；vertex-epoch 版本只复现 +3.9% 且 p99 变差。当前无法建立
  又便宜又完整的状态 token。后续 draw-boundary epoch 版报告过约 67.5% HC
  命中率，但首次 A/B 的关闭分支错误地同时禁用了原始 run continuation，导致
  基线被人为压低；修正后的 true-off 对照仅 35.977 -> 36.734 FPS（约 +2.1%），
  且 p99 变差。此前所有大幅收益作废，完整原型已从源码撤回。
- 仅增加 `D3D12_VERTEX_SIMD` 或提高 cap，不能解决 HC。
- 完整 LTO 和依赖挑选较好轮次的“平均收益”。

## 实验顺序

1. 在空闲主机上对 v27 做三场景 cap120 基线，使用 1 ms frame-gap、GPU timestamps、
   Present stats 和真实 stress input；每场景至少两轮。
2. 加入 phase telemetry，确认 HC 每帧 22.4 ms 中 PPU、SPU、顶点、同步各占多少。
3. 做 PGO/ThinLTO 组合，因为它成本低且可与现有代码并行验证。
4. 做 sparse vertex fast path；先以 5 秒逐顶点 oracle 和 20 秒 A/B 验证。
5. 并行设计 GPU vertex decode 原型，选择 HC 单一 draw 类别做等价和性能试验。
6. 单独完成 `0x37DB0` 的真实 job 边界捕获，不混入 context reuse。
7. 只有前 1-4 项合并后仍不足 120 时，才启动 SPU block JIT。
8. G2 达标后再实现 120 Hz Present/repeat；最后做完整内容验收。

## 停止条件

- 任一阶段出现未解释的画面差异、音频差异或存档差异。
- 优化依赖改变 guest 时钟、降低游戏逻辑频率或跳过 flip/fence。
- 相邻交替 A/B 平均收益低于 3%，且没有 1% low/长帧改善。
- 候选在任一压测场景回退超过 5%，除非它被明确拆成独立路径。
- 主机负载门槛失败，或测量混入其他 Python/渲染/下载任务。

## 当前结论

目标可达性属于高难度工程，而不是简单解锁。最现实的组合是：

> PGO/布局优化 + RSX 稀疏顶点路径 + GPU 顶点解码 + CPU/GPU 流水线 +
> 有限 SPU 原生扩展

其中 GPU 顶点路径和流水线是跨过 2x 门槛的关键。SPU 原生 C 重编码仍有价值，
但必须按真实边界推进，不能以“更多重写”替代全局架构优化。

2026-11-12 的 image-2 `0x37DB0` fast-copy 在 10 秒 HC 窗曾约 +7.94%，但 20 秒
ABBA 为 41.387 -> 40.899 FPS（约 -1.18%），1% low、p99 和最大帧也没有稳定优势。
因此短窗收益判定为波动，v21 fast-copy 不晋升，正式入口不变。

`-march=native` 的同选项 20 秒 ABBA 为 38.276 -> 39.361 FPS（约 +2.84%），
同样未达到 3% 晋升门槛；不再作为当前性能候选，只保留为参考机构建实验。

编译期关闭 PPU profiler breadcrumb 的 ABBA 平均约 -3.84%，虽然尾部帧更好，
但不满足吞吐晋升门槛；默认 profiling 保持开启。

## 2026-11-12 新基线与 workload compare-cache 晋升

旧 `build-native-image2-v5-20261112/DSIgnitionProbe.exe` 比同目录正式 EXE
更旧，身份可能仍包含已撤回的 run-reuse 原型。已从当前源码重建带匹配 PDB
的冻结 Probe `build-native-image2-v5-probe2-20261112`，之后所有新实验从该
基线开始。

可靠 CPU 采样推翻了先前的 HLE callsite 解读：

- `func_00013F60` 的多数样本在 `precise_host_wait`，不是 PPU 计算热点。
- 渲染线程的可执行代码叶节点集中在 `rsx_fetch_attrib`、
  `upload_tris_vp_ix`、`srv_write_ex` 和 GPU fence。
- SPU worker 的可执行代码叶节点包括 workload content hash、context
  zeroing、完成态 LS 拷贝、`spu_shufb` 和解释/原生边界。

`PORT_SPU_WORKLOAD_COMPARE_CACHE_FORCE=ON` 在当前基线完成 20 秒 HC ABBA：

| 顺序 | FPS | p99 ms | p99.9 ms | Max ms |
|---|---:|---:|---:|---:|
| 基线 A1 | 39.14 | 35.10 | 40.08 | 40.67 |
| cache B1 | 49.08 | 33.16 | 35.95 | 36.83 |
| cache B2 | 43.41 | 35.93 | 39.04 | 40.86 |
| 基线 A2 | 39.18 | 34.27 | 37.18 | 37.47 |

以上原始会话实际为 **720p / scale=1**，见 2026-11-12 合并分辨率勘误。
均值 `39.16 -> 46.25 FPS`，约 `+18.1%`；较慢候选轮仍约 `+10.9%`。
全字节变更、地址/尺寸复用、淘汰、OOM fallback、保护尾页和 8192 次并发读取
测试通过，晋升为研究候选。详细身份与证据见
`docs/performance/workload-compare-fresh-abba-20261112.md`。

该收益仍远不足以达到 120 Hz。下一组明确目标：

1. 每 job 完成的 `256 KiB` LS 快照拷贝。
2. 每 job `spu_context_init` 清零的 `256 KiB` 嵌入式 LS。
3. RSX `rsx_fetch_attrib` / indexed draw / GPU pipeline。

### 2026-11-12 后续：快照删除、context reuse 否决、decoder 内联

本节是 720p CPU 路径实验；不能据此声称 4K 帧率或估算 4K120 的剩余吞吐。

- 从进程启动起带 `SPU_LSREAD_TRACE=1` 跑完 HC/TR/SO，三款都没有任何
  chain-handle `sys_spu_thread_read_ls` 调用。
- 默认保留快照语义；研究候选新增 `PORT_SPURS_JOB_LS_SNAPSHOT=OFF`。HC
  20 秒 ABBA 为 `41.67 -> 49.11 FPS`，约 `+17.9%`，p99 明显改善。
- 单独启用 `PORT_SPURS_JOB_CONTEXT_REUSE=ON` 在 HC 上为
  `48.28 -> 15.43 FPS`，约 `-68%`，独立否决；不再作为组合候选。
- `rsx_fetch_attrib` 的 float/half 循环原先逐分量调用外部 decoder。保留公开
  ABI，增加 TU 内 inline helper 后，HC 20 秒 ABBA 为
  `47.50 -> 51.78 FPS`，约 `+9.0%`，p99 约 `29.31 -> 25.73 ms`。
- 顶点转换 oracle 通过：384,000 vertices、24,576,000 components、全部格式、
  random/edge masks、mapping changes、四种 rounding modes。

相对当前源码的 **720p** 新基线，HC 累计约 `39.16 -> 51.78 FPS`，约 `+32.2%`；
`2.32x` 只表示此 720p 实验到 120 的算术差距，4K 仍需重测。详细记录：
`docs/performance/hc-spu-rsx-fastpaths-20261112.md`。

后续 10 个微优化/缓存候选均完成同前进度门槛测试，全部因收益不足或尾部回退
撤回，包括 prepared vertex plan、VBMI 替换 RZ、enabled-only fetch、固定
type/size 展开、SRV 缓存、整 draw/索引缓存和 `spu_shufb` fast return。
`DSIGN_GEOMETRY_RZ_HOIST` 两组合并约 `+3.6%`，p99 改善但 p99.9 出现两个
约 50ms 离群，因此保持 opt-in，不并入稳定研究基线。完整淘汰表见
`hc-spu-rsx-fastpaths-20261112.md`。

