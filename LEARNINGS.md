# Learnings

## 大量音效重叠时先区分混音满幅与设备队列故障

人质SO2B1的原V5和preclip诊断两轮均未记录设备underrun/drop；密集派兵最终PCM出现硬截断，quiet正常。
新增原始声道诊断后，游戏浮点PCM本身峰值2.7493、downmix约2.7482，requested port level=1；不能把问题笼统归因于8声道下混系数或队列堵塞。
修复候选在原始混音诊断之后、原有hardclip之前处理输出，保留原有guest消费/事件时钟；默认关闭，原入口不切换。
linked stereo、256帧lookahead和150ms恢复使普通信号保持unity，峰值到来前平滑降增益；需要分别验证信号界限、实际密集派兵和听感，不能只测不爆表就宣称全部声音问题解决。

## 计时重置会令原生棋盘与元件地址失效，布局相同也必须重新确认

HC计时重置可能复用同一root地址/vtable/尺寸，同时销毁全部元件；这些字段相同不能证明仍是上一局。
内部输入计划现核对实际关卡重新open次数，操作后重取格子指针和type/owner/坐标，避免继续读取退休对象。
放置未成功也不能单独证明道具数量上限，应先排除教程、计时重置和更新延迟。本次成功方案用了3个分光器，不据失败尝试推导上限。
原作Laser在+B4/+B8保存8字节float2光束点列；只读这些实际路径可定位入口，且不用新增截图或重写物理。
2A1的row0入口会把红光反射出界，改从row1进镜阵后原生过关；混色器6,5最后放置。只证明该局，不等于全分支已验收。

## x86 SPU 浮点模式需要完整作用域与实际路径证据

原生 packed float 的 RTZ/FTZ/DAZ 只能在 SPU 执行作用域内启用，正常返回、halt/longjmp、嵌套与独立线程都要恢复完整 MXCSR 和 TLS 状态。
double/frds 临时切回 RN 并保留 denormal；常量输入必须避免编译器按默认 RN 折叠。IEEE RTZ 溢出会饱和到 FLT_MAX，边界也须保守修复。
每条浮点 helper 读取 MXCSR 的初版虽逐位正确，微测反而约11.5ns；作用域维护 TLS 标志后约1.7ns，对照原普通 fma+fm 约5.7ns。
微测不是游戏 FPS。必须对同一冻结 EXE 交替开关，核对实际日志 active 状态、原生时钟/运动/暂停与私有存档，并将长帧和吞吐分别报告。
直接调用捕获的几何函数不会经过 spu_run_with_halt：重放必须显式进入真实 scope API，并证明 active=1 和退出恢复，不能仅凭编译宏或环境变量认定路径已测试。

## 统计查询与等待原因必须独立标记

mode2没有DXGI getter时，输出not-called哨兵和stats_queried=0；结果直方图不计作API失败、查询数保持0。
模式0/2/1/0四轮都无旧长帧，不能把getter轮未复现解释为getter消除了停顿。
旧长Present内部CPU采样也有空洞，宽括号CPU计数不能区分内部阻塞与调度；QPC耗时不是CPU执行耗时。

两个精确FMA原型的小微测收益仍不是FPS。更直接的x86原生RZ计算需要SPU作用域、double RN隔离和调用者状态恢复，
还必须防编译常量折叠及IEEE RTZ溢出饱和FLT_MAX误判。现有ARM机制可供参考，不能据此声称x86已支持。

## 编译路径收益不能替代正常帧率验收

同源AVX2解释器候选的HC ABBA组均28.1265→30.5428，暂定+8.59%，但两组各两次且单轮范围重叠，
不能称可靠因果收益。SO/TR吞吐接近原版，锁30的SO仍出现低14及78～215ms的Present等待，因此不晋升。
`FRAME_GAP`仅在Present==S_OK后记录，已经能证明这些长调用成功返回；GetFrameStatistics不必作为成功返回的证明。
有统计查询的TR没有复现旧长帧，只能算未复现，不能把周期查询偷偷当修复。进一步需要无DXGI查询的栈/返回观测。

