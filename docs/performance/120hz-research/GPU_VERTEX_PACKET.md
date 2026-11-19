# GPU 顶点 packet：draw 快照与完整 VPSlot 对照

日期：2026-11-13。状态：**合成数据正确性通过；尚未接入游戏，性能待验证**。

本阶段把前一阶段的单属性格式 oracle 扩展成 draw 级描述符、原始数据和独立索引。
目标是让 GPU 生成与当前 CPU 路径完全相同的 256-byte VPSlot，先保留既有 shader/PSO 消费格式。
测试不代表真实 4K 游戏 FPS，也没有证明实时 guest 写入与异步提交的同步语义。

## 数据与约束

新增实验库 `tools/ps3recomp/libs/video/rsx_vertex_packet.h/.c`，尚无 backend 调用点。

- 800 字节 little-endian draw 描述符：32 字节头、16 个默认 float4 位模式、16 个 32 字节属性描述。
- 独立有界 arena：先保存索引，再保存需要读取的源跨度和初始化的尾部 padding。
- MAIN/LOCAL/inline、frequency divide/modulo、缺省分量、未知类型的旧 float 回退均显式编码。
- 构建器无分配、GPU 调用或环境缓存；调用者明确传入舍入模式和 no-frequency 状态。
- 描述符、默认值、索引和源字节均拥有副本。调用结束后的源修改不改变 packet。
- 地址回绕、inline 有效起点但尾部不足、容量不足、无法证明物理连续的映射都返回失败，`magic` 保持零。
  失败的部分 arena 不能提交。回退不代表该 draw 无法由旧 CPU 绘制。
- 旧 CPU 是“先解析元素起点，再按物理指针连续读取分量”。把不连续 IO 页直接拼成逻辑区间会改变语义，
  所以 read callback 必须证明整个跨度物理连续；否则回退。inline 起点超出声明范围则沿用默认寄存器。
- 成功 packet 的 `raw_base` 可在合并进提交批次时重定位。GPU job 为 `(draw_id, vertex_ordinal)`，
  不包含指向 live VM 的地址。

GPU 消费器验证 header、索引、source span、频率参数与 job 范围；错误写入独立 bit mask，
不依赖 D3D12 调试层发现越界。属性循环有界为 16；SM5 无法承受展开后的代码体积，因此没有强制展开该循环。

## CPU 独立对照

`vertex-packet-cpu-20261113-02` 分别运行原始频率与真正 `VP_NOFREQ` 模式，各 4096 个 draw。
基准从原始 VM/state 调用未改动的 `rsx_fetch_vertex_masked`，再与拥有副本的 packet 消费结果比较。

| 模式 | 成功 packet | 顶点 | 32 位分量 | 位差异 | 拒绝地址回绕 / inline 尾部 |
|---|---:|---:|---:|---:|---:|
| 原始频率 | 4084 | 136802 | 8755328 | 0 | 0 / 12 |
| 禁用频率 | 3908 | 131000 | 8384000 | 0 | 176 / 12 |

还验证了精确容量边界、巨大 index count 拒绝、输入索引与输出 arena 别名、空 draw、
专门构造的不连续 MAIN IO 映射拒绝，以及 snapshot 后修改默认值/索引/源内存/映射的独立性。
不连续映射属于专门负例；不是上表随机 draw 中的普通成功案例。

CPU 第一版 `vertex-packet-cpu-20261113-01` 的第二次命令实际没有启用 nofreq，不能算双模式通过。
直接重放还发现 `SetEnvironmentVariable` 不能替代此路径所需的 CRT `_putenv_s/getenv` 更新。
已改成强类型 argv、严格命令行、实际模式回传校验和 CRT 环境设置。旧报告和失败重放保留，
其 `decision.json` 标为 `validation_incomplete`；不能把第一次的重复普通模式当作额外覆盖。

CPU 冻结 EXE：`9d196c49527122bae2f0827dcfe9160a1d029854b9257bd7124ad3aaabcc50bb`。

