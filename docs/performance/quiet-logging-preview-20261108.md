# 静默日志预览：降低 SPU 线程 I/O 争用（2026-11-08）

这是在综合私有预览上做的低风险运行时减负增量。正式入口没有切换，音频仍暂停，三款小游戏的真实帧率尚未用空闲机器重测。

## 改动

- 正常交互启动器设置 `PS3_VERBOSE=0`。启动器把 stderr 重定向到文件，而 SDK 默认会把重定向 stderr 当成详细日志请求；这会让多个 SPU 线程争抢同一个文件锁。
- 异步 SPU 的逐任务 `dispatch/start/return` 日志改为服从 `ps3_log_verbose()`；诊断模式仍可通过 `PS3_VERBOSE=1` 或 `-Diagnostics` 保留详细输出。
- frame clock 追赶落后 tick 时不再重复轮询速度控制和调试内存文件，避免后台负载下把无关控制工作放大到每个 catch-up tick。
- RSX FIFO 空闲且没有待处理 flip/回收时直接跳过 walker 和锁，新的 put、flip 或回收等待仍走完整路径。
- 连续 FIFO 空闲后把轮询从 1 ms 放宽到 2 ms；可用 `RSX_IDLE_POLL_MS` 在 1–16 ms 范围覆盖，减少空闲场景的主机线程唤醒。
- 速度/热键控制线程默认从 10 ms 改为 16 ms 轮询；可用 `DSIGN_CONTROL_POLL_MS` 在 4–100 ms 范围覆盖，降低辅助线程本身的唤醒频率。
- generic SPU task 的上下文构建日志也改为详细模式专用；正常预览不再为每次任务执行 `fprintf/fflush`，避免 SPU worker 争抢重定向 stderr 的 FILE 锁。
- SPU task signal 仍先更新 guest signalled 位；没有停放的 WAIT_SIGNAL 任务时跳过无效的 host 条件变量广播，已有停放任务的唤醒路径不变。
- 游戏逻辑、FIFO、渲染和输入路径没有改变。

## 二进制

- EXE：`port/ds-ignition/spu-image2-33348-36498-36e58-20261108-quiet-preview/DSIgnitionProbe.exe`
- SHA256：`72d2e1871adeed24ed9cb922283f25166a977a47b51f7d1e7581fd231fdfc9ea`
- PDB SHA256：`35d4b18b63300c31c59013fe1dfa3b3282f503b9927f1de91eddacf900d03062`

旧综合预览构建已保存到 `artifacts/combined-preview-baseline-20261108/DSIgnitionProbe.exe`，便于回退和后续统一 A/B。

## 正确性

- NID 缓存独立测试：Debug/Release、C11、晚注册负缓存失效、不同表隔离、8 线程 240 万次查找全部通过。
- HLE 分发测试：晚注册、ABI 参数/返回值、未解析 NID 全部通过。
- 综合预览二进制重新链接成功；未宣称真实 FPS 改善。
- 异步 SPURS 任务改用外置 LS 上下文；10 秒启动 smoke 无崩溃，日志显示 58–60 presents/s。这只是稳定性 smoke，不是三款小游戏帧率结论。
- 外置任务 helper 独立回归：taskset 上下文参数、r3 override、LS 写回、coherency/MFC 清理共 5 项通过。
- frame clock 修改后的启动 smoke 无错误，日志在启动后显示 58–60 presents/s；仍不是三款小游戏真实帧率证据。
- FIFO 空闲快速返回后的启动 smoke 无错误，日志显示 59–60 presents/s；仍不是三款小游戏真实帧率证据。
- 自适应空闲轮询 smoke 无错误，日志确认 `idle FIFO poll interval=2 ms`，随后稳定 59–60 presents/s；仍不是三款小游戏真实帧率证据。
- 控制线程轮询改动后的启动 smoke 仍无错误；该改动只影响热键/控制文件检查频率，不改变游戏 tick、FIFO 或渲染路径。
- generic task 日志门控后的烟测无崩溃；本轮机器仍有后台占用，出现过 54–60 presents/s 波动，未作为性能证据。
- task signal 条件变量快路径的 Linux 回归：`test_spu_taskset_wake` 11/0，`test_spurs_signalled_atomic` 2/0。
- 静默启动烟测中不再出现 `[spu_workload] signal task` 日志；详细模式仍保留该诊断输出。
- 重复 signal 在 guest 位已经置位时不再重复 coherency 写回或 host 唤醒；原子信号回归保持 2/0。

## 使用

`artifacts/launcher-preview/IgnitionLauncher.exe` 仍是私有预览入口；它现在会通过 `start-interactive-combined-preview-20261108.ps1` 启动这份静默日志二进制。电脑空闲后再分别测 HardwareCrack、TraceRoute、SystemOverride 的 20 秒真实 Gameplay，并保留 GPU/Present、最差一秒、1% low 和长帧数据。