## 兼容性应由实际构建、指令检查和发布入口共同保证

优化版的 AVX-512 依赖来自构建选项，不是移植本身的硬要求。面向 12100 等主流 CPU，发布基线改为
SSE4.1/AVX2/FMA；不能只删 launcher 的 512 检查，否则旧 EXE 仍可能执行不支持的指令。
新包要关闭编译依赖、校验实际 EXE 的指令并按 manifest 检查 CPU；旧包保持原防护。
隐藏 CLR 的 512 支持只证明启动判断分支，不能模拟目标 CPU 或推导帧率。链接模块扫描也不能覆盖所有外部 DLL。

本机 AVX2 已跑通三类隐藏场景，cap60 的激光约33.5、派兵58.6、追踪55.6帧，仍不能替代12100/2060实测。
cap30 出现294.355ms间隔，其中Present261.606ms、prior fence0.021ms；应继续诊断 Present，而非把所有长帧归给浮点回退。
兼容性修复、性能优化、实际低配验收分别记录，发布说明明确剩余工作。

## 上限与实际吞吐、1 秒最低与帧时间最低要分开

V5 同一二进制实测 cap60→120：HC 约41.5不变，SO约60不变，TR约57有波动。
保留原虚拟 VBlank 的60Hz频率，上限本身不改变它；外循环还能处理 pending flip，不能因此推断统一硬锁。
SO 原生 clock/QPC 边界约 ±0.6% 内吻合，才可额外说明这段未见时间加速；其它类型只验证1×配置与原生运动/暂停。
DISPLAY 的最低1秒统计值不是瞬时最低或1%low；本轮 >50ms 为0，也不能覆盖50ms以下的帧时间波动。

全局缺席谓词内联的 microbenchmark 更快，不保证整个解释器更快。此次573项正确性通过、50.3亿次以上
原生 shadow 无差异，但整体 ABBA 未见收益，应保持关闭而不是挑一轮较快结果晋升。

## 解释器缺席快速路径必须保留有副作用的 miss

全局位图没有函数不代表 lookup 无副作用：命中 pending resident span 的 miss 仍需验证代码字节。
内联版本复用同一保守谓词，每步读当前 4 个驻留槽并 acquire 当前注册发布；view 指向活的单调表，
不是一次性快照。项目 lookup hook 存在时禁止 view，step hook/显式返回点仍先执行。
原生 shadow 保留完整 resolver 的比较；不拿 shadow 模式的 FPS 当吞吐提升。

## PAD 报告配额和实体布局都必须单独核实

PAD_FILE 只有耗尽上一份 positive-report 配额后才接纳下一条。写入 600 报告后只等 1.8 秒，
再等 15 秒松键确认，可能只是驱动截止；SO c 批次同期 DISPLAY 持续 30，不能称游戏卡死。
按键前后暂停并核实原生时钟/数量稳定，才能减少读取单位时的销毁/复用干扰；净数量本身不是生成计数。

SO slot3 移动单位的 owner+40、其它较长字段不能套用到静态类别 0/1/2。早期原始长窗口可能跨到
相邻堆对象；当前静态观察只读 vtable/位置所在的 32 字节共同前缀。不把 root+4DC 不变当作入口未变化的证明。

## Job 正常返回不代表生成了绘制命令

Ignition 几何链的 priority 是 `00 00 08 08 00 00 00 00`，只给物理
SPU 2/3 初始化输出 ring（全局 0x500E00 的 +0x180/+0x200）。旧运行器
忽略 priority，且仅对有 JOBCRT 签名的 job 写 LS 0x1C8，Edge 模块因此
一直报告 SPU 0。裁剪实际留下 60 个索引，输出分配却因 lane 0 ring 为空
而失败，最后只用 NOOP 填回命令洞。修正后原生设备边框、赛道、技能 HUD
同时恢复，40000 条方法快照里有 543 个 indexed draws，旧路径为 0。