## 实际显卡对照

当前通过包：`artifacts/performance-research/gpu-vertex-packet-20261113-04/`。
NVIDIA 硬件 vendor `10de` / device `2685`，非 WARP，debug layer 开启。

| 模式 | 输入 draw | 可提交 packet | 顶点 | 32 位分量 | 原始 arena 字节 |
|---|---:|---:|---:|---:|---:|
| 原始频率 | 512 | 511 | 17527 | 1121728 | 692712 |
| 禁用频率 | 512 | 489 | 16786 | 1074304 | 1154984 |

两种模式共 **34313 顶点 / 2196032 分量零位差异**。包括高位索引配 inline 零 stride、四种舍入模式、
MAIN/LOCAL、inline、原始 VM 与描述符在 dispatch 前被覆盖、非完整末尾线程组和完整输出哨兵。
这些数是合成 packet 证据，不能外推真实游戏中的 admission 比例或带宽/FPS 收益。

每种模式另外运行三类负例，原始输入、期望输出和实际输出均留存：

| 负例 | 预期 error mask | 输出行为 |
|---|---:|---|
| 错误 magic | 4 | 对应 job 保持 poison |
| 不足的 source span | 128 | 对应 job 保持 poison |
| 越界 draw id | 2 | 额外 job 保持 poison |

全部负例的 mask 和输出符合预期。八次 dispatch 的位对照、前后哨兵和 D3D12 error 均为零异常。
共享格式函数提取后，`gpu-decode-shared-format-20261113-01` 也重新通过原有 657409 个格式 case 和哨兵回归。

GPU 冻结 EXE：`dcb69bbeaed91ef0d10f4e1f8fc5a01ee95888decc78e01fe23dee624e111b22`。
包中保留 110 个 oracle 文件的哈希、全部 metadata/raw/jobs、root constants、CPU 期望、GPU 读回、
错误 counter、DXBC、调试消息、编译/链接/运行 argv、EXE/PDB 及运行期间的主机计数。
各次前置失败和修复原因分别保存在 01–04 的独立目录和 `decision.json`，没有覆盖。

## 下一步：真实 draw 捕获与时序

2026-11-13 更新：下列捕获与离线差分已按默认关闭的诊断开关实现，并通过三类真实游戏的 24 个有限样本。
完整结果、边界与剩余同步/批处理工作见 [GPU_VERTEX_CAPTURE.md](GPU_VERTEX_CAPTURE.md)。以下保留原阶段计划便于追踪。

1. 使用默认关闭的编译开关，在 indexed draw 新 run、CPU 仍拥有当前 RSX state 时捕获。
   不把额外分支放进普通可玩构建；trigger 由私有 probe 在进入实际 Gameplay 后创建。
2. 捕获原始索引、packet、raw arena 和普通内存中的 CPU 期望值，保留实际 fenv/nofreq、mask、场景和 native 4K 日志。
   不读取 write-combine upload heap 来构造期望值。
3. read callback 验证 IO 页的物理连续性与可读 VM 区域，inline 检查声明范围与实际可读范围。
   失败保留理由与 admission 计数；不能越过约束强行打包。
4. 对照捕获前后的源字节与必要状态，识别 guest 写入期间的非稳定快照。
   合成数据所有权测试没有证明真实 guest 与 FIFO/flip/fence 的同步。
5. 离线把真实捕获送进已验证的 GPU 消费器，记录所有差异。出现差异时先区分格式、寻址与写入竞态，不能只挑通过的 draw。
6. 之后才做有界提交环、批量 dispatch 和渲染器实验接线；防止每 draw 单独 dispatch/barrier 抵消收益。
   是否可以把逐元素读取合并成跨度快照，需要明确时序依据；必要时先按原读取边界 gather。
7. 正确性成立后择机做真实 4K A/B，主机不稳时继续实现与留档，不凭合成数据宣布提速或切换默认入口。
