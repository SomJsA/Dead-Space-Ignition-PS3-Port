# 测量启动链兼容性修复（2026-11-08）

当前机器占用较高，本轮没有进行新旧 A/B，也没有把失败的单轮启动当作性能证据。

`scripts/native-pad-io.ps1` 原先调用 .NET Framework 不支持的三参数 `File.Move` 重载，Windows PowerShell 5.1 会在真实 Gameplay 诊断开始前失败。现在改为已有目标使用 `Move-Item -Force`，首次发布使用两参数 `File.Move`，保留文件被读取时的重试逻辑。

验证：PowerShell 5.1 解析通过，临时报告的首次发布和覆盖发布均通过。该修复只恢复测量链可运行性，不改变游戏逻辑、渲染路径或性能结论。
