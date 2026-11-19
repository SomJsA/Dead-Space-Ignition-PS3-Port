# r11 帧来源诊断（2026-11-13）

目标仍 active：内部 3840×2160、1x 下稳定 120 个唯一游戏帧尚未实现。r11 是默认关闭的诊断研究构建，不能用其开销未验证的计时与 r9/r10 做性能 A/B。没有新数学算法，也没有改变游戏时钟、60Hz 完成通知、flip/FIFO 语义或普通试玩入口。

冻结目录 `artifacts/vertex-compute-game-avx2-20261113-r11`：

- EXE SHA256 `08c15a0c4cc3bb479c2ca76d52bca76e472418ca723414891a8db8e71c21119f`
- PDB SHA256 `bef790c8e6c4547c2bd2948d87a719c539dcb9155b31ca4214df0fbed68b9787`
- 相比 r10，PORT/SDK 选项唯一差异是新增 `PORT_RSX_FRAME_LINEAGE=True`；生成几何 C/头及报告四项哈希一致。ISA 审计 13,397,548 条指令，AVX512 候选为零。

`-ResearchFrameLineage` 构建开关仅给 main.cpp、cellGcmSys.c、D3D12 backend 单元增加定义，CMake 默认 OFF；未给所有 PPU/SPU 单元加定义。研究 cohort 用 `-FrameLineage` 显式启用收集，关闭时清除继承的 PATH/RUN_ID。即便收集关闭，含观察器的构建也按 diagnostic 标注。普通入口拒绝此构建；冻结准备模块检查 manifest/cache 标志及观察器源码清单。

完整原生 configure/build 日志、Ninja 全部命令、三项实际对象与选中编译命令另冻在 `artifacts/frame-lineage-native-build-20261113-01`；命令清单确认此定义只出现在上述三项编译中。归档时核对可变 build EXE 仍匹配 r11，未把后续对象冒认为 r10。

## 观察到的链路与边界

已有 `ppu_boot_frames_presented` 实际递增于后端调用之后，并不检查是否真的成功 Present；其注释已纠正。D3D12 的 frame_count 又会在粗略每秒统计中归零，不能用作单调来源 ID。

新观察器分别记录请求、FIFO marker 到达、pending 消费、完成通知/交付、guest/boot 后端调用、sync/flip/clear/submit 批次及真实 Present HRESULT/前后 QPC。调用与批次 ID 为 host scope，线程局部父子关系可核验；pending 消费与下一次 guest 调用在同线程关联。生产者 request 与 FIFO marker 之间没有可靠 token，暂不建立虚假的一一对应；ResetFlipStatus 也会推进原有 request 序号，序号不能直接当帧数。

60Hz `next_tick += 16666667` 原样保留。额外日志均在现有 FLIP_LOCK 外写出；锁内只取诊断局部快照。已有 pending coalescing、计数与通知规则均不修改。日志的全局序号表示观察器锁的写入顺序，不保证跨线程因果顺序；同线程 QPC/嵌套关系由分析器检查。

日志先用 CREATE_NEW 创建，绑定 PID 和 32 位小写十六进制运行标识；无有效标识、无路径或已有文件时禁用，已有文件不改。缓冲 64KiB、约半秒刷新，最多约 64MiB 加一个 limit marker；原生截图 checkpoint 在批次末刷新，减少强制停止丢失窗口内记录。写入错误/达到上限只停止观察器，分析器拒绝不足的窗口覆盖。额外串行化、I/O 和时间扰动未量化。

## 测试与两次实际 HC

独立 C fixture 使用真实观察器实现，实际 LLVM O3，保存 EXE/PDB/对象/命令与 frontend 日志。覆盖禁用、无效标识、已有文件不覆盖、64MiB 上限，以及多线程 TLS、嵌套调用/批次、离屏无 Present、空批次 Present、同批次两次成功、失败 Present、无来源 Present 和未知 pending。最终 fixture 保留 5 次真实进程、259 次预期成功、22 项错误证据拒绝；三项构建/启动负例在输出或启动前拒绝。合成 native 报告只是绑定测试，不作为游戏证据。

两次真实 HC 均为 r11/RZ1/FORCEoff/CPU ControlClean、内部 4K1x、120 cap，完整 LS 快照、memset reuse；固定布局/运动/暂停回归与私有 PROFILE 前后哈希通过。没有声称全流程或音频验收。归档分别为 `artifacts/frame-lineage-hc-20261113-01/session` 与 `...-02/session`，profile 后缀 vla/vlb。

| 实际 Stopwatch 窗口 | 批次入口 | sync / submit | 成功 Present | Present 所在空批次 | 先前同线程有非空批次入口的间隔 |
|---|---:|---:|---:|---:|---:|
| 10.0734119 秒 | 975 | 514 / 461 | 461 | 459 | 461 / 461 |
| 10.1809024 秒 | 1023 | 522 / 501 | 501 | 501 | 501 / 501 |

这不是 FPS 提升证据。先前批次可以写持久显示资源，再由空批次 Present；因此“空批次”不证明重复画面，非空批次入口也不证明 GPU 提交/完成，更不证明唯一 title 更新。第二窗口的 batch begin/end 为 1023/1022，是窗口边界穿过批次；整个第二 trace 尾部有一个未结束批次，已如实保留，窗口覆盖仍完整。

两份 JSONL 分别 11,143,711 / 11,352,372 字节，103,483 / 104,542 个事件。所有分析始终 `performance_validated=False`、`unique_game_frames_proven=False`、`goal_complete=False`。实际游戏与构建主机门槛 failed，其他短验证 insufficient，不晋升或计算跨窗口收益。

## 保留的失败和修正

1. 第一 cohort 原生命令与 archive 验收成功，分析阶段因要求通用测量 JSON 的 `scene_verified=True` 而失败。此流程原本将 native 验证放在独立报告。分析器现绑定该报告的 PID/stamp/EXE/PDB、测量名称、截图与统计项；覆盖缺失/错配负例。原失败 result/stderr 保留。
2. 第二 cohort 同样原生验收成功，分析器因最后一条周期样本在 9.971 秒而误判不足 10 秒。现使用同一 Stopwatch 的 `cpu_window_seconds=10.1809024` 作为结束边界；第一窗也重算为 10.0734119。原样本、旧分析及失败不改写。
3. 第一独立总复核将 source snapshot 目录误写为 selected，实际为 files，在读取阶段失败；已更正，错误日志保留。

抽出 `scripts/validate-vertex-compute-cohort.ps1`，后续 cohort 直接调用同一后处理入口。两份已归档游戏分别通过离线验证，不再为分析器修正重复启动游戏。验证入口保护已有验证文件不覆盖；绑定保存的运行标识，不依赖当前父进程环境。没有把原来两次 exit1 的整条 cohort 记录改成 exit0。

## 复核入口与下一步

`scripts/verify-frame-lineage.py` 使用成功离线运行中冻结的分析器重放 JSONL，并复核冻结 EXE/PDB/源码/生成几何、实际进程/模式/原生报告、fixture、负例、原失败和正式身份。最终结果 `artifacts/frame-lineage-proof-20261113-final.json`；原先 896 hashes 的 `...-01.json` 仍保留。

优先补两条缺失的因果链：title 更新及 WaitFlip/回调的实际调用位置；先前 GPU 批次对持久显示资源的写入与后续 Present 消费。需要独立状态/调度 oracle 后才考虑任何节奏改动。现有 r9/r10 C 优化候选仍等待可靠主机交替 A/B；普通预览、正式版本和原始存档身份保持。目标继续 active。
