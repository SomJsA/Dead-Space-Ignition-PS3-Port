# 默认关闭的游戏 GPU 顶点路径（2026-11-13）

已将原生 C packet/batch、CPU 回退和 D3D12 compute executor 接入实际游戏 renderer。HC/TR/SO 的原生 4K、1x 短流程，以及 SO 强制整帧 CPU 回退均通过。**实验仍默认关闭，未切换正式发布或可玩预览；未证明实际提速或稳定 4K120。**

权威汇总为 [vertex-compute-game-20261113.json](vertex-compute-game-20261113.json)，独立复核了 2033 项文件哈希。源代码、命令、原始 stdout/stderr、主机计数、私有存档、内存观察、图片和失败记录都保留。

## 当前冻结版本

`artifacts/vertex-compute-game-avx2-20261113-r4/DSIgnitionProbe.exe`，SHA256：

`40f217f4a4bd2817daf68fe1f85f3e69a48ab9fa213e42bdde6f37974a051e57`

同目录包含 PDB、CMakeCache、生成的 shader C 字符串、完整选定源码副本与 manifest。13,390,152 条指令的 ISA 审计未发现 AVX-512 候选。前三个冻结版本也保留；不能拿它们的结果替代 r4。

可变构建目录仍为 `port/ds-ignition/build-vertex-compute-game-avx2-20261113`。每次增量构建前，旧原始编译日志已另存到对应实验的 `compiler-logs`；记录器也保存完整输出。发布/旧预览和原始玩家存档哈希复核一致，两个暂存区为空。

## 实际接线

`PORT_RSX_VERTEX_COMPUTE=OFF` 是默认值。只有隔离研究构建开启它，普通预览入口在 PrepareOnly 阶段也拒绝该构建。shader 来自构建时嵌入的已验证 HLSL，不读取工作目录中的任意 shader 文件。

`rsx_d3d12_vertex_producer.inc` 在原 `upload_tris_vp_ix` 的同步 draw 回调中复制源、构建 batch/run，并始终推进原 CPU VB/IB 偏移，预留回退空间。GPU run 仍服从 `ix_can_continue`；连续 256 索引块保持一条三角形流及首次索引缓存。

中途容量失败时，整个未结束 run 从不可变快照物化到其 CPU 预留区，keys 播种原 stamp/slot 缓存，再 rewind 当前 batch 尾部并继续原 CPU 路径。此前 GPU draw 不受影响。整帧 slot 不可用时，逐 record 物化到预留区。scratch 和原缓存表在接受 GPU run 前分配。

render_frame 在 Reset 后、graphics setup 前录制一次 compute；实际逐 draw 切换 GPU/CPU VB 与 IB。GPU 使用全局 job 索引和 BaseVertex=0，CPU 保留局部 IB 和原 VB 偏移。Execute 后立即 Signal executor fence，随后才处理原 pending label 等待/退役；collect 确认后才能复用 slot。clear/sync/帧切换会清理 producer batch，但不丢失已复制到 GPU slot 的输入或其 lease。

## 原生复制瓶颈与修正

最初三个 HC 尝试未完成自动摆放。r3 最后统计的 snapshot 12467.287 ms 中，VirtualQuery 占 12359.603 ms，约 99.1%；这是同次诊断的分阶段开销，不是相对旧版的 FPS 对照。只在单 draw 内缓存权限区域仍不足以消除大量调用。

r4 使用 `rsx_vertex_snapshot_copy.h/.c`：在本进程内以有界 ReadProcessMemory 同时完成可读范围检查与复制，短读不作为成功，不沿用跨 draw 的权限缓存。Microsoft [接口说明](https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-readprocessmemory) 要求请求区域全部可读。这里仍不锁定源内容，不能排除并发 guest 写入。

原生测试验证了 4096 组可读/只读/非对齐复制，以及 10 个 NULL、别名、溢出、超容量、跨不可读页、guard、未提交页负例；guard 保留、未提交页未被提交、vectored fault=0。没有把现有 MFC 的“已提交”位图误当“可读”证明。

进一步直接抽取 **r4 实际 renderer 的倒序原地 BE 索引展开代码** 编译对照：512 组 16/32 位输入、3 个超范围 key 拒绝与前后哨兵通过，16 位样本覆盖全部 65536 个值。参考实现正序读取独立输入，能检出错误的原地覆盖。来源 SHA 与 r4 manifest 匹配，见 [原生复制/索引报告](vertex-snapshot-copy-20261113.json)；包 `vertex-snapshot-copy-20261113-02`，EXE/PDB 冻结。

