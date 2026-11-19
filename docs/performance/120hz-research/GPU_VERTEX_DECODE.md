# GPU 顶点解码：第一阶段格式 oracle

日期：2026-11-12。状态：**正确性通过，游戏接入和性能待验证**。

最新扩展迭代为 **04**：657,409 个输入 / 2,629,636 个分量，零位差异、零输出哨兵改写、零调试层错误。
该扩展明确覆盖只包含一个有效输入的最后线程组，以及末尾舍入模式切换。
以下先保留 03 的初次通过证据，再记录边界扩展；历史包不覆盖。

本阶段验证能否把 RSX 属性格式转换搬到 GPU，并逐位保持当前 CPU `rsx_fetch_attrib` 的行为。
它没有替换游戏渲染器，不以独立计算测试的完成速度推断游戏 FPS。

## 已完成的证据

独立 D3D12 compute 程序在实际硬件适配器上完成：

- 657,408 个输入、2,629,632 个 32 位输出分量，**0 个位差异**。
- 四种 CPU 舍入模式：最近偶数、向下、向上、向零。
- 穷举所有 half 编码，包括现有 CPU 路径对 subnormal 的带符号零处理、Inf/NaN payload。
- 穷举 signed16 范围，覆盖 S1 归一化与 S32K；覆盖 UB/UB256、CMP 极值与随机数据、float/未知格式回退。
- 验证禁用属性、0..7 分量数、缺省分量及含特殊浮点位的寄存器默认值。
- NVIDIA 硬件（vendor `10de`、device `2685`），非 WARP；D3D12 debug layer 开启，0 个错误。

归一化转换采用小整数精确除法与显式舍入，以避免 GPU reciprocal-multiply/FTZ 与 CPU 除法之间的位差。
half 按现有 CPU 位规则转换，不能直接用 `f16tof32` 替代现有 subnormal 语义。
这些证据证明的是与**当前移植 CPU 参考实现**等价，不是独立证明所有格式与真实 PS3 硬件完全一致。

## 实验包

- 父迭代 `gpu-decode-format-oracle-20261112-01`：编译/链接参数问题，失败输出保留。
- 父迭代 `gpu-decode-format-oracle-20261112-02`：SM5 的 vector l-value 不能配合动态 loop，失败输出保留。
- 通过迭代 `gpu-decode-format-oracle-20261112-03`：固定四分量循环加谓词后逐位通过。
- 边界迭代 `gpu-decode-format-oracle-20261112-04`：输出前 256 字节、后 1024 字节哨兵保持 `0xa5`；
  末尾 63 个无效线程未越界写入。保存了完整带哨兵输出供复核。

目录：`artifacts/performance-research/gpu-decode-format-oracle-20261112-03/`。

包内保留主仓库/SDK HEAD 与完整已跟踪差异、显式选定的未跟踪源码、编译命令和版本、原始 stdout/stderr、
运行期间 CPU 计数、编译后的 DXBC、全部原始输入/CPU 期望/GPU 输出，以及各文件哈希。
`candidate/` 另外冻结 EXE/PDB；EXE SHA-256 为
`c0024243998b5ca72a22369d61036f75f4c18428552b9eedc21a4274cb484f89`。

机器可读通过结果位于 `oracle-hardware/report.json`；原始运行结果位于 `runs/hardware-format-oracle/result.json`。
每次失败和撤回原因写入对应目录的 `decision.json`。主机计数不足以建立稳定性能窗口，因此没有速度结论。

最新 04 的目录为 `artifacts/performance-research/gpu-decode-format-oracle-20261112-04/`；
冻结 EXE SHA-256 为 `92473458b28e5fa912bc56d8e335a174043dcd1331dd1adca441a76c5c1b630c`。
`oracle-hardware/report.json` 保存所有原始输入、参考值、GPU 输出、哨兵及 DXBC 的哈希。
命令期间的 CPU busy 平均约 25.4%，范围约 18.6%–32.1%，不将本次运行视为稳定 A/B 窗口。

第一版记录器的 `wall_seconds` 包含事后的源码快照开销；03 及其父包保留该原始字段，不能把它当作纯 GPU/命令耗时。
后续记录器已将该计时限制为命令启动、等待和计数器收尾，明确排除事后归档与哈希计算。

## 接入之前的下一道边界

当前测试采用每属性 48 字节独立 case，只适合 correctness oracle。**不能直接把此测试布局放进游戏当作优化**。
下一阶段需要：

1. draw 级描述符与紧凑原始顶点数据分离，避免为每个顶点重复上传默认值和元数据。
2. 证明 MAIN/LOCAL 地址解析、频率 divide/modulo、inline 边界、guest 写入可见性与缓冲寿命。
3. 以批次聚合 compute 工作，避免每个小 draw 都新增 dispatch/barrier；保持 FIFO、flip、fence 次序。
4. 先输出与现有 256-byte VPSlot 完全相同的顶点，再考虑按 shader 输入压缩布局。
5. 对真实 draw 捕获进行 CPU/GPU 差分；不支持的映射、跨度或格式走现有 CPU 回退。
6. 正确性通过后再择机做相邻 A/B，未测得可比收益前保持独立实验开关。

默认可玩预览、正式包和玩家存档均不因本阶段改变。

## 下一阶段数据布局约束

下一阶段把默认寄存器/格式/stride/frequency 放在 draw 级，把紧凑源数据和唯一索引单独上传；
先保持现有 256-byte VPSlot 输出，以复用已经验证过的图形 shader/PSO 路径。
每个小 draw 单独 dispatch/barrier 可能抵消 CPU 收益，必须研究按提交批次聚合 GPU 转换。

源跨度过大、32 位地址运算溢出、MAIN IO 页不连续、inline 范围不足或不支持的格式必须明确走 CPU 回退。
不能把 CPU 参考的逐顶点 guest 读取无条件替换成延迟 GPU 读取：需要在同一 draw 语义边界保存原始字节，
证明缓冲区所有权和 guest 写入可见性，并用真实 draw 捕获对照。研究过程中首先实现独立 packet oracle，
不能绕过这些边界直接切换可玩入口。

2026-11-13 已完成合成 draw packet 的 CPU/GPU 差分和负例检查，见
[draw packet 阶段报告](GPU_VERTEX_PACKET.md)。真实 guest 同步和游戏接入仍未验证。
