> 2026-11-01 22:58: System Override 中央网格与单位已在实际最终画面恢复；根因为未处理 INLINE_ARRAY。SDK 605f3e0 + 344350c，7 项回归及旧源负对照通过；实际派兵输入有效，正在验证局末存档。详见 HANDOFF.md 顶部。

# Progress Log

## 2026-11-03：大量派兵硬削波修复预览已准备

- 同程序开关两段密集派兵最终PCM满幅比例1.8991%/0.9162%降为0/0；新AVX2兼容候选原始混音2.75倍满幅、最终峰值0.9990001，无满幅/非有限样本/underrun/drop。
- 新独立入口 `Play-Ignition-Audio-Preview.cmd`，c32dc46d…，1×/cap30，SO2B1关前0c155cdf…测试档/字幕ON；730着色器和管线对象、37中文及视频草稿保留，旧包不切换。未打开前台。
- 三类20秒原生运动/输入/暂停与私有存档不变检查通过，HC27.85/SO30/TR30；本段长帧0不构成稳30保证。实际EXE指令扫描13,159,158条，AVX512候选0。
- 五旧包及新包PrepareOnly/父音频环境还原通过，缺音频实测证据打包在写入前拒绝；13关键存档/51文件保全。所有本轮自有后台游戏/助手已join。
- 权威 `docs/performance/system-override-audio-clipping-fix-20261103.json`。硬截断这个组件已修复，音效抢占/漏播等听感、整条剧情和人质光线关仍未验收。

## 2026-11-03：大量派兵爆音定位为混音硬截断，输出保护候选进入原生对照

- R1原V5/R2 preclip诊断均完成并回收；Normal优先级R2密集段原始峰值2.749308，最终PCM满幅3.22321%，quiet无满幅，各阶段underrun/drop/nonfinite=0。
- SDK4e9f82d默认关闭的混音诊断，dac64aa默认关闭的256帧lookahead stereo limiter；4,819,763项信号不变量检查通过，正常流一块延迟后逐位一致。
- 候选EXE27c50544…冻结保全，正在同程序开关对照，不改动旧版入口。尚未宣称听感或音效排队问题全面修复。
- 人质光线关第一候选原生Triangle未清除目标格即安全停止，未改道具/内存；各自Probe/watcher已join，人质用户2452…档保全。该关仍待解决。

## 2026-11-03 21:47：代理打赢照明故障第一光线关，三份原生存档校验通过

- 用户人质事件首场派兵胜利也已保全，后续hack_2b_2.crack交给代理；前台由用户自行关闭，watcher确认最终保存。
- 照明故障hack_2a_1.crack经原生光束点定位入口，11件/3分光器内部输入完成，原生进入comic2a_2并保存e2ea112e…。
  三ZIP各4文件/manifest/双checksum/字幕ON通过；标准计划和权威证据见 `docs/saves/lighting-failure-first-native-win-20261103.json`。
- 新只读光束点观察器与重载/失效对象保护；失败候选保留，C/D/E/F协调器均已回收。不是全剧情/全分支通关或稳帧结论。
- 用户报告大量派兵爆音，开始以人质派兵关前档独立采集AUDIO_RATE/游戏PCM和实际单位压力；原因/修复仍待验证，人质光线关仍待解决。

## 2026-11-03 20:18：用户追踪关通关，新原生存档已双份备份

- 用户操作V5，实际asset为hack_1_4.hack；manual-win-20261103-201145的新PROFILE为f42680ac…，与原86da5962…不同。
- 原生自动保存20:18:38和显式user-tr-win快照20:18:58各4文件，manifest哈希/PROFILE双校验通过，live一致，字幕ON。
- 游戏保持运行，用户继续操作，watcher继续保存；后续隐藏性能测试不得打断。完整路径与hash在 `docs/performance/manual-tr-win-20261103.json`。

## 2026-11-03：默认关闭的x86 SPU浮点候选，激光关ABBA取得约25.1%阶段性收益

- SDK5ef24ad提供完整MXCSR/TLS scope、原生floatRTZ及精确边界回退，double/frds仍RN。CMake/运行两级默认off，未切换用户入口。
- RN/RZ两模式各4套oracle、各446,840,832 lanes零差异；实际return/halt/nested/thread作用域1,014项、52,000,000 double操作与真实完整几何快照重放均通过。
- 冻结EXEad9ee71b…，13,310,131条指令无512候选；真实激光旋转cap60/1×各30秒，0/1/1/0均值30.2013/37.8097/35.0840/28.0700。
  组均29.1357→36.4468（+25.0935%暂定）；on两窗无>50ms，off共3个。最低一秒分别29/36/32/25，未达稳60，偶发长帧不能据此认定修复。
- 解析器3真实有效+5损坏拒绝，五旧包PrepareOnly/父环境恢复、实验打包拒绝、四checkpoint/XLSX/37资源/旧EXE/PDB/ELF/四私有存档复核通过。
- 所有本轮自有进程和协调器已结束；目标active。三类正常30、SO/TR吞吐、目标低配/长时间前台验证仍待做。
  权威 `docs/performance/avx2-scoped-rz-native-provisional-20261103.json`；新fixture分Headroom/Normal/OtherGames，保留旧发布和存档。

## 2026-11-03：低干扰Present模式与两个仅artifacts浮点原型