另一个独立错误是跳过 EA=0 的非零尺寸 DMA 输入。原生 job 根据每个
元素的 size 构建指针表；省掉占位会让后续配置错位，出现“culling without
allocating an extra uniform table”。回归在旧实现失败 2 项，修正后通过。

## 倍速要修改连续的 guest 时钟，不能只解除 Present 限制

切换时重新锚定 host/guest counter，避免乘上新倍率导致 uptime 跳变或倒退。
PPU、SPU decrementer、sysGetSystemTime、sleep、周期 timer 和 vblank 应同源；
timer 的事件时间戳仍按 guest period 前进。长等待需周期重查当前倍率。
慢 WARP present 后的补 tick 循环内部也要轮询复位，不能等数百次补 tick 后才响应。
音频采样设备和宿主同步保护仍走真实时间，影片实际倍速与音画同步需单独验收。

## `c0..c3` 被引用不代表它们是投影矩阵

旧 fallback 在 `c00` 不满足 `0 < c00 < 8` 且 shader 提到 `c0..c3` 时，
会把前四个常量替换为 vkcube 投影。DS Ignition 的 VS slot 5
（hash `8A799471`）直接用 `v0.xy` 写位置，却用 `c0..c4` 计算纹理坐标；
`c00=0` 在这里合法。日志确认 fallback 多次触发，实际改坏的是纹理参数。
本项目 launcher 设置 `VP_NOFIXPROJ=1`，保留游戏自己的常量；不要靠一个
矩阵元素猜测 guest 数据是否有效。

## PSO 的常量缓存策略必须与实际 decompiler API 一致

D3D12 后端原来使用跳过 inline constants 的 code hash，却调用把常量写成
HLSL literal 的 `rsx_fp_decompile`，并未使用已分配的每 draw FP 常量缓冲区。
同代码的新颜色/alpha 因而复用首次编译的旧值。必须调用 buffered API，并把
其声明适配到 b1 的固定布局；显式 inline 模式则要把常量值纳入 hash。
4096 字节程序最多 128 个 instruction/constant 对，缓冲区按此容量分配。

SPU 的 shader upload ring 也会复用：硬件写断点已捕获
`mfc_do_transfer -> memcpy` 改写 `0xC060AD40`。deferred submission 应保存
draw 当时的 FP code，再从同一份快照提取常量、hash 和编译。单次 head 对比
相同不能证明整个程序生命周期安全；本轮 sampled heads 尚未捕获到差异。

## Validation 日志不能让重复 warning 吃完 error 配额

ClearRenderTargetView 的 optimized-clear-value mismatch（id 820）可能每帧
重复。过去 80 条全局配额会被它占满，后续 error 全被静默丢弃。现在 warning
等普通消息和 error/corruption 使用独立配额，分别最多 8 / 80 条。

## RSX 线段同样需要 guest VP/FP 与对应 PSO topology

仅把 triangles/quads 送到 shader 路径会让 LINES 落到 legacy passthrough，
忽略原 VP/FP、纹理和目标，表现为碎条或消失。PSO cache key 必须包含
point/line/triangle 类，回放时设置实际 IA topology。同一个 BEGIN/END 内的
连续 DRAW_ARRAYS 批次需要合并，否则 line-strip 的连接段会丢失。

## Display-as-texture 需要在消费者位置读取当前结果

全帧末尾保存的 backbuffer 是最终合成，不能代替本帧中间场景。若最终合成
已黑，读取上一帧拷贝会形成黑色反馈。仅对已注册的 display RGBA8 纹理，在
消费者 draw 之前按顺序 CopyResource，保留 B8 影片平面走普通纹理路径。
修复后两帧捕获显示 `0x04AF0000/0x05230000` 非黑，线路 RT 也非黑；但这仍
不代表最终 HUD 合成正确，必须继续核对最终显示。

## Taskset 的 workload 身份必须同时发布给 guest 和 SPU

只有宿主 `(spurs, queue) -> taskset` 映射不够。SPU 的 IWL 队列通知会把
`workload id` 编进 signal ID，再从 `spurs + 0xB00 + wid * 0x20 + 8`
读取目标 taskset。此前所有 taskset 都写 `wid=0`，而 workload data 为零；
PPU 发出的队列通知能成功，SPU consumer 转交唤醒却找不到目标。

