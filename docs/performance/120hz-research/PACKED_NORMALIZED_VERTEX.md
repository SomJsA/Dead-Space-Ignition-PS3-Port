# r19：严格浮点环境下的归一化整数 SIMD（2026-11-13）

状态：全状态/浮点 oracle、实际代码生成审计和三小游戏原生4K1x回归通过，收益待测。持续目标 active；没有证明4K120唯一游戏帧。默认 OFF，不替换正式/普通试玩入口。

## 目标与实现

r18实际栈的UB归一化源行与实际COFF显示逐分量 `divss`。CMP已有编译器 `divps`，本轮没有重复实现CMP。新 `PORT_RSX_VERTEX_PACKED_SIMD` 默认OFF，要求已启用 `PORT_RSX_VERTEX_SIMD` 和已验证的Clang编译器；只对UB/S1的2..4分量提供并行整数转浮点/除法。单分量、源/输出重叠、精度异常未屏蔽时保持标量。原子runtime selector仍为现有 `D3D12_VERTEX_SIMD`，runtime0覆盖回退。

精确读取2/3/4个字节或2/3/4个BE s16，不扩大访问范围；只写实际分量，缺省常量保持。S1的 -32768/32767 行为也保留。源地址解析、分频、动态映射、inline/main/local、未知类型、r18 float/half整数解码不改。新计算只有有限整数精确转float，以及除以正常非零常数，可能触发的计算异常为inexact；精度未屏蔽时的顺序写入必须保留。

## 发现并修复的真实编译器语义差异

首版 `_mm_div_ps` 输出位一致，却在case24/mode1的完整状态检查中将MXCSR从期望 `1FA0` 变为 `1FA1`，多出invalid标志。两次失败产物01/02原样保存。

实际COFF重定位证明：编译器因只存低两个分量，把UB与S1分母常量的高两槽改成0，产生额外0/0。对应常量为 `__xmm@0000000000000000437f0000437f0000` 和 `__xmm@000000000000000046fffe0046fffe00`。这说明只比较输出无法证明等价。

候选改为函数内 `#pragma STDC FENV_ACCESS ON` 的受约束向量除法，并在UB/S1 case内约束标量fallback，防止编译器重新向量化回退而改变未屏蔽异常前的写入顺序。不能只对intrinsic表面添加注释。最终r19实际COFF中6处packed除法的4槽分母均非零，负对照02有两处分母含零的除法；审计保存实际对象、反汇编和常量重定位。6与9是代码中不同分支的指令数量，不是运行时间收益。

## 原生 oracle

最终 `artifacts/packed-normalized-oracle-20261113-04/report.json`：

| 检查 | 数量 | 口径 |
|---|---:|---|
| 完整状态 | 263,168 | 每例分别runtime0/1；状态/guest buffer/解析序列/默认值/canary/MXCSR |
| 密集检查合计 | 25,211,840 | 每例两个候选模式，包含原float/half覆盖 |
| 新增UB/S1密集输入 | 8,421,376 | 每个8/16位输入、16种对齐、1..4分量；轮换16个MXCSR设置 |
| 精度屏蔽、其余异常mask组合 | 12,288 | 其余五位32组合、舍入/FTZ/DAZ/sticky环境 |
| 真实未屏蔽精度异常组 | 27,648 | 32种其他mask、各个可能首次inexact分量位置；每组reference+candidate0/1三次异常 |
| 源保护页 | 960 | float/half/default/UB/S1精确读取边界 |
| 目标保护页 | 960 | 精确输出与前置canary |

27,648组共82,944次被捕获的实际SEH浮点异常，比较异常代码、异常上下文MXCSR、异常前输出及canary。不是对“应该回退”的模拟。陷阱前清除sticky位，保留其他mask与舍入/FTZ/DAZ控制；部分env编号因此重复控制组合，数量不代表全部唯一控制状态。正常/NOFREQ/typed-debug三个原生进程分别执行，typed消息保持。先行03已通过288组/进程的精度异常检查，04扩大其他mask覆盖；两者原样保留。

编译沿用实际r17 fetch flags（/O2 /Ob1、-O2、/clang:-O3、-msse4.1、ffp-contract=off、fno-strict-aliasing等），reference为冻结r17标量C，legacy为独立旧header邻接目录，candidate加入两个SIMD宏。旧alias反例仍复现，新实现仍符合标量。共同header来源限制与r18保持：formats.h有旧PDB checksum；fetch.h匹配编辑前快照但无旧PDB条目；commands.h为两侧共同current copy，无checksum不能当作匹配。没有把这些覆盖称为穷尽证明或性能验证。