- SDK fc3a79c提供默认关闭的Present mode2，原返回/窗口观测、不查DXGI统计。100项C oracle、7项解析器检查通过。
  新冻结4ce7043f…扫描无512候选；同一EXE的SO0/2/1/0四轮均/低30、无长帧，未复现不当修复。
- 旧SO长帧同时缺乏独立采样器的新线程状态观察；当前Job未配置显式CPU rate，未据此断言驱动或调度原因。
- 两个仅artifacts的FMA原型各通过4套/446840832 lanes精确校验，微测改善不足以晋升，SDK计算源与用户入口保持。
  下一步评估已有SPU浮点作用域向x86移植，强制恢复调用者状态并保留double RN；尚无该实现。
  目标active，详见 docs/performance/present-return-only-native-provisional-20261103.json、avx2-fma-prototypes-20261103.json
  和 avx2-optimization-next-20261103.json；本轮自有进程均结束。

## 2026-11-03：新 AVX2 性能目标 active，解释器候选未通过稳帧验收

- 用户要求新目标自主推进，已新建无指定token_budget的active目标；旧paused记录不再代表当前目标。
- 原AVX2的TR30q诊断平均/低30、无>50ms，未复现不算修复。HC60w真实调用栈确认几何与SPU解释执行热点。
- 仅将解释器/channels编译为AVX2/FMA的新候选0d1f30aa…：4套helper校验通过，446840832 lanes零差异，
  72项指令helper通过，EXE13157744条指令扫描无512候选，SDK源未改。
- 11轮独立原生场景完成：HC ABBA组均28.1265→30.5428，+8.59%仅暂定，单轮波动大。
  SO60约59.63→59.97，TR60约56.09→55.15。锁30的SO出现低14和8次>50ms间隔，**未晋升**。
  七次长帧包含78～215ms成功Present；额外SO栈采样均/低30、无>50ms，没有复现，不当修复。
  本轮所有进程均结束；原存档/XLSX/两用户EXE/37资源/11私有存档及入口保护复核通过。未改用户入口。
  证据 docs/performance/avx2-runtime-simd-native-provisional-20261103.json；完整稳帧目标仍未完成。

## 2026-11-03：AVX2 入口显示缺少 AVX-512 的性能提示

- 检测未提供本游戏所需 AVX-512 时提示使用 AVX2、性能可能下降且部分小游戏更明显；停留3秒自动继续。
  本机支持所需512时不提示，当前兼容 EXE 不自动切换旧 V5；发布说明已写明。
- 仅启动准备验证覆盖屏蔽512的新包提示、旧包拒绝、本机无提示及四旧发布包回归，全程未启动游戏。
  PrepareOnly 保持 JSON 输出、无提示等待；证据 docs/performance/avx2-startup-notice-20261103.json。
  没有修改游戏二进制/资源/存档，没有新的性能结论。

## 2026-11-03：新增 AVX2 兼容版并纳入发布说明

- 原优化 V5 需要 AVX-512；新 AVX2/FMA 版本去除此限制，提供独立手动入口和存档，旧 V5 保留。
  后续打包默认 AVX2，强制匹配 EXE 的 ISA 审核；RELEASE_NOTES.md 已记录兼容性修复及性能局限。
- 原生精确浮点校验 446,840,832 lanes 无差异；链接 EXE 13,158,758 条指令扫描无 AVX-512 候选。
  CLR 隐藏 512 的启动判断测试通过；五个新旧包 PrepareOnly、父环境恢复、37 中文资源与原始存档/XLSX 保护核验通过。
- AVX2 三类各 cap30/cap60 场景完成，所有协调器已退出。9950X/4090D 上 cap60 均值
  HC33.4763 / SO58.639 / TR55.6497，锁30也有偶发长 Present；不是低配硬件或稳帧验收。
  未测试实际无 AVX-512 机器、12100/2060，未承诺稳60/120。可变 probe 现在是 AVX2 配置。
- 新入口 Play-Ignition-AVX2-Preview.cmd 未自动启动。证据见 docs/performance/avx2-compatibility-native-provisional-20261103.json。
  完整汉化和性能目标未完成，目标面板仍为此前的 paused 状态。

## 2026-11-03：完成三类 V5 的 cap60/cap120 实测

- 1280×720、1×、每档 30 秒的隐藏原生压力。平均 / 最低 1 秒值：TR 56.94/36 → 57.5333/41；
  SO 59.9667/59 → 60/60；HC 41.4524/38 → 41.5517/38。六窗 >50ms 均 0，非全流程稳帧证明。
- SO 两档各峰值 18 个移动单位，原生时钟与真实时间吻合；提升上限没有得到 120fps。
- 内联 SPU 实验 ABBA 关闭39.502、开启38.7065，无收益，未晋升。正常入口仍 V5 1×/30。
- 四原始存档、XLSX、V5 EXE/37资源及六私有测试存档复核通过；所有本批测试进程已退出。
  权威 docs/performance/gameplay-caps-v5-20261103.json；目标面板当前 paused。

## 2026-11-03：SPU 内联缺席检查进入原生吞吐对照

- SDK 0ea2025 实验默认双重关闭；573 项离线回归及 Windows 编译、实际 object 内联核对通过。
- 三类隐藏原生影子测试至少 5,027,921,920 个 inline 候选经原 resolver 检查，无 mismatch。
- 四旧入口 PrepareOnly 清除新开关并恢复父环境；V5 EXE 和 37 个资源未替换。
- cap60 同二进制 ABBA 与三类 cap30 正常压力正在进行；目前不报告新 FPS 收益。
  证据见 docs/performance/spu-inline-address-native-provisional-20261103.json。

