# 同 draw 重叠源范围共享：从 r6 调用栈到 r7 原生 C 实现

目标仍为真实内部 3840×2160、1x 游戏速度下稳定 120 个唯一游戏帧/秒，状态 active。r7 是独立研究包，未切换正式发布或普通预览，没有已确认的 FPS 收益。

冻结目录 `artifacts/vertex-compute-game-avx2-20261113-r7`，EXE SHA256 `846ce8fa88640cb38f3693f4c71c8ffe527903ea2453aa3ab4d14e7a37c8f118`。EXE/PDB/CMakeCache/所选完整源码/生成 shader 头/ISA 审计均保留；r6 的编译日志已在 build-06/compiler-logs 另存。800 字节 GPU packet、解码 shader 和原 CPU 解码器均未改变。

## 选择这处优化的实际依据

先使用同一冻结 r6 EXE 关闭 full-VB 诊断，在内部 4K、1x、120 上限的 HC 固定反射板流程中采集四条线程的真实 x64 调用链和全线程 CPU 时间线。native 布局/运动/暂停断言通过，采样器在线程退出后的栈展开自检也通过。

测量窗口里，渲染线程 CPU 为 9062.5ms，约 0.8984 核；631 个窗口内快照中，首个可符号化应用帧落在 `rsx_vertex_snapshot_copy` 的有 189 个，`vcomp_upload` 调用链也频繁出现。SPU 几何线程使用约 0.663 核，包含几何内核与等待；PPU 两条线程中多见 `precise_host_wait`。这些是壁钟栈样本，包含等待，不可当作函数 CPU 百分比。

最大单次暂停为 0.6147ms，其余三线程最大约 0.34–0.36ms。这组运行受采样影响，不用于判断 FPS。原始 CSV、module 地址、QPC、CPU 时间、暂停时间、sampler EXE/PDB/哈希、会话和测量输入均已归档到 `vertex-runtime-stack-hc-20261113-01`。

分析器新增 `--frozen-executable`，在可变 build 已转为 r7 后仍使用匹配的冻结 r6 EXE/PDB 展开同一份原始数据。所有 gap 中的符号化帧和 leaf 计数一致。早期 inclusive 计数列表的相同计数项受 Python set 顺序影响；现在用函数名作为稳定次序，保留旧输出而不覆盖。

## 独立共享布局合同

保留原 `make_plan/capture_plan/run_append_planned` 接口和逐字节布局。新接口为：

- `rsx_vertex_packet_make_shared_plan`
- `rsx_vertex_packet_capture_shared_plan`
- `rsx_vertex_batch_run_append_shared`

共享计划使用独立 host 类型和 magic，不改变 GPU ABI。只合并同一 location、源起点模 4 相同、严格重叠的区间；用至多 16 个区间的连通分组处理传递重叠。不合并相邻但不重叠的区间，不读取区间之间的空隙，也不推测不同 location 的物理别名。

每个属性保留 source_bytes、stride、first_element、format、frequency、max_vertex 和默认值；仅把 data_offset 改到组内相对位置。相同起点模 4 保证新 data_offset 仍四字节对齐。每组末尾分配并清零 32 字节尾部。

**共享属性的未用尾部可能是邻近的已初始化源数据，不再保证每属性独立全零。** 组末尾仍为零，所有解码器可能读取的未用字节均可寻址、已初始化，输出只取实际分量的位。这是独立新合同；不能静默把共享计划传给旧 byte-identical 接口。

capture 在任何源回调前验证完整 group membership、无重复属性、无空隙的严格覆盖、规范顺序、对齐、溢出、location/inline/频率与所有边界。每组只执行一次同步源回调，完整成功才发布 packet。renderer 沿用有界 own-process ReadProcessMemory 和物理连续映射验证，不保留 live VM 指针。这仍依赖原同步 draw 的源生存期合同，没有新增一般 guest 并发写同步证明。

batch 先完成原有所有配额/去重，再直接捕获到未发布 raw 尾部。晚失败恢复 run/hash/counts 和已提交前缀。连续 256 索引块仍缓存第一次解码值，不能按 packet 拆开三角形流。整 run 及整帧 CPU 回退使用同一份自有共享快照，lease/fence/graphics 消费位置不变。

## 正确性证据

CPU 两种频率模式合计 267802 顶点、17139328 个 u32 分量，与未修改旧 builder、原 CPU fetch 及 CPU bits decoder 零差异。全部已获取属性的源字节一致，默认值/描述符除 raw offset 外一致，job/IB/绘制拓扑一致；新 raw 布局本身不宣称逐字节一致。

每模式检查 7 个零回调拒绝、第二回调失败后的完整回滚、三个 256 索引块的首次缓存。另有 10 类坏 group 的零回调拒绝，显式覆盖传递重叠、严格相邻区间、不同模 4、不同 location、inline、紧配额成功/差一字节失败、组尾为零与属性内部尾部确实非零。旧 separate 模式的相同 corpus 再跑，packet/raw/batch 仍逐字节一致。