失败现场 `q=0x14DC4100` 尚有 1-2 项真实工作、5 个 consumer 全部停在
`WAIT_SIGNAL`，资源线程等待 `EventFlag 0x002A3A00`，主线程尚未走到
`func_001DA3C4`。因此 Luminance 首次 notify 缺失是上游资源队列睡死的结果。
诊断中仅补一次 task signal 就能让真实 worker 完成工作；不能把补信号作为修复。

正式修复：同一实例分配不同 wid，发布 guest WorkloadInfo.data，构造 SPU
context 时把同一个 wid 写到 LS `0x1D8/0x1DC`。普通 workload 分配也必须避开
taskset 占用的槽，销毁/实例退役时释放身份。工具提交：`3600b17`。

## 可玩性输入测试要关闭周期自动按键

`PAD_AUTOPRESS` 每 240 次 pad polling 周期性发送 CROSS 和 START，进入玩法后
会反复暂停，不能用它证明手动玩法推进。VM launcher 的 `-NoAutoPress` 可保留
`-Profile`/`-Diagnostics` 的取证设置，同时只通过 `PAD_FILE` 驱动输入。

## FIFO 向后 resync 必须结算被遗弃的 flip

`GetFlipStatus` 长期为 `WAITING` 不一定是 frame clock 停止。先比较
`s_flip_req_seq/s_flip_tick_seq` 和 `s_fifo_flips_queued/s_fifo_flips_reached`。
如果向后回卷的 write head 已放弃旧 ring tail，而 queued 比 reached 多 1，
下一次 vsync 永远等不到完成事件。修复应在 resync 层结算 abandoned markers，
再让正常 tick/pump 产生 DONE，而不是在 guest 查询处硬改返回值。

## JobGuard 超时与 flip 卡住要分开判断

`GetFlipStatus` 卡住会表现为 flip sequence/gate 不再变化；`Luminance`
JobChain 问题则是 `RunJobChain run#1` 后 `JobGuard 0x11000D00` 等不到
`JobGuardNotify`，同时画面可能是 `draws=0` 的空帧。两者不能混为一个修复。
成功样本在 8 次 `SendSignal(taskset=0x002A3B00)` 后出现
`JobGuardNotify -> 0 remaining`；该次历史失败样本没有该行。

## HLSL 的 `rsx_tex[16]` 要求 root signature 也覆盖 16 个槽

只创建当前观察到的纹理数量不够。D3D12 看的是 shader 静态声明的资源范围；
DS Ignition 新场景即使只实际采样少数纹理，也可能编译出引用 `s15` 的 PS。
错误会表现为整个 PSO `E_INVALIDARG`，Debug Layer 才给
`Shader sampler descriptor range ... BaseShaderRegister=15`。

## RPCS3 的默认 XInput 布局是移植验收基线

`Default.yml` 中 `Cross=A, Circle=B, Square=X, Triangle=Y`，`Back=Select`，
`Start=Start`，肩键/扳机分别对应 L1/R1/L2/R2。Dead Space Ignition 菜单提示
“Circle Back / Cross Select”。移植版应保持同一布局，避免把 PS3 的确认/取消
习惯和 Xbox 物理键位混为一套。

## SPURS job binary 必须保留链接期 LS 0x4000 基址

Job module 的入口、常量池和相对分支都按 `LS 0x4000` 生成。把 raw binary
放到 LS 0 后，lifter 代码虽然能进入入口，但常量读取会落到指令或其他数据上。
DS Ignition 的 EdgeGeom 因此把复制长度解释成巨大地址，`r9` 每轮增加 64，
直到 32 位回绕才可能结束。日志中的 `bc-loop` 是 staging bug，不是 lifter
生成了错误的循环。

## `PAD_FILE` 必须遵守虚拟手柄的报告节奏

