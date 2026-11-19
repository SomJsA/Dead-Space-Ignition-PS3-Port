# SSE4.1 SHUFB 化简：正确性与代码生成已验证，游戏收益待测

本机大量项目并行运行，当前不将 FPS 差值归因于新改动。此实验先验证字节级语义和实际生成指令；没有发布性能预览，也没有游戏提速结论。

## 改动与边界

SPU 字节位置 `p` 在 host `u128` 中位于 `p ^ 3`。原 SSE4.1 实现将 A、B、C 转到 SPU 字节顺序，再把结果转回。新实现直接使用 host 顺序，只将来源索引异或 3。特殊选择值的零、全一、0x80 规则保持不变。

现有编译器已经把部分选择掩码化简成符号位 blend；新版本主要省去字节序的往返 shuffle。没有扩大 guest kernel、改变浮点结果、跳过 guest 数据、增加缓存或使用 AVX-512/VBMI。

默认关闭：CMake `PORT_SPU_SHUFB_HOST_ORDER=OFF`。显式打开时只对已有 AVX2 SPU 源及 runtime interpreter/channels 定义 `SPU_SHUFB_HOST_ORDER=1`。NID 缓存继续保留，LS 快照池和 VP 去重没有叠加。

## 验证

- Debug 与优化构建、旧生产路径与新生产路径，各比较 2,004,864 组向量。覆盖 256 种选择值的每个字节位置、同来源输入、普通选择、特殊常量和混合随机输入；全部与字节循环参考一致。
- 使用真实 HC 的 0x8770 入口/返回捕获离线回放。128 GPR、完整 256KB LS、九个控制字段及额外三个中断/深度/诊断状态用例均零差异；正确进入并恢复 SPU RZ 浮点作用域，无外部通道访问。
- 回放使用的生成 C 和头文件与当前生产生成物 SHA256 一致。原始 native capture 未改写。
- 同一编译器、AVX2 target、相同 noinline 测试入口的反汇编：21 → 17 条指令，`vpshufb` 6 → 2。此处包含加载、存储和返回；不能按该比例推算整帧收益。
- 新 EXE 实际解码 13,348,173 条指令，AVX-512 候选为 0。该静态检查不代表已在其他 CPU 或前台游玩环境通过验收。

复现：`scripts/test-spu-shufb-host-order.ps1`；只生成反汇编时加 `-CodegenOnly`。真实捕获回放使用 `scripts/replay-geometry-caller.ps1 -CpuTarget avx2 -ScopedFloatRz -ShufbHostOrder`，完整参数和捕获身份在实验目录内。

## 固定输入 CPU 成本筛选

另建两个离线回放程序，只在 `SPU_SHUFB_HOST_ORDER` 定义上不同；生成代码、RZ/AVX2 选项和实际捕获字节一致。8 对进程交替正反顺序，每个进程复现 2,048 次相同原始 HC8770 输入，共 32,768 次完整 LS/GPR/控制字段及待调度 trampoline 验证通过。

八对的每作业原始周期 p50 均较低，配对差值为 −5.80%、−8.57%、−5.71%、−7.14%、−4.41%、−4.35%、−5.71%、−7.04%，中位数约 −5.76%。原始数据全部保留于 `artifacts/shufb-cpu-cost-screen-20261105-a/`。

