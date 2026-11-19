# clang-cl 优化配置审计（2026-11-13）

构建 runtime 时看到 `argument unused during compilation: '-O3'`。经实际 driver/cc1 审计，**不能据此推断现有预览未优化**：本机 clang-cl 23 的 CL `/O2` 本身已经选择 LLVM O3。

| 调用参数 | 实际 cc1 | 结果 |
| --- | --- | --- |
| `/O2` | `-O3` | 当前优化构建已有 |
| `/O2 -O3` | `-O3` | 裸 `-O3` 警告为 unused |
| `/O2 /clang:-O3` | `-O3` | 明确传入 LLVM 参数 |
| `/Od -O3` | `-O0` | Debug 优化选项未生效 |
| `/Od /clang:-O3` | `-O3` | 修正后的 Debug |
| `/O2 -O1` | `-Os` | CL 小体积语义 |
| `/O2 /clang:-O1` | `-O1` | LLVM O1，另一项策略 |

仅修改 `port/ds-ignition/CMakeLists.txt` 中 `PORT_PERF_O3`：Clang+MSVC frontend 使用 `/clang:-O3`，GNU/其他 Clang 保留 `-O3`，MSVC 保留 `/O2`。PPU 的 `-O1`、profile/runtime 其他选项都没有改；不能把另一优化语义混入这次修正。

12 个 driver case 保留在 `artifacts/performance-research/optimization-driver-audit-20261113-02/driver`。完整 RelWithDebInfo 参数 `/O2 /Ob1 -O2 -O3` 与改为 `/clang:-O3` 的 **整个 cc1 argv 完全一致**。01 的检查器原先把 CL `/O2` 错当 LLVM O2，检查失败；反证、原始输出和说明已保留。

另外从实际 port CMake 配置、提取真实 Ninja 命令并编译新 executor C object：`runtime-optimization-config-20261113-01/configs` 中 Debug ON=O3、Debug OFF=O0、RelWithDebInfo ON=O3，三组都成功。每组有 configure/driver/compile 原始输出、argv、CMake cache 和 object SHA256，没有链接游戏。

这证明请求的编译配置能正确生效，**不是当前预览的 FPS 改善证据**。本轮没有修改已冻结 EXE 或正式选择，也没有趁机改变 PPU 优化策略。
