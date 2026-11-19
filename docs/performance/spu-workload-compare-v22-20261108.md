# 精确 workload compare cache：v22 私有实测（2026-11-08）

v22 独立启用 `PORT_SPU_WORKLOAD_COMPARE_CACHE_FORCE=ON`，没有叠加 NID，也没有复用已否决的 AVX2 workload-hash+NID 路线。EXE SHA256：`fc1cbc73a9bb50d90cab03b2d7bee35f71de12528fc82a2f7fc87571bf54bd2b`。正式 v5 与入口未改。

正确性：完整 image-2 oracle 0 GPR/LS/control diff；workload compare-cache 测试通过全字节变更、地址/尺寸复用、8 槽淘汰、OOM fallback、受保护尾部和 8192 次并发读取。

| 游戏 | FPS 中位（min–max） | FRAME_GAP p50 / p95 / p99 / max ms | 1%低帧 | 实际 ≥50ms | GPU batch mean p50 / p95 | sync/wait p50 ms |
|---|---:|---:|---:|---:|---:|---:|
| HardwareCrack | 38.4 (35.5–40.4) | 25.575 / 31.355 / 34.859 / 41.235 | 28.69 | 0 | 1.544 / 1.614 | 6.854 / 6.810 |
| TraceRoute | 59.0 (39.0–60.0) | 16.897 / 25.648 / 30.582 / 48.358 | 32.70 | 0 | 1.375 / 1.438 | 4.620 / 4.568 |
| SystemOverride | 60.0 (59.0–61.0) | 16.657 / 17.085 / 17.263 / 44.737 | 57.93 | 0 | 0.821 / 0.892 | 4.104 / 4.064 |

本轮在当前后台负载下三款都没有 FRAME_GAP ≥50ms；HC 中位 38.39、TR 59、SO 60。这个结果比单轮 v21 更少长帧，但没有相邻 A/B，不能归因或称验收。

附加 v22 栈诊断确认 compare cache 确实生效：SPU/job 线程不再出现 `spu_workload_content_hash` 热点，只出现 `spu_workload_compare_get`（22 个外部调用采样）；`spu_run_spurs_job`、`jg_wait`、`spu_context_init` 仍在。并行渲染线程仍有 341 个 `wait_for_gpu_impl` 采样，所以当前 HC FPS 不能只归因于 SPU。

下一步：机器空闲时用 v5/v16/v22 交替 A/B；若 compare cache 只减少长帧而拉低中位 FPS，保留 v16 或撤回 v22。
