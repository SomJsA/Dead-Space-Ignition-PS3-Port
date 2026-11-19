# NID-only 原生 4K 游戏内 A/B：2026-11-05

本轮结论：临时保留每线程 16 槽 NID 缓存；不打包新预览、不切换正式入口，音频问题继续暂停。HC、TR 两对均帧均提高，候选六轮均没有 ≥50 ms 长帧；SO 第二对的 1% low 较低，尚不能声称三款都改善。HC 距离 60 FPS 仍有差距。

## 后台项目并行运行的可比性补充

用户确认机器正在同时运行大量项目。本轮没有窗口内持续的系统/后台负载计数，只有轮前/轮后快照；相邻 A/B 不能消除核心争用、频率、内存/缓存或其他项目 GPU 活动的变化。因此上表和此前“提高”均指观察到的差值，不能把改善幅度或长帧归因于代码。该限制对有利、不利结果一视同仁，不剔除任何窗口，不据此晋升候选或发布预览。

GPU 统计也已补正：原表约 0.12 ms 是单独记录的一类短 GPU 批次，并非每帧总 GPU 成本。JSON 现分别保留 `observed_preceding_gpu_batch_ms` 和 `complete_observed_gpu_sum_per_present_ms`，后者只对各批次时间戳齐全的间隔求和，并明确缺失覆盖，禁止据少量短批次排除 GPU/队列因素。同步墙时间仍单独记录。

## 历史数据校正

交接中的 `hc-stress-60-iq`、`tr-stress-60-jd`、`so-stress-60-ja` 三份 NID 样本都没有设置 scale，三个原始启动日志均确认 `output=1280x720 scale=1`。因此交接的 37.421/37.465、58.255、60 不能当作原生 4K 结果。原始证据保留于 `artifacts/nid-only-source-audit-20261105/historical-resolution-correction.json`。本轮不沿用历史 HC 41.663 的机器状态或保留阈值。

## 方法及固定条件

每款独立执行 A/B/A/B，A 为旧 v5、B 为 NID-only；12 个新 profile，各自从同一个对应原生存档恢复。每轮都运行真实游戏逻辑和内部手柄输入；HC 检查旋转与暂停、TR 检查赛道位置与运行阶段、SO 检查世界时钟/单位/阶段。24 张端点图人工检查通过，全部原始 backbuffer 均为 3840×2160；12 份原始 pacing 日志均确认 cap=60。过场、教程和菜单不计入。

- `D3D12_IGNITION_SCALE=3`，cap60、1x，`SPU_FLOAT_RZ=1`、`SPU_MFC_LOOKUP_CACHE=1`、`DSIGN_GEOMETRY_EXTRA=1`。
- 其余预设为 geometry leaf 180、dynamic kernel 2、MASK_INPUTS=0、VERTEX_SIMD=0、vertex plan 关闭；共享同一 shader cache/preload 与异步输入/捕获。
- 两版均启用相同的 1 ms FRAME_GAP 逐帧记录、GPU timestamp、Present mode1。采集器的轮询尾部略超 20 秒，分析严格按相同 QPC 起点裁成 **20.000 秒**。
- 均帧为窗口内 Present 完成数 / 20；1% low 为最慢 ceil(N×1%) 个完整帧间隔的算术平均值取倒数。p99 是帧时间的线性分位数。最差一秒为窗口内滚动一秒的最少 Present 数。
- ≥50 ms 长帧同时检查完整落在窗口内及跨越边界的区间。所有候选两种计数都为零。帧时间直方分桶及 p50/p90/p95/p99/p99.9/max 保存在 JSON，原始逐帧数据不改写。
- 本轮机器负载与交接时约 65% 不同，只使用本轮紧邻 A/B；记录每轮前后系统 CPU，仍需承认后台调度变化。两对样本不等于统计显著性证明。

## 各轮结果

| 小游戏 | 轮次 | 版本 | FPS | 1% low FPS | 最差 1 秒 | p99 ms | 最长帧 ms | ≥50 ms |
|---|---:|---|---:|---:|---:|---:|---:|---:|
| HardwareCrack | 1 | 旧 v5 | 37.650 | 27.759 | 36 | 34.504 | 42.634 | 0 |
| HardwareCrack | 1 | NID | 38.950 | 28.331 | 37 | 33.709 | 38.774 | 0 |
| HardwareCrack | 2 | 旧 v5 | 36.650 | 27.890 | 34 | 34.494 | 41.277 | 0 |
| HardwareCrack | 2 | NID | 39.450 | 28.730 | 37 | 33.471 | 36.681 | 0 |
| TraceRoute | 1 | 旧 v5 | 58.850 | 26.155 | 41 | 26.448 | 144.599 | 1 |
| TraceRoute | 1 | NID | 59.300 | 36.741 | 48 | 24.830 | 30.852 | 0 |
| TraceRoute | 2 | 旧 v5 | 57.150 | 33.619 | 39 | 28.798 | 32.306 | 0 |
| TraceRoute | 2 | NID | 57.750 | 33.594 | 41 | 28.654 | 30.909 | 0 |
| SystemOverride | 1 | 旧 v5 | 58.200 | 14.202 | 23 | 18.149 | 272.181 | 3 |
| SystemOverride | 1 | NID | 60.000 | 57.564 | 59 | 17.260 | 17.666 | 0 |
| SystemOverride | 2 | 旧 v5 | 60.000 | 57.771 | 59 | 17.216 | 17.401 | 0 |
| SystemOverride | 2 | NID | 59.950 | 54.536 | 59 | 17.442 | 19.819 | 0 |

