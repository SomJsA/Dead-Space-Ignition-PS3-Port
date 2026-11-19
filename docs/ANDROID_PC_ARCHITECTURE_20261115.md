# ARM64 / AMD64 架构验收记录（2026-11-15）

本项目的目标架构已经可以明确分开：Android 平板走原生 `arm64-v8a`，PC 走原生 Windows AMD64；两端不依赖 ARM→x86 或 x86→ARM 的运行时转译。

## 证据

- Android 候选包：`artifacts/android-touch-20261114/DeadSpaceIgnition-perf960-arm64-final.apk`
  - SHA-256：`BCF34762C9446C21717E1C123EE485566B0D59A080E64D2DA3C49B4A8681853F`
  - APK 内 native 库仅有 `lib/arm64-v8a/`：`libmain.so`、`libSDL2.so`、`libc++_shared.so`
  - Redmi Pad Pro 的 `ro.product.cpu.abilist` 包含 `arm64-v8a`，因此直接加载 ARM64 native 库。
- PC 候选包：`artifacts/pc-test-candidate-20261114/IgnitionLauncher.exe`
  - SHA-256：`0C4607B959E7B93131706E5B7DEEBB4576A676AEE2437EB3245D006E18C264C9`
  - PE COFF Machine=`0x8664`，即 AMD64/x86-64。

## 结论

ARM64 端已经证明“原生架构构建、正常加载、启动器可运行”这条链路可行；因此 AMD64 端复用同一套 guest/runtime/渲染代码有较大希望，PC 候选也已经是原生 AMD64。剩余风险集中在 Vulkan/Adreno 与 Windows 图形后端的渲染差异，以及 Hardware Crack 的 GPU fence 工作量，属于渲染路径性能问题，不是架构转译问题。

当前状态仍是测试候选包：Trace Route 与 Hardware Crack 的显示/性能门槛尚未全部通过，稳定 30 FPS 不能宣称完成。这里的 AMD64 指 Windows PC 端；Android APK 当前只打包 arm64-v8a，没有把 Android x86_64 当作目标。


