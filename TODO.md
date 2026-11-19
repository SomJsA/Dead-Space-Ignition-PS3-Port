> 2026-11-01 22:58: System Override 中央网格与单位已在实际最终画面恢复；根因为未处理 INLINE_ARRAY。SDK 605f3e0 + 344350c，7 项回归及旧源负对照通过；实际派兵输入有效，正在验证局末存档。详见 HANDOFF.md 顶部。

# TODO

- [x] 整理当前键盘/XInput 映射、三个小游戏规则与攻略：`PLAYING.md`。
- [x] 默认 1× 的 F6/F7 与远程文件 1/2/4× 控制，统一 guest elapsed clocks、
  SPU decrementer、sleep、周期 timer 和本项目 vblank；时钟/VM 切换回归通过。
- [ ] 对实验倍速完成长片音画同步及正式玩法计时验收；当前 WARP 不保证实际倍速。
- [x] 汉化跑通：原生 STZ TEXT/FONT/BC2 atlas 两句中文清晰显示，保留原 ASCII。
- [ ] 汉化：完整文本/字体容量、布局与分支时码；生产启动默认字幕 ON。

## P0：解除黑屏

- [x] 恢复几何命令：job-chain 选择 SPU 2/3，全部 job 发布 LS 0x1C8。
- [ ] 按原版视频验收最终画面与实际玩法；用户确认当前仍有较大差距。
- [x] 内部 PAD_FILE 自动进入首关、独立原生存档备份与恢复到新测试档。
- [x] 优化 PPU O1、运行库 O2、SPU AVX2 构建；默认呈现上限 60。
- [ ] 解决未补写 self-JUMP 后验收长时间真实 Present FPS，目前约 13–19 且会停滞。
- [ ] 首关通关/失败重试、后续关卡入口及存档进度验收。
- [x] 用户首场 Trace Route 胜利，原生自动保存并进入 Comic1_2；四文件快照恢复校验通过。
- [x] 从 `first-win-verified` 重启验证原生 Resume 落点 Comic1_2。
- [x] 修正 fragment 尾部 flip 回退立即翻页造成的旧几何描述符复用，回归和长测通过。
- [ ] 第二关 System Override 六边形战场绘制仍缺失；完整画面与真实性能验收。

- [x] 定位 `cellSpursEventFlag(0x0052B580, pattern=0x0001)` 的首个阻塞来源：
  ATRAC 任务跳入未 lift 的 `LS 0x32B90` 覆盖代码。
- [x] 允许运行时 SPU 覆盖代码解释回退，启动可推进到 Bink。
- [x] 修正 GCM driverInfo / handlerMask / ISR queue 发布。
- [x] 修正 `CellSpursJobGuard` 128-byte guest 布局。
- [x] 消除 SPURS 热路径 stdout 洪泛。
- [x] 捕获并确认移植版 Bink 解码帧非零。
- [x] 用正式 JobChain/JobGuard 完成回调替代固定地址 gate 放行。
- [x] 修复正常影片颜色：排除 `SCREEN_AS_TEX` 对 B8 luma 平面的错误替换；
  `EaHd.bik`、`Blood.bik`、`Comic1_1.bik` 均显示正确颜色。
- [x] 为教程后首个交互场景补齐未 lift 的 SPU image
  `fp=0x21C3442AD039099A size=56320`。
- [x] 首次交互 trace 场景已在 VM 窗口内显示，不再黑屏。
- [x] 确认 image `202` Job 正常退出；修复 job staging 到 LS `0x4000` 后，
  EdgeGeom job 批量返回 `status=0x1`。
- [x] 定位首关 transition 后 PPU 不再轮询 `cellPadGetData` 的状态：
  向后 FIFO resync 遗弃了 queued flip，主线程卡在 `GetFlipStatus`。
- [x] 修复 HUD/trace 缺失：根因为几何 job 在没有输出 ring 的 SPU 0 上运行。
- [x] `0x028D0000` 玩法纹理已有完整发光线路、轨迹、障碍和粒子。
- [ ] 追踪该玩法纹理的主场景消费者/最终 display 合成；窗口仍缺完整面板。
- [x] non-indexed points/lines/line-strip 使用真实 guest shader 与 topology PSO；
  中间线路 RT 已出现真实线路像素（工具 `326d4aa`）。
- [x] 注册 display RGBA8 的后处理读取在消费者前拷贝当前 backbuffer；
  `0x04AF0000/0x05230000` 已非黑，最终合成仍待核对。
- [x] Profile 显式关闭 validation，并提供只优化 runtime 的构建选项。
- [x] PAD_FILE 遵守报告节奏并支持有限报告数的四轴输入，八项回归通过。
- [x] 真正接入每 draw FP buffered constants，使 code-only PSO hash 合法；
  保存 draw 时 FP code，87 项 FP 回归通过（`d3ed47c`）。
- [x] 本项目禁用误改 UV 常量的自动投影 fallback（`VP_NOFIXPROJ=1`）。
- [x] 可选 persistent display 模式保留 guest surface，并按 flip 复制到
  swapchain；影片/标题正常合成可复现（`d919284`）。
- [x] 将 VP SRV/sampler root signature 扩展到完整 `t0-t15/s0-s15`，修复
  `s15` 导致的整批 PSO `E_INVALIDARG` 和黄色错误覆盖。
- [ ] 将正式互动场景在无 validation 配置下复测，并把约 1-3 FPS 的
  render_frame 热点恢复到可交互水平。
- [x] 定位并修复 `Luminance` 首次 notify 缺失的上游根因：SPU consumer 的
  IWL 唤醒需要真实 taskset wid 和 guest WorkloadInfo.data；修复后私有 VM
  首次运行及 3 次重启均完成真实 notify 并进入影片，见工具 `3600b17`。
