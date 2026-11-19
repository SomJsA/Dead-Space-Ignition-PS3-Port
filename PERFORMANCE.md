# Ignition 性能验证

## 2026-11-05 二次优化：geometry补充入口 + runtime O3

- 候选 `b7f1ddc4…`：标准扩展音频内核、AVX2 runtime SIMD、作用域SPU浮点RZ、MFC缓存、runtime O3；显式 `DSIGN_GEOMETRY_EXTRA=1`，不启用LTO或image2合并内核。
- HC两轮均 **41.663 FPS**/最差一秒 **38.39**；TR均 **58.675**/最差 **40**；SO均 **59.85**/最差 **57**。相对上一版分别约 **+15.63%**、**+0.47%**、**-0.13%**。
- TR一轮有唯一一次 **50.29ms**间隔（Present 0.352ms，GPU 1.335ms），其余五轮无>50ms。仍不能称为三款稳60。
- LTO、预准备顶点计划、mask-inputs裁剪和扩大范围image2合并内核均实测回退并拒绝。权威：`docs/performance/native4k-performance-o3-geometry-20261105.json`；独立入口 `Play-Ignition-4K-Performance-Preview.cmd`，正式入口未切换。

## 2026-11-05 原生4K三款真实游玩回归

- 候选 `075f171d…`：3×原生4K几何/屏幕后处理、runtime SIMD、作用域SPU浮点RZ、扩展音频守卫内核、MFC查找缓存；1×，cap60，隐藏native presents。
- HC两轮均 **36.032 FPS**、最差一秒 **32.48**；TR均 **58.400**、最差 **39**；SO均 **59.929**、最差 **57**。六轮均无>50ms帧间隔。
- 对照正式4K版 b129ccad…：HC 27.278→36.032（约+32.09%），TR 53.700→58.400（约+8.75%），SO 59.900→59.929（约+0.05%）。
- 只使用 `hack_1_5.crack`、`hack_1_4.hack`、`hack_1_2.tur` 的关卡内开始/结束画面，不用过场。HC仍未达到60，不能把结果写成三款稳60。
- 权威：`docs/performance/native4k-performance-rz-expanded-20261105.json`。独立入口 `Play-Ignition-4K-Performance-Preview.cmd` 已PrepareOnly通过；正式入口未切换，音频验收不在本批范围。

2026-11-02：第三类仍未稳定30。cap60诊断仍均值27.665；新增pacing计时显示限帧等待很少。
主机同期存在其他较重CPU负载，后续约20–24的窗口与先前约28–29不直接混算。
2026-11-02：clang-cl 参数转发修复后，三类1×cap30后台复测：HC30秒均值29.757/中位30，
SO30秒28.525/中位29，TR15秒29.733/中位30。没有新的手工画面核验，仍不称前台稳定30。
同新编译配置下，SO精确等待52→180→52为29.828→30→30，开启21个样本均30；
总CPU约2.32→1.16→2.26核。是明显CPU节省，FPS收益不能与末基线区分；继续测另外两类时序。
已知编译选项现在经/clang:传递，完整重建无ignored argument；实际8770全状态CPU重放零差异。
V2可玩候选已冻结，根目录 Play-Ignition-Optimized.cmd 选择新包，保留原包及原生存档。
同配置：Trace Route 15样本均值29.7333、Hardware Crack 30样本29.675、System Override 21样本30.0；
中位数均30，CPU约1.39/2.67/1.16核。1×cap30、固定VBMI/caller/jobenv/direct/precise，FP缓存开启。
完整Play payload dbad0394…已通过同字节隐藏启动并读取第三关档进入Comic1_4；37中文资源SHA预检通过。
这仍是后台样本及机器图像检查；新人工画面核验与前台体验待补，不将全目标标记完成。

exact workload cache（SDK327f462）逐字节验证代码，Windows/GCC CPU正确性通过，native只约+2.28%，默认OFF。
高精度sleep（SDKde8b196）保持客体时钟与最短等待，FLS清理句柄；native约20FPS保持相近，
主线程占用约0.95→0.22核、总CPU3.57→2.76核。尚需其余小游戏时序验证，用户包默认OFF。
SSSE3 decode组合复测未再现收益，保持OFF。详见新 `*-native-provisional-20261102.json`。

