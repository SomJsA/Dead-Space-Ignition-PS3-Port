# Android 触摸版构建与验收（2026-11-14）

设备：Redmi Pad Pro `2405CRPFDC`，ADB `dc6ffe9`，Android 14 / API 34，ARM64 / Adreno 610。

## 最新安装包

[DeadSpaceIgnition-unified-launcher.apk](../artifacts/android-touch-20261114/DeadSpaceIgnition-unified-launcher.apk)，版本 `0.2-android-preview`，138232573 字节，已通过 `adb install -r` 安装到平板。该包包含统一测试入口、HUD 的“无新画面”提示、日志导出和稳定的 SPU 直接重查回 native 入口；Android 默认 `GCM_PARK_GRACE_MS=5000`，性能采样已关闭。

SHA-256：`7B60DF99E00562A0C6D868D16FC4C45E51C3A13248DF4FE13D9CACECA80EE3CA`。

## 启动器与诊断

- 桌面图标进入启动器，显示数据状态，提供“启动游戏”和“转储并导出日志”。
- 可开关游戏内 FPS。FPS 按每秒完成的游戏 presents 统计，旁边是采样窗口平均帧间隔；不是面板刷新率，也不保证暂停时每帧内容不同。
- 游戏内“转储日志”保存 ZIP；启动器通过 Android 文件选择器导出，可保存到下载目录。
- ZIP 包含 `runtime.log`、`fps.csv`、当前应用 UID 的 `logcat.txt`、`device.txt`，每个日志最多末尾 16 MiB，不含存档或资源。UID 过滤也能收集同一应用前一个进程留下的日志。
- FPS 每秒记录 `elapsed_ms,presents,fps,foreground`。切换前台时重启采样窗口；性能分析应只使用 `foreground=1`。Vulkan `perf:` 摘要提供 draws、同步次数/耗时、着色器编译耗时。

应用 ID：`com.hleig.dsignition`。启动器 `.LauncherActivity`，游戏 `.DeadSpaceIgnitionActivity`。

## 设备验证

黑屏原因之一已修复：`cellFs` 使用推导出的根目录，但 Bink 的底层 `sys_fs` 仍从 `.` 查找。Android 入口现同步 `PS3_VFS_ROOT`，日志已确认打开 `eahd.bik`。

已经观察并操作：启动影片、标题画面、虚拟 Start/× 确认、首次存档创建与重新读取、主菜单、剧情暂停/恢复、教学跳过、首关 `softwarehack/hack_1_1.hack` 加载。

截图：[启动器](../artifacts/android-touch-20261114/launcher-preview.jpg)、[主菜单与 FPS](../artifacts/android-touch-20261114/hud-preview.jpg)、[首关加载](../artifacts/android-touch-20261114/gameplay-preview.jpg)。

虚拟手柄含方向、△○×□、L1/R1、Select/Start。方向同时输出左摇杆轴；短点按锁存到游戏读取有效报告；取消触摸或失焦时释放。多点指针分别跟踪。

游戏内转储和启动器的系统文件导出均已实测，ZIP 解压与 CRC 校验通过。

## 性能状态

最初的 Debug APK 中 RSX、SPU 解释器和调度代码未优化。现为运行库/调度 O2、静态 PPU O1、静态 SPU O2，保持浮点及别名语义选项。

相近的启动影片阶段，旧版约 6 FPS，O2 版逐秒采样约 18–23 FPS；主菜单约 19–22 FPS。**不是关卡性能数据。** 首关原先出现数秒一帧，尚未通过流畅游玩验收。

后续修复：Vulkan draw batching；交换链方向修正；避免旋转导致每帧重建；16:9 居中显示；关闭逐任务/逐等待的高频日志；心跳每两秒且不再触发 GPU 回读；常规呈现仅回读中心像素，显式 PPM 转储才回读完整图像；持久 SPIR-V 缓存；补充 image-202 原生入口及带字节校验的 image-2 动态内核；在精确 image-202 表项命中而线程缓存误回退时，增加一次直接查表回 native。HUD 在采样窗口没有新的 guest present 时显示“无新画面”，不把静止窗口误解释成可用帧率。

原生入口 `0x36498` 在平板上通过了现有真实状态回放：编译路径和参考路径均与捕获的返回状态比较，128 GPR、256 KiB LS 和控制字段字节差异均为 0。`0x36E58` 的这份捕获涉及未捕获的 DMA，两条路径均由 fixture 拒绝继续，不能宣称该回放通过。

最新包还在 SDL 的恢复事件中重建 Android Vulkan surface，以适应 Java Surface/ANativeWindow 被系统替换；该恢复路径尚待最终设备复测。

本轮后期，ADB 活动日志显示另一应用 `org.dswii.extraction.debug` 打开 `OPEN_DOCUMENT`，平板随后也切到浏览器。受影响的后台 FPS 不用于验收。设备空闲后仍需进行首关前台稳定采样、方向/暂停交互和切后台恢复验证。

三玩法显示 QA 已新增隔离存档流程：`scripts/android-stage-save.py` 会先备份当前平板存档，再临时回灌 Trace Route、System Override 或 Hardware Crack 测试档。Trace Route 已确认打开 `softwarehack/hack_1_4.hack`，等待资源完成后中央节点/轨道/激光显示；其与 PC 参照截图的外框材质颜色仍存在差异，必须用同一存档、同一 hack、同一 1280×720 帧继续对照，当前不宣称三玩法显示验收完成。

本次 QA 已把原平板存档备份到 `artifacts/android-touch-20261114/tablet-save-before-three-game-qa/` 并恢复，恢复后的 `PROFILE.DAT` SHA-256 为 `16C24A2F02C00F1FD6A45266B77D91B592510B74138F6894ADF636CD8671B932`。Trace Route 平板帧与 PC `tr-later-hack14-playing-20261102-end.jpg` 的布局相近，但颜色/外框材质明显不同；Hardware Crack 在默认 park grace 5 秒后能持续显示完整棋盘、约 2–3 FPS，但仍有明显粉色材质覆盖；System Override 在等待转场结束后显示完整。关闭 batching、A8R8G8B8 remap 对照均未恢复颜色，实验未进入候选。

## 数据与构建

APK 不含游戏资源。平板已放置原工程数据：

`/data/user/0/com.hleig.dsignition/files/NPUB30269/PS3_GAME/USRDIR/EBOOT.elf`

`PS3_GAME` 包含 `PARAM.SFO`、`ICON0.PNG` 与原 `USRDIR`。原固件 `flashATRAC.pic` 位于 `files/NPUB30269/dev_flash/sys/external/`，已观察到加载与动态 SPU 代码执行。

存档：`files/NPUB30269/gamedata/dev_hdd0/home/00000001/savedata/NPUB30269-SAVEDATA/`。日志包：`files/logs/`。使用 `adb install -r` 保留数据。

构建：`android-app/gradlew.bat :app:assembleDebug --no-daemon`，NDK 27、SDK 35、Gradle 8.11.1、AGP 8.10.1。CMake 只构建应用/SDL2，使用本地 shaderc/glslang。

动态内核快照 `artifacts/spu-image2-softwarehack-20261107.ls.bin`，SHA-256 `35988326ADB6E2F5B1B4FCCEFEF955C4DA1C251056E48DAFDFBE5D33D89E7FDC`。生成器检查快照和代码身份，执行时逐字节检查代码，不匹配则走原解释路径。

交换链方向参考：[Khronos transform 定义](https://docs.vulkan.org/refpages/latest/refpages/source/VkSwapchainCreateInfoKHR.html)。