## 2026-11-03：SO 控制采样与失败策略留证

- 六个隐藏隔离 profile 完成 28 项按钮/摇杆观察，暂停状态下抽样读单位，Cross/Circle 得到不同原生 vtable。
- 独立同时双键策略 232 次输入、121.334 秒未通关、无新存档；这不是自主胜利或性能验收。
- 600 报告松键确认超时期间游戏继续 30 presents/s；60 报告配对观察通过，区分输入驱动与游戏停滞。
- 静态对象只采 32 字节共同前缀，原始用户存档、XLSX、V5 EXE 保护核对通过。
  证据与局限见 docs/saves/system-override-controls-20261103.json。

## 2026-11-01 20:45：用户首关通关并产生原生进度存档

- 用户打赢首场 Trace Route，原生日志写 PROFILE.DAT 后进入 Comic1_2。
- PROFILE 与本轮启动前有 22 字节变化，两项原生校验通过；4 文件 SHA256 快照
  已恢复到新 profile `first-win-verified`，启动 Resume 落点尚待验证。
- 新增手动启动模式（不发内部输入）和存档稳定/校验后自动快照监测工具。
- 上一轮用户碰两颗加速球卡住，get=0x3A5350；该轮没有新存档。
  已改用预留 HLE 边界记录，撤去会导致额外锁开销的 store bitmap 诊断。
- 6 FPS 以及未追踪时约 14–15 FPS 均未达到可交付性能，继续优化，不以通关替代帧率验收。

## 2026-11-01 20:25：GPU release 生命周期及命令来源

- `b286139` 修正 back-end/texture-read release label 过早发布，资源必须先被 GPU 读完。
- `feca649` 延迟批量发布全部 label，7 项回归通过，旧版 deferred 负对照失败 2 项。
  本机从逐条同步 2–3 FPS 回升约 13–19 presents/s，但长时间仍卡住，未验收通过。
- 分段 FIFO flip 不得提前自行回卷；fixture 旧版失败、新版通过。原生仍停在尾部 self-JUMP。
- 卡点不等于已执行 Edge job 的 descriptor 首地址，也未在 guest RAM/live SPU 找到引用。
  来源记录定位 PPU `func_00113E6C` 为同一 hole 每 128 字节写 self-JUMP；
  卡点可能位于 hole 中部，故首地址不相等不能排除已执行 job 填充不全。
  新增仅诊断的 PPU/HLE/SPU 来源及 hole start/end 记录，正在对齐完整范围。
- 两句原生中文已清晰显示，BC2 atlas、狮尾快剪黑；全部 ASCII 压缩块像素保留通过。
  完整汉化、生产默认字幕 ON、首关通关/后续存档仍未完成。

## 2026-11-01

### 自主复现、原生几何输出恢复与存档检查点

- 已获授权使用 PAD_FILE 自动确认/跳片，继续禁止 Computer Use。
  `drive-local-test.ps1` 多轮约 37–42 秒进入 hack_1_1，支持停在 Story、
  自动暂停、抓帧和独立存档 profile。
- 根因：几何链只允许 SPU 2/3，运行器却忽略 priority 且不为无 JOBCRT
  的 Edge job 发布编号，错误读取 SPU 0 的空输出 ring。修正两种创建 API
  和 job LS ABI 后出现赛道、设备边框及技能 HUD；用户明确指出显示仍差
  得远，原版画面对照和可玩验收未通过。
  证据 `artifacts/job-lanes-native-small.jpg`、`native-steer-pause-small.jpg`，
  仅确认菜单响应和按键被消费，转向因果验收待重做；40000 方法中 543 indexed draws。
- EA=0 输入段被跳过造成后续数据错位的独立错误已修正；旧实现的专项
  回归失败 2 项，新实现通过，含 lane 发布的 job 测试合计 24 项通过。
  两种 chain 创建 API 的 lane 选择测试与解释器交接测试通过。
- `save-checkpoint.py` 支持原生存档备份/散列校验/恢复到新 profile，
  兼容旧 zip。已恢复 4 文件并用恢复档启动；尚未取得后续关卡进度档。
- 完整场景当前 Debug PPU 约 10–18 actual presents/s，CPU guest 占约
  90%，不能再使用旧缺几何场景的 100+ batches/s 作为性能结论。
  PPU O1 优化编译进行中；默认呈现上限 60，计数与节奏修正待提交。
- 临时 flat-view 已移除；汉化两句原生字体/文本探针仍未显示验收。

### 操作攻略、手动倍速与汉化交接核对

- 新增 `PLAYING.md`，核对方向键同时映射十字键和满幅左摇杆、Z/X/A/S
  对应 Cross/Circle/Square/Triangle；补全三个小游戏规则、图解/流程链接。
- 修正 `PAD_NO_KEYBOARD=0` 被按“变量存在”误判为禁用的问题；VM launcher
  已经传 0，旧代码会意外关掉键盘 fallback。现在空值/0 启用，其他非空值禁用。
  工具提交 `583cce8`；共享时钟与回归为 `82fc69b`。
