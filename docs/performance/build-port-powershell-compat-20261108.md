# 构建脚本兼容性修复（2026-11-08）

`scripts/build-port.ps1` 的 AVX2、AVX-512、VBMI、SSSE3 检测改为反射探测。Windows PowerShell 5.1 缺少 `System.Runtime.Intrinsics.X86.*` 类型时，脚本会发出警告并继续交给 CMake/clang 验证；支持这些类型的 CLR 仍保留运行时拒绝不兼容 CPU 的检查。

验证：Windows PowerShell 5.1 下使用 `-SpuAvx2 -RsxVertexSimd -GuestObjectsOnly` 完成配置和目标编译，退出码为 0。没有启动游戏，也没有改变当前私有候选二进制身份。
