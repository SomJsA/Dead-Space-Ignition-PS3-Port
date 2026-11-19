# v16：MFC 缓存策略编译期固定（2026-11-08）

v16 在 v15 上把 `SPU_MFC_LOOKUP_CACHE=1` 再固定到编译期，移除 `mfc_for()` 每次访问的策略 TLS 读取和分支。MFC slot generation acquire、owner 生命周期、stale pointer 保护没有改变；v14 decode-cache force 也保留。本轮使用 address filter=1。

## MFC 正确性

force build + guarded allocator 测试：100,683 passed、0 failed；100,000 established lookup 仍为 0 次 registry read lock。

## 隐藏真实窗口

| 游戏 | 中位 FPS | 最低窗口 | Present 最大间隔 | ≥50 ms | GPU mean 中位数 |
|---|---:|---:|---:|---:|---:|
| HardwareCrack | 36.435 | 35.43 | 46.378 ms | 0 | 1.736 ms |
| TraceRoute | 58.00 | 42.00 | 50.357 ms | 1 | 1.423 ms |
| SystemOverride | 60.00 | 58.00 | 57.798 ms | 1 | 1.077 ms |

这些窗口不是 A/B，机器负载也不同；没有清晰的因果 FPS 收益，因此 v16 不晋升。正式入口未切换，v5 仍是当前候选。
