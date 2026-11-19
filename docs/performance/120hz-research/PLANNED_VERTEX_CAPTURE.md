# 顶点快照规划、直接捕获与独立 run 容量预检

研究目标仍 active：真实内部 3840×2160、1x 游戏速度、稳定 120 个唯一游戏帧/秒。以下为实验路径的正确性与工作量证据，没有已确认的 FPS 收益。正式发布、普通预览与原玩家存档均不切换。

## 已冻结的两次改变

| 版本 | 改变 | EXE SHA256 |
| --- | --- | --- |
| r5 | 先规划描述符和源范围，所有 batch 配额检查后直接捕获到未发布 raw 尾部，省去中间 raw arena 复制 | `65bd816fb1c5027706f1eaf13c3a105ee2e7c4701acad98b0e5211655e5cf9ca` |
| r6 | 共享原始 packet/raw/index 配额判定，在确定失败的独立 draw 上省去 run_begin 和空 run_rewind 的两次完整清表；补齐 run 与整个上传入口计时 | `067ffa41d9555d43d933d5a0a9f071b01f39fe652c408fcaacba186a33f85c28` |

目录分别为 `artifacts/vertex-compute-game-avx2-20261113-r5` 与 `...-r6`；EXE/PDB/CMakeCache/完整所选 native 源码/生成 shader 头与 ISA 审计均保留。可变 build 只是编译中间目录，不能作为版本身份。r5 的原编译日志已在 build-05/compiler-logs 另存。

两版仍使用同一个 800 字节 GPU packet ABI 和同一份 shader。`PORT_RSX_VERTEX_COMPUTE` 编译默认 OFF，普通可玩入口继续拒绝研究包。

## r5：先知道能否接纳，再读取顶点 payload

`rsx_vertex_packet_make_plan` 只复制描述符、默认属性与有界源范围，不访问源 payload，也不保留 VM 指针。`rsx_vertex_packet_capture_plan` 验证计划后执行同步回调，完整成功才发布 packet magic。原 builder 保留为参考。

`rsx_vertex_batch_run_append_planned` 先验证 packet/raw/index/job/table 配额与去重，再直接捕获到 batch 未发布尾部。失败回滚新 hash 项，保持 counts、run 与已提交前缀；未发布数组尾部不作保证。计划、索引、batch 和回调遵守不可重入、同步源生存期、互不别名合同。这没有证明一般 guest 并发写同步。

默认 `RSX_VERTEX_COMPUTE_PREPARE_MODE=planned`；同一 EXE 上可选 `legacy`，作为功能与以后受控测量的对照。新计划保持原 raw 布局及每属性 32 字节零尾部，成功 packet/raw/jobs/IB 逐字节不变。

CPU 两种频率模式覆盖 267802 顶点 / 17139328 个 u32 分量，四种舍入、inline/频率/边界与连续三个 256 索引块均零差异。每模式另有 7 个零回调拒绝和第二回调失败后的回滚检查。共享旧 append 的硬件四组回归也通过；新 planned API 的硬件证据来自实际游戏。

r5 的 HC/TR/SO 诊断、SO 整帧回退、HC legacy 共五组实际内部 4K、1x 测量窗口通过原生布局/运动/暂停或单位断言。独立复核 2769 个文件哈希，证据 [vertex-planned-append-20261113.json](vertex-planned-append-20261113.json)。这些计数含启动、布置与暂停，启动可 4x，不能除以十秒或当作唯一帧。

HC planned 最后记录：1434948 个计划、32675760272 字节成功提交到 batch、零 staging/中间复制；262930 次拒绝全部来自 32 MiB raw 配额，job/table/index/packet 拒绝均零。省去的 2835074456 字节指 GPU 准备 payload；普通 CPU 回退仍读取自身顶点，不能把它当作净内存带宽收益。

## r6：拒绝之前不建立空 run

新原生 C API `rsx_vertex_batch_packet_budget` 是只读、精确的初始 packet/raw/index 配额判定，与 append 共享同一实现。OK 仅表示这三个配额可容纳，仍须普通 append 验证描述符、别名、去重后的 job/table、源可读性。不能用索引总数预测独特顶点数。

renderer 仅在独立 draw 的该判定失败时提前返回 CPU。连续流仍执行原 append；失败时仍完整物化当前 run、播种旧 CPU 首次值缓存、回收尾部并继续原 CPU 路径。GPU draw、顶点值、三角形流与后续成功 run 的处理没有改换。

旧路径每次独立拒绝执行两次 `16384 × 8` 字节清表。新计数 `avoided_table_clear_bytes = preflight_rejects × 262144` 是被消除工作的算术量，不是测得的 DRAM 流量、耗时或 FPS。成功 run 仍清完整表，job/table 的晚失败仍正常回滚。

独立 C 差分把冻结 r5 batch.c 作为另一编译单元链接，8192 组真实追加/回滚序列中：2185 次跳过 begin/rewind、2486 次晚拒绝、2428 次成功、2731 组 continuation。接受/拒绝结果、所有已提交前缀与边界哨兵一致，提前拒绝时整个目标存储、batch/run/hash 均未改变。另测 invalid counts 与 packet 地址乘法上界。原 planned 格式/首次值/连续流 corpus 再次通过。