第二类使用 geometry54 / FP缓存1 / 1×cap30，新的20秒采样全部30；当前最终帧只留盘和数值比较，
人工画面验收仍待补。自动派兵首轮未通关，正在尝试分批病毒与spawn点策略；三份用户原生通关档保留。

当前三类隐藏候选测试接近 30 FPS、1× 逻辑；前台与后续完整游玩仍需验证。

2026-11-02 09:06：渲染 PSO 调试配置缓存初步接近 **29.24**，组合对照进行中。

外部栈候选定位 `vp_get_fp_pso` 每次查询 FP_FORCE/FP_FORCE_TEX0。新默认 OFF 的可选 first-use
缓存在 Windows/GCC 各288情形保持原 presence/empty/filter/null-draw 选择语义。
同进程 0→1→0 均值 **27.6505→29.241→28.003**（约+5.07%）；未做新的人工画面复核，仍属初步数据。

SSSE3 packed float/half 解码：首版小块 variable memcpy 引发回退，开启仅21.2175，拒绝推广；
fixed-size forced-inline 修正版 Windows/GCC 各8,388,616案例再次通过（含所有 half 和 protected pages）。
修正版native **27.4785→28.452→26.3542**，末基线有异常，尚需在 FP cache 开启基线上复测。
数据见 `docs/performance/vertex-decode-*.json` / `fp-env-cache-*.json`。user-play包保持原验证版本。

计时策略 system/honor/system 均值27.9205/27.7695/27.1205，无明确收益。
新 BootSpeed4 仅加速片头，到目标及finally均复位1×；新 native采样仍严格检查全部speed=1。

2026-11-02 08:44：直接暂存再提升约 **16–18%**，Hardware Crack 隐藏呈现率接近 28。

配置缓存保持开启，22→54→22 首轮 **23.9135→27.90→23.4275**，复测
**23.7065→27.7005→24.2135**，相对合计基线 +17.87% / +15.61%。
四组合的完整 job before/after LS/GPR 已在 Windows/WSL 对照相同；新截图只保存并做数值比较，
**仍待额外人工画面验收，不是前台稳定 30 FPS 证明**。
再打开 kernel 或 leaf 只出现约 1.5% 变化，vertex mask 开启均值与末基线几乎相同；均保持默认关。

独立可玩测试入口：根目录 `Play-Ignition-Optimized.cmd`，已预检但未自动打开前台。
geometry=54、kernel=0、vertex-mask=0、wide=0，1× cap30，原生中文资源与第三关进度副本，
独立存档会自动备份。`docs/performance/optimized-play-build-20261102.json` 记录冻结程序身份。
三类优化后的长期完整游玩、稳定 30 和新画面人工核对仍需继续，不因可启动包准备好而完成目标。

2026-11-02 08:27：作业环境配置缓存两次对照约 **+59–60%**，新画面人工验收待补。

CPU 慢路径优化 wide-repair 的 6→14→6 均值 15.5405→15.40→15.15，约 +0.36%，
无明显整体收益，默认关闭。只读非侵入 CDB 和 executable-section 外部栈采样随后定位
大量运行库调用来自每次作业的 getenv 查询。不能把栈候选或 RIP 样本当成 CPU 时间比例。

缓存仅保存每个 worker 的调试环境字符串，保留文件 gate/trigger 的实时 IO。
SDK 97948c7 默认不启用。1×、cap30、同 PID/EXE，mode6→22→6：

| 对照 | 基线 A 均值 | 开启均值 | 基线 B 均值 | 相对合计基线 |
|---|---:|---:|---:|---:|
| 首轮 | 14.789 | 23.646 | 14.900 | +59.29% |
| 复测 | 14.900 | 23.8365 | 14.95238 | +59.69% |

十二张首尾最终帧保存并与先前已核验的同一棋盘做像素比较；当前会话图片预算已超限，
**尚未载图人工复核，不能宣称前台或最终画面验收完成**。数据是初步改善，仍不足稳定 30。
`docs/performance/job-env-cache-native-provisional-20261102.json` 保存全部数据与限制。
Windows/WSL 均通过 192,000 并发查询，实际 gate 关闭/开启/关闭及真实客体指令/capture 验证。

下一项直接在 context LS 暂存作业以减少 calloc/copy（SDK 33884f0），四组合完整 before/after
LS/GPR 对照均通过，默认 OFF。22→54→22 原生游戏对照运行中，不提前声称有帧率收益。

