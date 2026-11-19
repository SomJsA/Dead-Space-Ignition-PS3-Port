# SPURS 完成作业 LS 所有权实验：暂不晋升

本实验保留完整 LS 语义，以移交已完成 context 的所有权代替每次作业结束复制 256KB。缓存池保持最近完成结果可读，下一次执行使用独立且重新清零的 context；8 字节 syscall 读取在锁内复制。实验默认关闭。

所有权/8线程并发、真实 runner 的8组合、解释器gate及捕获均通过；8种组合的前后完整 LS/寄存器哈希一致。性能测量仍未能证明可靠收益：HC/TR没有窗口内后台负载，SO两对有显著负载差；不据此给出因果收益或代码回归定论。

## 原始观察，全部保留

| 游戏 | profile | 版本 | FPS | 1% low | ≥50ms | 后台CPU均值 |
|---|---|---|---:|---:|---:|---:|
| HardwareCrack | hc-stress-60-uaa-20261105 | NID | 39.550 | 28.147 | 0 | 未记录 |
| HardwareCrack | hc-stress-60-uab-20261105 | NID+LS池 | 44.150 | 26.363 | 1 | 未记录 |
| HardwareCrack | hc-stress-60-uac-20261105 | NID | 40.350 | 27.026 | 1 | 未记录 |
| HardwareCrack | hc-stress-60-uad-20261105 | NID+LS池 | 48.150 | 33.123 | 0 | 未记录 |
| TraceRoute | tr-stress-60-uba-20261105 | NID | 59.600 | 41.296 | 0 | 未记录 |
| TraceRoute | tr-stress-60-ubb-20261105 | NID+LS池 | 56.800 | 18.433 | 3 | 未记录 |
| TraceRoute | tr-stress-60-ubc-20261105 | NID | 57.200 | 32.945 | 0 | 未记录 |
| TraceRoute | tr-stress-60-ubd-20261105 | NID+LS池 | 57.950 | 32.881 | 0 | 未记录 |
| SystemOverride | so-stress-60-uca-20261105 | NID+LS池 | 60.000 | 56.802 | 0 | 20.57% |
| SystemOverride | so-stress-60-ucb-20261105 | NID | 58.050 | 14.044 | 3 | 13.91% |
| SystemOverride | so-stress-60-ucc-20261105 | NID+LS池 | 59.250 | 27.779 | 3 | 27.03% |
| SystemOverride | so-stress-60-ucd-20261105 | NID | 60.000 | 56.737 | 0 | 18.75% |

HC两版各有一次长帧；TR实验第一轮3长帧；SO实验第二轮3长帧、参考第一轮3长帧。所有窗口计入，未剔除Present长调用。SO估计后台均值配对差6.65/8.28个百分点，p90差6.49/18.07个百分点，均标为大幅负载不匹配。

独立GPU批次日志并不覆盖全部主渲染批次，完整覆盖的GPU合计及缺失数见JSON；同步等待、Present长调用均单列。隐藏窗口不是前台scan-out或验收。

## 状态和复核

源码和新文件在 `artifacts/job-ls-pool-experiment-20261105/frozen-source/`，补丁 `sdk-experiment.patch`；二进制 `port/ds-ignition/build-ab-job-ls-pool-candidate-20261105/DSIgnitionProbe.exe`，SHA256 `10d739fdfa36c3cd636de54dc44a9ad180f2dd92119da956af720813806d0203`。

实验暂不晋升，恢复主SDK生产源码和当前标准Probe到NID-only。未来只有在负载证据更充分的窗口才重测，且保留本轮全部历史数据。正式入口不切换、音频继续暂停。

可比性口径见 `native4k-comparability-protocol-20261105.md`。`build-identity.json`、`tests/`、三款contact图和 `visual-review.md` 均保留于实验目录。
