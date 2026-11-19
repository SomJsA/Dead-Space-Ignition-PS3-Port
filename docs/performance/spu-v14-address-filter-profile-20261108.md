# v14 address-filter 运行时 profile（2026-11-08）

这是 v14 二进制的独立运行时 profile：只把 `SPU_LOOKUP_ADDRESS_FILTER` 从 0 改为 1，使用已有的 bitmap 过滤全局明确不存在 lift 的地址。没有改二进制，也没有切换正式入口。

| 游戏 | 中位 FPS | 最低窗口 | Present 最大间隔 | ≥50 ms | GPU mean 中位数 |
|---|---:|---:|---:|---:|---:|
| HardwareCrack | 39.00 | 38.00 | 57.638 ms | 2 | 0.745 ms |
| TraceRoute | 60.00 | 49.00 | 25.715 ms | 0 | 0.507 ms |
| SystemOverride | 60.00 | 56.00 | 17.154 ms | 0 | 0.380 ms |

这是单独 profile，不是 A/B；最低窗口仍不是正式 frame-level 1% low。它只说明 filter=1 在这一时段没有出现 TR/SO 长 Present，但不能证明相对 filter=0 的因果收益。SDK 默认仍保持关闭，v5 仍是正式候选。
