# image-2 0x37DB0 修正版 fast-copy：v21 私有实测（2026-11-08）

v20 已撤回：独立真实捕获 oracle 发现 31 个 GPR 字节差异。v21 补齐原始 SPU body 的 `r2/r3/r4/r6/r7/r8/r13/r14/r15` 可观察 clobber 后重新构建。正式 v5 与入口未变。v21 EXE SHA256 为 `7c5bc48c9e5c8c7871f610345bfe4eda7378d1bed85ec882f73ad151ba81e1e8`。

正确性：完整 36E58/36498 entry oracle 为 GPR/LS/control 全 0 差异；独立真实 37DB0 对齐 4KB 捕获 oracle 也为 GPR/LS/control 全 0 差异；SSSE3 helper 72 passed、0 failed。

| 游戏 | FPS 中位（min–max） | FRAME_GAP p50 / p95 / p99 / max ms | 1%低帧 | FRAME_GAP ≥50ms | FRAME GPU p50 / p95 ms | sync/wait p50 ms | Present attempt max / ≥50ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| HardwareCrack | 38.7 (26.6–43.0) | 24.178 / 38.422 / 52.326 / 88.850 | 19.11 | 10 | 3.001 / 3.101 | 5.399 / 5.359 | 88.850 / 10 |
| TraceRoute | 58.5 (40.0–60.0) | 16.919 / 24.112 / 28.758 / 56.452 | 34.77 | 1 | 3.844 / 5.289 | 4.733 / 4.695 | 74.293 / 2 |
| SystemOverride | 60.0 (56.0–61.0) | 16.648 / 17.106 / 17.281 / 49.106 | 57.87 | 0 | 3.041 / 4.134 | 3.544 / 3.501 | 77.008 / 1 |

这些仍是当前后台负载下的单轮隐藏诊断，不是 A/B 或正式验收。HC 本轮有 10 个 ≥50ms 实际帧间隔，TR 有 1 个，SO 没有；不能宣称冻结或低帧问题已解决。

v21 先保留为私有待测版本；机器空闲后必须与 v5/v16 做相邻交替 A/B，并复核可见真实游玩。
