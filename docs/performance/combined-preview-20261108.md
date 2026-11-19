# Dead Space Ignition 原生 4K 综合性能预览（私有版）

这是 2026-11-08 首版综合预览的历史记录。该版的 context reuse 已在 2026-11-09 真实 HC A/B 中确认回归并撤回；当前可用身份和三款游戏结果见 [v27 记录](combined-preview-20261109.md)。正式入口保持不变，音频问题仍暂停。

## 历史二进制身份

本页最初记录的综合预览（SHA256 `aa8aa770b987963639f6b9fe5d73da727e1c96e97ca0ae147eee93a134172a41`）已保存为 `artifacts/combined-preview-baseline-20261108/DSIgnitionProbe.exe`。当前供启动器使用的是同一源码组合、加入静默日志门控后的隔离副本，详见 [静默日志预览](quiet-logging-preview-20261108.md)。

- 该历史静默日志 EXE 原 SHA256：`72d2e1871adeed24ed9cb922283f25166a977a47b51f7d1e7581fd231fdfc9ea`；它已由 v27 覆盖，旧副本见 `artifacts/combined-preview-context-reuse-regression-20261109/`。
- 当前启动器身份和 SHA256 见 [v27 记录](combined-preview-20261109.md)。
- 正式 v5 SHA256：`3f4e9ac7679420568f357b4592fbe9b7c670a952f318049ebd736ef1edbf0153`

## 已合并内容

- NID 每线程 16 槽缓存与负缓存失效。
- SPU decode/MFC force、地址过滤、负 dispatch cache。
- SSSE3 LS quadword SIMD、host-order `shufb`、AVX2/FMA RZ force。
- geometry extra、RZ leaf hoist、dynamic kernel 37DB0 安全 fast-copy。
- workload compare cache force。
- SPURS direct-stage、job-env cache、precise sleep runtime bits（启动器固定 `DSIGN_GEOMETRY_LEAF=180`）。
- SPURS direct-stage 与 job-env cache 保留；context 堆复用、三缓冲 LS 快照复用已撤回。
- RSX FIFO 连续空闲后采用 2 ms 自适应轮询（可由 `RSX_IDLE_POLL_MS` 覆盖），降低空闲场景的 CPU 唤醒频率。
- 控制/热键辅助线程默认 16 ms 轮询（可由 `DSIGN_CONTROL_POLL_MS` 覆盖），减少后台控制检查对主机 CPU 的干扰。
- generic SPU task 上下文日志只在详细模式输出，避免正常预览中的每任务 stderr flush。
- 无停放 WAIT_SIGNAL 任务时跳过 host 条件变量广播；guest signalled 位和有停放任务的唤醒语义保持不变。
- 静默模式下 task signal 诊断日志关闭，减少少量 stderr I/O；详细模式不变。
- 重复 signal 不再重复写 guest coherency 或唤醒 host waiter，减少 SPU producer 的无效同步成本。

## 验证

- 完整动态 kernel oracle：reference/compiled 0 GPR、LS、control 差异，报告为 `artifacts/dynamic-kernel-native-oracle-combined-preview-20261108/report.json`。
- v26 同源 job/context 回归：37 passed，0 failed，包含重入 fallback。
- 综合预览 Gameplay smoke：进入 `hack_1_1.hack`，4 次 capture 正常退出，记录为 `artifacts/probe-session-20261108-091401-033.json`。

## 使用与限制

私有启动器：`scripts/start-interactive-combined-preview-20261108.ps1`。

这不是验收版，也没有性能结论。电脑空闲后，使用 `scripts/measure-native4k-candidate-ab.ps1`，分别对 HardwareCrack、TraceRoute、SystemOverride 做四轮相邻交替、每轮 20 秒真实 Gameplay，记录 FPS、最差一秒、1%低帧、长帧、GPU/Present 和背景 CPU。三款都完成前不切正式入口。

本轮主机门槛记录见 [host-load-gate-20261108.md](host-load-gate-20261108.md)：平均系统忙碌度约 55.61%，因此没有把本轮烟测 presents/s 当作 Gameplay 性能数据。
