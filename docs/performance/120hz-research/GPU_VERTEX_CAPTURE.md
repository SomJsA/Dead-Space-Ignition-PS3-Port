# 2026-11-13 真实 indexed draw 捕获与 GPU 差分

本阶段通过有限样本的真实游戏数据对照，尚未启用渲染器 GPU 顶点解码，也没有证明性能提升或完成 4K120。
最新机器可读报告为 [real-draw-capture-20261113-r2.json](real-draw-capture-20261113-r2.json)。
该报告复核 669 项保留文件哈希、实际分辨率/进程身份、冻结 EXE/PDB、源码稳定性和正负对照证据。
早期摘要 `real-draw-capture-20261113.json` 保留；r2 额外核验合成负例文件和基础设施回归日志。

## 已观测结果

所有实测均为原生输出 `3840x2160 scale=3`，私有存档、隐藏 Probe，触发时和停止后速度控制均为 1x。
初始 story 可用 4x 加快启动，进入 Gameplay 后原有脚本明确重置 1x，捕获触发器再次读取并核对控制文件。
这不是每个采样瞬间的时钟审计；原始控制、native 日志和场景测量文件都保留。

| 游戏 | 完整包 | 索引引用 | 每 draw 去重后的索引合计 | 对照分量 | raw 字节 |
|---|---:|---:|---:|---:|---:|
| Hardware Crack | 8 | 1,753 | 746 | 112,192 | 109,924 |
| Trace Route | 8 | 2,048 | 1,383 | 131,072 | 88,808 |
| System Override | 8 | 951 | 343 | 60,864 | 30,952 |
| 合计 | 24 | 4,752 | 2,472 | 304,128 | 229,684 |

全部 CPU/GPU 分量零位差异，前后输出哨兵零差异，error UAV 为零，D3D12 debug layer 零错误。
GPU 为 NVIDIA `10de:2685` 硬件适配器，非 WARP。全部 24 个真实包使用 16 位 BE 索引；
32 位索引由独立合成捕获样本验证。本批实际属性覆盖 F32、CMP、UB、SF，真实频率变换和 inline 覆盖不足，
不能把前一阶段的合成格式/频率覆盖当作本次真实关卡覆盖。

捕获窗口分别是：HC 原生完成六反射器布局后、TR 刚进入 Gameplay 且尚未跑到 course 160 前、
SO 原生确认输入后。后续各场景的 stress 测量文件保留，但不应把这 8 个包描述为覆盖整个测量窗口。
所有 capture postcheck 的源字节、索引、映射、可读性都一致；这不能排除 ABA 写入，也没有建立一般 guest 同步契约。

## 实现与隔离

- `PORT_RSX_PACKET_CAPTURE` 默认 OFF；仅在开启时为 backend 和捕获 C 文件定义宏。
  普通构建没有捕获函数调用和运行时判断。GPU consumer 仍只在离线工具内执行。
- 捕获点在 `upload_tris_vp_ix` 的新 indexed run、普通 CPU 解码之前；只接收位置数组启用且 64..2048 个索引的 draw。
  默认写入 8 个完整包，可配置 1..16；至多 64 次尝试，失败尝试保留状态和原因。
- `<目录>.trigger` 由 gameplay cohort 在确认 native asset、分辨率和 1x 后独占创建。
  输出限制于当前工程 `artifacts` 下的新目录；已有输出目录、文件和触发器均不覆盖。
- 保存原始 BE 索引解码结果、800 字节 packet、raw arena、普通 RAM 中的原 CPU 参考值、属性/默认寄存器、
  fenv/nofreq、PID/TID、内部尺寸、源 span/物理地址和 QPC 阶段时间。二进制完整写入后才创建 `.complete`。
- read callback 检查 Windows 可读区域和 IO 页面物理连续性，保留原 CPU 的 resolved-base + component addressing 语义。
  在参考解码后复读 span 和索引，比较字节与映射，变化也保留。没有读取 write-combine upload heap 作为期望值。
- 离线工具验证完整标记、计数、文件大小、进程/分辨率、输入前后哈希、GPU guard/error/debug，并保存全部 inputs、jobs、
  root constants、DXBC、CPU 期望、GPU 输出、readback、调试消息和执行 argv。

当前可玩预览冻结 EXE `e4bf6235…` 保持原值。启动器会拒绝选择 capture 构建；普通预览 PrepareOnly 仍通过，
诊断预览 PrepareOnly 按预期拒绝，记录在 `artifacts/continuous-*-preview-*-20261113*`。
正式发布选择、两个已有 release EXE 和玩家原始 `PROFILE.DAT` 均已复核原哈希。

## 正负对照与失败记录

`vertex-packet-capture-unit-20261113-03` 验证 first=1 的 16/32 位索引切片、实际 4K 元数据、捕获上限、已有目录保护。
稳定样本 GPU 回放零差异；故意在 snapshot 和 CPU reference 之间将一个 F32 从 1 改为 2 的样本，
源复读标记变化，GPU/CPU 恰好检出 1 个分量差异，native child exit=1。包装器只在显式 synthetic negative 模式接受此结果。
最新加固复测为 `gpu-packet-capture-replay-20261113-02`，还会核验输入文件删除和 postcheck 是否符合正/负例预期。

unit 01 被 PowerShell 5 的 native stderr/CRT warning 行为中断；02 成功写出第一个包后，又被预期诊断 stderr 中断。
两者均保留原日志、源快照和 `decision.json`，不计入覆盖。03 使用 PowerShell 7 通过。
记录器 6 项与 120 评估器 8 项回归均通过，r4 日志及其哈希见机器可读报告。

## 保留入口与下一步

主要实验目录位于 `artifacts/performance-research/`：

- `vertex-packet-capture-build-20261113-01`：冻结游戏诊断 EXE/PDB/CMakeCache，EXE `2eb5229c…`。
  编译使用原合并版 AVX2/FMA、完整完成 LS 快照；13,384,827 条反汇编指令中无 AVX-512 候选。
- `real-draw-packet-capture-20261113-01`：三个场景的 packet/raw/reference、触发清单及运行源码、命令、原始输出和主机计数。
- `real-draw-packet-replay-20261113-01`：逐 draw GPU 证据、分析，以及 `hc-full-session`、`tr-session`、`so-session` 的原始会话/测量归档。
  较早的 `hc-session` 归档未包含测量子目录，后续完整版本保留在 `hc-full-session`，没有覆盖前者。
- `real-draw-packet-summary-20261113-01`：汇总核验代码、原始运行日志和两次摘要生成记录。

各场景的 host idle screen 均未通过；部分离线回放与另一诊断会话并发执行，全部为正确性检查。
捕获分配、重复 CPU 参考、文件 I/O 和 GPU 设备初始化都影响时延，不把任何此处 FPS 或 QPC 结果作为 A/B。
QPC 记录还不含分配和证据 I/O，且参考循环重复解码索引；现有渲染器本来就做顶点去重，不能以 4752→2472 推导收益。

后续已完成原生 C batch/run、去重 GPU jobs、完整输出重建、连续块与局部失败回滚，见 [GPU_VERTEX_BATCH.md](GPU_VERTEX_BATCH.md)。
下一步先验证整个未结束 run 的 CPU 物化回退，再接入有界 GPU 提交与资源生命周期。
跨源内存写入的时序依据仍需单独证明；必要时按原 CPU 的读取边界 gather。
在这些条件满足前继续保持实验路径默认关闭，真实 4K A/B 与唯一游戏帧证明仍待完成，持续目标保持 active。
