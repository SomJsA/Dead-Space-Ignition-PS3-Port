# r16 提交跨度与 r17 FIFO 唤醒等待候选

2026-11-13。长期目标保持 active：真实内部3840×2160、1x、稳定120个唯一游戏帧尚未完成。本轮实现一个默认关闭的调度候选，并取得批次开始前真实热点证据。候选仅通过功能回归，性能待测；普通试玩、正式发布、原始玩家PROFILE保持。

## 实际改动与隔离

SDK 已有 `cellGcm_fifo_kick_wait()`：启用时等待已有的自动复位事件，关闭时回退 `Sleep`；guest fence 的 dry-queue 查询会发出 kick。SDK通用启动器已调用它，而本项目主循环此前仍直接 `Sleep(sleep_ms)`。

新增默认OFF的 `PORT_RSX_FIFO_KICK_WAIT`，仅在 main.cpp 的现有轮询等待位置选择该函数。超时仍取原来的1/2ms参数；没有修改 `next_tick += 16666667`、guest clock、catch-up、flip完成、命令队列、几何算法或游戏控制规则。被提前唤醒时仍按真实guest时钟判断是否应触发60Hz tick。这是减少等候尾部的候选，不足以单独完成唯一帧4K120目标。

| 冻结构建 | 等待方式 | EXE SHA256 | PDB SHA256 |
| --- | --- | --- | --- |
| r16 | 原 `Sleep`，提交诊断基线 | d496335e9ad5b2c3b8c5f41a72ecaa29fe63bf99e2f3f7a669728a2967181f0b | 9c379f85eaa096f89e2ca88e8a2a25d1f0ceacaf8665b051e2f9fed2cc94c14d |
| r17 | 原有kick事件等待，实验候选 | efc1e3909f42bef47cb57bb09ea95a4b3873b66bbf16f7940747cc43375a2662 | bb3e44b9ce89e73fff66f9b831fcadbcb3ddc5dc3f2c1589dd83a4e94716b092 |

两版本全部CMake缓存选项仅 `PORT_RSX_FIFO_KICK_WAIT=False→True` 不同；共同选定源码、几何四项生成文件一致。五个保留的原生对象中仅 main.cpp.obj 不同。实际COFF调用重定位确认r16没有、r17恰有一次 `cellGcm_fifo_kick_wait` 直接调用；另有一个源码局部main编译命令证明，prepare核对其摘要和开关。两版ISA各13,397,916条、0个AVX512候选。

普通预览入口拒绝kick研究构建。旧r15/未收集提交诊断的构建在cohort输出/启动前被拒绝；第三个最小合成manifest不含游戏EXE，用于直接验证普通入口的kick隔离规则。三项guard均通过，未启动游戏。

## 保持默认关闭的提交观察器

沿用 `PORT_RSX_FRAME_LINEAGE` 默认OFF，仍只在原来的五个TU编译。新增wrapper开始、实际walker PUT快照、wrapper结束三个事件，以真实日志event seq关联。PUT快照位于walker原有读取及acquire fence之后，未把外部探测值替代实际消费值。wrapper之外的空闲早退保持原样。

新增只读提交准备事件：在 `cellGcmAddressToOffset` 成功写出offset后，对已审查LR E0384记录当前EA、offset、guest TID、context和control寄存器。没有改生成PPU、加入所有VM写入的全局hook或把观察点叫作精确PUT store时间。

实际r16/r17 PDB的MD5重新绑定生成PPU000、实际HLE注册单元、GCM和main；原ELF的E0350..E03A8独立解码22条PPC、13项关键断言。它调用 GetControlRegister，执行sync，把context.current转换为IO offset，返回E0384后在E0390写PUT。原C文件中若干旧NID注释与实际注册不符，分析以编译绑定的注册单元为准。注册单元原文件、两个stub、函数片段、原PPC字节、参数和PDB输出均冻结。

准备事件发生在返回/PUT写入之前；后续可能有host调度、回调或trampoline。首次相等PUT快照只是“观察到匹配值”，没有给每次PUT store建立唯一写入身份，不能宣称得到精确发布时间或全部提交因果。

## 首次拒绝揭示多次walker调用

r16实际HC功能、原生布局/运动/暂停/私有PROFILE、4K1x和marker验证通过；整条cohort原退出码1保留，因为第一版分析器要求准备出的PUT恰好等于最终消费marker时的PUT。有3个样本中，walker先看到准备值，经过一次处理，之后PUT又前进，marker在下一次walker调用才消费。

没有重跑或改写原游戏数据。分析改为用同一request token、context、原始EA和IO cursor核对已审查的post-flip形状：currentEA=markerEA+20、准备offset=实际marker IO cursor+20；同时保留首次相等PUT观察和最终消费快照。3个后来前进的PUT及多次处理被显式记录。新增“双次walker/后来PUT前进”正例，原有17项坏证据拒绝和负QPC保留检查继续通过。r16归档数据离线重放通过。

## 功能回归范围

全部以下运行：ControlClean、原CPU顶点路径、RZ1、FORCEoff、完整LS快照、120输出cap、内部4K，逐测量样本1x。

| 构建/场景 | 归档 | 验证结果 | 测量窗请求数 |
| --- | --- | --- | ---: |
| r16 HC | fifo-submit-hc-20261113-01 | 原生功能通过，提交分析离线修正；原exit1保留 | 460 |
| r17 HC | fifo-kick-hc-20261113-01 | 布局/运动/暂停/私有PROFILE通过，含原生栈采样 | 454 |
| r17 TR 重试 | fifo-kick-tr-20261113-02 | 原生course区间、压力输入及请求采样通过 | 604 |
| r17 SO | fifo-kick-so-20261113-01 | 原生clock/单位数/活动阶段/暂停/私有PROFILE通过 | 606 |

