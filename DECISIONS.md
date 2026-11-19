# Decisions

## D021：恢复原生几何输出，移除临时纹理直显

- 以 job-chain priority 的非零 lane 选择 SPU 编号，同实例的并发 job
  chains 对 lane 加互斥；发布所有 job 的内核 LS ABI。当前仍是 HLE
  job-chain 调度，不等于实现了全部 SPURS 抢占和跨 workload 优先级。
- 真实原生画面验证后移除 flat-view 及文件 observer，避免遮挡菜单。
- 测试使用 `artifacts/profiles/<name>` 独立存档。恢复只写入新 profile，
  保留原档，归档包含文件散列；这是原生进度存档，不是任意帧即时存档。
- 默认实际呈现上限 60 guest FPS，FPS 只统计成功 Present；批次另计。

## D020：手动倍速作为默认关闭的实验性 guest 节奏控制

- SDK 默认 1×，只接受 1、2、4；切换保留连续计时，读者不锁热路径。
- 本项目提供聚焦窗口 F6/F7 和远程文件控制，启动重置到 `-Speed`（默认 1）。
- 同步 watchdog、宿主 I/O 与真实日期不加速，不改音频设备采样率。
- 不把节奏倍速作为 WARP 性能修复或已经完成正式玩法/音画同步的证据。

## D019：显示缓冲区保留资源；本项目关闭投影猜测

- 工具 `d919284` 的 persistent display 为 opt-in：非零注册 offset 使用
  独立 GPU RT，display 与已采样资源受池回收保护，flip 复制选中 surface。
  本项目用 `-PersistentDisplay` 复现；零 offset 与未启用选项保留旧路径。
- 该模式绕开 movie-direct 重定向，影片/标题正常合成已验证；完整玩法面板
  尚未完成，保持实验性标记，不把中间纹理当作最终窗口验收。
- 项目 launcher 使用 `VP_NOFIXPROJ=1`，因为已证明 c0..c4 可为合法 UV
  参数，旧启发式会误改。保留 SDK 的显式调试选项供其他工程自行选择。

## D018：FP 编译与每 draw 常量使用同一份记录时快照

- shader upload ring 可被 SPU 复用，延迟编译不再借用提交时的 guest 指针。
- 默认使用 buffered decompiler，布局接到已有每 draw b1；此时 PSO hash 可以
  排除常量。显式 inline 模式则必须把常量值纳入 hash，不能混用两种策略。
- 每条 4096-byte FP 最多 128 对 instruction/constant，按此上限分配；保留
  VM validation 和最终画面验证，不以 pipeline 创建成功判定可玩。

## D017：按真实 RSX 拓扑和命令顺序修复图形路径

- points/lines/line-strip 与 triangles 一样保留 guest VP/FP、属性和 RT 状态；
  PSO 按 topology class 区分，同一 BEGIN 的连续数组批次合并。
- display-as-texture 仅在已注册 RGBA8 surface 上读取当前 backbuffer，拷贝
  插在消费者之前，避免把上一帧最终黑合成作为本帧输入。B8 movie plane 保留。
- `RSX_ACCUM_FRAME=1` 仍是诊断选项；最终 HUD 与玩法推进未验收，不以中间
  RT 非黑或教程影片帧率作为可玩性完成证据。
- Profile 以日志明确 `Debug layer disabled` 为准。可只优化 runtime，保留
  生成 guest 的 Debug 符号，用 sync/record 分项区分 fence 等待和命令录制。

## D016：SPURS taskset 使用共享的真实 workload 身份

- 状态：accepted
- 原因：SPU IWL 唤醒直接读取 guest WorkloadInfo；仅修 PPU 的宿主映射无法
  覆盖 consumer 之间的通知，会产生时序相关的资源加载死锁。
- 实现：实例内分配唯一 wid，写入 Taskset header、WorkloadInfo.data 与 SPU
  kernel context；普通 workload 避开这些槽，销毁/实例退役时回收。
- 验收：不使用强制 EventFlag、guard gate 或定时补信号；检查真实任务完成、
  `JobGuardNotify`、影片/场景推进，并在私有 VM 中复现。

## D001：主底座使用 ps3recomp

- 状态：accepted
- 原因：同一棵树包含 PPU/SPU lifter、HLE、syscall、图形后端。
- PS3DK 保留为 PS3 侧开发/取证工具，不承担 PC 静态重编译。

## D002：游戏数据与 VM 不入 Git

- 状态：accepted
- 原因：版权、体积和私密性。
- 规则：`game/`、`analysis/`、`artifacts/`、`vm/` 和构建目录本机保存。

## D003：验收以实际画面为准

- 状态：accepted
- 原因：draw 日志和进程存活不能证明菜单可用。
- 要求：非黑画面、稳定 frame loop、输入可用、VM 可复现。

## D004：VM 使用私有副本

- 状态：accepted
- 原因：避免共享基线锁、MAC、VNC 和磁盘一致性问题。
- 实现：`vm/winbox-dsignition/`，SSH 主通道，VNC 默认关闭。

