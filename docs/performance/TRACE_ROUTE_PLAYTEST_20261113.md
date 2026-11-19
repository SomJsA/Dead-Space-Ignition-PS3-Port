# Trace Route 试玩分析与 r19 v3 配置修正

延续会话“检查暂存区与版本信息”的最后一次用户试玩。原始会话 `artifacts/DSIgnition-AllOptimizations-r19-20261113-v2/Logs/20261113-170740-552` 正常退出，exit=0，整次运行 257.319 秒。原始日志和 v2 包保持。

Trace Route 区间按 stderr 第 750 行 `hack_1_1.hack` 加载至第 2279 行 `hack_1_2.tur` 加载前界定，包含加载、开场、玩法和结算，不是纯赛道稳态基准。

| 输出统计 | 结果 |
|---|---|
| DISPLAY 样本 | 107 条，约每秒一条 |
| 未加权平均 / 中位数 | 54.4026 / 59.0 presents/s |
| 最小 / 最大 / P10 | 22.71 / 60.0 / 38.768 |
| 低于 50 / 低于 55 | 25 / 31 条 |
| 最长连续低于 50 | 8 条 |
| 日志速度 | 全部为 1x |

这些是输出 Present 计数，不能解释为唯一模拟/渲染内容帧。没有足够的带时间戳证据把每个 DISPLAY 行与 timeline CPU 样本精确对应，不对低帧段作 CPU/GPU 唯一瓶颈归因。

本次实际启动明确记录 `VTX-COMPUTE enabled=1 validate=0 ... copy_mode=readprocess prepare_mode=shared`。v2 settings 中 `vertex_compute_enabled=false` 是错误元数据：启动器清除了继承变量，却忽略该冻结 r19 程序在变量缺省时启用 compute。故原便携包交付文档中关于 v2“GPU compute 已关闭”的说法撤回，本轮试玩也不能当 CPU 优化组合的收益验证。区间无所检查的 FATAL / access violation / device removed / compute error 标记，仍不等于完整图形正确性证明。

修正版 `artifacts/DSIgnition-AllOptimizations-r19-20261113-v3.zip`：

- Start-Game / Start-60fps 显式设置 `RSX_VERTEX_COMPUTE=0`。
- 独立 `Start-GPU-Experiment.cmd` 设置 `RSX_VERTEX_COMPUTE=1`，标注实验标题和准确配置元数据；可复现刚才路径，但收益待测。
- 使用与 v2 完全相同的冻结 r19 EXE / PDB；不重新编译游戏。
- 新包 seed 取自 v2 的 UserData，PROFILE.DAT SHA256 相同：`648cb1e86029d96731f7cea461b4d05d5575cd205f3aaf51ba17e78be1df43b0`。

v3 ZIP 大小 1,912,067,109 bytes，SHA256 `4b1aa8689c366ffd3eb2bde85828676e9f13c6f449d2274bbb4619f80a658443`。已验证 1843 个不可变文件、ZIP CRC、中文/空格/& 路径解压迁移、Windows PowerShell 5.1、污染继承环境隔离、默认和实验配置检查、25 秒隐藏启动、SIMD actual=1、backend init 和日志导出。原版本与存档保护通过。

隐藏启动仍在电影/菜单阶段，未初始化 vertex producer，因而没有运行时 `enabled=0` 行；本轮仅证明显式子进程环境 0、准确元数据且没有观察到 compute 启用。必须在新一次实际玩法日志中核验 producer 关闭，不能把隐藏启动当成三玩法新回归或 GPU/CPU A/B。

保留 verification-03 首次失败：验证器误要求菜单阶段已有 `enabled=0`，实际未走该初始化。verification-04 改为核验显式子进程配置、拒绝任何 observed enabled=1，并如实记录 `runtime_vertex_producer_initialized=false` 后通过。

证据：[原始样本分析](../../artifacts/trace-route-playtest-20261113-analysis.json)、[v3 迁移与启动报告](../../artifacts/portable-relocation-verification-20261113-04/report.json)、[存档与二进制身份](../../artifacts/portable-v3-profile-and-binary-20261113.json)。尚无有效 A/B，不更新先前低置信度性能预估。