2026-11-02 07:49：8770 调用方 SIMD 缓存复测约 **+6.89%**，仍远未达到 30 FPS。

每个外部调用前发布缓存寄存器，返回后重载；中断/正常出口全发布，r0/r1 保持原位置。
真实 native 返回的全 LS/GPR/9 控制字段零差异，另 3 个 IRQ/嵌套/诊断测试比较全 context + trampoline 通过。
同 PID/EXE、1×、cap30、VBMI 全程开启，模式 2→6→2 各 20 样本：

| 模式 | 均值 | 中位 | 范围 |
|---|---:|---:|---:|
| 原 caller A | 14.55 | 15 | 14–15 |
| SIMD caller | 15.60 | 16 | 15–16 |
| 原 caller B | 14.639 | 15 | 14–15 |

首轮基线有 6.9 的低值，未删除，另做以上完整复测。12 张首尾最终帧已目视核对完整棋盘。
证据 `docs/performance/caller-cache-native-ab-20261102.json`。实验默认关闭。
System Override 同 build 完整棋盘已看见，20 秒 cap30 全部 30；Trace Route 已留测量和最终帧，
因当前会话累计图片超出用户 20 MB 上限，不继续载图，后者仍待新会话画面核验。

下一项 SPU 全范围浮点回退用 binary64 RTZ 和显式 SPU 打包，Windows/GCC 各 446,840,832
通道逐位通过；这是 CPU 正确性，**还没接入游戏，更没有帧率结论**。

2026-11-02 07:16：恢复后完成动态内核 oracle 和可靠同棋盘比较，**无 FPS 收益**。

外部 33348 改为实时解释器显式返回边界，原生 entry/return CPU 重放全状态零差异。
弃用丢失解释器包含帧的 lookup rejoin，改为默认关闭的 `SPU_INTERP_STEP_HOOK`；
新原生游玩参考 depth=1/pending=0，实际 private wrapper 的两种 CPU 重放也完全一致。
默认/step/combined hook 分别 32/40/42 模式及各 4 个 capture/filter 案例通过。

单报告暂停/恢复存在漏收，改为 4 reports/550 ms 并等待稳定；已读图核对中文暂停和恢复。
可靠 0→2→0 各 20 样本：均值 **14.85→14.45→14.35**，中位 15→14.5→14，
六张首尾最终帧均为同一完整棋盘，无菜单/失败页。相对两个基线合计约 **-1.03%**。
解释器线程平均约 0.88→0.62 核，但整体没有加速，内核继续默认关闭。
这仍是隐藏窗口呈现率，未达到前台稳定 30 FPS；不能把节省 CPU 当作整体 FPS 改善。
`docs/performance/inline-kernel-native-ab-20261102.json` 保存 oracle/散列/对照；
前两次缺少完整恢复的比较不作优化证据。自有 Probe 35020 已停，下一热点仍为几何处理。

2026-11-02 06:23：按用户要求暂停，保存已验证结果及未验收实验。

VBMI 同棋盘、同 PID/EXE 的 0→2→0 比较，1×、cap30：

| 模式 | 样本数 | 均值 | 中位 | 范围 |
|---|---:|---:|---:|---:|
| 原 shufb A | 20 | 13.4905 | 13.5 | 12.81–14 |
| VBMI | 21 | 14.2267 | 14 | 14–15 |
| 原 shufb B | 21 | 13.5238 | 14 | 13–14 |

相对两个控制窗口合计均值，初步约 +5.324%。六张首尾 backbuffer 已核对为同一完整棋盘，
无暂停/失败页。此为隐藏窗口呈现率，不能当成前台性能验收，亦未达到稳定 30。
元数据、二进制散列和帧散列见 `docs/performance/vbmi-native-ab-20261102.json`。
可复现入口 `measure-probe-simd-ab.ps1`；0/1/2/3 的 geometry control 分别选择普通、
局部寄存器、VBMI、二者组合。生产默认关闭这些实验。

优化后线程采样又确认：一条线程约 0.99 核运行几何/CRT，另一条约 0.91 核运行
SPU interpreter/decode/helper。原始 RVA 绑定冻结的 `build-release-vbmi-profile-20261102`，
不能拿后来 mutable PDB 符号化。含等待的指令快照不代表函数 CPU 时间百分比。