- 新增默认 1× 的 F6 循环 1/2/4×、F7 复位和 `speedctl.ps1 -VM -Speed`。
  统一 PPU timebase、sysGetSystemTime、SPU decrementer、sleep、周期 timer，
  并用同一 guest clock 驱动项目 vblank。Windows 标题同时显示倍速和真实 FPS。
- 时钟连续性/非法参数、并发单调性、sleep 与等待中切换、实际周期 timer
  测试通过：30ms 的等待分别约 30.1/7.6ms；105ms 内周期事件数 1× 为 5、
  4× 为 21，事件时间戳仍逐次增加 20000us。SPU event-ack 和 raw RunCntl
  回归通过，Windows 重配置构建成功。
- VM 最终烟测 `port-20261101-133319`：明确关闭 validation，窗口化
  EA/Blood/标题、Start→Cross→Comic1_1 正常；远程 1→2→4→1 切换均有日志，
  屏幕标题显示倍速。发现慢渲染补 tick 循环会延后控制，已在循环内部轮询。
- 倍速是实验性计时功能，不承诺影片实际 2/4 倍、长片音画同步或玩法验收。
  软件渲染性能和 `0x028D0000` 玩法纹理的最终合成阻塞仍待解决。
- 同一进程在剧情 2× 后用两次 Cross 跳到 TRManual，再加载 `hack_1_1` 并
  恢复 1×。最新正式批次 8.01/8.17/8.18 次/秒，render_frame 占 95–98%，
  其中绝大部分仍在 sync fence；没有改善软件光栅瓶颈。日志已复制到 artifacts。
- 键盘 flag 修复后的最终构建也已部署，PAD_FILE 八项回归再次通过。
  最终独立启动 `port-20261101-133910` 默认 1×，窗口/EA 影片正常；主机与 VM
  exe SHA-256 均为 `C3D386239FCD0EB85EAE6C7D6599B53C07CDB0651E7A9E8A493E852DCAF71450`。
  收尾已停止任务和 DSIgnitionRecomp/cdb，任务 Ready，残留进程 0。
- 已读用户提供的汉化会话：本地字幕与 170/170 容器往返已完成，
  修改图集也能回读；未做修改资源的游戏加载验收，中文仍需字形/布局和时码对齐。


### 解除 Luminance 首次 notify 缺失的上游资源队列死锁

- 失败运行 `port-20261101-111337` 的原生栈显示：主线程在资源请求的 update
  循环，资源线程在 `cellFsAioRead -> func_00011400 -> EventFlagWait`；尚未
  到负责 JobGuardNotify 的 `func_001DA3C4`。
- `q=0x14DC4100` 在所有 5 个 SPU consumer 睡眠时仍有 1-2 项待处理工作。
  内存通知记录显示 consumer 转交的通知无人接收；一次诊断性 task signal
  可让真实任务完成、EventFlag 唤醒并恢复 Luminance notify。
- 根因是 CreateTaskset 固定 `wid=0` 且未发布 guest WorkloadInfo.data。
  SPU 的 IWL signal 读到空目标；此前 PPU 的 queue-owner 查表只能覆盖半条路径。
- 工具提交 `3600b17` 分配实例内唯一 wid，发布 guest data，并把 wid 同步到
  SPU kernel context。补齐普通 workload 槽冲突防护、销毁/实例退役时回收。
- Windows Debug 构建成功；taskset identity、requested-size、SPURS scheduler、
  task signal race、coordinator kick 五项回归均通过。scheduler fixture 补齐
  前次 event-port 变更需要的私有队列/端口桩，恢复原测试的链接与运行。
- 原启动参数下首次运行加 3 次独立进程重启，均收到真实
  `JobGuardNotify(0x11000D00)` 并进入影片；未启用任何强制放行。
- Profile 运行继续通过 `EaHd/Blood/Comic1_1/TRManual1`（后续发现该次
  Debug 构建仍启用了 validation；见下方修正）。
  教程影片截图 `artifacts/identity-profile-current-small.jpg` 约 22.6 FPS，
  该数值只属于教程影片，不能当作正式玩法性能。

### 修正性能测量与合成输入报告

- 工具 `85f407e` 支持显式 `D3D12_DBG=0`；之前 Debug 构建忽略这个
  关闭请求，故早期 Profile 的“无 validation”标记无效。新 VM 日志已确认
  `Debug layer disabled`，适配器为 Microsoft Basic Render Driver（WARP）。
- 构建脚本新增 `-ProfileRuntime`，仅优化 ps3recomp runtime，保留生成 guest
  代码的 Debug 配置与符号，避免重新优化所有巨大 PPU 编译单元。
- 工具 `86f6d18` 为 PAD_FILE 添加有限报告数的四轴输入，并删除每次调用
  强制正长度的逻辑。虚拟手柄自身每 4 ms 产生新报告；hold 仅在新报告递减，
  drain 可正确结束。八项输入回归全部通过。
- 手动 START 已在正式阶段打开游戏内暂停菜单；玩法方向输入的实际结果仍需验收。

### 线路 shader 路径与当前 display 读取

- 工具 `326d4aa` 将 non-indexed points/lines/line-strip 送到真实 VP/FP 路径，
  PSO cache 区分拓扑类型，同一 BEGIN 的连续数组批次合并。复用的 draw record
  清零，避免残留 movie_direct/FP/RT 字段污染后续帧。
- 线段修复后可见线路图案和玩法警告文字；注册 display RGBA8 的读取进一步
  改成消费者 draw 之前捕获当前 backbuffer，避免上一帧黑结果反馈。