虚拟手柄已每 4 ms 产生新报告。强制每次 `cellPadGetData` 都返回正长度会使
游戏的 drain 循环永远读不到 `len=0`，或在一轮循环里消耗全部 hold。工具
`86f6d18` 删除强制正长度，hold 只在实际正长度报告时递减；原有八项输入回归
通过。文件可写 `<mask> <reports> [lx ly rx ry]`，支持有限时长的纯摇杆输入。

## Debug 构建的 Profile 必须显式关闭 D3D12 validation

原后端在 Debug 构建中无条件 EnableDebugLayer，launcher 不设置 `D3D12_DBG`
不能关闭它。因此早期 `-Profile` 的“无 validation”结论无效。工具 `85f407e`
使 `D3D12_DBG=0` 真正关闭，launcher 的 Profile 也显式设为 0；以初始化日志
`Debug layer disabled` 为准。VM 使用 Microsoft Basic Render Driver（WARP）。

## Root signature 必须覆盖 shader 实际引用的纹理单元

`fp=0x00808941` 读取 `rsx_tex[4]`，即使前四个单元正常，D3D12 仍会拒绝
PSO 并返回不透明的 `E_INVALIDARG`。检查时先看 HLSL 实际使用的最高纹理
单元，再核对 SRV range、sampler root parameter、per-draw descriptor window
和 draw record 数组是否一致。

## 未绑定的 SPU user event 必须回 ENOTCONN

SPURS job 的 `send_event` 会先写 out-mailbox，再由 interrupt mailbox 请求
PPU 事件。如果端口未绑定，只记录“dropped”并返回会让 SPU 永远等不到
in-mailbox 应答，表现为同一个 PC 反复重试。按 RPCS3 语义消费 out-mailbox
并写回 `CELL_ENOTCONN`，任务才能继续走错误分支。

## image lift 成功不等于事件链路成功

`EdgeGeomJob` image `202` 已能执行后，首个遗留错误变成
`SPURS user event on unbound port 1`。因此看到 job 进入后，还必须核对
SPURS 私有 event queue/port、EventFlag 的 `spuPort/eventQueueId`，以及未绑定
端口的 mailbox 应答。

## JobGuard 超时日志可能只是服务链空闲等待

首次交互画面出现后，`guard 0x11000D00 still closed after 20 s` 仍会周期性
打印，但不再对应纯黑阻塞。判断是否真卡住要同时看实际画面、Job 是否进入/
退出、输入轮询和后续状态变化，不能只凭这一行日志。

## 影片色偏先查纹理替换，不要先改 YUV 公式

`SCREEN_AS_TEX` 会把 1280x720 纹理替换成上一帧 backbuffer。Bink 的 Y 平面
也正好是 1280x720 B8；如果只按尺寸判断，Y 会被屏幕拷贝替换，而 U/V 仍是
真实平面，结果就是蓝白高对比/负片效果。B8/NON-RGBA 平面必须排除在此替换外。

## `fmt & 0x40` 是 UNNORM，不是普通采样

`fp=0x2001` 的图集是 BC2/UNNORM，顶点 UV 为 `0.5..1153.5` 的纹素坐标。
D3D12 sampler 只接受归一化 UV，编译后必须对所有 `Sample` 坐标除以纹理
尺寸；否则整个菜单图集都采到边界外，只剩顶点色或黑块。

## 影片直绘只重定向真实 composite target

不能把所有 `fp=0x601` 都改到 backbuffer。只有目标
`0x01A20000` 是 Bink composite；其它同 shader 的 mask/UI pass 也必须留在
原目标。后续黑 luminance pass 应跳过，菜单 UI 则通过 `fp=0x2001` 白名单放行。

## 运行时 SPU miss 会伪装成 JobGuard 超时

教程结束后出现 SPU image miss 时，直接症状是
`JobGuard 0x11000180 / 0x11000D00 still closed`，但根因是程序没有 lift，
任务根本没有执行。应优先检查 `spu_workload ... no lifted image`，用
`SPU_DUMP_MISS` 保存原始 image，再重新生成 workload。

## 全程使用窗口化验收

RPCS3 和移植版都保持窗口化，不进入独占全屏。窗口化既可同时对照两边画面，
也避免测试过程抢占地桌面。