各请求均对应已审查提交形状和实际PUT快照，数量不代表唯一模拟帧或GPU内容身份。TR脚本没有HC/SO同样的PROFILE前后哈希断言；正式原始PROFILE另行独立哈希保护，不外推验证范围。

SO的606个请求中595个捕获到原样的准备PUT，另11个在walker读取前PUT已前进；这11个仍通过真实marker EA/IO cursor/context和消费快照对应，没有伪造一个未观察到的中间值。它们缺少准备值首次观察时间，相关分布只含595项。最终复核首版错误要求606个中间值全部可见而失败，原失败保留；补入“值未捕获但真实消费有效”的正例后按实际覆盖范围复核，没有改写原生回归结果。

首次TR `fifo-kick-tr-20261113-01` 在测量前失败：前缀读取从30.086s/course159.1165跳到33.751s/course188.3181，phase仍0，越过目标160允许的上界180。失败未被改称通过；原始prefix、session/stdout/stderr、私有PROFILE和错误结果独立冻结。同参数、全新私有恢复的第二次通过。不能从这次失败或重试推断游戏提速。

所有游戏运行的host筛选均failed；r17 HC还增加原生栈暂停，和r16采样设置不同。因此这些运行不能作为速度A/B，即使计数看起来有差异。未来须相同诊断配置、同场景及合格主机交替测试，候选继续未晋升。

## 独立原生检查

- 实际kick API在环境0/1两个原生进程中共18项检查：信号只消费一次、未信号零超时、worker信号所有权、关闭回退及8项FIFO/flip状态字段不变；没有通过耗时阈值宣称收益。每个进程还跑原SDK22项FIFO检查。
- 新只读提交helper的64组完整PPU context比较通过，覆盖开关、已知/错误LR、参数低32位、null及禁用时无效指针；helper不访问guest内存。完整A2O/模块集成另由真实GCM和游戏证明。
- 真实GCM加实际scope logger的原SDK22检查通过；5个原生drain scope验证通过。
- 分析器17项坏证据拒绝、负QPC显式保留、多次walker及PUT前进正例通过。
- 后续补充PUT值未原样捕获的正例；缺失时间保持缺失，没有用0补齐样本。
- 实际GCM编译参数仅关闭研究宏，r15/r16两份477,313个预处理C token相同。原始约3MB文件留在磁盘，未整段读入会话。

## 改变下一步选择的证据

r16的460个测量窗请求全部找到首次相等PUT快照，3个最终消费PUT已前进。单次不稳定主机的观察墙钟如下，不是CPU百分比或提速：

| 观察跨度 | p50 ms | p90 ms |
| --- | ---: | ---: |
| request→准备offset | 0.0031 | 0.0038 |
| 准备offset→首次观察相同PUT | 0.98875 | 2.43265 |
| 首次相同PUT观察→marker读取 | 17.98425 | 20.56562 |
| 处理起点→首个非空后端批次开始 | 12.49045 | 15.06497 |
| 首个批次开始→marker读取 | 5.4453 | 6.11069 |

“处理起点”取实际首次相同PUT快照，跨多次walker时保留所有处理范围；没有把最终消费调用才开始的时间误当全部处理起点。各项中位数不能直接相减分配原因，尚无精确PUT store身份。

r17 HC依据同一真实trace确定walker TID21656，再使用归档原生栈、实际Stopwatch窗口和原生PDB。642个窗口快照里370个位于“观察PUT→首批次开始”的时间并集；这些样本中192个leaf为 `rsx_fetch_attrib`，28个为 `upload_tris_vp_ix`，13个为 `cellGcmResolveIO`。源码行按实际PDB MD5匹配，非leaf return PC按PC-1关联。所有原始symbolizer输入/输出、CSV、报告和源码局部片段冻结。

样本包含等待、采样偏差及最高0.6578ms的短暂线程暂停，不能当函数CPU占比或性能收益。它们把下一步原生C工作指向原CPU顶点fetch/格式解码/地址解析路径；须沿用端序、缺省分量、inline/frequency、映射边界、NaN及FP环境等价oracle。此前GPU捕获复制成本和低复用缓存的反例仍保留，不据本次结果自动晋升旧分支。

唤醒等待可能减少尾部空等，但大段处理仍在原CPU路径。真实4K120还缺全physics/dt消费者、唯一更新/内容身份及完成调度证明，不能以120 cap或重复Present完成目标。

## 留存与继续

实验原命令/负载/源快照/错误在 `artifacts/performance-research` 对应 `fifo-submit-*`、`fifo-kick-*`、`fifo-pre-render-stacks-*`；冻结EXE/PDB、五对象、编译命令、预处理文本、原始trace、回归及失败都保留。独立复核脚本 `scripts/verify-fifo-submit-kick.py`，最终 `artifacts/fifo-submit-kick-proof-20261113-final.json`。

继续保持r17为隔离研究候选，先推进有真实热点支持的CPU fetch等价优化，再在可比主机测试唤醒候选的收益/尾部与CPU成本。普通试玩、正式/v2/v5、原PROFILE、r9/r10/r15身份受保护。额度重置仍为用户手动完成、自动消耗0次、一次性授权关闭；本轮无新截图。