- `capture-display-current/frame_00..01` 中 `0x04AF0000/0x05230000` 已收到
  非黑彩色场景，`0x028D0000` 有线路像素。最终 trace 合成仍不完整，偶有
  黑帧；不能据此标记可玩。
- Windows Debug + optimized runtime 构建通过；PERF 增加 sync/record 分项。
  本轮 `RSX_ACCUM_FRAME=1` 为 A/B 诊断，尚未固化为默认行为。

### Fragment 常量缓存与延迟提交取证

- 发现后端 cache 使用排除常量的 code hash，实际却仍调用 literal API，
  未读取已保存的每 draw 常量。这会把新颜色/alpha 复用成首次编译的旧值。
- 改为 buffered decompiler，显式适配 b1 前五个 vec4 的布局，提供 128 个常量
  槽与 256-byte 对齐的 CB stride。显式 inline 模式仍对完整字节做 hash。
- 记录 draw 时保存 FP code，之后 hash/编译与常量提取都用同一份快照。
  硬件写断点已捕获 SPU DMA 重写 shader upload ring；见
  `artifacts/watch-fp-entry.txt`。采样的 record/submit heads 相同，尚未证明它
  是最终黑帧的根因，保持与已确认的常量 cache 错配分开判断。
- 新增文件触发抓帧（工具 `0cb0c6c`），已在 VM 验证消费 marker 并写出
  `frame_1000`；避免依赖优化局部变量的 debugger 重置。
- Windows 构建成功；fragment decompiler 回归 87 passed / 0 failed。
  validation 将 warning 与 error/corruption 配额分开，避免 820 重复 warning
  遮住后续错误。最终图形效果与玩法验收仍在继续。

### Persistent display、UV fallback 与当前验收边界

- 工具 `d919284` 为非零注册 display offset 保留独立 GPU RT，并按 flip
  复制选中 surface，避免每个部分 batch 清空其输入；采样资源与 display
  受回收保护。该 opt-in 模式可经 launcher `-PersistentDisplay` 复现。
- 此模式自动绕开 movie-direct，EA/Blood/章节/教程影片和标题可走正常合成。
- 捕获 VS slot 5/hash `8A799471`：v0.xy 直接写位置，c0..c4 用于 UV，
  旧启发式却因 c00=0 替换这些常量。项目 launcher 已设 VP_NOFIXPROJ=1。
- `capture-persistent-nofix` 中 `0x028D0000` 已有完整发光线路、轨迹、
  障碍与粒子。最终 display 仍主要为手持设备背景，完整玩法面板未显示；
  下一步追踪这张纹理的主场景消费者/真实方法流。
- 实际出现 Hack Failed / Restart（`artifacts/nofix-pause-check-small.jpg`）。
  CROSS 后重新产生场景 draw；方向报告均被读取，但前后捕获存在失败/冻结或
  部分 batch，尚不能据此证明玩家轨迹受控。未标记可玩或通关。
- 该轮 validation 记录 0 error/corruption、0 PS compile failure；只有
  optimized clear-value warning。多数 7-9 render batch/s 样本 98-99% 等待
  WARP fence，另有 guest 慢样本，不能把 batch rate 当作玩法更新率。

### Flip 回卷死锁、16 槽采样器与玩法输入打通

- VM 中复现黄色 loading 冻结点：主线程持续在 `cellGcmGetFlipStatus()` 的
  `WAITING` 分支休眠；运行时内部为 `s_flip_status=1`、
  `flip_req_seq=0xB54`、`flip_tick_seq=0xB52`、
  `fifo_flips_queued=0x5AA`、`fifo_flips_reached=0x5A9`。
- 根因是 FIFO 向后回卷 resync 放弃旧 ring tail 时没有把其中已排队但永远
  到不了的 flip 记账，导致下一次 vsync 永远没有可完成的 flip。
- `gcm_fifo_resync_why()` 现在仅在 resync 目标地址位于旧 get 之后时，把
  abandoned queued flips 标为 reached；后续仍走正常 tick/pump 完成流程，
  不直接伪造 guest-visible DONE。新增回归断言覆盖此路径。
- `hack_1_1.hack` 之后的黄色 loading 恢复推进，进入游戏内
  `Resume Game / Leaderboards / Help & Options / Exit Game` 菜单。
- 新场景暴露 `PSO E_INVALIDARG`：Debug Layer 报 fragment shader 使用
  `s15`，而 root signature 只覆盖到 `t4/s4`。D3D12 后端统一扩展到
  `VP_TEX_UNITS=16`，同步 SRV range、sampler table、draw record 和
  per-draw descriptor window。
- 修复后同一场景不再出现 `s15` PSO 失败，画面由黄色错误覆盖恢复为正确的
  彩绘互动场景；`PAD_FILE 0x4000` 被实际消费并记录
  `[cellPad] PAD_FILE press 0x4000`，玩法阶段 pad polling 已恢复。
- Debug/validation 场景约 1-3 FPS；初步 `-Profile` 轻场景测得 30-50 FPS，
  仍需在正式互动场景复测并优化 render_frame 热点。
- 从 RPCS3 `Default.yml` 固化 XInput 键位，并新增
  `docs/CONTROLS.md`、`scripts/padctl.ps1`。
- 证据：`artifacts/flipfix-240s.png`、`artifacts/tex16-scene2.png`、
  `artifacts/tex16-after-cross.png`。

