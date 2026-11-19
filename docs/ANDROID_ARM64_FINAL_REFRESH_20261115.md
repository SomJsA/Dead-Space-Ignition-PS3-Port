# Final ARM64 package refresh (2026-11-15)

最终 RelWithDebInfo ARM64 APK 已重新构建，保留 CUBE 六面材质修复、960x540 host target、启动器、FPS/日志导出和默认动态深度正确性路径。

- APK：`artifacts/android-touch-20261114/DeadSpaceIgnition-perf960-arm64-final.apk`
- SHA-256：`BCF34762C9446C21717E1C123EE485566B0D59A080E64D2DA3C49B4A8681853F`
- 签名：本机 debug keystore，仅用于私有 ADB 复测
- 设备：已安装并停在 `.LauncherActivity`

本轮计数诊断确认真实 Hardware Crack 约 550–580 draws/frame、11 passes；动态深度正确性路径约 6 次深度转换/frame，GPU fence 仍是主瓶颈。静态深度缓存、draw barrier off、640x360、完整/粗粒度帧缓存均未达到稳定 30 FPS，均未进入默认候选。默认包仍不能宣称三款游戏稳定 30 FPS 或 PC/Android 同帧一致。