## 不要用日志活动代替画面验收

RSX clear/draw、D3D12 pipeline ready 和进程存活，只能证明提交链路存在。
必须看到实际非黑帧，并验证输入和 frame loop。

## SPURS IWL event flag 的 `addr` 不是空任务集

`_cellSpursEventFlagInitialize(spurs, taskset, ...)` 允许 taskset 为 0。此时
flag 属于 CellSpurs instance，必须写 `isIwl=1`、`addr=spurs`。把两者照旧写成
0 会让 SPU2PPU 完成事件找不到 owner，PPU 侧一直看到 event bits 为 0。

## 一个 CellSpurs 可以拥有多个 taskset

只用 spurs EA 做 LFQueue wake 查找会命中第一个 taskset。Bink 队列实际属于
`0x002A3B00`，却被唤醒到 `0x125DA000`。TaskInfo 的 argument 中保存 queue EA，
用 `(arg0 & ~0xF) == queue_ea` 可以确定正确的 taskset，再按队列中的 0-4 task id
投递信号。

## 运行时 SPU 覆盖层必须允许解释回退

ATRAC 任务在 `0x05F58` 跳入 `LS 0x32B90` 的运行时覆盖代码。没有 lift
入口时直接结束任务，会让 PPU 等一个永远不会出现的音频完成事件。
`SPU_INTERP_UNLIFTED=1` 让真实运行时字节先执行，遇到已 lift 地址再回跳；
这是当前启动能继续的关键路径。

## GCM HLE 初始化必须发布 guest driverInfo

只设置 HLE handler slot 不够。guest 自己的 libgcm 还会读取
`RsxDriverInfo + 0x12C0` 的 handler mask，并依赖 ISR event queue。
修复后日志从 `handlers=0 qid=0` 变为 `handlers=0x80 qid=1`。

## `CellSpursJobGuard` 不能只写一个计数

真实对象是 128-byte BE 结构。`ncount1`、`jobChain`、`requestSpuCount`、
`autoReset` 和 `zero` 都在后续控制流中读取；只写 `ncount0` 会让同一个
JobChain 的两个 guard 行为不一致。

## 热路径 printf 会直接改变启动行为

`_cellSpursSendSignal` 每帧无条件打印会生成十几万行 stdout，把资源解压与
音频启动拖慢数量级。热路径日志必须限次或按环境变量启用。

## 移植版已经有真实 Bink 解码结果

B8 平面 `163C0900` / `163F8D80` 的 640x360 内容非零并且逐帧变化。
`MOVIE_PREVIEW=1` 可以把该平面直接送到交换链，作为客户端/合成链路的
可视定位工具；但正式验收仍要求正常 RSX 合成，不允许把预览当修复。

## 黑屏发生在影片之后的 luminance 链，不是解码

`RSX_CAP` 证明 `0x01A20000` 已经包含完整 EA 标志，Bink 平面和第一段 RSX
draw 都是真实的。之后 `0x04AF0000` luminance RT 为黑，最终 display draw
采样它，于是交换链继续黑。不要把“无画面”笼统归因于 Bink 解码。

## RT-to-backbuffer 还必须核对 command-list state

`MOVIE_DIRECT` 已经能发出 `RT 0x01A20000 -> backbuffer` 的 composite 请求，
`RTT_SAVERT` 同帧能读回非黑 RT，但 backbuffer 回读仍是黑。下一步应检查
resource barrier、copy footprint 和 backbuffer current index，而不是继续
调整视频解码。

## Bink 结束不等于主循环结束

影片结束后 Bink Audio/IO 线程正常退出，主线程继续运行并出现新的 FP
pipeline。黑屏不是影片线程退出把进程带死，而是后续 frontend 渲染同样没有
正确落到最终交换链。

## RT 有内容不代表 backbuffer 拿到内容

`RTT_SAVERT=1A20000` 非黑，但 `rtcopy_to_backbuffer()` 全屏 draw 后回读仍黑，
且 D3D12 debug layer 无错误。下一步必须核对 swapchain 当前 backbuffer index
与 RTV descriptor，而不是继续怀疑影片解码或 shader 编译。