### EdgeGeom job 基址与 HUD PSO 打通

- 诊断确认 `bc-loop` 不是 lifter 死循环：job binary 的链接期地址从
  `0x4000` 开始，却被 staging 到 LS 0，导致常量/指针读取错位并把复制计数
  解释成巨大地址。
- `spurs_job.c` 改为把 binary 放到 `LS 0x4000`。修复后同一批
  `job 0x11D9xxxx` 不再自旋，连续返回 `status=0x1` 并进入首关背景。
- 此处曾尝试让 PAD_FILE 每次 held poll 强制正长度；后续发现会使 drain
  自旋，已由 `86f6d18` 改为遵守虚拟手柄自身的报告节奏。
- `fp=0x00808941` 使用 `rsx_tex[4]`，而 VP root signature 只有 `t0-t3`，
  D3D12 PSO 返回 `E_INVALIDARG`。扩展为 5 个 SRV/sampler 单元后，
  `[FP] guest FP pipeline ready (fp=0x00808941)`。
- 首关背景已可见；当前仍约 1-7 FPS，且 HUD/trace overlay 和 pad polling
  尚未稳定，下一阶段继续定位过场后状态机和性能。
- 证据：`artifacts/lsbase-gameplay.png`、`artifacts/tex5-final.png`。

### 教程影片与后续场景启动排查（历史记录）

- 将运行时捕获的 `EdgeGeomJob` 原始 SPU image
  `fp=0x21C3442AD039099A size=56320` 包装、lift，并作为 image `202` 注册。
- 补齐 SPURS 实例私有 event queue/event port，以及 EventFlag
  `spuPort`/`eventQueueId` 的绑定。
- 修正未绑定 SPU user event 的返回值：现在消费 out-mailbox 并向 SPU 回写
  `CELL_ENOTCONN`，不再让任务在同一 `send_event` 上无限重试。
- 当时窗口内出现完整线路、数值与动画，约 22-33 FPS。后续核对认为这里是
  教程影片；保留历史证据，不作为正式玩法画面或操控完成的依据。
- 输入的菜单阶段闭环仍有效；玩法阶段的 `PAD_FILE` 轮询和状态推进仍在验证。
- 证据：`artifacts/vm-eventack-gameplay.png`、
  `artifacts/vm-eventack-gameplay-small.jpg`。

### 影片颜色、标题菜单与章节输入打通

- 确认影片“负片”不是 YUV 公式错误：`SCREEN_AS_TEX` 把所有 1280x720 绑定
  替换成上一帧屏幕拷贝，连 Bink 的 B8 luma 平面也一起替换。排除 B8 后，
  `fp=0x601` 读取到真实 Y/U/V，`EaHd` 与 `Blood` 恢复正确青色/暗红色。
- 修正 `fp=0x2001` 菜单图集的 UNNORM 坐标：UV 是 `1..1153 x 1..567` 的
  纹素单位，D3D12 必须按纹理尺寸缩放到 0..1。修复后完整标题菜单可见。
- `run-port.ps1` 固化窗口化启动参数：`MOVIE_DIRECT_DRAW=1`、
  `MOVIE_OVERLAY_FP=2001`，并支持可选 `-PadFile`。
- 通过 `PAD_FILE` 注入 START/CROSS：进入标题、选择 `Ignition`、触发
  `Comic1_1.bik` 和 `TRManual1.bik`。输入链路已闭环。
- 证据：
  `artifacts/port-colorfix2.png`、`artifacts/port-unnorm-menu.png`、
  `artifacts/port-comic1-1.png`。
- 教程后新交互场景 dispatch 一个未 lift 的 SPU image：
  `fp=0x21C3442AD039099A size=56320 owner=0x12199E60`。程序被丢弃，
  `JobGuard 0x11000180 / 0x11000D00` 随后等待超时，当时阻塞在此，后续已修复。

### SPURS v2 ABI 与 Bink 队列路由

- 补齐 `_cellSpursTasksetAttribute2Initialize`、`cellSpursCreateTaskset2`、
  `_cellSpursTaskAttribute2Initialize` 和 `cellSpursCreateTask2`。游戏实际调用了
  这些 NID，先前它们返回未初始化寄存器，现已按 SDK 的 BE guest layout 实现。
- 补齐 `cellSpursTaskGetLoadableSegmentPattern`、
  `cellSpursTaskGenerateLsPattern`，以及 `cellVoice` 的 3 个通知队列/码率 API。
  当前游戏导入表中不再出现 unresolved HLE NID。
- 修正 IWL event flag：当 `_cellSpursEventFlagInitialize` 传入 `spurs` 而非
  `taskset` 时，guest flag 现在写入 `isIwl=1`，`addr=spurs`。此前两个字段都为
  0，SPU2PPU 完成事件无法找到 owner。
- 修正 ANY2ANY LFQueue 的唤醒路由：同一 `CellSpurs` 可拥有多个 taskset，仅按
  spurs EA 查表会把 Bink queue wake 错发给 `0x125DA000`。现在按 TaskInfo 中保存的
  queue EA 找到 `0x002A3B00`，Bink worker 能被正确唤醒并实际运行 16-31 ms/轮。
- `0x002A3A00` 已从永久 `BLOCKED` 变为反复 `EventFlagWait WAKE`；启动从
  “约 5 分钟才进入影片”改善为约 30 秒进入 frontend 资源阶段。