## 实际游戏验证

每组使用独立 profile，实际 backbuffer BMP 头与日志均为 3840×2160；正式观察窗口的速度文件及游戏原生状态按 1x 核对。窗口各 10 秒，HC 还核对六反射器布局/旋转/暂停，TR 核对 course 运动及前后暂停，SO 核对原生 clock、active phase、单位数量和前后暂停。

下表是最后日志的**整会话累计下界**，包含启动、布置、暂停和测量，不能按 10 秒相除算 FPS；启动阶段可用 4x。job 也会跨帧重复，不代表唯一顶点或唯一游戏帧。

| 场景 | 完成的 VB 对照 | 逐位一致 job | 实际 GPU draw | 实际 CPU draw |
| --- | ---: | ---: | ---: | ---: |
| HC | 1004 | 107408673 | 396470 | 252753 |
| TR | 1552 | 43894580 | 831266 | 66091 |
| SO | 1493 | 15079574 | 472868 | 61954 |
| SO 强制整帧回退 | 0 | 0 | 0 | 1041936 |

前三组共 4049 次已确认的完整 VB 对照、166382827 个 job，未见位差异；55953 次 VB 切换。HC 自然触发 3005 次 run 接管；SO 强制回退执行 2880 次，dispatch=0。日志未见 D3D12 severity 0/1，记录到 severity 2 的 clear-value 警告，未将其隐藏。

对应包：`vertex-compute-game-hc-20261113-05`、`vertex-compute-game-tr-20261113-01`、`vertex-compute-game-so-20261113-01`、`vertex-compute-game-so-fallback-20261113-01`。

已查看一次六张开始/结束图的缩小拼图：`vertex-compute-game-qa-20261113/actual-gameplay-montage.jpg`，368729 字节。棋盘、光路、赛道、单位和 HUD 可见，前后状态变化，未见明显缺失几何或贴图；这不是逐像素控制组等价证明。原图与 QA 记录保留，勿重复把原始 4K BMP 内联进会话。

## 开关与保留失败

研究 EXE 中 `RSX_VERTEX_COMPUTE=0` 走原 CPU；`RSX_VERTEX_COMPUTE_VALIDATE=1` 加 CPU shadow、全容量 poison/readback 和逐位检查；`RSX_VERTEX_COMPUTE_COPY_MODE=query` 保留旧查询方式，默认 readprocess；`RSX_VERTEX_COMPUTE_FORCE_FALLBACK=1` 强制整帧 CPU 物化。参数和环境均记录在 probe session 中。

HC01 因 wrapper 漏传 ShaderPreload 所需独立 cache，在启动游戏前拒绝。HC02/03/04 因光标未按预期移动而停止，均为 incomplete，未记作游戏通过；原始 session 和 partial archive 保留。r2 增加了阶段计时、实际 graphics 计数与诊断 CPU shadow；r3 增加了系统查询计时和 info queue；r4 改为 checked native copy 后，HC05 才完成流程。

默认 OFF 的实际 runtime 静态库也重编并冻结：`vertex-compute-default-off-20261113-01`，lib SHA `3341e0fdc59767ec28cef5d15dfb1aa846891679b6cd6ed4d7b63b6f71e7cabb`，未重链接旧游戏 EXE。记录器 6 项回归通过，普通预览研究构建拒绝测试通过。

## 性能与下一步

所有主机 idle screen 都 failed/insufficient。诊断模式会额外计算 CPU shadow、填充旧诊断 VB/IB、扫描/读回整个 GPU 容量，所以原始日志中的 FPS 不能作为新路径收益。四组均为隐藏私有 Probe，前台扫描输出未验收。最终 process 按自测协议停止，最后尚未确认的少量提交不包含在上述下界中。一般 live guest 同步、完整游戏流程、音频、设备移除/Signal 失败及正常关闭等仍未完成验收。

下一步先减少 HC batch 已满后仍逐 draw 构包/复制的浪费，并考虑合并同 packet 内重叠的 interleaved source span，保留首次值、频率、舍入、跨块三角形和完整回退。改 packet 布局时必须重跑 CPU/GPU 格式/索引 oracle，不能只看新游戏画面。随后做非诊断路径功能回归，在主机条件允许时，用同一冻结 EXE 的 CPU/GPU 开关做交替 A/B，并继续核对真实 4K、1x、唯一游戏帧和尾帧。持续目标 active。
