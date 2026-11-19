# 2026-11-13 自有快照的 CPU 解码与连续流接管

新增 `tools/ps3recomp/libs/video/rsx_vertex_decode.h/.c`，提供不依赖 live VM 的 packet 解码，
以及从 batch 的指定范围恢复 CPU VB、局部 IB 和原始索引 key 的接口。用于 GPU 路径在一个未结束 run 中资源不足时，
将此前的首次缓存值完整交回 CPU，再继续原索引流。当前已实现库和独立接管验证，尚未接入游戏 backend。
机器可读结果为 [vertex-materialize-20261113.json](vertex-materialize-20261113.json)。

## 已验证的行为

| 验证 | 覆盖 | 结果 |
|---|---|---|
| 冻结原 CPU 格式参考 | 657409 case / 2629636 分量；半精度和 s16 穷举、CMP/UB/未知格式/默认值、四种舍入 | 完整输出文件逐位一致 |
| 当前原 CPU VM fetch | normal 136802 + nofreq 131000 个索引引用，合计 17139328 分量 | packet 解码、单 draw 和混合模式整 batch 重建零位差异 |
| 中途容量失败后接管 | 两模式 × 四种舍入 × job/table 两种失败，共 16 个 run | 12288 个索引引用的首次值、key/slot 和三角形流保留 |
| 已冻结的 CPU/GPU batch | 四数据集、42137 引用、23347 个唯一 job、1032 次全量/局部范围物化 | CPU VB = 旧硬件 GPU VB，重建流 = 原 CPU 流 |
| 调用线程状态 | 934522 次 fenv/MXCSR 检查，故意使用与包不同的线程舍入和已有异常标记 | 浮点环境保持原值 |

GPU batch 的四组分别为 normal、VP_NOFREQ、连续 256 块、真实 HC/TR/SO 捕获。
本阶段没有重新 dispatch GPU；使用上一阶段留存并重新核对哈希的真实硬件输出作第三方参考。
真实捕获部分仍为 24 个新 run 的 4752 引用；中途失败接管为合成验证，不能描述成已经在游戏里触发过。

独立核验脚本重算原 key、IB 展开并比较实际文件，复核 119 项文件哈希、冻结 EXE/PDB、运行源码稳定性和失败记录。
主机检查为 insufficient，运行很短且不属于 A/B；这些结果均不证明实际游戏提速。

## 实现契约

`rsx_vertex_packet_decode_bits` 接受整个自有 raw arena，支持 packet.raw_base 重定位；输出固定 256 字节、16×4 个分量的位表示。
它在局部内存完成解码后才写目标，失败保持目标原值。无需切换全局 `vm_base`、调用 GCM resolver 或访问原 guest 内存。
新 object 的未定义符号只有 security cookie、assert、memcpy、memset，没有 VM、旧 fetch 或 fenv 控制函数依赖。

解码只有整数运算和位复制：F32 保留原位，半精度保留原 CPU 的 subnormal→带符号零及 NaN payload 规则，
S32K/UB256 使用精确整数到 F32 位转换；S1/UB/CMP 使用有界 u64 整数商/余数，按包记录的 nearest/down/up/zero 得到规范化结果。
S1/CMP 最小值不额外 clamp，CMP 始终给出 x/y/z/w，与当前原 CPU 行为一致。这是兼容当前实现的证据，不是重新证明 PS3 硬件规范。

`rsx_vertex_batch_materialize` 接受 `{first_index,index_count,first_job,job_count}`：

- VB 按这个范围的首次 job 顺序排列；IB 改为减去 first_job 后的局部 slot，keys 保留对应原始 u32 索引。
- 整个 batch 也可以物化，但必须保留原 draw plan，不能将无关 draw 合成一条渲染命令。
  给一个 run 恢复原 stamp/slot 表时必须使用该 run 的聚合范围，并继续应用旧渲染器的 key/缓冲区准入限制。
- 先验证全部索引、job、packet、属性寻址，再写任何目标。输入在两个阶段全程不可变，输出与所有 batch 存储及彼此分离。
  因而即使最后一个 job 或晚到的 packet 无效，VB/IB/keys 都保持原值。
- 目标可以是普通 RAM 或调用者管理的上传区域；实现不读目标内容，也不分配内存或发布 draw。
  实际 GPU fence、原缓存的播种、run 状态切换和提交仍由未来 backend 接线负责。

测试覆盖容量精确匹配/不足、空范围、晚到非法 ordinal/job/packet、越界 remap、相交目标、与源重叠、溢出指针。
两模式分别有 9 项拒绝带完整目标 hash 校验，并额外检查单顶点失败不写、其他 alias 和边界分支。

## 接管验证的方法与边界

