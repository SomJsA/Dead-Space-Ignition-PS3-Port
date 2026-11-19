# Android ARM64 640x360 对照记录（2026-11-15）

设备：Redmi Pad Pro 2405CRPFDC，Android 14/API 34，arm64-v8a，Adreno 610。guest 显示语义保持 1280x720，Vulkan host offscreen target 改为 640x360。

## 结果

- 标题/菜单与进入场景：约 15–18 FPS；640x360 没有把负载推到稳定 30 FPS。
- 与已测的 960x540 对比，640x360 的 FPS 基本同级，像素量不是当前主瓶颈。
- 640x360 ARM64 包已实机安装并运行到开场、主菜单和实际游戏场景；输出仍为平板的 1920x1200，16:9 内容保持正常。
- CUBE 六面材质别名路径在同一候选源中生效，Hardware Crack/Trace Route 之前的粉色覆盖已消失；材质正确性优先于继续降低分辨率。
- 当前剩余瓶颈集中在 SPU/绘制提交/同步路径；仅改内部渲染尺寸无法达到 30 FPS。

## 包

- 本次 640x360 对照：`artifacts/android-touch-20261114/DeadSpaceIgnition-perf640-cube-probe.apk`
  SHA256 `2151D3352D5754F756856FC7AB47B4A18539A48BCEB5EFA751E627E7696B0D23`
- CMake 默认探针仍为 `DSIGN_ANDROID_RENDER_TARGET=960x540`；640x360 通过同名 cache 变量选择。

640x360 仅用于分辨率对照，不替换 960x540 材质修复候选。

设备收尾：LauncherActivity 前台，原始 PROFILE.DAT SHA256 `16c24a2f02c00f1fd6a45266b77d91b592510b74138f6894adf636cd8671b932` 已恢复。

