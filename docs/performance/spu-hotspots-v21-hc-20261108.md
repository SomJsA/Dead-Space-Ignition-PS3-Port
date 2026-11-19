# v21 HC SPU/渲染线程热点诊断（2026-11-08）

这是隐藏 4K 诊断窗口，不是 A/B 或正式验收。EXE SHA256 为 `7c5bc48c9e5c8c7871f610345bfe4eda7378d1bed85ec882f73ad151ba81e1e8`。采样包含等待，不能直接当 CPU 百分比。

| 线程 | CPU window | 主要证据 |
|---:|---:|---|
| 9056 | 17.281 s | `spu_run_spurs_job`、`jg_wait`、`spu_context_init`、`spu_workload_content_hash`、`spu_shufb`、`spu_ls_read128` |
| 27508 | 12.359 s | `wait_for_gpu_impl` 387 snapshots；`rsx_fetch_attrib`、`upload_tris_vp_ix`、`vp_record_cb`、`cellGcmResolveIO` 有效栈 |
| 26848 | 6.969 s | `precise_host_wait` 582 snapshots；PPU VMX/guest wait |
| 25116 | 0.563 s | 主要是 `precise_host_wait` / timed wait |

HC 当前帧率受 GPU 提交等待与后台负载显著影响；SPU 线程确实存在 workload hash、SPURS job 启动和 LS/shufb 成本，但不能用这轮把它们直接换算成 FPS 收益。旧的“AVX2 workload 内容哈希 + NID”路线仍按原决议否决，不重复。下一步应在空闲机器做 v5/v16/v21 相邻 A/B；若要继续 SPU，只能针对 `spu_context_init` 或有独立正确性门槛的 workload 缓存做隔离实验。
