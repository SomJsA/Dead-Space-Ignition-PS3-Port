# r8：独立 run 最少 job 预检与剩余热点

长期目标仍 active：真实内部 3840×2160、1x、稳定 120 个唯一游戏帧/秒，未达到可验收状态。r8 是独立研究包，没有切换正式发布或普通预览，没有有效 A/B 收益结论。

冻结目录 `artifacts/vertex-compute-game-avx2-20261113-r8`，EXE SHA256 `176940ef084fd35b0499bee982ad3e0e64e64b8de3ab81fb131d9af36b020782`。EXE/PDB/CMakeCache/所选完整源码/shader 头/ISA 审计保留，13392668 条指令、0 AVX512。r7 原编译日志另存 build-07/compiler-logs。

## 为什么只检查独立、非空、零余量

r7 共享源范围移除了 HC 的主要 raw 压力，却暴露了 job 配额拒绝及空 run 的清表成本。一个独立 run 的 hash 初始为空：只要有一个索引，就必须分配至少一个 job，即使所有索引完全相同。没有任何可用 job 时，建立空 hash 再追加/撤回不能成功。

新原生 C `rsx_vertex_batch_fresh_budget(batch, packet, caller_job_room)` 在原有 packet/raw/index 检查后，仅对非空 packet 判断 global job 余量、硬 job 上界或调用方额外 job 余量是否为零。`caller_job_room` 对应 renderer 为旧 CPU 回退保留的 VB 空间，保留原来减一的边界规则。

**该判断只用于独立 run。** continuation 即使没有新的 job 空间，也可能所有 key 都命中既有缓存；空 draw 也不需要新 job。两者仍走原通用 append。不能用“索引总数超过空余 job”代替真正去重结果。

producer 把 CPU 预留空间计算移到 run_begin 前，使用新只读检查。提前拒绝时不建 run、不碰表、不执行顶点源回调，原 CPU 路径继续处理 draw；连续流的完整物化/首次值缓存播种/尾部回收保持不变。

新增 `fresh_job_rejects` 和 `fresh_cpu_room_rejects`，仅计原 packet/raw/index 配额本可容纳的新拒绝。已有 `preflight_rejects` 仍包含此前初始配额拒绝；`avoided_table_clear_bytes = preflight_rejects × 262144` 只计算旧 begin/空 rewind 的两次清表写入，不是实测 DRAM 流量、耗时或 FPS。

## 证明范围

把冻结 r7 batch.c 作为独立编译单元链接，与新调度执行相同共享 packet 序列。8192 组覆盖已有前缀、独立/连续 run、重复 key、global/调用方零余量、部分余量、raw/index/packet/hash 失败和空 packet。

- 994 次新 global 零余量拒绝、496 次调用方零余量拒绝、1498 次原有初始配额拒绝。
- 247 组零余量 continuation 仍成功，36742 次代表源解码保持第一次缓存值，后续源 payload 故意改变。
- 742 个零余量空 packet 成功；其他成功/晚失败与 r7 一致。
- 已提交 packet/raw/job/IB/draw 前缀和边界哨兵一致；提前拒绝时整个目标存储及 batch/run/hash 不变；源回调次数与 count 发布时机保持。

独立复核还确认：从 r8 batch.c 移除唯一新增 fresh_budget 函数后，整份文件与冻结 r7 一致。packet、CPU decoder、executor、safe-copy、backend 及 shader 都与 r7 同身份。因此本轮不重复 r7 的全部格式/GPU oracle，既有共享布局和 TR/SO/整帧回退证据仍属于 r7；r8 新跑的是受该压力影响的 HC 诊断及 Runtime。

## 实际 HC 两组回归

两组均冻结 r8、内部 4K，10 秒测量窗口逐样本 1x，原生反射板布局、运行、暂停和私有存档断言通过。采样窗口之外日志包括启动/布置/暂停，启动可 4x，以下累计量不能除以十秒当帧率。

| 项目 | HC Validate，vha | HC Runtime + 栈采样，vhb |
| --- | ---: | ---: |
| full-VB 检查 / job 日志下界 | 967 / 115458424 | 0 / 0，明确关闭诊断 |
| 实际 GPU draw / CPU draw | 370911 / 229368 | 756390 / 499196 |
| 新零 job 预拒绝 | 42314 | 75752 |
| 全部预拒绝 | 42880 | 75752 |
| 算术避免的清表写入字节 | 11240734720 | 19857932288 |
| 剩余空 run 回滚 | 141192 | 340822 |
| raw / job 拒绝 | 578 / 188127 | 0 / 418623 |

两组 capture failure 为零，D3D12 严重错误为零，自然连续 run 接管通过。诊断组少量 raw 拒绝不能因为 r7 某次为零而忽略；工作负载/时序和整会话窗口不同，不作横向性能推断。

预检只消除了确定的零余量失败。大量空回滚仍存在，说明还有“余量非零，但本次独特 key 太多”的晚失败。下一步应记录失败时的有效 job room 分布，再评估是否值得在紧余量情况下做有界独特索引预判；不能直接把总索引数作为独特数。

## 剩余热点与日志

Runtime 使用同 r8 EXE，120 上限、关闭 full-VB 诊断，采集四条真实 x64 栈及全线程 CPU 时间线。最大暂停 0.565ms，原始 QPC/module/CPU/栈 CSV、采样器 EXE/PDB 和全部 native 输入归档。匹配冻结 r8 EXE/PDB 可离线重放。

渲染线程测量窗口 CPU 8937.5ms，约 0.8863 核；624 个窗口栈样本中，首个应用帧在 safe-copy 的 175 个、render_frame 65 个、srv_write_ex 54 个、vcomp_upload_inner 52 个、append 37 个。SPU 线程约 0.6911 核，包含几何路径、context 初始化及等待。另两条 PPU 多见 precise_host_wait。这些是含等待的壁钟栈样本，不能当函数 CPU 百分比或与 r6 不同会话做速度对照。

Runtime 仍启用 D3D12 debug、profiling、隐藏呈现，采样还会短暂停线程。尤其 SRV 创建位于驱动调用处，下一步应先提供明确的关闭 debug 的功能/采样模式，再确认普通运行热点；当前不能据此直接修改 SRV 缓存或宣称驱动成本比例。

机器证据 [vertex-fresh-job-budget-20261113.json](vertex-fresh-job-budget-20261113.json)，503 项文件哈希独立复核通过。命令 `vertex-fresh-evidence-20261113-01/runs/verify` 退出 0，源码无漂移。默认 OFF 实际 runtime 重编并冻结 lib 和五个 object，旧 capture EXE 未重链接；记录器 6 项、语法/差异、普通入口拒绝 r8 均通过。

原发布/普通预览/玩家 PROFILE.DAT 身份保持，两暂存区空。没有新增图片读取；r7 的缩图视觉检查只作为 r7 证据，不冒充 r8 同帧对照。全部游戏和采样器进程已停止。

仍缺稳定主机下同 EXE 交替 A/B、前台扫描输出、唯一游戏帧来源和稳定 4K120 验证。继续实际热点优化，保持目标 active。
