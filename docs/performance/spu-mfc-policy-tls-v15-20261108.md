# v15：MFC 缓存策略 TLS 化（2026-11-08）

v15 在 v14 基础上把 `SPU_MFC_LOOKUP_CACHE` 的首次策略读取从进程级原子变量改为每个 host worker 的 TLS 缓存。MFC slot generation、slot 生命周期和 stale-pointer 安全检查没有改变。v15 还包含 v14 的 decode-cache force；本轮真实窗口使用 address filter=1。

## 单测

启用 guarded allocator 的 MFC cache 测试通过：

- `SPU_MFC_LOOKUP_CACHE=1`：100,000 次 established lookup 为 0 次 registry read lock；总计 100,683 passed、0 failed。
- `SPU_MFC_LOOKUP_CACHE=0`：100,000 次 lookup 为 100,000 次 registry read lock；总计 100,683 passed、0 failed。

## 隐藏窗口

| 游戏 | 中位 FPS | 最低窗口 | Present 最大间隔 | ≥50 ms | GPU mean 中位数 |
|---|---:|---:|---:|---:|---:|
| HardwareCrack | 41.00 | 39.00 | 28.652 ms | 0 | 0.578 ms |
| TraceRoute | 60.00 | 22.00 | 365.843 ms | 3 | 0.521 ms |
| SystemOverride | 60.00 | 58.00 | 17.257 ms | 0 | 0.388 ms |

TR 普通 Present attempt 日志本轮出现过 365.843 ms 间隔，但同一 v15 的逐帧 gap 复核记录 1,150 帧，P95 22.967 ms、P99 29.527 ms、最大 43.630 ms，实际帧间隔没有 ≥50 ms。两类指标需分开看；仍需空闲机同一时段 A/B。正式入口不变，v5 仍是当前候选，v15 不打包、不宣称验收。
