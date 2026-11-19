# v16 负派发缓存：显式 4K 隐藏实测（2026-11-08）

这是私有优化候选的单轮探索记录，不是 A/B、正式验收或正式入口切换。候选 EXE SHA256 为 `877bea6fad50da1e2709adce478531bdc61a49cd57cb3a0bbd7c5c4a0c441d8f`。离线正确性依据 `artifacts/spu-negative-cache-oracle-20261102.json` 的 172 项矩阵。

配置：`D3D12_IGNITION_SCALE=3`、`DSIGN_GEOMETRY_EXTRA=1`、cap60、1x、`SPU_FLOAT_RZ=1`、`SPU_MFC_LOOKUP_CACHE=1`、`SPU_DISPATCH_CACHE=1`、`SPU_DISPATCH_NEGATIVE_CACHE=1`、decode cache=1、address filter=1、dynamic kernel=2。每款 20 秒真实游戏内压力输入；过场/菜单不计入。逐帧诊断使用 `D3D12_FRAME_GAP_MS=1`，因此只用于长帧分布。

| 游戏 | 显示 FPS 中位（min–max） | 帧间隔 p50 / p95 / p99 / max ms | 1% 低帧 | 实测帧间隔 ≥50ms | Present attempt gap max / ≥50ms | GPU mean p50 / p95 ms | Present p50 / p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| HardwareCrack | 43.0 (41.0–44.0) | 22.459 / 30.434 / 33.577 / 46.288 | 29.78 | 0 | 99.867 / 1 | 0.680 / 0.685 | 11.082 / 12.106 |
| TraceRoute | 60.0 (42.0–60.0) | 16.727 / 21.176 / 28.637 / 46.945 | 34.92 | 0 | 79.160 / 1 | 0.498 / 0.514 | 17.571 / 19.859 |
| SystemOverride | 60.0 (57.0–61.0) | 16.673 / 17.094 / 17.330 / 44.486 | 57.70 | 0 | 62.002 / 1 | 1.005 / 1.090 | 17.145 / 17.951 |

解释：三款的逐帧 `FRAME_GAP` 样本都没有 ≥50 ms；每款各有 1 个 `PRESENT_DIAG attempt_gap` ≥50 ms，它是隐藏窗口 Present 尝试间隔，不能直接等同于游戏帧冻结。GPU 平均时间均低于 1.1 ms 中位/P95，当前证据不支持把 GPU 限制误判成 CPU 优化空间。

限制：每款只有一轮、20 秒、当前后台负载下的隐藏 owned probe；未做同一时段交替 A/B，诊断日志本身有少量开销。v5/NID 正式候选与正式入口未改。后续应在机器空闲时做相邻交替 A/B，并再做可见真实游玩确认。