第一版新 fixture 因缺少未使用 builder 的 `vm_base` 链接符号失败；已明确补 fixture 的空 VM 定义。旧失败、源码快照和编译日志完整保留，不计作通过。

r6 五组真实游戏回归全部通过：HC/TR/SO 诊断、SO 整帧回退、HC Runtime（120 上限）。三组诊断累计下界 3667 次完整 VB 检查、142920394 个 job 零差异，实际 GPU draw 1539498、CPU draw 410470。SO 整帧回退实际 CPU draw 1039047，dispatch 为零。

HC 诊断中的 256573 次 raw 拒绝，由 246833 次独立预检和 9740 次连续 run 接管组成；空 run 撤回为零。按旧路径计算省去 64705789952 字节清表。Runtime 独立预检 466211 次、省去 122214416384 字节清表。上述是整会话工作量，不作主机不稳时的耗时/FPS比较。

独立复核 [vertex-budget-preflight-20261113.json](vertex-budget-preflight-20261113.json) 的 1289 个文件哈希全部通过，包含冻结 native 源码/EXE/PDB/ISA、旧 C 差分、五组原始游戏输入、默认 OFF runtime 重编、记录器 6 项、普通入口隔离及原发布/预览/玩家存档身份。最终命令为 `vertex-budget-evidence-20261113-01/runs/verify-final`。

验证器先后发现自己对 TR 报告字段的错误假设、补冻目录相对/绝对路径混用；按各小游戏的原有原生断言修正，并保留失败日志和首次补冻副本。最终 r5 Runtime 输入补冻目录为该 bundle 的 `r5-runtime-inputs-02`，不覆盖任何旧报告。r6 源码在这两次验证器修正期间没有改变。

## 日志与计时边界

原 snapshot/append 时钟没有覆盖 run_begin/rewind，不能据此认为未记录工作免费。r6 新 `[VTX-COMPUTE-RUN]` 包含：

- `setup_ms`：预算预检、run_begin 和原 CPU 预留空间计算。
- `rewind_ms`：run 接管与空 run 撤回中的 rewind 子阶段。
- `takeover_ms`：完整 CPU 物化/缓存播种/rewind，已包含接管的 rewind。
- `upload_ms`：启用后的整个上传入口，包含 snapshot/setup/append/takeover；初始化另计。不能重复相加嵌套计时。
- `preflight_rejects`、`run_begins`、`empty_rewinds`、`avoided_table_clear_bytes`：解释实际走了哪些路径。

planned 的 payload I/O 在 append 内，legacy 的 payload I/O 在 snapshot 内；两模式不能单独横比某一个阶段。诊断会另外生成 CPU expected、填 CPU hole、poison/读回完整 GPU VB，耗时不代表普通运行。

归档现在同时复制 measurement report 外部引用的原始 native 样本、截图、逐线程 CPU CSV/JSON。r5 首次 Runtime 的旧归档不改写，缺失的外部输入另外补冻。CPU-only timeline 没有指令地址采样；线程 CPU 总量或 render_frame 外时间本身不能直接定位到某个顶点函数。

## 非诊断路径与性能结论边界

wrapper 明确增加 `Runtime` 和 120 帧上限选项。Runtime 使用同一冻结 EXE，`RSX_VERTEX_COMPUTE_VALIDATE=0`，要求真实 dispatch/graphics 执行、checks/checked_jobs 为零，并继续检查 shader 错误字。此前同 EXE 诊断提供逐位对照，但 Runtime 仍启用 D3D12 debug、profiling，窗口隐藏，不是正式发布或干净 benchmark。

r5 HC Runtime 的原生 4K、1x、120 上限短流程已通过。19 个超过阈值的 gap 样本中，GPU batch 中位 2.086ms、prior fence 中位 0.029ms，只能说明这些抽到的 batch/fence 不是该组长 gap 的全部时间；不是全帧 GPU 耗时或 GPU 已不构成瓶颈的证明。CPU timeline 无调用栈，仍需进一步定位 guest/SPU/renderer 准备与同步。该记录的 hidden present 中位 21.34，不能当作唯一游戏 FPS 或相对旧版收益。

所有收益保持待测；4K120 未完成。以后须同冻结 EXE、同场景、1x、真实 4K、相近主机条件做交替 A/B，并补唯一游戏帧来源与尾部帧时间。

## 后续方向

24 个既有真实 draw 的重叠源范围估算：仅合并同 location、同起点模 4、严格重叠的区间，raw 预测 HC 减少 24.05%、TR 25.93%、SO 46.91%。见 [vertex-source-overlap-20261113.json](vertex-source-overlap-20261113.json)。这只是小样本布局估算，r5/r6 尚未实施，不能外推整个会话或 FPS。

共享布局会改变每属性独立零尾部和 raw offset 的既有合同，须另设入口并重新证明所有格式/舍入/频率/continuation/回滚与 GPU 边界。不要为此静默改现有 byte-identical 接口。另可研究成功小 run 的稀疏清表，但需保留 hash 冲突、首次值、事务失败与 run 所有权合同。容量观测已指出 raw，而不是 job/table；不要盲目增大其他上限。
