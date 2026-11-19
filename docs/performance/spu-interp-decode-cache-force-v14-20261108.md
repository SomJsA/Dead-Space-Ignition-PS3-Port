# v14：解释器 decode cache 编译期固定（2026-11-08）

v14 是 v13 上的私有实验。启动器已经固定 `SPU_INTERP_DECODE_CACHE=1`，因此构建时把 decode-cache 策略固定为 1，移除解释器每条指令的策略判断。缓存仍逐次比较完整 PC 和 live instruction word，DMA、overlay、自修改代码的失效语义保持不变。

同一编译参数下的对象反汇编确认：force 版 `spu_decode_live` 直接进入 TLS cache 索引和 valid/PC/word 比较；默认版还包含 TLS 开关初始化、`getenv` 路径和关闭缓存分支。两版的 cache miss/live-word 校验段一致。证据见 [assembly evidence](C:/Users/somjs/Documents/ChatGPT/HLEIG/artifacts/spu-decode-cache-force-assembly-20261108.json)。

## 身份与正确性

- EXE SHA256：`6584109289938e938a04d00783e7cfd18a47411b99a46d875da28524e0fe02a9`
- PDB SHA256：`1f457405764100b8abd2c25fc4fd51ac14d3c777f9db1506361d228ea38811dd`
- `PS3RECOMP_SPU_INTERP_DECODE_CACHE_FORCE=ON`
- address-filter oracle：三种模式各 393,272 次检查，0 失败
- 解释器/编译回跳 oracle：114 个案例通过
- NID、HLE、SPURS 回归测试通过

## 普通隐藏窗口

三款各 20 秒，4K/scale3、cap60、1x、float-RZ、MFC cache、geometry extra 均开启。不是 A/B，也不是验收。

| 游戏 | 中位 FPS | 最低窗口 | Present 最大间隔 | ≥50 ms 间隔 | GPU mean 中位数 |
|---|---:|---:|---:|---:|---:|
| HardwareCrack | 41.67 | 35.00 | 67.406 ms | 2 | 1.654 ms |
| TraceRoute | 60.00 | 42.00 | 312.842 ms | 2 | 0.512 ms |
| SystemOverride | 60.00 | 58.00 | 17.126 ms | 0 | 0.383 ms |

TR 的普通 Present 日志有两个大间隔，因此 v14 暂不晋升。随后对同一 v14 的 TR 开启逐帧诊断：1,175 个帧间隔记录的中位数 16.711 ms、P95 19.161 ms、P99 27.091 ms、最大 47.290 ms，实际 frame_gap 没有 ≥50 ms。两类数据的观测对象不同，不能把它们混为一个结论。

正式入口未切换，音频继续暂停，v5 仍是当前正式候选。v14 等电脑空闲时与 v5 做同一时段相邻交替测试后再决定是否保留。