image 2 的 0x36800 高页仍是解释热点。新实验只选 36498..36E58 的真实 2,496 字节，
每次匹配全部代码字节，保留外部 33348 的实时解释路径。`PORT_DYNAMIC_KERNEL` 默认 OFF。
SDK 可选 lookup hook 同时覆盖解释器 rejoin 和实际分派，默认 32 / hook 34 边界模式通过。
03 的原生 reference entry/return 已保留，但 **CPU oracle 未运行，新编译体未启用**。
必须通过完整原生返回状态比较后才能测 compiled mode2；不能用缺 DMA 的旧 replay 代替。
源码、hash 与下一步见 HANDOFF 和 `dynamic-kernel-capture-pending-20261102.json`。

2026-11-02 05:20：8770 真实入口/返回 oracle 与 VBMI helper 验证。

新版 capture 可指定 `DSIGN_GEOMETRY_CAPTURE_PC=0x8770`，捕获函数入口和真正返回后的
全部 LS/GPR 及控制字段。`geometry-caller-8770-native-01.*` 取自隐藏 Probe 的真实
Hardware Crack；原始函数 Windows CPU 重放与实际 native 返回：128 GPR、256 KB LS、
9 个控制字段全部零差异。重放遇到任何外部通道读/写/count 立即退出 73，未伪造 DMA 输入。
结果在 `geometry-caller-native-oracle-01/report.json`。这是本次正常执行路径闭合的证据，
不代表 8770 所有分支都没有外部 I/O；其条件 mailbox RPC 和间接回调仍需保守处理。

SPU byte shuffle 增加 AVX-512VBMI/VL 编译路径：双表 byte permute 直接处理主机字节顺序，
普通 selector 快路径省去原本的多次 shuffle/blend，特殊 00/FF/80 仍严格保留。
无 VBMI 编译标志时保持原来的 SSE 实现。可选 runtime 开关只供后续同场景 A/B。
Windows direct/runtime 与 GCC：全部 256 selector、每个 byte 位置、200 万混合/普通/特殊
向量均对 scalar 和 SSE reference 逐位通过。Windows 普通 selector 微基准约 1.2→0.4 ns，
runtime 模式约 0.6 ns；该时钟粒度很粗，**不是游戏 FPS 或整体提升比例**。
新 helper 对同一 8770 native entry/return oracle 也完全一致，见
`geometry-caller-vbmi-native-oracle-01/report.json`，尚未接入 Probe 测原生 FPS。

另有 `PORT_SPU_RUNTIME_SIMD`，仅为 SDK interp/channels 两个源文件加已有 SIMD flags，
默认 OFF。私有 build 原生 bounded 约中位 14，但未逐帧确认，且未证明有增益，仍属实验。
普通用户游戏 PID 101072 与其 binary/资源保持；无自有 Probe 残留。

2026-11-02 04:20：几何 8318 的 SIMD 局部寄存器实验。

新增 `generate-geometry-leaf.py`，固定原始 C/H 及函数体散列，生成独立副本，
原生成文件不改。仅 image 202 的 8318 纯 LS/寄存器函数：r0/r1 保持原位置，
在所有 5 个显式返回和 SPU_RET 前写回修改过的寄存器；LS 诊断打开时走原路径。
`PORT_GEOMETRY_LEAF_REGS` 编译选项默认关闭，运行时默认也仍走原函数。

真实 Hardware Crack 入口捕获在 `geometry-leaf-8318-native-01.*`，image 202、
r0=8868，说明来自热点 8770 的调用。LS 4000 起 56,320 字节与原 ELF 零差异。
Windows 和 POSIX replay 对比完整 128 GPR / 256 KB LS、PC/状态/中断/host_depth/
trampoline。原输入、强制待处理中断、host_depth=0、实际 wrapper、LS 诊断回退
共 5 例均逐字节相同，无跳过外部 DMA。

| Windows 同一入口，5,000 次重放 | 原函数耗时 | 局部寄存器耗时 |
|---|---:|---:|
| 78 个 u128 局部变量 | 0.189784 s | 0.634062 s |
| 78 个原生 SIMD 局部变量（选中） | 0.185771 s | 0.147862 s |
| 24 个 SIMD 局部变量 | 0.189114 s | 0.180593 s |
| 9 个 SIMD 局部变量 | 0.189835 s | 0.180672 s |

