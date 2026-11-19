# 原 CPU 路径与实验 GPU 路径的无 debug 基线

长期目标仍 active：真实内部 4K、1x、稳定 120 个唯一游戏帧/秒。此阶段没有新的游戏 EXE，没有受控 FPS 收益结论。两组运行都使用冻结 r8 `176940ef084fd35b0499bee982ad3e0e64e64b8de3ab81fb131d9af36b020782`，SPURS context reuse 保持 OFF，完成 LS 快照保持 ON。

## 明确运行与验证范围

wrapper 新增 `RuntimeClean` 和 `ControlClean`：前者执行实验 GPU 顶点准备，后者关闭实验 compute、执行原 CPU 顶点路径。两者均关闭 full-VB 诊断、D3D12 debug layer 和 info-queue 请求，保留原生布局/运动/暂停断言、4K 捕获、QPC、全线程 CPU 及有界真实调用栈。实验 GPU 路径仍检查 shader 错误字；CPU 控制没有执行 compute，不能声称检查了该错误字。

`D3D12_DBG=0` 在实际 backend 中显式关闭 debug。`D3D12_IQ` 却按 getenv 是否存在判断，字符串 `0` 仍会触发队列处理，因此必须移除变量。归档器既核对会话标志，也要求真实启动 stdout 出现 `Debug layer disabled`，拒绝 enabled/unavailable/含混标记和残留 IQ 请求。旧诊断模式仍要求实际 enabled 与 IQ 请求。8 项边界/旧 r8 正例测试通过。

两组实际 HC 固定反射板均为内部 3840×2160、120 上限、10 秒测量窗口逐样本 1x，原生布局、运行、暂停及私有存档前后哈希通过。窗口外启动可 4x。两组 host 门槛均 failed，隐藏窗口/采样暂停等条件仍在，不作为交替 A/B 或唯一游戏帧证据。

| 路径 | bundle / profile | 验证范围 |
| --- | --- | --- |
| GPU RuntimeClean | vertex-runtime-clean-hc-20261113-01 / hc-stress-120-vhc-20261113 | compute 实际 graphics 执行、错误字、原生状态；无 full-VB/debug 验证 |
| CPU ControlClean | vertex-cpu-control-clean-hc-20261113-01 / hc-stress-120-vhd-20261113 | stderr 确认 compute disabled，所有 compute stats 为空；原生 CPU 路径与状态 |

## 改变下一步选择的证据

实验 GPU 路径的渲染线程窗口 CPU 为 8937.5ms，约 0.8851 核；643 个壁钟栈样本里，220 个首应用帧在 `rsx_vertex_snapshot_copy`。其中 162 个调用链属于顶点源捕获，58 个属于索引捕获。SPU 线程约 0.769 核。安全复制是该实验增加的开销，减少它不自动等于比原路径更快。

原 CPU 路径则观察到：

- SPU 线程 TID67844，9937.5ms、约 0.9785 核，653 个样本中 `spu_run_spurs_job` 97 个、`spu_context_init` 40 个。前者 76 个 leaf-line 指向完成 job 的整 LS memcpy；后者在完整 context memset。
- 渲染线程 TID14628，5171.875ms、约 0.5092 核，644 个样本含 frame_clock 206、rsx_fetch_attrib 127、GPU wait 70、render_frame 33、srv_write_ex 27。frame_clock 对应源码位置包含 Sleep。
- 两条 PPU 分别约 0.2862 与 0.0154 核，多见 precise_host_wait。

这些是两个独立窗口的观察，栈样本含等待，不能当函数 CPU 百分比或速度比。它们足以把当前优化起点转到原 CPU 路径的 SPU job 管理/LS 快照及几何计算，继续把 GPU 路径作为未晋升的研究分支。SRV 创建没有成为本次无 debug GPU 路径的领先应用叶，暂不据此前 debug 数据修改 descriptor 缓存。

## 独立 LS 清零/快照机制模型