实际 NVIDIA 硬件三组（普通、VP_NOFREQ、连续流）共 37385 个索引引用、20875 个 GPU job，2392640 个重建流分量零差异；完整输出 guard 和 debug layer 正常。每组四类故意坏 GPU 输入、错误 remap、源存储事后改写均正确检出或保持自有数据，连续流覆盖四种舍入。见 `gpu-vertex-shared-20261113-01/oracle`。该合成测试不冒充真实 capture 重布局；实际游戏另行验证。

## 实际游戏与新的容量压力

r7 通过 `RSX_VERTEX_COMPUTE_PREPARE_MODE=shared` 选择共享布局，同一 EXE 保留 `planned` 和 `legacy` 控制。编译默认仍 OFF，普通入口继续拒绝研究包。私有 wrapper 显式选择模式，Runtime 关闭 full-VB 诊断，仍有 debug/profiling/hidden 开销。

HC 首组完整诊断通过，日志下界 119155432 个 job 逐位一致，原生反射板/运行/暂停通过。实际已成功 batch 追加少用 9953622948 字节 raw、少读取 9870829412 字节源 payload、少调用 2587298 次安全复制。按同一组成功追加的原始布局计算，raw 缩小约 28.73%；这是工作量比值，不是帧率比较。

HC 的 raw 拒绝变为零；185087 次拒绝转为 job 配额，其中自然 run 接管仍执行并通过对照，capture failure 为零。剩余独立 job 失败造成 182257 次空 run 撤回。说明 raw 共享已移除一项实际限制，同时暴露新的 job/清表开销，不能只引用节省字节而忽略新增容量瓶颈。

`[VTX-COMPUTE-SHARING]` 分别记录候选与成功追加的 packet 数、raw/payload/调用节省量以及最大 group。成功追加也包含以后因整 run 接管而回收的 GPU 准备，不能当作最终 GPU 上传量或全游戏净内存带宽。计数覆盖启动、布置、暂停和窗口，启动可 4x；仅实际测量窗口核对 1x。

六组实际游戏回归最终全部通过：HC/TR/SO 共享诊断、SO 共享整帧 CPU 回退、HC 共享 Runtime（120 上限）与同一 r7 EXE 的 HC planned 控制。三组共享诊断累计下界 3996 次完整 VB 检查、176159106 个 job 零差异，实际 GPU draw 1756547、CPU draw 353538；planned 控制另外 1028 次检查、104812339 个 job 零差异。

共享 Runtime 记录 20522044280 字节成功追加的源 payload 读取被消除、5090635 次复制回调被消除；raw 拒绝仍为零，406698 次 job 拒绝中有 403839 次空 run 撤回。没有 full-VB 诊断、capture failure 或 D3D12 严重错误；仍为 debug/profiling/hidden 研究环境，host 门槛失败，不能把这些量或其相对 r6 的差别当作 A/B 提速。

独立机器证据 [vertex-shared-capture-20261113.json](vertex-shared-capture-20261113.json)，1736 项文件哈希复核通过；验证器 `scripts/verify-vertex-shared-evidence.py`，最终命令 `vertex-shared-evidence-20261113-01/runs/verify` 退出 0、源码无漂移。r7 ISA 审计 13392603 条指令、0 AVX512。默认 OFF 实际 runtime 重编并冻结 lib 及 packet/batch/decoder/executor/snapshot-copy 五个 object，旧 capture EXE 未重链接；记录器 6 项、语法/差异检查与普通入口拒绝 r7 均通过。

六张真实开始/结束图做成 1536×1368、285568 字节缩图，仅看一次，未见明显几何/纹理缺失，HC 激光、TR 路径、SO 单位和 HUD 变化可见。原始图不变，没有旧版同帧像素等价结论。QA 位于 `vertex-shared-game-qa-20261113-02`；第一次 QA helper 对 begin/end 字段的 schema 假设错误，空目录与失败说明保留，修正后使用新目录，未影响任何游戏证据。

原正式发布、merged 普通预览与原玩家 PROFILE.DAT 的身份保持，两仓暂存区仍空，全部游戏/采样器进程已停止。全部源/二进制/配置/原始日志与失败说明可审计，长期目标仍 active，4K120 未完成。

## 后续

优先继续分析 job 配额为零时的独立 draw：新 run 的第一个非空索引一定需要至少一个新 job，可研究在不影响 continuation 缓存命中的前提下提前拒绝。不要把“总索引数大于空余 job”当成通用拒绝条件。

还需重新定位共享后的 CPU 主要热点，区分渲染准备、SPU 几何及 SRV 写入。择机做同一冻结 EXE、同场景、真实 4K1x 的交替 A/B，并补唯一游戏帧来源与尾部帧时间。主机门槛失败时继续代码/oracle/日志，不将 Present、batch 或 flip 计数冒充 120 个唯一游戏帧。
