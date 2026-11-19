# 2026-11-13 原生 C 顶点批处理与连续索引流

本阶段新增 `tools/ps3recomp/libs/video/rsx_vertex_batch.h/.c`，形成可由渲染器复用的自有快照、
首次索引去重、全局 GPU job/索引映射，以及连续调用状态。游戏 backend 尚未调用该库，也未启用 GPU 顶点解码。
机器可读证据为 [vertex-batch-20261113.json](vertex-batch-20261113.json)，独立核验 337 项文件哈希及原始二进制映射。
没有实际游戏帧率收益或 4K120 完成声明。

## 验证结果

CPU 两种频率策略各运行 4096 个原始 draw、四种舍入模式。原频率成功打包 4084 次、136802 个索引引用，
VP_NOFREQ 成功打包 3908 次、131000 个引用；共 267802 引用 / 17139328 个 32 位分量重建后零位差异。
独立 snapshot 中的缺省寄存器、源索引和 live state 在消费前被破坏，输出仍与直接原 CPU VM fetch 的参考值一致。
每种模式还核验 24 个预期拒绝，计数、已提交数组前缀及连续 run 的 hash table 均按约定保持。

实际 NVIDIA `10de:2685`、D3D12 debug layer 开启、非 WARP 的 GPU 结果如下。
“索引引用”是完整原 CPU 输出流，“job”是实际送入该次 compute dispatch 的首次索引代表。

| 数据集 | packet / chunk | 完整索引引用 | 唯一 GPU job | 对照的原输出分量 | 有效 compute dispatch |
|---|---:|---:|---:|---:|---:|
| 合成原频率 | 511 | 17527 | 10296 | 1121728 | 1 |
| 合成 VP_NOFREQ | 489 | 16786 | 9555 | 1074304 | 1 |
| 连续索引流 | 12 | 3072 | 1024 | 196608 | 1 |
| HC/TR/SO 真实捕获 | 24 | 4752 | 2472 | 304128 | 1 |

以上唯一 job 和完整索引流全部逐位一致。每种数据另做四次 GPU 负例：bad magic→4、bad span→128、
bad draw job→2、短 job buffer 常量→1。共 20 次 dispatch，包含 16 次负例；输出前后哨兵完整、错误 mask 精确、
debug layer 零错误。主机端越界 remap 会在读取前拒绝，原目标数组不变。
这些是离线不同 draw/帧/场景的合并；不能将 compute 次数或 job 数的变化换算为游戏提速。
旧 CPU 渲染器本来就去重，不能以 4752→2472 宣称相对旧渲染器的解码工作减半。

## 连续 256 索引块的必要性

`rsx_commands.c` 的 `NV4097_DRAW_INDEX_ARRAY` 直接把每个命令的 1..256 个索引同步交给 backend。
`rsx_d3d12_backend.c` 中 `ix_can_continue` 结合连续 first、shader、begin_epoch、IB/VB 位置判断是否续接；
`d3d12_draw_indexed` 在续接时增加前一条 record 的 index_count，继续复用同一个顶点索引表。
顶点 mask 变化、帧/clear 边界和失败都会使旧 run 失效。

因此每个 packet 独立去重虽能通过之前 24 个“新 run”捕获，却不够替换真实路径。
256 不是 3 的倍数，三个 256 块要作为一个 768 索引的三角形 draw；拆为三条 draw 会丢失并错相拼接跨块三角形。
native run API 让一个 run 跨 packet 复用首次 job，保留原索引顺序，并输出聚合的 first_index/index_count。
重复索引沿用它在本 run 首次解码的值，后续 packet 的源字节变化不覆盖它，匹配原 CPU stamp/slot 缓存。

CPU oracle 使用三个 256 块、重叠索引、每块改写源数据，验证首次缓存值、全局 slot、完整重建及拓扑计数；
还在添加部分新 key 后故意触发 job/table 容量失败，检查 run、计数、hash table 与已提交数组完全回滚，再成功续接。
GPU oracle 使用独立 `unordered_map` 模拟原 CPU 首次值缓存，四组舍入模式、F32 和带 divide/modulo 频率的 S1 属性，
12 个 packet 最终形成 4 个聚合 draw plan、1024 个三角形。参考来源 packet 也独立保存，负例会污染跨块复用的对应输出。
真实 24 个捕获仍只有新 run，没有把这些合成连续块冒称为真实连续流覆盖。

## C API 与提交约定

`rsx_vertex_batch_append` 对独立 packet 去重；`rsx_vertex_batch_run_begin/append/end` 对调用者已确认可续接的索引流工作。
库不会自行替代 `ix_can_continue` 的游戏状态判断。所有可变缓冲区、scratch、batch/run 对象和输入均须按头文件约定分离。

