# Android 移植首轮实测（2026-11-13）

结论：当前工程存在可复用的 ARM64/POSIX/Vulkan 基础，已经在 ADB 设备上运行原生探针与现有 NEON 正确性测试。尚未生成游戏 APK，也没有运行游戏本体；本轮不提供 Android 帧率或 4K120 可行性承诺。

## 设备实测

| 项目 | ADB / 原生探针结果 |
|---|---|
| 型号 / 连接 | Xiaomi 2405CRPFDC，序列号 dc6ffe9，ADB 授权正常 |
| 系统 | Android 14，API 34，V816.0.17.0.UNSCNXM，安全补丁 2024-11-01 |
| SoC / GPU | ro.soc.model=SM6225；Vulkan/GLES 均报告 Adreno 610 |
| ABI | arm64-v8a、armeabi-v7a、armeabi；本轮实际编译并运行 ARM64 ELF |
| 内存 | MemTotal=5,833,372 KiB，约 5.56 GiB；瞬时可用量不是游戏内存预算 |
| 屏幕 | 1200×1920；SurfaceFlinger 当前 90 Hz，列出的最高模式为 90 Hz |
| 图形 | GLES 3.2；pm 声明 Vulkan 1.1，实际物理设备报告 Vulkan 1.1.128 |
| Vulkan 能力 | BC / ETC2 / ASTC 支持；shaderInt64=0、shaderFloat64=0，storage buffer 上限 128 MiB |
| 页大小 / 存储 | 4096 字节；/data 探查时可用约 52 GiB |

ro.product.marketname 返回 Redmi Pad Pro，但这里只采用实际型号、SoC、驱动和显示模式作能力判断，不套用产品名称对应的网上规格。

## 已完成的原生验证

复用本机已安装 NDK r29（29.0.14206865），工具链路径为 `E:/CodexBuilds/DSWII-XR-20261102/android-sdk/ndk/29.0.14206865`。目标 `aarch64-linux-android26`。只写入 `/data/local/tmp/dsign-platform-probe-*` 的本轮探针文件，没有安装 APK或启动其他游戏。

1. 真实 ARM64 进程成功 `mmap(MAP_NORESERVE)` 4,295,032,832 字节，与 main.cpp 的 `0x100010000` arena 一致。对 0、0x10000、0x1fffffff、0xe0000000、0xffffffff、0x10000ffff 六处做初始零值和写入读取校验，再解除映射。只触碰少量页，不等于消耗或验证了 4 GiB 物理内存。
2. 实际创建 Vulkan instance/device/graphics queue，执行 4096 字节 `vkCmdFillBuffer`，设置 transfer→host 内存屏障，等待 fence，逐字校验 1024 个 32 位值全部正确。这验证基础提交和回读，不覆盖 shader、swapchain、RSX 或游戏画面。
3. 将当前 SDK 原样的 `test_spu_int_neon.c` 编译到 ARM64 并通过 ADB 执行：200,000 组 × 27 ops、800,000 组 × 60 per-lane ops 两个现有测试阶段通过。
4. 原样执行 `test_spu_float_neon.c`：4,000,000 随机、2,000,000 边界、2,000,000 零操作数用例及测试内附加检查通过。参考是同一头文件的 scalar helper，不是独立 PS3 硬件 oracle；不涵盖所有 FP 环境、lifted geometry、SPURS、线程及游戏行为。测试附带的微基准输出原样保留，不用它推算游戏收益。

证据：[最终平台与 NEON 报告](../artifacts/android-port-probe-20261113-03/report.json)、同目录 commands.json / 原始 stdout / stderr / vkjson。01、02 的失败和中间结果保留。

## 已修复的入口障碍

`port/ds-ignition/main.cpp` 的速度控制线程无条件引用 Windows 前台窗口和 F6/F7 API，Android 编译报三个错误。现在仅 Windows 编译热键块，POSIX 保留已有 speed file 控制，并修正 GetLastError 的 printf 参数类型。

同一入口原先只有 Windows D3D12、Apple Metal、其他平台 null 三个分支，忽略 `PS3RECOMP_RSX_VULKAN`。新增显式 Vulkan 分支，避免未来打开构建选项却仍走无窗口软件后端。

验证：实际 NDK 分别编译 null / Vulkan 两个 ARM64 main 对象，通过 llvm-nm 验证 Vulkan 对象引用 `rsx_vulkan_backend_init/present/pump_messages`，没有引用 null init；Windows clang-cl `/Zs` 同样通过。完整游戏尚未链接。证据：[入口预检报告](../artifacts/android-entry-preflight-20261113-01/report.json)。已交付 Windows v3 仍使用冻结 r19 原 EXE，没有把这些源码修改伪称为已交付的二进制变更。

## 完整游戏仍缺少的工作

| 层次 | 当前证据与缺口 |
|---|---|
| 构建依赖 | 使用真实 Android CMake 工具链配置游戏，当前第一处失败是 `SDL2 not found`。需构建 Android ARM64 SDL2，并提供目标架构的 CMake package；guest shader 路径还需目标架构 glslang，不能误用宿主 Windows 库。 |
| 应用入口 | 目前目标是普通可执行文件，尚无 APK / Activity / JNI / SDL_main 接入。需要处理主线程、Surface 生命周期、暂停恢复、横屏、返回键和资源路径。 |
| 图形 | SDK Vulkan 后端使用 SDL Vulkan surface，可作为基础；源码每次 clear/draw/present 同步提交并等待，性能风险显著。guest programs 需启用并提供 HLSL→SPIR-V；仅固定功能回退不能当真实游戏画面验收。 |
| 游戏特有表现 | Windows D3D12 中的 Ignition 缩放、加载字体、电影直绘、字幕 cue、持久显示等必须逐项对照 Vulkan 实际表现。共享 RSX 支持不等于这些扩展已经适配。 |
| CPU/SPU | 现有 NEON helper 可用。AVX2/FMA、SSSE3、x86 RZ、FIFO kick wait 和 D3D12 compute 等 Windows 研究开关不能照抄。先用 ARM 可用路径，之后为几何、LS、动态音频 kernel 和严格 FP 行为建立真实 ARM oracle。 |
| 输入 / 音频 / 存档 | Android SDL 音频与手柄、触屏控件、资源导入及应用私有存档尚未集成或实测。PC PowerShell、盘符、DLL 和完整 Windows 启动包不可直接使用。 |

Android 官方定义 ARM64 为 `arm64-v8a`，提供 NEON；Android native 二进制使用 ELF，支持直接以 C/C++ 重编译现有可移植源码。[Android NDK ABI 文档](https://developer.android.com/ndk/guides/abis)。Vulkan 设备/API 与 NDK 构建环境只是起点，仍需应用及窗口集成。[Android Vulkan 入门](https://developer.android.com/ndk/guides/graphics/getting-started)。

## 建议的下一阶段

先补 Android SDL2 / glslang 与最小 APK 壳，完成真实游戏启动和菜单出图；再以内部 1280×720、1x 验证 HC / Trace Route / Software Override 三种玩法、输入、音频、存档和暂停恢复。功能成立后才测性能、持续负载和更高分辨率。当前设备显示模式最高 90 Hz；本轮没有 Android 游戏 FPS 数据，不能把 PC 4K120 目标或 helper 微基准迁移成手机端承诺。

复现探针：`python scripts/probe-android-port.py --ndk <NDK路径> --serial dc6ffe9 --out artifacts/<新的输出目录>`。输出必须为尚不存在的 artifacts 子目录，保留每次命令与失败。源码：[平台探针](../scripts/android-port-probe.c)、[运行脚本](../scripts/probe-android-port.py)。
