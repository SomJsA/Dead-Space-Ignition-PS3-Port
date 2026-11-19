# r15 FIFO 标记身份与实际等待跨度

2026-11-13。目标继续 active：内部3840×2160、1x、稳定120个唯一游戏帧尚未完成。本轮补齐请求到FIFO标记的实际身份，改变下一步诊断方向；没有修改VBlank、flip完成、等待、游戏速度或几何数学算法。普通试玩、正式发布及原始PROFILE保持。

## 实际结果

冻结 r15 EXE SHA `7c4bbe7324835af86515f07caaeb229a357b9577d62532e2b95ffccc81c5e13e`，PDB SHA `8845d8af7f9c2bedfc15c10f1fc0a0ab3a178be924ff13281c129f0943aae5ac`。owned stage为 `probe-freeze-vertex-compute-game-avx2-20261113-r15`。ISA13,397,772条、0个AVX512候选；五个真实TU宏命令、对象和完整构建日志归档。几何四项生成hash与r10相同。

HardwareCrack实际回归：ControlClean、内部4K、RZ1、完整LS快照、120 cap、1x，布局/运动/暂停/私有PROFILE检查通过。同Stopwatch窗口10.1741425s内487个请求、标记写入、原始标记读取、FIFO到达、tick、DONE及成功Present。487个请求均与自己的标记写入身份、实际EA/原始word和消费记录对应；487个tick/DONE都观察到其request所指标记已经读取。相同数量不证明唯一游戏帧、GPU完成或Present内容身份。

完整trace有7,978个标记写入及请求、7,977个匹配读取，没有未匹配外部读取或未消费覆盖。退出时最后token172604尚未消费，原样保留；它不属于计时窗内请求。分析器对明确测量窗严格检查，不能把退出尾部丢掉或把它误判成计时窗覆盖失败。

主机稳定性筛选failed；本次是功能/诊断证据，不作收益A/B或FPS结论。研究诊断有额外锁和I/O开销，未量化。r9/RZ1↔r10/RZ1的性能候选仍待合格主机对照，额外诊断r15不能与其计时作收益比较。

## 原生实现

沿用默认OFF的 `PORT_RSX_FRAME_LINEAGE`。新增事件15：真实 `vm_write32(markerEA,word)` 后、发布 `ctx->current` 前，记录EA/word/context/queued快照，返回日志内唯一event seq作为观察身份。经局部out参数直接传递给 `gcm_flip_request`，写入request事件的d，不使用全局缓冲号或TLS猜测请求。

新增事件16：walker已读取真实word、尚未执行原来的flip副作用时，记录EA/word/advance前的get/put。随后与原有FIFO_REACHED事件按同线程、原始word和get+4核对。buffer号可重复，只有同一EA/word的唯一未消费写入可以匹配；重用、未提交、覆盖、外部手写和重同步遗留都显式保留。没有把缺失token推断成某个最近请求。

标记写入/请求不等于控制寄存器PUT已经发布给RSX。完成事件仍记录既有latest-request序号快照，不能擅自把它改称每个标记独立的完成ID。pending-take→调用→批次→Present是另一段既有观察链，尚未建立唯一内容/GPU完成身份。

当前cohort的 `-FlipMarkerIdentity` 需FrameLineage与冻结manifest的marker能力标记，否则输出/启动前拒绝。分析严格区分全trace遗留和测量窗覆盖，不改生产队列或状态。

## 默认关闭等价与反例

复用真实SDK GCM oracle，保持原来的22项检查逐字不变，实际LLVM-O3的观察器OFF/ON各22项通过。ON链接真实有界logger；其中5次写、3次匹配消费、1次外部手写读取和2个未消费写都保留，验证器没有用宽松配对把历史测试的重同步/未提交情况抹掉。

按r15 Ninja实际GCM编译参数，仅把研究宏改为0，分别预处理冻结r14/r15 GCM。两份477,313个C token完全相同，token SHA `5b699fdb77666176014a3381a479cc64b1fd2d4f9f78d1faf6346c68202cb4d1`。保留约3MB的两份原始预处理文件、参数和stderr，不读入会话。此检查证明本轮GCM改动在OFF时消失；不证明启用诊断无计时开销。

20项错误证据拒绝覆盖缺失/未知/重用token、错buffer/thread、EA/context边界、word/计数/序号位宽、错get/put、地址重用、未消费覆盖和未提交。另有合法同EA同buffer循环使用、窗外退出尾部的正例。第一次测试只因一个反例同时触发更早的“覆盖”拒绝、预期错误文本不符而失败；保留原失败及产物，修正测试预期后通过。未放宽验证器。两个启动guard拒绝旧r14和未开启收集的r15，未创建cohort输出或启动游戏。

## 等待跨度与下一步

以下均为一个不稳定主机诊断运行的观察墙钟间隔，不能当CPU百分比、提速或单帧耗时：

| 观察跨度 | p50 ms | p90 ms |
| --- | ---: | ---: |
| request API事件→原始标记解码 | 18.2606 | 19.91894 |
| 标记解码→tick | 1.8088 | 2.13610 |
| tick→guest DONE通知 | 0.0068 | 0.0115 |
| DONE→下一次已知getter观察 | 0.5471 | 0.57346 |
| request→解码期间同线程非空后端批次的时间并集 | 5.1592 | 5.58646 |

487条完整区间按既有request序号、实际marker token和原始QPC重新核对，tick source均0，未裁剪负值；实际无负/乱序区间。批次重叠用并集合并，包含host工作和GPU等待，不能称为CPU利用率。Present调用的重叠中位数为0。不能直接相减各项中位数来分配剩余时间原因。

探索性分析第一版的“前getter→DONE后getter”中位41.371ms跨度，所有487组中间都另有一次getter读取；这跨越流水线操作，绝不能报成单帧周期。第二版明确记录中间getter数量、0个相邻getter配对和后端批次重叠。两版原始结果都保留。独立复核用原QPC、另一个端点扫描并集算法及标准库分位数复算。

这些证据将下一步优先级移到标记写入之后的guest提交/flush、PUT发布可见性，以及消费前的同步/调度跨度。需要先界定请求→提交可见→walker进入→同步批次→marker读取，再判断可减少的开销。不能仅凭原先60Hz等待栈就断言修改ticker足以达到120；所有时钟/物理/内容身份约束仍保留。

主要证据：`artifacts/flip-marker-hc-20261113-01`、`flip-marker-native-build-20261113-01`、`flip-marker-gcm-oracle-20261113-01/02`、`flip-marker-analyzer-20261113-01..03`、`flip-marker-off-equivalence-20261113-01`、`flip-marker-latency-20261113-01/02`；完整命令、主机采样、源快照及失败在 `artifacts/performance-research`。独立复核入口 `scripts/verify-flip-marker-evidence.py`，摘要 `artifacts/flip-marker-proof-20261113-final.json`。

额度重置仍为用户已完成、自动消耗0次、一次性授权关闭。本轮没有再用卡，没有查看新截图。目标保持active。
