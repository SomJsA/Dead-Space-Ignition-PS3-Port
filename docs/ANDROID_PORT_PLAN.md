# Android 平板移植路径与验收目标

## 工程路径

| 层 | 目录 | 作用 |
|---|---|---|
| Android 壳 | `android-app/` | Gradle、Manifest、LauncherActivity、游戏 Activity、虚拟触摸板、FPS 与日志导出 |
| 游戏入口 | `port/ds-ignition/main.cpp` | Android 环境、VFS、Vulkan、SPU/PPU 启动参数 |
| 游戏本体 | `port/ds-ignition/recompiled/`、`port/ds-ignition/stubs.cpp` | 生成的 PPU 与 HLE 支撑 |
| SPU | `port/ds-ignition/spu/lifted/` | 静态镜像、任务模块、image-202 补充入口注册 |
| 通用运行库 | `tools/ps3recomp/runtime/` | PPU/SPU、文件系统、线程、解释器和动态内核运行时 |
| Vulkan/SDL | `tools/ps3recomp/libs/video/`、`third_party/SDL2/` | RSX Vulkan 后端、绘制引擎、SDL Android surface |
| Android 诊断 | `port/ds-ignition/android_profile.cpp`、`android-app/.../RuntimeLogs.java` | 可选原生热点采样、FPS CSV、runtime.log、UID logcat ZIP |
| 构建产物 | `artifacts/android-touch-20261114/` | APK、构建日志、设备截图、日志包和验收记录 |

APK 不内置游戏资源。设备私有数据根为：

`/data/user/0/com.hleig.dsignition/files/NPUB30269/`

其中 `PS3_GAME/USRDIR/EBOOT.elf` 是启动参数，`dev_flash/sys/external/flashATRAC.pic` 是音频固件，`gamedata/dev_hdd0/home/00000001/savedata/NPUB30269-SAVEDATA/` 是存档。安装升级使用 `adb install -r`，不覆盖存档。

## 三款 Android 显示目标

首阶段固定逻辑分辨率 1280×720、1×，平板只负责 16:9 居中显示。三款目标分别是：

1. **Trace Route**：`softwarehack/hack_*.hack`，首测 `hack_1_1.hack`。
2. **System Override**：`packetattack/hack_*.tur`，首测 `hack_1_2.tur`。
3. **Hardware Crack**：`hardwarecrack/hack_*.crack`，首测 `hack_1_3.crack`。

每款先完成四项显示门槛：进入对应资源后有完整棋盘/赛道/单位画面；无黑屏、粉色覆盖、黑块、横向旋转、错位或缺失中央内容；暂停后恢复仍能显示；日志能记录对应资源路径。门槛通过后再测虚拟输入和帧率，最后才做性能优化。当前 Trace Route 和 System Override 已能出内容，Trace 有颜色差异，Hardware Crack 仍有明显粉色/黑块，因此总门槛未通过。

## 当前目标顺序

1. 保存并可恢复平板当前存档，使用隔离测试存档依次启动三款玩法。
2. 逐款采集小尺寸截图、`runtime.log` 和前台 `fps.csv`，记录资源路径与显示结果。
3. 修复任何显示错误后，再做输入/暂停/前后台恢复回归。
4. 以实际关卡数据定位 Vulkan 深度回读、SPU 解释执行和绘制提交热点；不把启动影片或菜单帧率当作玩法性能。
5. 最终 APK、SHA-256、设备记录和日志包统一放在 `artifacts/android-touch-20261114/`。

验收记录只写真实设备结果；PC 端三款 4K 性能数据不能替代 Android 平板验收。