这是 QPC wall time 微基准，排除输入重置，不是 FPS；不能把内核耗时下降 20.4%
当作整场景增幅。实际同一 PID、同一棋盘、同一 EXE、1×/30 上限，控制文件切换
关闭→开启→关闭，原生日志都确认 eligible=1，三个 20 秒窗口为：

| 阶段 | 呈现率均值 | 中位数 | 范围 |
|---|---:|---:|---:|
| 原函数 A | 14.35 | 14 | 14–15 |
| SIMD 局部变量 | 14.70 | 15 | 14–15 |
| 原函数 B | 14.35 | 14 | 13–15 |

六张首尾最终 backbuffer 均已核对，是同一完整游玩棋盘，光束仍活动，没有暂停或失败页。
**均值仅约 +2.4%**，中位数的 14→15 会放大观感，仍只是单场景初步结果。
报告：`geometry-leaf-native-ab-report.json` 及 `hc-leaf-ab-*-20261102.json`。
Probe 74328 已停止；用户普通进程 101072 保留。此二进制 SHA256
`d0a16e28ba323422cdc768ca75d627c2f57bfe99216ca1baab66e44432aa488f`。

控制文件只在自有 Probe 内以 host 时间每 100 ms 检查，避免逐 draw 文件 I/O。
`set-probe-geometry-leaf.ps1` 验证进程/路径，原子发布 0/1 并等待 native 日志确认。
`test-geometry-leaf-generator.py` 的 4 项测试还验证源漂移/非法寄存器/覆盖原文件拒绝。
下一热点 8770 包含条件 mailbox/间接调用，不能按纯 leaf 盲目缓存；需要先捕获其
真实入口及返回状态，验证实际路径是否无需外部服务，再推进缓存和调用边界写回。

2026-11-02 03:30 更新（优先于下文）：

| 同为 1×、30 上限的 Hardware Crack 短窗口 | 样本 | 后台 presents/s 中位数 | 范围 |
|---|---:|---:|---:|
| 新发布二进制，解码缓存关闭 | 20 | 13 | 12–13 |
| 解码缓存打开 | 20 | 13 | 12–14 |
| AVX-512 RTZ 初版 | 20 | 14 | 13–14 |
| AVX-512 最终版，正确归零输入、合并安全性检查 | 20 | 15 | 15–16 |
| 最终版同一棋盘，另显式尊重 timer resolution 请求 | 20 | 15 | 15–16 |

最终两行首尾四张最终 backbuffer 均人工检查过，完整棋盘、光束及 HUD 可见，
没有暂停/失败弹窗。不同启动的随机棋盘装饰不同，**不能据此断言严格的百分比收益**，
更不能当作前台 FPS 验收或稳定 30。用户正常进程 101072 未重启或替换。
最后一行是在同一棋盘上改变计时策略，未见收益；早期
`hc-honor-timer-bounded-20261102.json` 实际停留暂停菜单，已标记无效游玩基准。
注意：**Start 只打开暂停，继续应在“继续游戏”按 Cross**，不能假定 Start 会关闭菜单。

最终报告 `hc-avx512-final-bounded-20261102.json` 和
`hc-avx512-final-timer-bounded-20261102.json`。EXE SHA256
`61d88c77be52d73314a398a1245d4c7c6168fab4f8cf2461d479cd3275f08927`，
PDB `579982d25b44839742f3cbaef47ebd36301c2866ecd1f53dd8c43ab11f8f0e21`。
最终 Probe 56216 已停止，普通用户游戏保留。

SDK `6868aa4` 的 `SPU_AVX512_RZ` 编译选项使用 AVX-512 单指令 RTZ/SAE，
输入/输出非正规数按 SPU 归零；IEEE FLT_MAX 饱和值和非有限结果回到原精确实现，
保留 SPU exponent-255 有限值范围。不修改主机 MXCSR 舍入模式。
Windows clang-cl 与 WSL GCC 均通过已有整数参照测试：800 万组随机/边界/零值案例，
再加 446,840,832 个 class/exponent/random 通道，逐位零差异。
`avx512-final-float-windows.log`、`avx512-final-float-wsl.log` 可复查。

```powershell
scripts/build-probe.ps1 -BuildName build-release-probe -Configuration RelWithDebInfo -SpuAvx512Rz
```