- 最新构建无 unresolved NID，仍在继续解决影片开始前的剩余同步/资源阶段。

### 启动链路继续推进

- 确认 ATRAC 音频任务会从 `LS 0x32B90` 进入运行时覆盖代码；启用
  `SPU_INTERP_UNLIFTED=1` 后，该覆盖层由解释器执行，`0x0052B580`
  不再永久阻塞。
- 补齐 GCM 的 `driverInfo`、`handlerMask` 与 ISR event queue 初始化。
  修复后 guest 看到 `handlers=0x80`、`qid=1`，不再出现 `handlers=0 qid=0`。
- 按 RPCS3 的 `CellSpursJobGuard` 128-byte 布局修正 HLE 初始化：
  `ncount0/ncount1/jobChain/requestSpuCount/autoReset/zero` 均回写 guest。
- 移除 `cellSpursSendSignal` 热路径的无条件 stdout 洪泛；启动速度恢复可用。
- 加入默认关闭的 guest watchdog，可打印 PPU thread LR、lv2 syscall 和栈。
- 定位到 JobChain 包装对象的 gate byte；实验性、环境变量保护的放行可将流程
  推进到 `Begin play: EaHd.bik`，Bink Audio/IO 线程成功创建。

### 已取得真实移植版画面

- `TEX_SAVE=1` 捕获到移植版实际解码的 Bink Y 平面：
  `artifacts/texsave-probe/texb8_*_640x360_*.bmp`。
- 接触表证明连续帧内容在变化，是 EA HD 图形的旋转/淡入过程：
  `artifacts/texsave-probe/bink_contact.png`。
- 新增默认关闭的 `MOVIE_PREVIEW=1`：把解码后的 B8 视频平面直接复制到
  D3D12 交换链。回读得到清晰的 EA 标志画面：
  `artifacts/movie-preview-20261101-005810/frame_005_small.png`。
- 该预览是定位工具，不是正式验收；正常 RSX 合成路径仍然输出黑帧。

### 当时的阻塞（已由后续章节修复）

- JobChain 包装层的完成状态仍依赖实验性 gate 放行。
- Bink Audio/IO 已启动，但正常 RSX 合成未把 YUV/亮度平面正确送入最终画面。
- 仍需实现正式完成回调/合成路径，之后验证菜单输入、稳定 frame loop 和 VM。

### RSX 合成定位

- `RSX_CAP` 在影片激活后确认：
  - `op004` 用 `0x163C0900` / `0x163F8D80` 两个 B8 平面绘制到
    `0x01A20000`，shader `fp=0x601`，实际输出 EA 标志；
  - `RTT_SAVERT=1A20000` 能读回完整、非黑视频帧；
  - 后续 luminance / post-process 将 `0x01A20000` 转成
    `0x04AF0000`，但该 RT 为黑，最终 display 被黑帧覆盖。
- `DISPLAY_TEX_RT=1A20000` 诊断只得到错误的深蓝竖条，证明不能简单替换
  luminance pass 的 display 采样源。
- `MOVIE_DIRECT=1` 已能在日志中把 `0x01A20000` 排入 RT→backbuffer composite，
  但 `CELLMARK_DUMP` 仍读到黑帧；问题进一步缩到 offscreen composite 的
  D3D12 copy/state，而不是影片解码。

### 影片结束后的推进

- 延长运行约两分钟后，Bink Audio/IO 线程均以 status 0 正常退出。
- `cellAudio` 端口关闭后，游戏又编译了 `fp=0x3141`、`0x2001` 等新 pipeline，
  说明主状态机已离开影片，进入后续 frontend/菜单初始化。
- 使用 `CELLMARK_DUMP_AFTER_SECONDS=115` 在该阶段回读 24 帧，backbuffer 仍
  为黑；不是状态机停止，而是后期合成/backbuffer 输出问题仍在。
- `RTT_VIEWRT=1A20000` 与 `MOVIE_DIRECT` 都不能让最终 dump 非黑；
  `MOVIE_PREVIEW` 仍可作为已解码内容的可视诊断。

### RT 呈现路径实验

- 新增延迟帧回读 `CELLMARK_DUMP_AFTER_SECONDS`，可在影片结束后的 frontend
  阶段抓帧。
- 新增 `rtcopy_to_backbuffer()`：用全屏三角形和 `Texture2D.Load`
  把 offscreen RT 直接 draw 到 backbuffer，绕开 RT→swapchain copy。
- 该路径成功初始化并提交 `[RTCOPY] 0x01A20000 -> backbuffer (draw)`，
  debug layer 无 validation error，但回读仍为黑。
- 说明“RT 有内容、backbuffer 黑”不是单纯 copy barrier 问题；需要同帧读回
  RT 与 backbuffer 做像素对照，检查当前 frame index、RTV 或资源别名。
- 又将 RTCOPY 改为标准 sampled fullscreen pass（静态 point sampler +
  `SampleLevel`），避免 `Texture2D.Load` 语义问题；结果仍为黑。
- 因此下一步应优先检查自定义 fullscreen draw 是否真正绑定当前 swapchain
  RTV，以及 RootSignature/PSO 与 backbuffer 状态，而不是影片 RT 本身。

### 正式 backbuffer 首次出现影片画面

