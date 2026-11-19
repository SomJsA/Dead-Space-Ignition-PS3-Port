# Android ARM64 渲染瓶颈复测（2026-11-15）

设备：Redmi Pad Pro 2405CRPFDC，Android 14/API 34，Adreno 610。测试包保持 CUBE 六面材质修复。

## 已验证的优化

- `assembleRelease` 的 `RelWithDebInfo`（`-O2 -g -DNDEBUG`）已在平板安装；标题/菜单约 60 FPS，但 Hardware Crack 棋盘仍约 1 FPS，说明主瓶颈不在 Debug 编译开关。
- guest 1280x720 的主色彩/深度 target 已真正缩放到 host 960x540；640x360 与 960x540 的 FPS 仍基本相同，说明填充率不是主因。
- 同一 framebuffer 的连续 draw 已合并到约 11 个 render pass；Hardware Crack 仍约 550–570 draws/frame、同步等待约 0.7–0.8 秒。减少 render-pass begin/end 没有把场景推到 30 FPS。
- 深度静态缓存、设备本地 draw ring、禁用深度/混合等 A/B 均未形成可接受的性能/正确性组合，当前候选保留正确性路径。
- 新增了 `vkEndCommandBuffer` / `vkQueueSubmit` / `vkWaitForFences` 分段计时；Hardware Crack 实测约为 `0.4 ms / 3–5 ms / 0.72–0.74 s`，瓶颈明确在 fence 覆盖的 GPU 工作，而不是 CPU 命令结束。
- Vulkan 显式 subpass dependency + 关闭外层 target barrier 的 A/B 也已在真实 Hardware Crack 存档上复测：约 12 passes/frame、fence `0.72–0.74 s`，没有收益，最终候选恢复保守 barrier 配置。
- “相同帧复用上一帧”缓存实验在真实棋盘上没有形成稳定 hash 命中（画面/清除状态每帧变化），未进入候选包。

## 当前结论

平板瓶颈已经收敛到大量 guest draw 的 GPU/驱动提交与 shader 执行路径；单纯降低内部尺寸、改 fence 边界或 Debug→RelWithDebInfo 都不足以达到稳定 30 FPS。材质正确性仍通过，稳定 30 FPS 和 PC/Android 同帧一致性仍未通过。

## 诊断补充（2026-11-15）

新增每帧计数后，真实 Hardware Crack 棋盘确认约 550–580 draws/frame、11 render passes；原正确性路径约 6 次 `depth_conv`/frame。将 `PS3RECOMP_ENG_DEPTH_STATIC=1` 做 A/B 后，`depth_conv` 降为 0，但 fence 仍在约 0.28–0.87 秒之间，且该策略会冻结深度别名，不能作为通用可玩候选。关闭 `PS3RECOMP_VK_DRAW_BARRIER` 反而回到约 0.75 秒；640x360 + 静态深度在同一棋盘约 0.86 秒，分辨率继续降低没有收益。启用完整/粗粒度帧缓存均没有稳定 hash 命中（`cache_hits=0`）。以上实验均已关闭并回滚；计数日志和输入触发的缓存失效钩子保留在源码，默认候选仍走动态深度正确性路径。

## Scoped barrier A/B（2026-11-15）

增加可选的 scoped Vulkan memory/image barrier，将 `ALL_COMMANDS + MEMORY_READ/WRITE` 收窄到颜色/深度附件、片元采样与 transfer 阶段；真实 Hardware Crack 棋盘实测 fence 仍约 `0.76–0.78 s`，与保守 barrier 同级，没有收益。开关已关闭，默认候选恢复原有保守同步。

## Optimal attachment layout A/B（2026-11-15）

E2 render pass 增加了可选的 `COLOR_ATTACHMENT_OPTIMAL` / `DEPTH_STENCIL_ATTACHMENT_OPTIMAL` subpass reference（进出布局仍保持 GENERAL），用于验证 Adreno tile attachment 路径。真实 Hardware Crack 棋盘 fence 约 `0.74–0.75 s`，没有收益；默认已关闭。

## 深度提交边界与 shader 热点复测（2026-11-15）

- 试验性地把动态深度读回追加到已有 draw batch，减少每帧一次完整提交等待；真实 Hardware Crack 从约 `sync/frame=9.0` 降到 `7.0`，但 `fence_ms/frame` 仍约 `0.80–0.81 s`，画面没有性能收益，已回滚。
- 通过临时 shader marker 记录到真实棋盘的热点管线：高频管线包含 `id=90`（234 draws，VS/PS 1987/1391 字符）、`id=46`（123 draws，5911/4007）、`id=55`（132，3788/2665）、`id=66`（180，3788/2665），多数带 `cube=0x8008/0x800A`；另有少量 5–10k 字符的 cube fragment shader。说明瓶颈是 Adreno 上的实际 fragment/cube/depth 工作，继续减少 CPU fence 次数或只降输出分辨率不足以达到 30 FPS。
- shader 诊断已关闭；最终候选仍使用动态深度正确性路径、960x540 内部/输出目标与保守 barrier。

## 2026-11-15 GPU depth A/B 收尾（暂停）

Adreno 610 上的 `DSIGN_GPU_DEPTH_CONVERT=1` 已完成一次真机 A/B：动态深度 CPU 读回、打包、上传计时均降为 0，应用未崩溃，Hardware Crack 材质/颜色仍正确；但 640x360 棋盘 fence 仍约 36–40ms（复杂帧约 25–28 FPS），没有达到稳定 30 FPS 的验收线。尝试加入 480x270 目标后因用户要求暂停而取消编译，未安装、未纳入候选。

工作区已恢复到默认 `DSIGN_ANDROID_RENDER_TARGET=960x540`；默认开关为动态深度、`DSIGN_FAST_REG_INIT=1`、GPU 深度转换关闭、frame cache 关闭，设备已停止游戏并回到 Launcher。下一次继续时，应从 GPU shader/draw 执行量入手，而不是重复分辨率 A/B。