此选项仅用于支持 AVX-512F/VL 的 CPU/OS，脚本先检查，普通构建默认关闭。
`SPU_INTERP_DECODE_CACHE=1` 解码缓存实验保持默认关闭：10M 解码/覆盖/PC 冲突/
双线程检查及开关两种配置共 32 个调用/返回/自修改代码案例通过，但无明确 FPS 收益。
`interpreter-cache-native-replay-02/report.json` 仅 LS/GPR 对照，外部 DMA 未捕获而被跳过，
已补明限制；**不可当作完整 native 函数重放或性能数据**。

新增 `sample-probe-thread.ps1` 用只读 context 采样已校验的自有 Probe 线程，
采样时确保 finally 恢复线程，并核对所属 PID。原生游玩样本显示几何 image 202 的
8318/8770 是热点；drain 仍以属性读取较热。
`hc-playing-thread-101348-symbolized.json` / `hc-playing-thread-94236-symbolized.json`
绑定冻结的 `build-release-cache-20261102` PE/PDB，避免用后续二进制错误符号化。
下一步重点是这些几何函数的寄存器/内存搬运，仍需真实现场和逐位回归。

计时策略实验用 `probe-process-policy.ps1`，只控制自有 Probe 的计时位，保留执行速度策略。
依据：[Microsoft SetProcessInformation](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-setprocessinformation)。
这不是系统全局设置，也未操作用户的普通游戏进程。

2026-11-02 02:50 更新：

- 新增 `measure-probe-scene.ps1`，只统计开始/结束两张原生最终帧之间的短窗口。
  观察到长时间挂机会进入失败提示页，此时 30 presents/s **不是游玩性能**。
- `hc-mask-off-bounded-20261102.json`：20 样本，中位 13。起始帧仍在开盖动画，
  结束帧是完整棋盘；不把开盖瞬间当作稳定场景。
- `hc-mask-on-bounded-20261102.json`：21 样本，12–13，中位 13，首尾完整棋盘。
  `D3D12_MASK_INPUTS=1` 实际反射到 0105/010D 等输入掩码，未见明显帧率收益。
  此窗口同时发生了 Python 字体回封，保留为初步结果，不能算严格性能对照。
  该实验保持默认关闭；真实 DXBC 反射及 2,000 组 CPU 顶点对照通过。
- image 202 补充入口的 BC0C、BC44 从真实 LS/GPR 现场做纯解释器/生成代码对照，
  所有 128 个寄存器和完整 256 KB LS 均零字节差异，原生棋盘可加载。
  `DSIGN_GEOMETRY_EXTRA=1` 仍为实验开关，初步中位约 13，未证明性能提升。
- 六份 ZIF/ZIG 已严格解包，转换成游戏格式支持的未压缩块，再读结果逐块相同。
  Hardware Crack 原生棋盘确认可加载，但同样约 13。增加约 3 倍存储，未切默认。
  `predecode-geometry.py`、`test-geometry-streams.py` 及可选 staging 参数可复现。
- `hc-main-profile-symbolized.json` 绑定归档 PE/PDB 的两份完整主线程报告：
  3,654 栈快照，464 在 exe 内，热项含时钟/睡眠；不能当作 CPU 时间占比。
  `hc-drain-profile-symbolized-final.json` 显示 drain 的属性读取较热，但上述掩码
  实验并未改善整场景吞吐。继续定位 SPU 等待链，而非据此宣称渲染已优化完成。

当前新增二进制与匹配 PDB 已冻结在 `build-release-masked-20261102`，报告记录 SHA256。
普通游戏进程 101072 和 `build/DSIgnitionRecomp.exe` 未停止或替换。

2026-11-02 的隔离原生测试：

| 配置 | Hardware Crack 后台呈现样本 | 证据 |
|---|---|---|
| Debug，运行库 O2 / PPU O1 / SPU O2 AVX2，Debug CRT，主程序 Debug | 20 个样本中位 9，8–9 | `artifacts/hc-debug-baseline.json` |
| RelWithDebInfo，运行库 O2 / PPU O1 / SPU O2 AVX2，发布 CRT，主程序 O2 | 30 个样本中位 13，9–14 | `artifacts/hc-release-baseline.json` |

