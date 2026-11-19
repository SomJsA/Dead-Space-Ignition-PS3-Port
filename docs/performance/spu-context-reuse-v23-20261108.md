# SPURS job local-store reuse：v23 私有候选（2026-11-08）

本轮针对 HC 栈诊断中反复出现的 `spu_context_init` 做了一个仅私有构建启用的路径。v22 已启用 direct staging，因此每个同步 SPURS job 不再需要独立的第二份 staging LS；v23 为每个 host worker 复用一个页分配的 256KB local store，在下一 job 前调用 Windows `DiscardVirtualMemory`，再用 `spu_context_init_external_ls` 清零架构状态但跳过 256KB 内嵌 `ls_store` 的完整写入。嵌套/重入 job 会回退到原始 `spu_context_init`。

## 身份与范围

- 私有候选：`port/ds-ignition/spu-image2-33348-36498-36e58-20261108-v23/DSIgnitionProbe.exe`
- SHA256：`07ab6534ed6c16d6b9b1bbee43e56cb42a1dbb8620dfc9815096c0969daa84b2`
- 构建选项：`PORT_SPURS_JOB_CONTEXT_REUSE=ON`、`PORT_SPURS_JOB_DIRECT_STAGE=ON`；其余 v22 的 geometry、AVX2、LS SIMD、decode/MFC force、compare-cache force 等开关保持一致。
- 正式 v5 二进制和正式入口未改；v23 不是正式候选，也不是验收版本。

## 正确性验证

- `tools/ps3recomp/tools/test_spu_context_external_ls.ps1`（最终输出 `artifacts/spu-context-external-ls-v23-final-20261108`）：`DiscardVirtualMemory` 后 256KB 全部读为零；外部 LS 初始化后的寄存器、状态和 LS 指针检查通过。
- v23 完整工程构建和链接通过。
- 最终 SHA 对应的真实 Gameplay 自检进入 `hack_1_1.hack`，完成 4 次 capture 后正常退出；没有崩溃或冻结。会话记录：`artifacts/probe-session-20261108-063231-392.json`。
- `git diff --check` 和 `python -m py_compile scripts/generate-dynamic-kernel.py` 通过。

## 隐藏测量记录

候选在同一台当前有后台负载的机器上进入 `hack_1_1.hack`，随后做了单轮 20 秒隐藏采样，记录在 `artifacts/spurs-context-reuse-hc-20261108.json`。这一轮没有设置 `D3D12_FRAME_GAP_MS`，因此只有 presents/s 统计（中位 19.5），没有真实游戏内 frame-gap、最差一秒或 1% 低帧数据；它只能证明候选在游戏路径上稳定运行，不能作为 HC FPS 结果，也没有与旧版交替 A/B。

下一步应在机器空闲时，按既定 20 秒真实游玩协议重新启用 frame-gap/GPU/Present 记录，并与 v5/v16/v22 相邻交替；如果中位帧率没有改善或出现长帧，撤回该私有开关。正式入口继续保持不变。
