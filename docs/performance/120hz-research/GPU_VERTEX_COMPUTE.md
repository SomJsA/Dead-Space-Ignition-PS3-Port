# 原生 C D3D12 顶点 compute executor（2026-11-13）

新增 `tools/ps3recomp/libs/video/rsx_d3d12_vertex_compute.h/.c`，把已验证的 packet/batch shader 放进有界、可复用的 DIRECT queue 资源环。本文记录独立硬件阶段；后续已接入默认关闭的游戏实验并通过三款 4K1x 短流程，见 [GPU_VERTEX_RENDERER.md](GPU_VERTEX_RENDERER.md)。仍没有 FPS 收益结论。

## 本轮硬件证据

权威包 `artifacts/performance-research/d3d12-vertex-compute-20261113-04/oracle`，冻结 EXE SHA256 `65746ec38e13a12c6574fa362208befeb061b4872e702eb5a9a55898179e6f3b`，同目录来源、DXBC、PDB、编译命令及原始读回保留。汇总见 [JSON](d3d12-vertex-compute-20261113.json)，独立复核器 `scripts/verify-d3d12-vertex-compute.py`。

- 实际 NVIDIA 10de:2685，debug layer 启用、0 errors；20 次提交，其中 18 次同 command list 的真实 indexed graphics 消费。
- 178052 个索引引用 / 11395328 个 u32 分量，GPU 光栅读回逐位等于冻结原 CPU 流；生产模式仅读回错误计数，诊断模式检查完整 VB、未用容量及前后哨兵。
- 2 个 slot 连续复用；12 次 GPU 地址稳定复用、15 次过期 lease 检查、219 个预期 API 拒绝。队列人为被 fence 挡住时，4 项忙状态检查通过，没有把尚未提交完成的资源判成可复用。
- prepare 后故意改写全部生产者 packet/raw/jobs/IB，输出仍一致；两个无效输入 dispatch 分别检出 magic=4 / job=2，随后在同 slot 修复提交，错误计数确实归零。
- 独立 Python 复核 145 项哈希，并重新从整数 RT 重建全部顶点流、检查最后一组未使用像素、12 份完整诊断快照和 lease/fence 单调性。

测试 VS/GS/PS 使用所有 16 个 uint4 attribute，按原 IB 的引用顺序输出整数像素。这证明真实 IA 读取新 VB/IB 正确；它没有覆盖游戏的具体 shader、混合 draw 或 live guest 同步。

## 生命周期与调用合同

每 context 固定 1..4 slot；packet≤4096、raw≤64 MiB、jobs≤1M、indices≤4M，所请求资源合计≤1 GiB。初始化接受可信的已测试 cs_5_0 DXBC，不在运行时加载任意外部 shader 文件。

`FREE/COMPLETE → prepare → PREPARED → record → RECORDED → ExecuteCommandLists → submitted → IN_FLIGHT → collect → COMPLETE`。

prepare 把整个自有 batch 复制入 persistent mapped upload；之后不持有源指针。lease 带 context 身份、generation、slot，防止跨 context 或过期引用。record 将 VB 从 UAV 转为 VERTEX_AND_CONSTANT_BUFFER，返回 VB/IB 只能在同一条 originating list 消费。调用者随后必须在创建时的同一 DIRECT queue 执行该 list 恰好一次，再调用 submitted；模块在图形消费者之后 Signal 自有 fence。

collect 只在自有 fence 到点后 Map/readback，并确认 GPU 错误和哨兵；即使外层已经 wait_for_gpu，也必须 collect 确认才能复用。wait 上限 15 秒，超时仅表示 BUSY。Signal 失败将 slot 隔离，不猜测已完成。destroy 拒绝 recorded/in-flight/未确认或隔离资源；设备移除才允许终止清理。prepared 可以 cancel；recorded 只能在调用者已经 reset/discard 且从未 Execute 时 abandon，这个外部事实不能靠 API 自动证明。

资源状态和 fence 规则依据 Microsoft 的 [fence 生命周期](https://learn.microsoft.com/en-us/windows/win32/direct3d12/fence-based-resource-management)、[barrier/缓冲衰减](https://learn.microsoft.com/en-us/windows/win32/direct3d12/using-resource-barriers-to-synchronize-resource-states-in-direct3d-12) 与 [root descriptor](https://learn.microsoft.com/en-us/windows/win32/direct3d12/using-descriptors-directly-in-the-root-signature) 文档。buffer 的下一次 COMMON 起点依赖前次 Execute 完成后的 decay，不假设同次 Execute 的不同 list 之间已经 decay。

## 失败保留和范围

01 的 C COM `GetDesc` 输出参数写法导致编译失败；03 的测试变量 `small` 与 Windows RPC 宏冲突导致编译失败。02 基础硬件测试通过，04 扩展覆盖通过；旧目录、日志、decision 都保留。设备移除、Signal/Map 失败隔离分支已实现，但未故障注入，不能写成这些硬件异常已实测。

实际项目 runtime 静态库也编译通过：`vertex-runtime-build-20261113-01/build-check`，四个原始 lib/object 已复制到 `frozen-runtime` 并记录身份，游戏 EXE 未重链接。随后发现的 clang-cl O3 拼写问题见 [编译审计](COMPILER_OPTIMIZATION_AUDIT.md)，不影响本轮 `/O2` 硬件测试的实际 LLVM O3。

## 游戏接线的下一步

默认 OFF 的实验路径必须仍以 `ix_can_continue` 为准，连续 256 索引块只发一条聚合 draw。为每个 GPU run 预留旧 CPU VB/IB 空间；中途失败先从不可变快照物化整个未结束 run、播种原 stamp/slot 缓存，再由原 CPU 路径继续；不能从变化后的 VM 重读已有顶点。

接管后只撤回 batch 当前尾部 run，不能丢弃前面已排队的 GPU draw。整帧 slot 忙时将所有 GPU run 物化到预留 CPU 空间。真正渲染循环须逐 draw 切换 CPU/GPU VB/IB，compute 放在同 list 的 graphics 之前，Execute 后立即 submitted，并保持 clear/sync/帧切换/label 退役顺序。预分配回退 scratch，不能等到已经发布前缀后才发现回退分配失败。

之后才进行隔离游戏构建、实际 HC/TR/SO 4K1x 功能检查和有效时机的交替 A/B；正式入口、可玩预览和原始存档继续保留。