两次均从同一个第二关胜利快照恢复到新 profile，以 1×、30 上限进入 `hack_1_3.crack`。
用户正常进程 101072 始终保持运行；采样阶段无编译器运行。最终 backbuffer 都有完整棋盘和光束：
`hc-full-mt-native-final.jpg`、`hc-release-native-final.jpg`。

这里是隐藏 swapchain 的呈现计数，**不是前台 FPS 验收**；两个棋盘的随机装饰不同，
发布配置还同时改变了主程序优化与 NDEBUG，不能把全部差值归因于 CRT。
正常启动器尚未切换到发布配置，三类玩法仍需更严格的固定条件对比。
`hc-debug-baseline-preliminary.json` 采集时有编译并行，仅保留为过程记录。

独立发布 Probe 构建不触碰普通 `build/DSIgnitionRecomp.exe`：

```powershell
scripts/build-probe.ps1 -Parallel 4 -BuildName build-release-probe -Configuration RelWithDebInfo
scripts/start-local-probe.ps1 -Hdd0Root artifacts/l10n-hdd0-full-mt-v4 `
  -Profile new-isolated-test -Stage Gameplay `
  -Executable port/ds-ignition/build-release-probe/DSIgnitionProbe.exe
```

已有 Probe 必须先处理其自己的会话，启动器拒绝同时运行另一个。物理输入、震动、声音和窗口激活均禁用。
PAD、抓帧、HDD1、速度文件、存档及元数据独立；捕获助手验证 PID 的实际 exe 路径。
不要调用会停止正常游戏的旧 `drive-local-test.ps1` 来做后台测试。

CPU 分析使用 opt-in `PS3_SAMPLE=5` 与 `PS3_SAMPLE_RVAS=<file>`。
入口在 Windows 的主 PPU 线程启动采样器，默认不启用。采样器会暂停自己的线程读 RIP，
对性能有明显扰动（当前场景约 13 降至 8）；采样运行的数据不能并入基线。

```powershell
.\.venv\Scripts\python.exe scripts/analyze-native-samples.py artifacts/hc-profile-rvas.txt `
  --exe port/ds-ignition/build-release-probe/DSIgnitionProbe.exe `
  --symbolizer "$env:LOCALAPPDATA/Programs/LLVM/bin/llvm-symbolizer.exe" `
  --last-blocks 2 --out artifacts/hc-profile-symbolized.json
```

工具按匹配 PE/PDB 符号化真实 RVA，保留所有线程及 executable 外采样总数。
这些是含等待线程的栈快照，不能把某函数占比冒称为 CPU 时间占比。
第一份稳态窗口 4,558 次快照，175 次在 exe 内；热项含 image 202 的几何代码、
SPU interpreter/decoder/lookup 以及 RSX 属性读取。下一步用 `SPU_INTERP_STATS=5`
辨别解释器的 image/入口，随后补齐实际遗漏的 lift 或优化经过验证的查找路径。

解释器统计与现场已确认：

- `hc-interpreter-stats-reports.json`：诊断窗口约 22.6–23.6M interpreted steps/s。
  高页在 image 2 的 0x34000–0x36800；高频入口另属于 image 202，
  包括 BC0C、BC44、D1CC、FE8C、FEB4、FF00、FF14、FF2C。
- `geometry-202-interpreted.{ls.bin,gpr.bin,json}`：实际 image/owner 都是 202，
  PC BC0C，r0 D1CC。将 LS 4000 开始的 56,320 字节与原包装 ELF 比较，
  **零字节差异**。这几个入口在现有生成源码中没有注册函数；下一步补静态入口。
- `edge-inflate-interpreted.*`：image 2、PC 36E58、r0 711C。
  高 LS 页的 64 字节片段未在静态 ELF 或低 LS 找到相同内容；
  动态生成/另行加载的可能性仍需核实，不能沿用静态模块直接替换。

可复现的一次性现场捕获开关：`SPU_INTERP_CAPTURE=<prefix>`，可配
`SPU_INTERP_CAPTURE_IMAGE`、`SPU_INTERP_CAPTURE_OWNER`、`SPU_INTERP_CAPTURE_PCMIN`。
IMAGE 是执行上下文，OWNER 按当前 resident code 区域判定；二者不可混用。
输出原始 LS、host u128 GPR 数组及元数据；不改 guest 状态，默认关闭。
Linux 实际解释器/调度边界的 16 模式，以及捕获成功/3 类过滤回归均通过。