- packet 和 raw 都复制到 caller 提供的批量存储；source raw_base 必须为 0，输出 packet 的 raw_base 自动重定位。
- job ABI 仍为 `{packet_id, source_ordinal}` 两个 u32，与既有 HLSL 一致。indices 存全局 job slot；首次出现顺序稳定。
  `UINT32_MAX` 是合法索引 key，不用它作为 hash 空槽标记。
- hash table 使用 slot+1 空槽标记和至多 50% 占用，探测次数有界；总 job 数限制为 1<<20，对应当前 256 MiB 输出上限。
- header、索引区、属性 span、padding、频率、地址乘法、容量、指针区间和 overlap 在写入/发布前检查。
  本次验证包含精确容量、非零 index_offset、大量重复和高位索引、空包、非法 header、溢出地址、alias 与部分失败。
- 失败时所有 count 和已提交前缀不变，未提交尾部不得提交；连续 run 新增的 hash 项也回滚。
  成功在完整写入后才更新计数。buffer/reset/GPU fence 的生命周期仍由调用者管理。
- 运行中的 run 不允许穿插其他 append 或 batch reset；续接会核对 owner 和尾部计数，检测已失效的状态。

未在普通 backend 热路径加开关或分支。SDK 下次配置会通过原有 video C 源文件 glob 编译该库，未调用时不改变游戏行为。

## 证据位置与版本

`artifacts/performance-research/vertex-batch-cpu-20261113-03/oracle-verified` 是当前完整 CPU oracle；
冻结 EXE `9b82bd44…`、PDB、源码和 raw logs 在同一实验包。CPU 01 为初版，02 增加精确容量，03 增加续接与回滚；
03 的第二次运行还要求包装器检查续接覆盖字段，之前目录都保留。

`gpu-vertex-batch-20261113-02/oracle` 是当前四数据集 GPU oracle，冻结 EXE `cb0c09f2…` / PDB；
01 只有独立 packet，没有续接覆盖，保留作阶段记录。
每组保存 input packet/raw/jobs、重映射 IB、chunk 范围、聚合 draw plan、原 CPU 流、期望来源、所有实际/期望输出、
完整 readback+error counter、DXBC、调试消息、编译/链接/运行 argv 及主机计数。

`scripts/verify-vertex-batch.py` 使用自己的字典，从原始 packet/索引重算首次代表、全局 slot 和来源归属，
检查 chunk/draw plan 覆盖、跨 chunk 拓扑，重新扩展实际 GPU 输出并检查哨兵和每类错误 counter；并非只信汇总 PASS。
对应记录器包是 `vertex-batch-evidence-20261113-01`。原发布选择、旧 release、可玩预览和玩家原存档哈希复核一致。

## 下一段实际接线前的约束

源码检查表明：GCM walker 在同步执行 draw method 后才推进 FIFO 命令；backend 的 upload 函数在 draw 回调内读取源。
`release_gpu_label` 交给 backend 的 `release_label`；D3D12 将 label 暂存，`render_frame` 提交 GPU 工作后、或 `d3d12_sync`
等 GPU 完成后才退役 label。这些是接线位置与所有权候选依据，尚不是完整 live guest 同步证明。

后续已完成不借用 live VM 的 CPU 解码/物化库和连续流接管仿真，见 [CPU_VERTEX_MATERIALIZE.md](CPU_VERTEX_MATERIALIZE.md)。
同一 command list 的 compute→VB 和有 fence 的资源环已独立硬件通过，见 [GPU_VERTEX_COMPUTE.md](GPU_VERTEX_COMPUTE.md)。
当前run的尾部回收/CPU接管/后续GPU复用也已通过，见 [CPU_VERTEX_MATERIALIZE.md](CPU_VERTEX_MATERIALIZE.md)。下一步实际连接 renderer。
尤其不能在一个未结束 run 中容量不足时，直接把已积累的 256 索引块独立绘制，再把后半段切到旧 CPU 路径；这会改变三角形边界。
可行的回退需要保留已缓存的首次值和索引流，将整个未结束 run 物化为 CPU VB/IB 后继续旧路径，或提供已证明等价的跨批次续接方案。
GPU 输出与 CPU fallback 的 VB/IB 绑定、clear/同步/帧切换、标签退役和资源复用也都需要实测。

当前主机 idle screen 未通过；没有做 A/B，也没有改发布或启动游戏。持续目标 active，真实 4K、1x、唯一游戏帧的稳定 120 FPS 未完成。