日志 `artifacts/performance-research/packed-normalized-vertex-20261113-01`，oracle/diagnostics退出1，strict-fenv/all-exception-masks退出0。所有编译、链接、原生stdout/stderr及warning保留。

## 冻结与关闭开关证明

`artifacts/vertex-compute-game-avx2-20261113-r19`：

- EXE SHA256 `e0108468223b6d3f8f84dae3d06951a2f3d32d5d2e085c31f1a2301705199a73`
- PDB SHA256 `7d8464e139aeefc828660786a944c5b9a45d3144e295774af05f3f707156dc0b`
- 实际fetch对象 SHA256 `04d4605d832a4d645044d92ca84c39aee612c48a7954c03804bb8a3b98c0033f`

r18→r19 cache只新增 `PORT_RSX_VERTEX_PACKED_SIMD=True`（r18未定义此key）；另外有明确fetch/helper源码变动。五个实际observer对象 main/GCM/backend/sysprx/timer 全与r18逐字节相同，几何四项也相同。所有原时钟、kick wait、1x、60Hz tick保持，不用游戏加速伪造帧数。实际fetch编译命令恰有base与packed两个宏，并由编译命令证明哈希、manifest、prepare互相核对；stage `port/ds-ignition/probe-freeze-vertex-compute-game-avx2-20261113-r19`。

整EXE反汇编13,398,114条/AVX512候选0；fetch有8个PSHUFB、无硬件half转换。此审计不证明所有CPU/DLL兼容或运行收益。实际对象、5 observer对象、Ninja/cache/构建日志分别保存。

去除新宏但保留r18的base SIMD宏，使用实际r19 flags比较冻结r18/r19 fetch：去空行及行首尾空白后7,121行完全相同，原始预处理输出分别362,474/362,473字节，不能声称原始字节相同。首次比较因相对输入路径在build cwd下找不到而exit1；修正绝对路径后在新目录02通过，原错误保留。缺base SIMD的构建在创建输出前拒绝，普通launcher也拒绝packed-only合成manifest；未启动游戏。

## 三游戏、元数据失败与实际路径

冻结r19、VertexSimd1、RZ1、内部3840×2160、原1x、120输出上限、独立私有存档：

| cohort（20261113-01） | 原生功能 | 选定请求 | 准备PUT值被观察 |
|---|---|---:|---:|
| packed-normalized-hc（vya） | 布局、运动、暂停通过 | 510 | 510 |
| packed-normalized-tr（vyb） | course/输入/测量通过 | 609 | 609 |
| packed-normalized-so（vyc） | clock/phase/unit/暂停通过 | 604 | 592 |

三者均没有guest memory写入。HC/SO私有PROFILE前后哈希保持，TR无等价的PROFILE hash断言。SO有12个准备值未被快照捕获、最终消费PUT前进的记录；精确marker身份和完整多pass scope仍对应，missing观察时间不填0。请求和PUT值不是唯一游戏帧。

首次HC的原生archive已通过，但新校验因session build-option白名单漏记packed开关而exit1。没有重跑游戏或改写原session/result。用session EXE/PDB哈希与冻结实际编译命令证明重新绑定，在 `packed-normalized-game-20261113-02/hc-offline` 离线补齐验证/marker/scope，`packed-mode-validation.json`明确记录原字段缺失及证据来源。修正白名单后TR/SO原session已记录该开关。不能把原HC命令exit1改称exit0。

HC额外clock观察+stack sampler，真实walker TID58944，实际窗口639快照/pre-render379，最大suspend0.3636ms。用实际EXE/PDB与源MD5绑定，窗口内捕获新S1 helper的1个叶样本，证明此新路径实际执行；本次没有UB helper叶采样确认，不能据此说它未执行。原始symbolizer、PC-1与源码片段全存。样本数不是CPU占比，不与r18的样本计数作速度比较。

三游戏host screen均failed，当前只有正确性结论。额外分支、getcsr、strict FP及布局成本可能抵消并行除法收益；保持实验状态。HC有栈采样/clock诊断，不能拿这些回归数据做性能A/B。后续主机允许时应统一诊断关闭状态与实际场景，比较r18 SIMD1和r19 SIMD1（其他设置相同），并保留r19 runtime0回退对照；r19 runtime0还关闭float/half，不能单独隔离新增整数路径收益。

独立复核：`scripts/verify-packed-normalized-vertex.py`；最终 `artifacts/packed-normalized-proof-20261113-final.json`，重放frame/marker/scope并校验实际样本、原生对象、错误归档、正式发布/原PROFILE、两级暂存区。目标仍active，无新截图；用户手动额度重置已完成，自动使用0次、一次授权关闭。
