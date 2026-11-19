# HC 60 FPS 上限诊断（2026-11-09）

这轮先排除了“移植层把 HC 锁在 30/60 FPS”的假设：v27 在外部 `D3D12_MAX_FPS=120`、同一 20 秒真实 Gameplay 下仍为约 44.05 FPS，帧间隔 p50 21.4 ms，pacing 统计 `waited=0`。因此当前 HC 不是被 30 FPS 或外部 60 FPS cap 卡住，而是 guest/CPU 路径没有在 16.67 ms 内完成下一次 flip。

栈采样和 VTX_STATS 给出新的热点证据：

- RSX 线程集中在 `rsx_fetch_attrib`，并伴随 `cellGcmResolveIO`。
- SPU 线程集中在 `spu_lifted_lookup`、`spu_interp_run_until` 和几何 RZ dispatch。
- 20 秒窗口约 20.6M index references/s、8.6M distinct vertices/s、8.1M conversions/s；indexed upload 约 412.7 ms/s。
- 属性类型主要为 float/half/UB/CMP，现有 SSSE3 vertex SIMD 打开后 HC 仍约 44.2 FPS，说明仅做 float/half 解码 SIMD不足以到 60。

已尝试但未应用的 page resolve cache v28 单轮约 42.1 FPS，低于 v27 且主机有波动，源码已撤回，v27 仍是应用版。随后让 prepared vertex path 真正接管 indexed draw，20 秒窗口约 42.05 FPS，低于 v27 约 44 FPS；5 秒逐顶点校验没有发现差异，但该路线当前性能回归，已否决并不应用。

下一步只沿新热点继续：修正 prepared indexed path 的启用/覆盖边界后做等价校验，再实测顶点转换；不改 guest 逻辑速度、不绕过 flip/wait 语义，也不把 60 FPS 目标用外部解锁伪造出来。