- [ ] 修复正常 RSX 合成：把 non-zero Bink Y 平面送入最终交换链，不依赖
  `MOVIE_PREVIEW`。
- [x] 完整场景 batch 的 `0x04AF0000/0x05230000` 已收到非黑彩色输入；
  后续应排查最终玩法面板，不再把所有 luminance 输入都视为全黑。
- [ ] 核对 `MOVIE_DIRECT` 的 RT→backbuffer copy/barrier/current index，
  确认为何 `RTT_SAVERT=1A20000` 非黑而交换链回读仍黑。
- [x] 确认 Bink 结束后主状态机继续推进，Bink Audio/IO 正常退出。
- [ ] 抓影片后 frontend 阶段的 RSX manifest，定位新的黑屏 render target /
  shader。
- [ ] 同帧读回 `0x01A20000` 与 backbuffer，检查 `fi`、RTV descriptor、
  resource alias 和 swapchain current index。
- [ ] 验证自定义 fullscreen RTCOPY draw 的 RootSignature/PSO/backbuffer RTV
  绑定；`Texture2D.Load` 与 `SampleLevel` 两种采样方式都已排除。
- [x] 把影片 draw 直接重定向到 backbuffer，首次在正式交换链看到 EA 标志。
- [x] 验证 movie-direct 连续帧稳定回读，不依赖 CPU 预览。
- [x] 用 `MOVIE_OVERLAY_FP=2001` 保留正式标题 UI overlay。
- [x] `fp=0x2001` 已验证为非黑转场层，不作为菜单完成证据。
- [x] 修复 `fp=0x2001` 的 UNNORM 纹素坐标缩放，图集菜单可正确显示。
- [x] 抓取 `fp=0x3141` 在 frame 250+ 的正式 backbuffer 帧。
- [x] `fp=0x3141` 已抓取，结果为黑覆盖；`fp=0x2001` 为黄色转场。
- [x] `MOVIE_SEED_SCREEN` 不能修复完整 post-process 黑覆盖。
- [x] 为 frontend 选择正确的最终可见 draw：保留 `fp=0x2001`，跳过黑覆盖。
- [x] 把影片重定向和 menu overlay 逻辑固化到 `scripts/run-port.ps1`。
- [x] 分析影片后 frontend 的 `fp=0x3141` / `fp=0x2001` draw，让菜单 overlays
  不再被影片 direct path 跳过。
- [ ] 对照 RPCS3 同时刻的 SPU task、event flag 与 guest thread 状态。
- [ ] 禁止把 `SPURS_EF_FORCE` 当作修复；它只用于 A/B 验证。
- [x] 确认影片负片/色偏来自 B8 luma 被 `SCREEN_AS_TEX` 替换，不是 YUV
  shader 公式。

## P1：补 HLE 覆盖

- [x] `_cellSpursTasksetAttribute2Initialize`
- [x] `cellSpursCreateTaskset2`
- [x] `_cellSpursTaskAttribute2Initialize`
- [x] `cellSpursCreateTask2`
- [x] `0x1D344406` = `cellSpursTaskGetLoadableSegmentPattern`
- [x] `0x9197915F` = `cellSpursTaskGenerateLsPattern`
- [x] `0x2A01013E` = `cellVoiceCreateNotifyEventQueue`
- [x] `0x35D84910` = `cellVoiceSetNotifyEventQueue`
- [x] `0x7E60ADC6` = `cellVoiceSetBitRate`
- [x] 修正 IWL event flag 的 `spurs/taskset` owner 选择
- [x] 按 queue EA 修正多 taskset 场景的 LFQueue wake 路由

## P2：VM 验收

- [x] 复制私有 VM，禁止直接运行共享基线。
- [x] 重新生成 MAC，关闭 VNC，独立 displayName。
- [x] 验证 SSH。
- [x] 恢复 guest 交互登录态并验证 agent 截图。
- [x] 在 VM 内准备构建依赖。
- [x] 把源码快照同步到 VM。
- [x] 在 VM 内复跑 PPU loader，并完成输出哈希对照。
- [x] 在 VM 内构建并运行 smoke test（无桌面模式）。
- [x] 为 VM 内构建安装 VS Build Tools、CMake、Ninja、LLVM。
- [x] 将 VM 截图和行为日志写入 `artifacts/`。
- [x] 恢复交互桌面后做 D3D12 窗口化视觉验证。

当前私有 VM 已有可用交互桌面，窗口化图形与截图均可复现。早期自动登录
限制属于历史记录，不是当前验收阻塞。

## P3：可玩性

- [x] 菜单输入（START/CROSS 已通过 `PAD_FILE` 驱动）。
- [x] 影片正常播放与正确颜色（正式交换链，不使用 CPU 预览）。
- [x] 通过标题菜单进入 `Ignition` 章节。
- [x] 完整播放 `Comic1_1.bik` 并进入 `TRManual1.bik`。
- [x] 首次交互场景解除纯黑阻塞并显示 trace 画面。
- [x] EdgeGeom SPU job 基址修复，首关背景可见。
- [x] 首关 HUD composite PSO 可创建；最终扩展到完整 16 纹理/sampler 单元。
- [x] 从 RPCS3 XInput 配置固化 PS/Xbox/`PAD_FILE`/键盘映射。
- [ ] 音频解码与混音。
- [ ] 存档和奖杯路径。
- [ ] 首关交互稳定，并验证一次输入能改变玩法状态，而不只是被 pad 消费。
- [ ] Release 构建与性能。

