# image2 解释器热点诊断（2026-11-08）

这是一次单版本诊断采样，不是 A/B，也不是三款小游戏真实 Gameplay 帧率测量。统计副本使用当前综合预览的全部运行时开关，只额外编译 `PS3RECOMP_SPU_INTERP_STATS_DIAGNOSTIC=ON`；候选预览没有启用该开关。

## 观察

- 启动日志确认 image2 曾从 `LS 0x32B90` 进入运行时加载代码：`[spu] img=2 interpreting unlifted LS 0x32B90`。
- 9 秒窗口内没有出现 `[spu-interp] ... steps/s` 统计窗口；该入口在本次启动路径上没有形成持续的解释器热点。
- 统计副本的渲染初始化仍报告 guest 1280×720、内部输出 3840×2160、scale 3；启动后的显示记录为 59–60 presents/s。诊断模式有额外日志和统计开销，这些数字只用于确认稳定启动。
- GPUWAIT 约占批次间隔的 3–9%，不能据此把 guest/SPU 时间误判成 GPU 优化空间；诊断 PERF 行中稳定窗口的主要时间仍在 recording 之外。

## 决定

当前没有足够证据把 `LS 0x32B90` 整段重写为 C/x86。继续转换前需要在空闲机器的真实 Gameplay 窗口确认该入口的持续步数、长帧关联和调用边界；否则容易优化启动代码而不改变三款小游戏的帧时间。正式入口和私有候选均未因这次诊断切换。

记录文件：`artifacts/interp-diagnostic-run-20261108.stderr.log`；诊断二进制位于 `port/ds-ignition/spu-image2-33348-36498-36e58-20261108-interp-diagnostic/DSIgnitionRecomp.exe`，仅作分析副本。
