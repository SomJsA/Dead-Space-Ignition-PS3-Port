# image-2 0x37DB0 对齐快拷贝 + SSSE3 LS 路径：v20 私有实测（已撤回，2026-11-08）

> v20 已撤回：独立 0x37DB0 捕获 oracle 发现 GPR 差异。请看 v21 修正版记录。

v20 只作为私有候选。正式 v5 EXE、正式入口和音频范围未改变。v20 EXE SHA256 为 `d51ac0bb7193a410eb93fa64dc76ea2d7cdbc4d9180ddaba9603abe248b57f36`；image-2 entry/return oracle 为 0 GPR、0 LS、0 控制字段差异，返回 PC `0x37300`。`test_spu_helpers` 在 SSSE3 路径下 72 passed、0 failed。

源码策略：在已验证的 image-2 `0x37DB0` 纯向量拷贝例程中，仅当源/目的/长度 16 字节对齐、范围不越过 256 KiB LS 且不重叠时使用 host `memmove`；其它情况回到完整生成 SPU body。`spu_ls_read128/write128` 增加可选 SSSE3 lane-reverse，保持 SPU 大端字节语义。

| 游戏 | FPS 中位（min–max） | FRAME_GAP p50 / p95 / p99 / max ms | 1% 低帧 | FRAME_GAP ≥50ms | FRAME GPU p50 / p95 ms | sync/wait p50 ms | Present attempt max / ≥50ms | Present call p50 ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| HardwareCrack | 39.4 (38.0–41.4) | 25.012 / 28.093 / 30.944 / 51.392 | 32.32 | 1 | 6.694 / 8.250 | 7.697 / 7.662 | 72.620 / 2 | 0.228 |
| TraceRoute | 60.0 (43.0–60.0) | 16.771 / 21.644 / 28.836 / 44.473 | 34.68 | 0 | 3.895 / 5.610 | 4.643 / 4.612 | 74.206 / 1 | 0.239 |
| SystemOverride | 60.0 (57.0–60.0) | 16.679 / 17.088 / 17.335 / 65.537 | 57.69 | 1 | 4.162 / 5.326 | 5.011 / 4.976 | 72.511 / 2 | 0.253 |

FRAME_GAP 的 GPU 时间、sync/wait、Present call 是不同维度：HC GPU 中位约 6.694 ms、sync/wait 约 7.697/7.662 ms，TR 约 3.895/4.643/4.612 ms，SO 约 4.162/5.011/4.976 ms。GPU 有实际成本，但没有覆盖完整帧间隔；不能把 GPU 或 CPU 单独当作唯一瓶颈。`PRESENT_DIAG attempt_gap` 的异常值仍与实际 FRAME_GAP 分开记录。

这三轮是当前后台负载下的单轮隐藏窗口探索，不是同一时段 A/B。HC 逐帧样本出现 1 个约 51.4 ms 长帧；SO 逐帧样本出现 1 个约 65.5 ms 长帧；不能宣称冻结问题已解决。

后续门槛：机器空闲时做 v5/v16/v20 相邻交替 A/B；若 v20 没有稳定改善或长帧回归，则撤回这条快路径。
