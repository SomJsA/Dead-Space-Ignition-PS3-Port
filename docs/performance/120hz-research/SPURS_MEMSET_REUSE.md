# SPURS memset 复用候选 r9（2026-11-13）

状态：真实 runner 正确性与三款小游戏原生回归通过，整游戏性能收益待测。目标仍为真实内部 3840×2160、1x、稳定 120 个唯一游戏帧，尚未达成。

## 改动与隔离

沿用 v24/v26 已有的三 LS 缓冲、每 worker 的 TLS heap context 和 busy/OOM fallback，只增加显式 `memset` 重置模式。完整完成态 LS 快照继续保留，正常复用时仍发布完成缓冲，下一 job 避开当前视图；没有启用 snapshot-off。

`PORT_SPURS_JOB_REUSE_LS_MEMSET` 默认 OFF，要求 context reuse 与 LS snapshot 同时 ON，只给 `spurs_job.c` 增加编译定义。普通预览的 builder 显式关闭两个复用选项，普通入口拒绝 context reuse 实验。旧 discard 配置仍保留；没有把此前约 -68% 的旧候选晋升。

研究构建必须显式传 `-ResearchSpursMemsetReuse`。冻结 r9 位于 `artifacts/vertex-compute-game-avx2-20261113-r9`，EXE SHA256：

`54503b78a094664d40b28a7b9a105629ff6b5d44524ebd1cd0f55ed6c2f46160`

此目录沿用 vertex-compute 研究构建名称，但本轮三次玩法全部使用 **ControlClean：compute=0、validate=0、D3D12 debug=0、IQ 环境变量缺席**。实际 geometry leaf=244，direct-stage 位开启，内部渲染 4K，测量窗口每个 speed 样本均 1x。GPU 研究源码和 shader 未改。r8/r9 共同冻结源码中仅 CMake、builder 和 `spurs_job.c` 改变；r9 额外冻结初始化头和 build-port 脚本。

EXE/PDB、CMakeCache、所选源码、shader、生产 `spurs_job.c.obj` 均冻结。ISA 审计解码 13,392,898 条指令，AVX-512 候选为 0；生产对象引用 `memset`、MFC release、coherency unregister，不引用 `DiscardVirtualMemory`。

每 worker 首次 acquire 记录 reset/snapshot 模式。该标记是初始化尝试，**不是完成 job 数或分配成功计数**；三个玩法各观察到两个 memset/retained 标记，归档器拒绝 discard 或 snapshot unsupported。

## 实际 runner 对照

新 fixture 使用真实 `spurs_job.c`、channel、MFC 和 coherency 实现，guest job entry 为确定性的测试函数。Windows 上分别编译默认 full-context clear/copy、旧 discard reuse、新 memset reuse。

- 三种模式均保留原有 37 passed / 0 failed。
- 每模式 64 代 job：入口和完成态的完整 256 KiB LS、所有架构对象字节一致；只排除物理 LS 内嵌存储及 LS 指针身份。三份状态 SHA256 均为 `427183c98bc6201eaf1ae1858bbb327e9f493aed0989786cffdee2fe21d936ad`。
- 每代写满 LS，下一 job 执行期间逐字节检查上一完成快照；完成后再逐字节检查当前快照。
- 置脏 MFC 私有 engine，检查下一代为初始状态、每次 runner 退出已释放 slot；真实 reservation enlist/unregister 后复用 context 的 `coh_listed` 清除。
- 嵌套 job 返回后外层整个 context/LS 均保持，外层完成快照正确。覆盖 LS 分配失败、context 分配失败、fallback OOM，以及 context busy 但 LS 可取得时的回退和 busy 释放。
- 两个 worker 同时停留在 entry，证明 context/LS 地址不同、各自字节及 TLS mailbox 独立。完成发布刻意串行；旧快照视图/handle 是全局变量，**这不是并发读者或通用线程安全证明**。
- 旧模式实际调用 discard 70 次，新模式 0 次。

最终证据：`artifacts/spu-job-memset-oracle-20261113-03`，报告与所有编译输入/输出/状态文件冻结。记录包 `spu-job-memset-oracle-20261113-01/runs/oracle-03` 退出 0，源文件无漂移。首轮 oracle-01 因 clang-cl `/Fo` 指定单个对象但同时传入多个输入而失败；修改为对象目录后 oracle-02、最终 oracle-03 通过，失败日志保留。

## 原生玩法与采样

| Case | Profile | 验证 |
| --- | --- | --- |
| HardwareCrack | hc-stress-120-vhe-20261113 | 固定六反射板布局、运行旋转、前后暂停、私有 PROFILE 不变 |
| TraceRoute | tr-stress-120-vhe-20261113 | 原生 course 前进、前后暂停、stress input |
| SystemOverride | so-stress-120-vhe-20261113 | 原生 clock、active phase、unit counts、前后暂停、私有 PROFILE 不变 |

均是同一 r9、10 秒测量窗口、实际 backbuffer 3840×2160、1x，无 guest memory 写入。TR 报告不提供 HC/SO 那种成对的 PROFILE 哈希，不扩张这项声明；原玩家 PROFILE 另由保护清单逐 SHA 校验。证据分别为 `artifacts/spu-job-memset-{hc,tr,so}-20261113-01/session`，含原始 native 状态、图片、CPU/QPC、环境、存档 watcher 和日志。

HC SPU TID 86800：CPU 10015.625 ms / 平均 0.9935 核，窗口 655 个壁钟栈样本；`spurs_job_reuse_ls_acquire` 50，其中 49 个映射至 `spurs_job.c:223` 的 memset；`spu_run_spurs_job` 23，完整 context initializer 不再列为叶热点。另有 x8_trunc0 50、x8_st 33、x8_narrow 32、float RZ active 28。

渲染 TID 93400：CPU 5890.625 ms / 平均 0.5843 核，643 样本；frame_clock 188、rsx_fetch_attrib 153、GPU wait 61。另两 PPU 平均约 0.3038/0.0201 核。一个 PPU 的最大暂停为 29.2306 ms，必须保留此采样扰动；SPU 最大暂停 0.5748 ms。

这些是热点定位。与上一轮 r8 的不同时间窗口比较，只能说明代码路径/热点变化，不能把样本数差额换算为 CPU 百分比或 FPS 收益。三组 host screen 均 failed；没有稳定主机相邻 A/B，也没有前台唯一游戏帧来源证明，不晋升。

## 独立复核与后续

[机器证据](spurs-memset-reuse-20261113.json) 独立校验 **902 项文件哈希**、三份状态、三组 native 玩法、原始栈/采样器/PDB 身份、生产对象 reset/cleanup 符号与保护清单。`spu-job-memset-evidence-20261113-01/runs/verify-01` 退出 0，源码无漂移。

现有发布、v2/v5、merged 普通预览和原玩家 PROFILE 身份保持；两仓暂存区空。本轮无图片读入上下文。原生小游戏 Probe/采样进程均退出。

下一步：为冻结 r8 与 r9 准备各自独立、身份可复核的 CPU clean 启动路径，待主机条件允许做同场景交替 A/B。现有 cohort 要求 mutable EXE 与当前所选源码匹配，不能用已经修改的工作区直接冒充 r8。保持 r9 实验状态，结合新 SPU 叶热点继续寻找可证明等价的 C 优化。不要跳过全 LS 清零、取消完成快照或以游戏加速凑 120。
