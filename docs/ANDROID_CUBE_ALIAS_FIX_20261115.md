# Android CUBE surface alias 修复记录（2026-11-15）

本轮把 Hardware Crack / Trace Route 的粉色材质问题收敛到 Vulkan E2 的 CUBE 采样路径：

- guest unit 15 使用 fmt=0xA5、64x64、cube=1，但之前绑定的是 2D render-target view，导致 CUBE descriptor 类型不匹配并采样 1x1 magenta dummy。
- Vulkan VIEW 现在保留 cube 元数据。
- draw engine 会从连续 guest surface 中收集六个 face handle。
- Vulkan 创建 cube-compatible image，并按六个 face 复制对应 2D surface，再用正确 remap 建立 CUBE view。
- 静态 alias 在进程内缓存，避免每个 draw 重复六面复制。

## 设备验证

设备：Redmi Pad Pro 2405CRPFDC，Android 14/API34，Adreno 610，arm64-v8a。

- Hardware Crack：棋盘由粉色覆盖变为真实灰色/青色棋盘，六面 alias 日志显示 faces=6；当前同步 draw 路径仍约 1 FPS。
- Trace Route：同一修复包可进入 Trace Route 界面，外框不再出现原先的粉色覆盖；完整 PC/Android 同帧哈希仍未完成。
- 960x540 host / 1280x720 guest 保持 16:9，640x360 对照没有带来 FPS 提升。

最终显示探针：

- APK：artifacts/android-touch-20261114/DeadSpaceIgnition-perf960-arm64-final.apk
- SHA256：BCF34762C9446C21717E1C123EE485566B0D59A080E64D2DA3C49B4A8681853F
- 清单：artifacts/android-touch-20261114/cube-final-candidate.json

当前仍不是发布候选：Hardware Crack 约 1 FPS，稳定 30 FPS 与 Android/PC 同帧一致性尚未通过。640x360 对照实测约 15–18 FPS，与 960x540 基本同级，不能靠继续降分辨率解决。最终包改为 RelWithDebInfo（`-O2 -g -DNDEBUG`），并把 guest 1280x720 的主色彩/深度 target 真正缩放到 host 960x540；这两项没有把 Hardware Crack 推到 30 FPS。平板已停在 Launcher，原始 PROFILE.DAT SHA256 16c24a2f02c00f1fd6a45266b77d91b592510b74138f6894adf636cd8671b932 已恢复。

同尺寸截图的简单颜色审计显示，Hardware Crack 预修复样本的粉色比例约 38.0%（高红/蓝、低绿像素），修复后为 0.0%；这是材质 fallback 消失的证据，不等同于完整像素级 PC 等价。


