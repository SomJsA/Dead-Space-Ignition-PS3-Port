# SPURS job LS 快照复用：v24 私有候选（2026-11-08）

v23 已经把 `spu_context_init` 的 256KB 清零改成了 worker 级页复用，但 job 完成时仍然把整个 LS 复制到 `s_job_ls`。v24 保留原有 `sys_spu_thread_read_ls` 可见语义：每个 worker 使用三个页分配 LS 缓冲，完成的缓冲作为快照暴露；下一 job 只轮换到不是当前快照的缓冲并丢弃其页。这样下一 job 运行期间上一 job 的快照仍可读，同时省去常规路径的 256KB 完整复制。重入 job 仍回退到原始路径。

## 身份与范围

- 私有候选：`port/ds-ignition/spu-image2-33348-36498-36e58-20261108-v24/DSIgnitionProbe.exe`
- EXE SHA256：`0513f6555ab8ca18e59678c988b3b7c5c64e477abbab01e64580c8e8e9238325`
- PDB SHA256：`35028a963466c106d08e815193a4ba48c91d9a410e7a5bb2538cbe546cd32958`
- `PORT_SPURS_JOB_CONTEXT_REUSE=ON`、`PORT_SPURS_JOB_DIRECT_STAGE=ON`；其余 v22/v23 选项保持一致。
- 正式 v5 二进制和入口未改；v24 不是正式候选，也不是验收版本。

## 正确性验证

- 独立 job 栈测试：`artifacts/spurs-job-stack-context-reuse-v24-20261108/run.log`，**33 passed, 0 failed**。
- 测试覆盖：栈/缓存布局、零 EA input hole、lane 选择，以及上一 job 的 LS 快照在下一 job 开始时仍保持可读。
- 动态 kernel oracle：`artifacts/dynamic-kernel-native-oracle-v24-20261108/report.json`；reference/compiled 均为 0 GPR、0 LS、0 control 差异，未触发外部 channel。
- 最终二进制 Gameplay smoke：`artifacts/probe-session-20261108-064440-366.json`，进入 `hack_1_1.hack`，完成 4 次 capture 后正常退出。
- 外部 LS 页丢弃测试：`artifacts/spu-context-external-ls-v23-final-20261108`，通过。
- 供后续手动体验的私有启动器：`scripts/start-interactive-spu-job-snapshot-20261108-v24.ps1`。

## 性能状态

本轮没有进行三款小游戏的相邻 A/B，也没有把隐藏 smoke 当作真实游戏内帧率。下一步机器空闲时，按既定 20 秒真实游玩协议打开 frame-gap、GPU/Present 统计，对 v5/v16/v22/v24 交替测量 HardwareCrack、TraceRoute、SystemOverride；在此之前不保留 v24 为正式预览，不宣称验收通过。
