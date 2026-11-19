# Dead Space Ignition 私有性能预览 v27（2026-11-09）

本轮把 `PORT_SPURS_JOB_CONTEXT_REUSE` 从综合候选中撤回。v26/组合预览在同一 HC 协议下稳定落到约 16.7–17.2 FPS，并出现每轮 336–348 个 ≥50 ms 帧；v27 关闭该编译开关后恢复到约 43.7–45.0 FPS，候选两轮均无 ≥50 ms 帧。context reuse 的独立正确性测试通过，但它在真实 HC 路径上造成了回归，因此不再随预览启用。

## 当前身份

- 私有预览入口仍为 `scripts/start-interactive-combined-preview-20261108.ps1`。
- 启动器使用的 EXE：`port/ds-ignition/spu-image2-33348-36498-36e58-20261108-quiet-preview/DSIgnitionProbe.exe`。
- EXE SHA256：`8ba3c19f48989f07aa53efc879a7b68dd48dee6e13f50ec7ee181d98c0679cbd`。
- PDB SHA256：`c0095fa205e3831dbdf3a089b2d1c9dfa2283761b496a54dd22b8aa58a1b1df5`。
- 构建源目录：`port/ds-ignition/spu-image2-33348-36498-36e58-20261108-v27`。
- `PORT_SPURS_JOB_CONTEXT_REUSE=OFF`；direct-stage、job-env cache、workload compare cache、SPU image-2 native path、NID cache、RZ、geometry extra、RSX SIMD 和 quiet logging 保留。
- v26 回退副本保存在 `artifacts/combined-preview-context-reuse-regression-20261109/`。
- 正式 v5 SHA256：`3f4e9ac7679420568f357b4592fbe9b7c670a952f318049ebd736ef1edbf0153`；正式入口未切换。

## 三款真实 Gameplay A/B

协议固定为 3840×2160、scale 3、cap60、1x、`SPU_FLOAT_RZ=1`、`SPU_MFC_LOOKUP_CACHE=1`、`DSIGN_GEOMETRY_EXTRA=1`，每轮 20 秒；两款二进制相邻交替，分别记录 GPU/Present、帧间隔和背景 CPU。完整机器可读结果见 `artifacts/stable-ab-summary-20261109.json`。

| 游戏 | 参考两轮 FPS | v27 两轮 FPS | v27 1% low | v27 最长帧 / ≥50 ms | GPU batch p50 | Present API p50 |
|---|---:|---:|---:|---:|---:|---:|
| HardwareCrack | 48.15 / 22.70 | 43.70 / 45.00 | 28.30 / 29.32 | 39.49 / 35.05 ms；0 / 0 | 0.12 / 0.11 ms | 0.22 / 0.22 ms |
| TraceRoute | 59.10 / 49.60 | 59.75 / 59.60 | 45.65 / 39.87 | 28.75 / 32.59 ms；0 / 0 | 0.11 / 0.11 ms | 0.29 / 0.27 ms |
| SystemOverride | 60.00 / 60.00 | 60.00 / 60.00 | 57.72 / 57.48 | 17.66 / 17.73 ms；0 / 0 | 0.11 / 0.11 ms | 0.27 / 0.26 ms |

参考 HC 第二轮和参考 TR 第二轮分别出现了 226 个和 8 个 ≥50 ms 帧，背景 CPU 配对检查也标记了 aggregate mismatch；这些轮次保留在报告中，不能用来宣称平均 FPS 收益。v27 的 HC/TR/SO 两轮均没有长帧回归。GPU batch 和 Present API 都处于亚毫秒级，当前掉帧主要不是 GPU 饱和，应继续看 CPU/SPU 调度与工作量路径。

## 正确性与限制

- NID 缓存独立测试：0 failures，包含晚注册负缓存失效和 8 线程碰撞查找。
- SPU taskset wake：11/0；signalled atomic：2/0；external LS：1/0；external lifted task：5/0。
- 动态 kernel oracle：reference/compiled 0 GPR、LS、control differences。
- 以上是稳定但非空闲主机负载下的工程进展记录，不是最终验收；音频问题仍暂停，正式入口不切换。