历史 v23–v26 context/LS 复用采用 DiscardVirtualMemory，后续 ABBA 曾记录回退，因此没有盲目重新启用。新 C 模型调用真实 `spu_context_init` / `spu_context_init_external_ls`，比较：

1. 原式完整 context 清零 + 完成时复制 256 KiB LS。
2. 三缓冲外部 LS，discard 清零 + 发布完成缓冲指针。
3. 同样三缓冲/快照寿命，显式 memset 清零 + 发布指针。

256 代正确性运行逐字节比较完整 LS、GPR/架构前缀和后缀，忽略物理 LS 指针及未使用内嵌 LS 的身份差别；上一完成快照在下一次 prepare 和 mock job 期间仍保持原值。外部初始化未触碰 0xA5 填充的未用内嵌 LS。

计时另行执行确定性 mock staging，不做上述全字节验证，避免把验证读放进成本；不执行真实 SPURS、MFC 或几何。每行 3000 次、64/192 KiB 两种 staging footprint，正反顺序各一次。当前 context 大小为 268848 字节。

| 模型 / footprint | 两轮 wall ms | 两轮页错误增量 |
| --- | --- | --- |
| 原式 / 64 KiB | 10.603 / 10.773 | 2 / 0 |
| discard / 64 KiB | 106.196 / 103.922 | 48000 / 48004 |
| memset 复用 / 64 KiB | 5.389 / 5.635 | 0 / 0 |
| 原式 / 192 KiB | 13.787 / 14.556 | 0 / 0 |
| discard / 192 KiB | 165.655 / 165.301 | 144000 / 144000 |
| memset 复用 / 192 KiB | 9.678 / 9.729 | 0 / 0 |

这些只支持“显式 memset 复用值得作为新候选验证”的机制假设，不证明整游戏提速或旧回退的全部原因。GetThreadTimes 粒度使部分短行 CPU-ms 为零或超过同次短 wall 区间，不能把它们当零成本；原始 thread cycles、wall、页错误均保留。discard_calls 包含 16 次 warmup，而时间/页错误差值不含 warmup；实际 discard 无 fallback。

模型包 `spu-ls-reset-model-20261113-01/model`，EXE/PDB 已冻结，SHA `ddeaf35b2aea8f5be21472998c275ca22549e27bdef020ddbb2ce6f4d66847ce`。本轮没有改生产 spurs_job.c 或游戏构建选项。

## 权限缓存没有启用

检查了 vm.h 的 commit/protect、spu_dma.h 的按需提交及 ppu_loader.cpp 的直接保护修改。现有 committed bitmap 不是完整可读权限、guard 状态或撤销映射的同步证明。没有用该 bitmap 绕过安全读取，也没有新增跨 draw 的权限缓存。若未来继续 GPU 复制优化，仍需完整的权限变更覆盖、所有权和同步设计；当前原 CPU 路径的 SPU 证据优先级更高。

## 归档与下一步

独立机器证据 [native-path-baseline-20261113.json](native-path-baseline-20261113.json)，528 项文件哈希复核通过，命令 `native-path-baseline-evidence-20261113-01/runs/verify` 退出 0，源码无漂移。两组全部原始栈/CPU/QPC/module/暂停时间/native 样本、采样器身份和模型编译/输出保留。8 项 debug 范围测试、记录器 6 项、语法/差异检查通过。正式发布、普通预览、原玩家存档及 r8 native 源码/EXE 身份不变，暂存区空，无新图读取。

下一步应验证新的 **memset LS/context 复用候选**，保留完成快照语义，覆盖真实 SPURS job 的完整 LS/GPR/control、上一快照在下一 job 准备期间可读、slot 轮换、重入 busy fallback、MFC/coherence 清理、OOM fallback 和多 worker 所有权。不能把本模型当作这些路径已经通过。

构建必须显式隔离、默认关闭并冻结；旧 discard 路径和关闭 LS 快照的配置仍不晋升。再按真实 4K1x 玩法和待条件允许的交替 A/B 判断收益。唯一游戏帧、前台输出和稳定 4K120 继续待证，目标 active。