`Texture2D.Load` 改为 sampled `SampleLevel` 后结果仍黑，进一步说明问题不在
纹理读取函数，而在 fullscreen draw 本身的 backbuffer 目标/状态绑定。

## 直接在原 draw 上改 render target 比事后 blit 更可靠

影片 draw `fp=0x601` 原本正确写入 `0x01A20000`。把这条 draw 的目标直接改成
backbuffer，并跳过后续 luminance 覆盖，就能由游戏自己的 shader 正常显示 EA
标志。这个结果比任何自定义全屏 blit 都更强，说明后续修复应优先在 draw
录制层重定向，而不是再加第二条呈现管线。

`MOVIE_DIRECT_DRAW=1` 已经在正式 backbuffer 连续回读到 EA 标志帧，确认该
路径可用。剩余 frontend overlay 出现得更晚（frame 249），抓帧窗口必须继续
后移，不能把影片阶段的结果当作菜单验收。

`fp=0x2001` 虽然能显示，但内容是整屏黄色，属于转场/闪光层；不要因为它
“非黑”就判定菜单成功。`fp=0x3141` 是更晚的 frontend overlay 候选。

frame 250+ 实测中 `fp=0x3141` 输出黑覆盖，`MOVIE_SEED_SCREEN` 也不能修复。
因此 luminance/post-process 不能只靠补 display-copy 输入；必须选择正确
render target，或对 frontend 结束 draw 做明确的可见输出旁路。

## RPCS3 GUI 安装可能互相等待

`Loading games 0%` 不代表 PKG 处理失败。`--headless --installpkg` 可绕过 GUI
扫描，日志会明确输出安装结果。

## VFS 根必须匹配游戏布局

运行时需要 `PS3_GAME/USRDIR/EBOOT.ELF` 的结构，不能只把 ELF 放在普通目录。

## 历史排查：Event flag 曾是启动 gate

`cellSpursEventFlagWait` 会 poll guest BE event word。强行写 bit 只证明等待点，
不证明 SPU 工作真的完成。必须找到真实 Set 路径。

## VM 副本必须独立

共享基线不能在多副本间同时运行。复制后必须重新生成 MAC、修改 displayName、
关闭或改 VNC 端口，并忽略所有大磁盘和 `.lck`。

## 快照会恢复部分 VMX 设置

回滚 `clean-baseline` 会恢复 VNC 和旧运行态字段。回滚后必须重新确认：
displayName、VNC、MAC、DHCP lease。不要假设复制时改过一次就永久有效。

## DHCP lease 解析不能跨 lease 块

用正则匹配 MAC 时必须限制在当前 `lease {...}` 块内，否则会跨过中间的
`}`，错误匹配到另一个 IP。当前脚本已改为 `[^}]*?`。

## VM 内 pipeline 可以直接做确定性对照

只复制 ELF 和固定 commit 源码即可复跑 loader；四个 JSON 的 SHA-256 与主机
完全一致，说明分析阶段已具备 VM 可复现性。

## SSH 启动的 GUI 进程没有可呈现桌面

SSH 服务位于 session 0，D3D12 会枚举到 Microsoft Basic Render Driver，
`CreateSwapChainForHwnd` 返回 `0x887A0022`。这不等于游戏图形代码一定错误；
但也不能算视觉测试通过。VM 构建和 PPU/SPU 逻辑复现仍然有效。

## exe 哈希不要求跨构建一致

主机和 VM 都使用 clang-cl 23.1.4，但 CMake 版本、绝对路径和 PE 时间戳不同，
最终 exe 大小相差 512 字节、SHA-256 不同。比较应以行为和分析 JSON 为准。

## AutoAdminLogon 配置必须完整

只有 `AutoAdminLogon=1` 和用户名不够；`DefaultPassword` 缺失时仍会停在登录
界面。凭据补全属于敏感配置，工具策略阻止自动写入，因此交互测试必须等人工
登录一次。

