# Android 与 PC 测试候选包验收记录（2026-11-14）

这轮候选包把两端启动入口统一为“启动器 → 选择测试存档 → 启动游戏”。PC 启动器是 `artifacts/pc-test-candidate-20261114/Launch-PC-Test-Candidate.cmd`；Android 启动器是 APK 的 `.LauncherActivity`。两端都使用同一工程资源、同一三款测试存档哈希和 1280×720 / 1× 基线。

## 可复测包

- PC：`artifacts/pc-test-candidate-20261114/IgnitionLauncher.exe`，SHA-256 `0C4607B959E7B93131706E5B7DEEBB4576A676AEE2437EB3245D006E18C264C9`。运行同目录的 `Launch-PC-Test-Candidate.cmd`；需要完整工程根目录。候选 ZIP：artifacts/pc-test-candidate-20261114.zip，SHA-256 2E045DC7EB0BB71A4D3BC9250126100D1820F07FFBE49F224AB48EAE07BECB80。
- Android：`artifacts/android-touch-20261114/DeadSpaceIgnition-unified-launcher.apk`，SHA-256 `7B60DF99E00562A0C6D868D16FC4C45E51C3A13248DF4FE13D9CACECA80EE3CA`（138232573 字节）。包名 `com.hleig.dsignition`；APK 不重复打包游戏资源，平板数据路径为应用私有 `files/NPUB30269/`。
- 两端清单：同目录 `candidate.json`。Android 端的“恢复启动前存档”用于 QA 后回到原平板存档；日志导出包含 runtime.log、fps.csv、UID logcat 与设备信息。
- 跨端总清单：artifacts/test-candidate-20261114.json，记录两端包哈希、共同基线和显示门状态。

## 对齐输入

| 游戏 | 资源 | 测试存档 PROFILE.DAT SHA-256 |
| --- | --- | --- |
| Trace Route | `softwarehack/hack_1_4.hack` | `86da5962107e892957bbebd69424d36b2373c1ca15d7cd74b03798eee5d3388f` |
| System Override | `packetattack/hack_1_2.tur` | `272fce0e2bb227d4f500edbb89bffbf563cc65c80ba5103ac65d0b9a134709ec` |
| Hardware Crack | `hardwarecrack/hack_1_5.crack` | `648cb1e86029d96731f7cea461b4d05d5575cd205f3aaf51ba17e78be1df43b0` |

## 当前显示验收

- **System Override：通过当前观察。** Android 在转场稳定后出现完整六边格战场，约 21–22 FPS；仍需在相同 PC 帧上做最终像素级留档。
- **Trace Route：未通过。** Android 已加载目标资源并显示中央节点、轨道和激光，但与 PC 1280×720 参照帧相比外框材质/颜色偏紫，PC 为棕蓝色。
- **Hardware Crack：未通过。** 新统一 APK 的复测已进入目标棋盘，但仍有粉色覆盖；稳定观察约 2–3 FPS，画面细节完整。最终 Android 入口把 `GCM_PARK_GRACE_MS` 设为 5000 ms：在默认窗口会于 2–3 秒触发的 `jump-park` 重同步，在 90 秒观察内未再出现，说明 guest/FIFO 初始化丢包已得到实质缓解，但颜色/材质仍与 PC 不一致。对照证据为 `artifacts/android-touch-20261114/hc-grace5-live4-preview.jpg`、`hc-grace5-live4.png`；默认窗口失败证据仍保留在 `qa-clean-hc-stage5.png`、`qa-clean-hc-final-runtime.log`。

诊断留档：`artifacts/android-touch-20261114/qa-geometry-rejoin-clean-runtime.log`。诊断 APK 未作为候选包发布，设备已恢复到稳定候选 APK 和原始平板存档。

另一次 Android-only FIFO 追赶阈值实验（64 KiB → 16 KiB）仍在约 2 秒后触发相同的 `jump-park` 重同步和 watchdog，已回滚；延长 park grace 的结果已进入当前候选，未改变 PC 包，实验日志保留在 `artifacts/android-touch-20261114/qa-hc-fifo16k-runtime.log`。

后续 Android-only 零 `put` 停车保护曾让 Hardware Crack 从 0 FPS 推进到完整棋盘、约 3 FPS，但约 30 秒后仍出现 FIFO recycle/watchdog；配合 `ceqbi/gbb/clz/lqx` 微步的后续运行未形成有效游戏帧证据，均已回滚。相关对照图和日志保留在 `artifacts/android-touch-20261114/qa-hc-park-zero-later-preview.jpg`、`qa-hc-park-zero-runtime3.log` 及 `qa-hc-park-zero-ceqbi-gbb-clz-lqx-runtime.log`。

一次性 Vulkan 纹理追踪也未观察到 `[vktex-compressed]` 或 `[vktex-off]`；Hardware Crack 目标画面走 draw-engine 路径，粉色覆盖不能归因于 guest callback 的 dummy texture。追踪日志为 `artifacts/android-touch-20261114/qa-hc-texture-trace-runtime.log`，追踪代码未进入候选包。

随后 draw-engine 绑定追踪同样没有 `[engtex-miss]`，目标 draw 的纹理句柄存在；日志 `artifacts/android-touch-20261114/qa-hc-engtex-trace-runtime.log` 只保留了 FIFO/watchdog 现场，追踪代码已移除。关闭 Vulkan batching 的对照仍保持粉色且降到约 1 FPS，已拒绝；A8R8G8B8 三种 Vulkan remap 对照也未恢复蓝灰材质，其中 BGRA 试验还产生右侧文字残影，均未进入候选。当前剩余问题集中在 guest shader/颜色状态或资源材质本身，FIFO 停滞已由 5 秒 park grace 缓解。

曾做过 Vulkan BC1/2/3 CPU 回退实验：初始背景材质恢复，但实际棋盘仍粉色且约 1–2 FPS，实验包未进入最终候选。 SPU 动态代码的 ceqbi 微步实验曾把热点阶段提高到约 8–10 FPS，但后续动态指令仍会退回解释器并再次降到约 1 FPS，未进入最终候选。 现有 image-202 补充入口在 CPU 回放中与解释器为 0 字节差异，但 Android policy/SMC rejoin 没有命中这些入口，direct-entry 实验未进入最终候选。因此候选包已可安装、启动、选择存档、恢复存档和导出日志，但三款游戏的“Android 与 PC 显示一致”门槛尚未完成，不能标记为最终发布包。















## 阶段性收尾（2026-11-14，平板交还）

- 已停止临时 Android 诊断运行，移除 `SDL_ENV.*` 诊断元数据并重新构建干净 APK；候选包哈希保持 `7B60DF99E00562A0C6D868D16FC4C45E51C3A13248DF4FE13D9CACECA80EE3CA`。
- 已安装干净候选 APK，恢复原始平板 `PROFILE.DAT`，设备端校验为 `16c24a2f02c00f1fd6a45266b77d91b592510b74138f6894adf636cd8671b932`，当前前台为 `.LauncherActivity`。
- 已清理临时 `files/rsx-passdump` 目录；诊断 pass dump 只用于确认应用级开关与 dump 管道可用，没有写入发布包，也没有改变显示门结论。
- 阶段结论：启动器、日志导出、存档恢复和 Android/PC 候选包已可交付复测；System Override 当前观察通过，Trace Route 与 Hardware Crack 的 Android/PC 像素/材质一致性仍待后续修复，目标保持 active。