每次作业的输入恢复和完整输出比较在测量区间之外。空计数区间中位数多为 2,580 cycles，约为作业原始周期 p50 的 9%；该开销没有从观测值中扣除。CPU 周期不换算为秒；QPC 的作业墙时间和包含恢复/验证的整循环线程 CPU 时间另列。计数器依据：[QueryThreadCycleTime](https://learn.microsoft.com/en-us/windows/win32/api/realtimeapiset/nf-realtimeapiset-querythreadcycletime)、[GetThreadTimes](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getthreadtimes)。

这只是同一条既有捕获路径的筛选信号，不是完整 SPURS job、三款小游戏或4K渲染结果。核心/频率/缓存争用、计数分辨率和背景活动仍会影响观测；不能据此推算游戏 FPS 或发布预览。初版计时器错误要求返回 trampoline 为空，已按原始入口的实际调度状态修正；失败日志保留，未计入有效成本轮次。

## HC 探索性游戏窗口

原生3840×2160、全部指定开关、cap60/1x；新profile，每轮精确20秒真实游戏。按新版/基准/新版/基准反向交替，基准仍为NID-only，未叠加LS池。

| 配对 | NID FPS → SHUFB FPS | 1% low | ≥50ms | 后台CPU均值差（新版−基准） | 判断 |
|---|---:|---:|---:|---:|---|
| 1 | 39.25 → 45.45 | 28.59 → 30.36 | 0 → 0 | −1.55个百分点 | 未发现明显总量差异；仍非因果证明 |
| 2 | 35.00 → 39.35 | 27.04 → 25.18 | 0 → 0 | +5.96个百分点 | 负载不匹配，尾帧观察更差 |

两对均帧方向有利，但第二对尾帧更差且负载不匹配，HC仍未到60。全部原始窗口和端点保留，不晋升。8张端点图已确认活动HC棋盘，非教程、菜单或过场；原始backbuffer均为4K，旋转/暂停状态检查通过。

之后TR启动前20秒背景采样标准差4.46个百分点、范围24.79个百分点，未满足事先约定的探索性启动条件；没有启动新的TR性能组。TR/SO的新SHUFB游戏内结果仍待测，不能用离线CPU或HC结果替代。原始记录在 `artifacts/host-stability-before-shufb-tr-20261105.json`。

## 新版剩余热点

另外运行全新诊断 profile `hc-stress-60-wxa-20261105`，全部4K/cap60/1x及指定开关。该轮带线程短暂停采样，**排除于A/B与收益判断**。

SPU热线程在20秒内约19.281秒CPU；1726个快照中，外部CRT调用的171个返回点靠近作业结束LS快照，66个靠近context清零，34个靠近作业binary复制。RZ模式查询97个叶子采样点仍明显；工作负载content hash也热，但既有否决路线不因“仍然热”而重开。

渲染线程约12.750秒CPU、1550个快照。包含调用的命中：`rsx_fetch_attrib`526、`upload_tris_vp_ix`620、`vp_record_cb`57、`cellGcmResolveIO`18。前两者是父子路径，不可相加；这些快照包括等待，不能当作CPU时间百分比。

下一条待验证假设：在已存在且无外部通道的几何叶子入口确认RZ作用域，然后仅为这段封闭函数使用已有RZ运算/修复实现，省掉逐指令重复TLS查询；没有改变数值算法、扩展image2内核或绕过非RZ回退。尚未实施或形成性能结论。

## 冻结身份与当前状态

独立实验 EXE：`port/ds-ignition/build-ab-shufb-host-order-20261105/DSIgnitionProbe.exe`。

SHA256：`6ef41b86fcaee4f5a6871a710cbd537b7306dad9c97121237012e3cc73087919`。

源码、构建开关、PDB、指令计数、native replay 和 ISA 审计保存在 `artifacts/shufb-host-order-experiment-20261105/`；索引为 `build-identity.json`。

标准 Probe 已关闭该实验并重新构建，完整 EXE SHA256：`ca861dc060e693b5dbe2e48b835246e0dd615b8ac0315311ca0eb104e76d8de5`。`.text` SHA256 为 `8b0de881d8f6a2add493bc2b8f55ecb3c48d80c1d822237488a95d98057fe4ae`，与 NID-only 基准完全相同。正式入口保持原样，音频继续暂停，没有游戏进程或性能 A/B 在后台运行。

仍需在负载证据足够的窗口里，对三款分别进行原生 4K/cap60/1x 的相邻交替新旧 A/B，记录 1% low、最差一秒、长帧及完整 GPU/Present/同步覆盖。任何一款的回退未排除前，不晋升新预览。可比性口径见 [后台负载协议](native4k-comparability-protocol-20261105.md)。

## 后续收尾状态

按用户随后要求，已将正确性验证过的 NID/SHUFB/RZ 组合应用到独立待测候选，并补齐默认关闭的构建开关；原始实验及上文数据保持历史记录。标准 NID-only 与正式入口均恢复/保持原身份，没有启动新的游戏帧率测试，也未晋升预览。最新身份与待测条件见 [收尾记录](perf-candidate-ready-20261105.md)。