每个合成 run 包含三个 256 索引块、变化的 F32/S1 源数据，保留 512 个不同索引的首次输出。
第一块成功进入 batch；第二块在部分添加新 key 后故意触发 job 或 table 容量不足，原 batch/run/hash 由前阶段事务逻辑回滚。
测试随后禁用 `vm_base`，从自有快照物化已提交前缀，使用返回 keys/slot 播种一个模拟的旧 CPU 缓存，
再恢复 live VM，只有新索引调用原 `rsx_fetch_vertex_masked`，继续第二、第三块。
完整 768 索引流和全部首次值对照通过，仍作为一条三角形 draw 的输入，保住跨 256 边界的连接关系。
这是实际 API 的组合验证，但尚未操纵游戏的 `s_ix_stamp/s_ix_slot` 或 draw record。

混合 batch 验证还在不同包具有不同记录舍入模式时一次物化全部输出，调用线程保持另一种模式及已有异常标志。
这能识别“临时沿用线程当前模式解码所有包”的错误，也避免生产实现通过切换线程模式干扰其他工作。

## 冻结证据与失败记录

- `artifacts/performance-research/vertex-materialize-cpu-20261113-01`：全格式/动态 VM/负例/接管 oracle，
  冻结 EXE `97bb3799…` 和 PDB；完整格式输入、原 CPU 参考、实际格式输出、源码、编译 argv、符号及主机日志均保留。
- `vertex-materialize-replay-20261113-02`：四组冻结 batch 的三方回放与每个 draw/run 范围检查，
  冻结 EXE `1f590dca…` / PDB；保留实际 CPU VB/IB/keys/重建流、输入哈希和运行日志。
- `vertex-materialize-replay-20261113-01`：首次构建脚本将 `/TP` 和单一 `/Fo` 同时用于 C++ 源与 C object，
  clang 报错，没有完成正确性验证。02 已拆分 C、C++ 编译和链接；01 原目录与 `decision.json` 保留。
- `vertex-materialize-evidence-20261113-01`：`scripts/verify-vertex-materialize.py` 的独立文件核验记录。

本阶段未启动游戏；正式发布选择、已有 release EXE、可玩预览和玩家原始 `PROFILE.DAT` 哈希都保持原值。

## 下一步实际接线

可复用的 D3D12 compute 提交模块已完成独立硬件验证，见 [GPU_VERTEX_COMPUTE.md](GPU_VERTEX_COMPUTE.md)。接下来在默认关闭的 renderer 实验中使用：

1. 初始化一次 shader/root signature/PSO，按有界 slot 分配 packet/raw/job 上传区、UAV 顶点输出和错误 counter。
2. 明确 slot 的准备、录制、提交和 fence 完成状态；在 fence 完成前不重用上传内存、输出资源或 allocator。
3. 在原 render_frame 的同一 command list 内完成 compute→VB 状态转换，保留原 graphics root/pipeline/IA 状态及 draw plan。
4. 通过原 `ix_can_continue` 准入连续 run。中途容量不足时先物化整个未结束 run、播种原缓存并转换 record，再继续 CPU。
5. 同时处理 clear、sync、帧切换、label 退役和混合 CPU/GPU VB/IB 绑定；验证后才做真实 4K、1x 关卡回归及择机 A/B。

原 GCM 同步 draw 回调、后续 FIFO 推进与延迟 label 退役是接线候选依据，尚未升级为完整 live guest 同步证明。
4K120 未完成，持续目标保持 active。

## 后续补充：回收当前 run 尾部

`rsx_vertex_batch_run_rewind` 已加入 host run 的 raw_begin，验证当前 owner、未结束状态、精确尾部和相邻范围后，
只回收本 run 的 packet/raw/job/IB，清理 run hash 并结束 run；失败保持所有已提交数据和状态。调用者必须先把整个 run 物化到独立CPU存储，且没有消费者仍持有被回收范围。

最新包 `vertex-tail-takeover-20261113-01` 扩展接管测试：先保留一个独立 GPU draw，再在当前 run 第二个256块故意容量失败，
从不可变快照恢复整个前缀并播种模拟 CPU 缓存，rewind 后立即让另一个 GPU packet 复用刚回收的尾部，最后继续原CPU索引流。
16组完整768索引流/首次值一致，此前draw保持原值；两频率各36个拒绝及前缀hash检查通过。全格式和动态对照仍零位差异。
实际项目runtime库也已重编冻结，接管EXE `04eafdf0…` / PDB保留，汇总 [209项独立文件核验](vertex-tail-takeover-20261113.json)。
后续已连接真实backend的stamp/slot和draw record，HC记录到3005次自然run接管，SO整帧强制回退也通过。
该默认关闭实验的范围、原始数据和局限见 [GPU_VERTEX_RENDERER.md](GPU_VERTEX_RENDERER.md)；仍没有FPS收益结论。