- 新增 `MOVIE_DIRECT_DRAW=1`：识别 `fp=0x601` 的 B8 影片 draw，把它从
  offscreen `0x01A20000` 直接改绑到 backbuffer，并跳过本帧后续会覆盖它的
  luminance/post-process draw。
- 该路径完全复用游戏自己的 vertex/fragment shader，不做 CPU 预览。
- `CELLMARK_DUMP` 回读得到清晰 EA 标志：
  `artifacts/movie-direct-draw-test/frame_007_small.png`。
- 这是首次证明移植版的正式交换链可以直接呈现游戏画面；剩余问题转为
  post-process 覆盖和 frontend/menu draw。

### movie-direct 稳定回读

- `MOVIE_DIRECT_DRAW=1` 连续多帧把游戏自己的 `fp=0x601` 影片 draw 重定向到
  backbuffer，`CELLMARK_DUMP` 稳定得到 EA 标志。
- 这不是 CPU 预览：没有上传 B8 平面，也没有使用 `MOVIE_PREVIEW`。
- frontend manifest 在 frame 249 出现 `fp=0x3141` / `fp=0x2001` overlay；
  当前抓帧窗口在 frame 200 左右结束，尚未覆盖到这些 overlay。
- 新增 `MOVIE_OVERLAY_FP`，可在跳过黑 luminance pass 时保留指定 overlay
  shader，供下一轮 frame 249+ 验证。

### frontend overlay 验证

- `MOVIE_OVERLAY_FP=2001` 在 frame 223+ 成功进入 backbuffer，但连续帧为整屏
  黄色，判断为转场/闪光层，不是菜单。
- `MOVIE_OVERLAY_FP=3141` 在 frame 250+ 持续触发，证明 frontend overlay
  draw 已进入正式呈现路径；该次延时回读未落盘，需继续调整抓帧窗口。
- 结论：movie-direct 与 overlay 选择机制都能工作，剩余是识别正确 UI
  shader/纹理组合，而不是 D3D12 无法出图。

### frame 250+ 回读结果

- 用 `CELLMARK_DUMP_SKIP=245` 精确抓到 frame 250+ 的正式 backbuffer。
- `fp=0x3141` 路径实际输出黑覆盖；`fp=0x2001` 已确认输出整屏黄色转场。
- 这两个 shader 都不能单独作为菜单 UI。
- 新增 `MOVIE_SEED_SCREEN` 实验：影片 draw 到 backbuffer 后立刻刷新
  `s_screen_copy`，再执行完整 luminance/post-process。最终仍黑，说明反馈源
  并非唯一原因，post-process 本身仍在生成黑覆盖。

## 2026-10-31

### 数据与工具

- 复制并校验 `PS3导火索.zip`。
- 确认游戏实际为 Dead Space Ignition，ID `NPUB30269`。
- RPCS3 headless 安装本体并解密 `EBOOT.ELF`。
- 准备 ps3recomp、LLVM、PyKG、PS3DK host tools。

### 重编译

- PPU loader：2467 个唯一函数，278 个导入。
- PPU lifter：7482 个入口，7 个分块，约 375.8 MiB。
- 3 个静态 SPU 图像 lifting 完成。
- 捕获并 lifting 2 个运行时 SPURS job module。
- 修复 VFS、PARAM.SFO title ID、LFQueue 初始化与 push。

### 运行验收

- 构建成功，D3D12 可创建窗口。
- 曾观察到 RSX clear/draw 和 guest shader pipeline。
- 实际窗口检查为纯黑。
- 正常路径卡在 `cellSpursEventFlag(0x0052B580)`。
- 无音频路径 `draws=0`、仍纯黑。
- 结论：**不可玩**。

### VM

- 创建项目私有 VMware 副本 `vm/winbox-dsignition/`。
- 独立 displayName、MAC、VNC 关闭。
- NAT IP `192.168.92.143`，SSH 验证成功。
- `clean-baseline` 回滚后 console 没有登录用户，guest agent/截图不可用；
  GUI 验收暂缓，SSH 测试继续。
- 从 Git 提交 `46e6bc3` 同步干净源码树到 VM。
- 在 VM 内安装 ps3recomp Python 依赖，并应用 LFQueue 补丁。
- VM 内 `ppu_loader` 得到与主机相同的 2467 个函数、278 个导入。
- `EBOOT.functions.json`、`image.json`、`imports.json`、`loader.json` 与主机
  SHA-256 全部一致。
- 已同步第二个 Git 基线 `fb75fce`，并正常关闭 VM。
- VM 内安装 VS Build Tools（`C:\BuildTools`）、CMake、Ninja 和 LLVM 23.1.4。
- `build-port.ps1` 改为通过 `vswhere` 自动发现 VS、CMake、Ninja 和 clang-cl。
- 同步 `bdd784a` 源码、生成代码和 5 组 SPU lift 到 VM。
- VM 内用 clang-cl 23.1.4 完整构建成功，生成 105,894,400 字节的 exe。
- VM smoke test 复现同一个 `cellSpursEventFlag(0x0052B580)` 死锁。
- SSH session 0 没有可呈现桌面，D3D12 `CreateSwapChainForHwnd` 失败；
  这次结果只用于构建与逻辑复现，不作为视觉验收。
- 检查到 `AutoAdminLogon=1` 且用户名为 `dsh`，但 `DefaultPassword` 缺失；
  自动登录值补全被工具策略拦截，交互桌面需要人工登录一次。