SO 第二对均帧 60.000 → 59.950、1% low 57.771 → 54.536；TR 第二对 1% low 33.619 → 33.594 基本持平。不能把首对旧版偶发长帧的消失全部归因于 NID 缓存，也不能只挑有利窗口。

## GPU、Present 与同步等待

下面仅列候选各轮；同步 wall time 已包含等待，不能与等待再相加。GPU batch 时间不包含所有队列排队或主机唤醒延迟。

| 游戏/候选轮 | GPU batch 平均/最大 ms | GPU 同步平均 ms | 其中等待平均 ms | Present 平均/最大 ms | DXGI 查询最大 ms |
|---|---:|---:|---:|---:|---:|
| HardwareCrack/1 | 0.120/0.145 | 2.970 | 2.902 | 0.223/0.820 | 0.004 |
| HardwareCrack/2 | 0.121/0.147 | 2.954 | 2.886 | 0.221/0.599 | 0.005 |
| TraceRoute/1 | 0.122/0.147 | 1.901 | 1.859 | 0.294/0.675 | 0.006 |
| TraceRoute/2 | 0.122/0.145 | 1.829 | 1.785 | 0.288/0.872 | 0.006 |
| SystemOverride/1 | 0.125/0.147 | 1.454 | 1.412 | 0.305/0.798 | 0.006 |
| SystemOverride/2 | 0.123/0.156 | 1.449 | 1.400 | 0.383/3.312 | 0.006 |

GPU 查询无 invalid/skipped；独立现有 Present 分析器也通过了三款代表窗口的 EXE/PDB、QPC 与返回值核对。GPU 批次短，但 HC 每帧同步仍约 3 ms，不能把整段约 25 ms 帧预算都算作 CPU 可优化空间。隐藏原生 Present 数据不作为前台扫描输出或最终验收。

## HC 继续诊断

另开新 profile `hc-stress-60-ta-20261105`，同样 4K/cap60/1x，独立采样 20 秒；该轮包含短暂停线程的栈采样，完全排除于 A/B 数据。

- SPU 热线程 43716：约 19.188 秒 CPU / 20 秒；包含 SPU job 初始化/复制、content hash、shuffle、LS load 和 geometry leaf。AVX2 workload 哈希等已否决路线不重做。
- 渲染线程 3248：约 13.047 秒 CPU / 20 秒，共 1298 个快照；`upload_tris_vp_ix` 540、`rsx_fetch_attrib` 440、`vp_record_cb` 28、`cellGcmResolveIO` 17 次包含调用的栈命中。upload/fetch 是父子关系，计数不可相加，也不是 CPU 百分比。
- `rsx_fetch_attrib` 自身叶子命中 348 次，函数入口、常量属性默认值写入、返回和解码均可见。渲染侧优先检查调用/默认值成本及同步次数；现有否决的 batch fetch、vertex plan、MASK_INPUTS、LOCAL 地址捷径不因“仍然热”而重开。
- VP 常量复制与 IO resolver 的当前采样不足以支持优先推进去重或地址旁路。未验证 VP 去重继续隔离。SPU 近单核满载与 GPU 同步等待必须共同纳入新实验选择。
- 下一次预览前还需针对 SO 尾帧做更多相邻对照，区分主机抖动与候选效应；本轮证据不足以打包。

## 源码、二进制和可重复运行

VP 去重补丁保存在 `artifacts/nid-only-source-audit-20261105/vp-dedup-isolated.patch`，SDK backend 已恢复到 HEAD，未验证 EXE 原备份保留。SDK 生产改动仅 NID 缓存；另有 HLE 测试与新独立测试。

重建 EXE SHA256：`becbebbd4753ca37b4d275279b57fa99223f7afaa764dbc6a8e04c78ee16aded`。

原候选 SHA256：`7b5bd940fb3cbb1230f6403dc0d7ddf9258ebe66e2b1a4b73336a3046920b3f9`。重建后的 `.text` SHA256 与原候选完全相同：`8b0de881d8f6a2add493bc2b8f55ecb3c48d80c1d822237488a95d98057fe4ae`；完整 EXE/PDB 身份及源码哈希见同名 JSON。旧 v5 冻结 SHA256 为 `b7f1ddc4c24bc5260990dc50c3c66febd6f8d904a3cc90476e80c8b7e1c06c80`。

- 独立 NID 测试：`./scripts/test-nid-cache.ps1`；Debug/O2、C11、8 线程 240 万次查询与同步发布后的晚注册失效通过；实际 `ppu_hle.cpp` 的晚注册/ABI/unresolved 测试也通过。注册写入需外部同步，不声称无同步写入安全。
- 统计测试：`./.venv/Scripts/python.exe scripts/test-analyze-native4k-ab.py`；已知 50 FPS、单帧 200 ms、精确窗口裁剪、错失帧记录拒绝三项手算校验通过。
- 游戏重测：`./scripts/measure-native4k-nid-ab.ps1 -Case HardwareCrack -Series <新字母>`，另两款替换 Case；每次要求全新 profile 和证据名。
- 原始窗口索引：`artifacts/native4k-nid-ab-{HardwareCrack-q,TraceRoute-r,SystemOverride-s}-20261105.json`。
- 端点复核：`artifacts/native4k-nid-ab-{hc,tr,so}-contact-20261105.jpg`；诊断：`artifacts/native4k-nid-hc-hotspots-20261105.json`。
- 本报告 JSON：`docs/performance/native4k-nid-cache-ab-20261105.json`。
