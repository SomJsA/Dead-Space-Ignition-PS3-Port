# SPURS context 堆复用：v26 私有候选（2026-11-08）

对 v25 的 `spu_run_spurs_job` COFF 汇编检查发现：虽然 local store 已外置复用，函数仍保留约 `0x423c8` 字节的栈帧和栈探测，因为 `spu_context` 本体仍是栈对象。v26 在 `PORT_SPURS_JOB_CONTEXT_REUSE=ON` 路径把 context 本体也改为每个 worker 的页分配复用对象；架构状态仍由 `spu_context_init_external_ls` 清理，重入/分配失败路径使用堆 fallback。默认构建不变。

## 身份与验证

- 私有候选：`port/ds-ignition/spu-image2-33348-36498-36e58-20261108-v26/DSIgnitionProbe.exe`
- EXE SHA256：`fccace5de638bd7bbeeb4bde6f56cc083babdef6da54118560346a93a81a0187`
- PDB SHA256：`b9b9837b31dc6bc32ea0c34f429641936e9d22c5cd93d338bb134c8ed404b4a4`
- 私有 job 汇编栈帧：约 `0x988`，不再出现约 270KB 的栈探测。
- Job/快照回归：`artifacts/spurs-job-stack-context-heap-v26-20261108/run.log`，37 passed，0 failed；新增重入 job 的 busy-context 堆 fallback 检查。
- 动态 kernel oracle：`artifacts/dynamic-kernel-native-oracle-v26-20261108/report.json`，reference/compiled 均 0 GPR/LS/control 差异。
- 最终 Gameplay smoke：`artifacts/probe-session-20261108-071025-368.json`，进入 `hack_1_1.hack`，4 次 capture 正常退出。
- direct-stage 组合 smoke：`artifacts/probe-session-20261108-071525-644.json`，显式 `DSIGN_GEOMETRY_LEAF=180` 后同样正常退出。

v26 仍是私有性能候选；没有三款小游戏的真实 20 秒相邻 A/B、长帧/1%低帧和 GPU/Present 对比，因此不宣称验收，也不切换正式入口。

后续测量需显式使用 `DSIGN_GEOMETRY_LEAF=180`：bit 0x20 开启 direct-stage，bit 0x10 开启 job-env cache，bit 0x40 开启 workload compare cache，bit 0x80 开启 precise guest sleep。仅进入 Gameplay 的 smoke 不代表这些 runtime bits 已开启。

体验启动器：`scripts/start-interactive-spu-context-heap-20261108-v26.ps1`。
