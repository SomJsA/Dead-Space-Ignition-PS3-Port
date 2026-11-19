# Android ARM64 专用重编译路线（2026-11-14）

## 结论

可以为 Dead Space Ignition 做只面向本游戏的 ARM64 AOT 构建，且同一套 lifted C/IR 可以同时生成 Android ARM64 和 PC x64。不能把 PS3 PPU/SPU 指令按字节直接改成 ARM64；必须保留 guest 语义层（寄存器、128-bit SPU 向量、DMA、内存序和同步），再把已确认的热点块编译为宿主函数。

当前工程已经具备这条路线的基础：静态 lifted PPU/SPU 源码随 APK 以 ARM64 原生代码编译；SPU 动态加载区保留解释器回退；image-2 有一个经过字节校验的动态 kernel AOT 入口，Android 启动时使用 `DSIGN_DYNAMIC_KERNEL=2`。未命中的动态入口仍会进入 `spu_interp_run_until`。

## 当前证据

- Android ARM64 性能采样（960x540 探针，运行时 profile 采样）显示热点集中在 `rsx_texture_decode`、`eng_depth_row_to_guest`、`mfc_for`/`spu_mfc_atomic`，说明单纯降低输出分辨率不能解决全部卡顿，CPU 转译/DMA/深度回写路径必须一起优化。
- `rsx_draw_engine up (960x540)` 已被运行日志确认；guest 仍由 `cellVideoOut` 报告 1280x720，证明可以把 guest 显示语义与 Android host offscreen target 分开。
- profile 采样结果保留在平板应用 runtime log；本轮没有把 profile 开关写入发布候选包。

## AOT 分层

1. **静态 PPU**：保留现有 lift，Android 用 Clang ARM64，PC 用 x64；优先对 PPU 热点做 O2/O3、LTO 和 PGO。
2. **静态 SPU**：继续使用已生成的 SPU C 函数；NEON/x64 SIMD helper 共享同一语义测试，避免为两种宿主维护两份算法。
3. **动态 SPU**：从 Hardware Crack 的 runtime image/overlay 记录入口、代码签名、返回点和 DMA 依赖；对稳定热点生成 guarded AOT 函数，入口前验证代码签名，失配时退回解释器。
4. **运行时边界**：保留 DMA、MFC、事件、锁线原子和自修改代码检查；只把纯计算块 AOT 化，不能绕过同步语义。
5. **双宿主产物**：AOT 生成器输出宿主无关的 lifted C/IR，Android 交给 clang `aarch64`，PC 交给 clang-cl/x64；差异只放在 NEON/AVX2 helper 和线程/窗口层。

## 已进入候选的低风险优化

Android 启动路径现在固定启用 `SPU_MFC_LOOKUP_CACHE=1` 与 `SPU_INTERP_DECODE_CACHE=1`。前者避免每次 MFC channel access 进入共享锁查找，后者保留 live word/PC 校验但复用解释结果。两者都是架构中立策略，后续会以三款游戏的 1% low FPS 和图像哈希复测。

## 验收门

- Trace Route、System Override、Hardware Crack：同一测试存档、同一 16:9 内部目标，Android 连续观察 60 秒平均/1% low 均不低于 30 FPS。
- 材质/颜色问题必须通过 Android/PC 同帧对比；降低分辨率不能掩盖错误。
- AOT 入口必须有代码签名失配回退证据；任何动态覆盖或 DMA 顺序错误都回到解释器并记录。
- Android 与 PC 均保留启动器、FPS、runtime.log、哈希和可复测清单。
## 当前性能探针包

`artifacts/android-touch-20261114/DeadSpaceIgnition-perf960-aot-probe.apk`（SHA-256 `0F99F6324BF8820D290A63C2628EBD96E0634B2CDBB0522FC11B7C5A81AE71F9`）使用 960x540 host offscreen target，并在编译期固定 `SPU_INTERP_DECODE_CACHE_FORCE=1`、`SPU_MFC_LOOKUP_CACHE_FORCE=1`；对应清单见 `artifacts/android-touch-20261114/perf960-candidate.json`。这只是性能探针，尚未替换 1280x720 发布候选。

## 2026-11-14 Vulkan 深度别名优化

Vulkan engine 已补上 `depth_as_color`：A8R8G8B8/DEPTH16 深度别名现在直接从 GPU depth readback 转成宿主纹理，绕过“写 guest 深度 → 再 hash/decode/upload”的旧路径；纹理 view 也支持从 texture handle 建立 crossbar view。当前运行日志在同一场景中不再出现 `depth guest fallback`，但 Hardware Crack 60 秒/30 FPS 以及材质一致性仍需专门存档复测。

## 2026-11-15 640x360 对照与 SMC 微步定位

`DeadSpaceIgnition-perf640-aot-probe.apk`（SHA-256 `BBAEFD4B38F944ED8F00D01C959C2B1F0C3BC51C5BAFE2207910CB776C063A17`）确认了 640x360 host target；guest 仍报告 1280x720。标题/菜单仍约 15–18 FPS，Hardware Crack 棋盘约 1 FPS，和 960x540 没有实质提升，因此当前平板瓶颈是 SPU 运行时、FIFO/同步和纹理/材质状态，不是像素填充。640x360 只作为对照包，不能作为发布分辨率。

Hardware Crack 的运行日志确认棋盘走 `surface ... 1280x720 fmt 3` 与 64x64 纹理面，未出现 `depth guest fallback`；画面仍有粉色覆盖，说明 `depth_as_color` 不是该材质错误的充分修复。SMC 微解释器随后加入了 RI10 compare、`gbb`、`lqx/stqx`、`clz`、`fsmbi` 的架构中立语义，但棋盘仍约 1 FPS，新增包只保留为实验记录，不晋升候选。

Android CMake 现在以 `DSIGN_ANDROID_RENDER_TARGET=960x540` 为默认探针；用 `-DDSIGN_ANDROID_RENDER_TARGET=640x360` 可重跑低分辨率对照，`1280x720` 可恢复原始 host target。ARM64 与 x64 共享这些 lifted C/IR 和 SMC 语义修补，差异仍只在宿主 SIMD/线程/窗口层。

## 2026-11-15 CUBE surface alias correctness修复

已定位并修复 Vulkan E2 的粉色材质根因：Hardware Crack / Trace Route 的 unit 15 使用 CUBE 纹理，原实现把连续的六个 64x64 guest render targets 当成单个 2D view，导致 CUBE descriptor 落到 1x1 magenta dummy。draw engine 现在收集连续 guest surface 的六个 face，Vulkan 创建 cube-compatible image 并按 face 复制，再建立 remap view；VIEW 也保留 cube 元数据。

Redmi Pad Pro 实测：Hardware Crack 棋盘粉色覆盖消失，Trace Route 外框可见且不再走同一粉色 fallback；最终显示探针 `DeadSpaceIgnition-perf960-cube-final-clean.apk` SHA256 `D45E0B149DF589EA887040B910BB69979849FE493BF829C7551ADC813007CE69`。当前 GPU/同步 draw 路径仍约 1 FPS，30 FPS 和 PC/Android 同帧一致性尚未通过，目标保持 active。