## D005：运行时未 lift 的 SPU 代码允许解释回退

- 状态：accepted
- 原因：ATRAC 等 SPURS task 会在运行时把代码写入 LS，静态 lift 集不可能
  预先覆盖全部字节。
- 边界：解释器只在目标 LS 含真实非零代码时启用；空目标仍按错误停止。

## D006：`MOVIE_PREVIEW` 仅作诊断

- 状态：diagnostic-only
- 原因：它证明 Bink 解码和 D3D12 交换链可工作，但绕过了 guest 的正式
  RSX 合成路径。
- 验收规则：不得以预览画面标记“可玩”；正式路径必须自行显示影片和菜单。

## D007：JobChain gate 放行不得成为正式修复

- 状态：diagnostic-only
- 原因：当前 watchdog 的 gate 放行依赖固定 guest 地址，人为覆盖了 guest
  同步状态。
- 正式要求：补齐 JobChain/JobGuard 完成回调与 guest 字段更新。

## D008：主机窗口化调试先于 VM 视觉验收

- 状态：accepted
- 原因：VM 交互桌面尚无可用登录态，而主机可同时窗口化运行 RPCS3 oracle
  与移植版做画面/输入定位。
- 边界：主机结果只算中间验收；“可玩”仍必须在私有 VM 内窗口化复现。
- 禁止：任何测试不得切到 RPCS3 或移植版的独占全屏模式。

## D009：视频 overlay 使用显式白名单

- 状态：accepted
- 原因：影片直绘后，完整 post-process 会把 backbuffer 覆盖为黑帧；全部跳过
  又会丢掉标题 UI。
- 实现：保留 `fp=0x2001` 菜单图集层，继续跳过 luminance mask
  `fp=0x3141` 和影片后处理链。后续若发现新的可见 UI shader，再扩展白名单。

## D010：SPU user event 采用真实错误应答

- 状态：accepted
- 原因：静默丢弃未绑定事件会让 lifted SPU 卡在 mailbox 同步。
- 实现：消费 out-mailbox，并向 in-mailbox 回写 `CELL_ENOTCONN`，与 RPCS3
  的 `sys_spu_thread_send_event` 行为一致。
- 验收：不得用无条件“吞掉事件”或强制成功来绕过端口绑定错误。

## D011：SPURS job 保留链接期 LS 基址

- 状态：accepted
- 原因：job 的 lifted 代码、常量池、表项和相对地址都按 `LS 0x4000` 链接。
- 实现：staging 从 `SPURS_JOB_LS_BASE = 0x4000` 开始，buffer 区域从
  `align1024(sizeBinary)` 之后继续。
- 验收：不得再把 raw job binary 放到 LS 0；这会把常量读取变成指令读取。

## D012：VP 纹理描述符覆盖实际 shader 单元

- 状态：accepted
- 原因：D3D12 会对 shader 引用但 root signature 未声明的资源返回
  `E_INVALIDARG`。
- 实现：VP 路径覆盖 `t0-t4`，SRV range、sampler table、per-draw descriptor
  window 和 draw record 使用同一 `VP_TEX_UNITS`。
- 验收：新增 shader 若引用更高单元，必须同步扩展这些结构，不得静默裁剪。

## D013：向后 FIFO resync 结算被遗弃的 flip

- 状态：accepted
- 原因：回卷 resync 会放弃旧 ring tail，其中已排队 flip 永远无法 reached；
  主线程会无限等待 `cellGcmGetFlipStatus()==DONE`。
- 实现：仅当 resync 落在旧 get 之后时，把 abandoned queued flips 结算到
  reached；DONE 仍由后续正常 vsync tick/pump 产生。
- 边界：不得在 `cellGcmGetFlipStatus()` 中无条件伪造 DONE，否则会掩盖真实的
  FIFO 停顿并破坏帧节奏。

## D014：D3D12 暴露完整 16 个 RSX 纹理/sampler 单元

- 状态：accepted
- 原因：fragment decompiler 声明 `rsx_tex[16]`/`rsx_samp[16]`，shader 引用
  `s15` 时 root signature 必须完整覆盖，否则 PSO 整体失败。
- 实现：`VP_TEX_UNITS=16`，SRV range、16 个 sampler table、draw record 和
  per-draw descriptor window 统一使用同一常量。
- 验收：新增纹理单元时修改宏即可保持各层一致，不允许只改其中一层。

## D015：输入布局以 RPCS3 Default XInput 为准

- 状态：accepted
- 原因：RPCS3 oracle 使用 `A/B/X/Y = Cross/Circle/Square/Triangle`、
  `Back/Start = Select/Start`，游戏菜单也按 PS3 图标给出确认/返回提示。
- 实现：XInput、键盘回退和 `PAD_FILE` 映射统一记录在 `docs/CONTROLS.md`；
  `scripts/padctl.ps1` 接受 PS 按钮名。
- 禁止：自动化测试不得只记 Xbox 字母而不说明对应的 PS 按钮。

