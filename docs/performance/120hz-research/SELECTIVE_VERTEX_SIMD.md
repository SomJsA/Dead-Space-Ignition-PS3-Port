# r18：选择性 SSSE3 顶点解码（2026-11-13）

状态：正确性与三小游戏原生回归通过，性能收益待测。持续目标仍 active；没有证明真实唯一游戏帧 4K120，也没有晋升普通试玩入口。

## 根据与修改

r17 的真实 walker 栈中 `rsx_fetch_attrib` 为 pre-render 主要叶热点。复查 2026-11-07 的 SSSE3 候选及其微基准：单 float 分量存在退化，而若干多分量格式有改善。该旧结果只用于选择实验范围，不能代替本次游戏 A/B。此前退化的 prepared vertex plan、间接解码调用、持久地址缓存等仍关闭。

沿用原整数位运算 BE float/half SSSE3 helper，只在实际 runtime selector 开启、分量数 2..4、源和目标虚拟地址范围互不重叠时调用。单分量保持原标量；未知类型仍先产生原 VTXTYPE 消息，再按 float fallback 解码。地址解析、分频、默认常量、inline/main/local 选择、缺省分量及原有 read/store 顺序保持。

新 `rsx_vertex_simd_disjoint` 采用 uintptr 差值检查重叠；发生重叠时恢复顺序标量语义。旧 SIMD 在输出指向源后四字节时确有反例，本次原生 harness 会先复现旧反例，再要求候选与标量逐位一致。整数 half 解码保持旧非正规数映射为带符号零以及 NaN payload/signaling 位，不使用 F16C 或硬件 half 浮点转换。这里证明的是旧移植实现的行为等价。

选择器初始化增加一行 `[VP-FETCH] startup_requested=1 actual=1`，没有每顶点计数或输出。构建通过现有默认 OFF 的 `PORT_RSX_VERTEX_SIMD`；普通 launcher 拒绝此 research manifest，cohort 在旧 build 请求 SIMD1 时于创建输出/启动游戏前拒绝。冻结准备须通过实际 fetch 编译命令证明。启动环境额外记录 `VP_NOFREQ`、`VTX_TYPEDBG`，本次三游戏均未设置。

## 严格 oracle 与失败记录

实际 r17 fetch 编译参数作为基础：clang-cl、/O2 /Ob1、-O2 /clang:-O3、-msse4.1、-fno-strict-aliasing、ffp-contract=off 等均保留，重定向输出/依赖，重命名 reference/legacy 公共 API；legacy/candidate 加 SIMD 宏。reference 使用 manifest 校验的冻结 r17 C，legacy 的旧 helper 与旧 C 相邻复制，candidate 使用 r18 源。reference 不定义 SIMD 宏。

最终 `artifacts/selective-vertex-oracle-20261113-03/report.json` 通过：

| 检查 | 用例数 | 范围 |
|---|---:|---|
| 完整状态 | 263,168 | 每例分别执行 runtime0/1，检查 RSX 状态、内存、输出、解析调用顺序及 canary |
| 密集位解码 | 16,777,792 | 每例两个候选模式；全 half 位模式、对齐/分量和确定性 float 数据 |
| alias | 27,984 | 含源/输出及状态/输出重叠 |
| masked vertex | 11,472 | 默认常量和 mask 的完整状态检查 |
| 源保护页 | 576 | 精确访问长度，禁止多读 |
| 目标保护页 | 576 | 精确写入长度，禁止多写 |

三个原生进程：正常分频、VP_NOFREQ、typed-debug quick。每个包含 16 种 MXCSR 组合：四种舍入、FTZ/DAZ 与预置 sticky 位。typed-debug 四种消息各恰好出现两次（reference/candidate）。所有格式、未知 fallback、size0/>4、stride0、32位 offset wrap、动态解析映射等由 harness 覆盖。用例数不等同于游戏覆盖率或穷尽证明。编译 warning 原样保留，未当作通过的性能证据。

保留两个先行尝试，不能把其来源限制擦掉：

- `...oracle-01` 语义检查通过，但旧 helper 的 include 搜索顺序存在来源绑定缺口；已写 `provenance-note.json`，不用作严格旧 header 独立绑定证明。
- `...oracle-02` 在编译前因错误要求所有 declaration header 都有 PDB MD5 而 KeyError，exit1 保留。
- 最终03将共同 header 复制给两个 TU。`rsx_vertex_formats.h` 有旧 PDB MD5 且匹配；`rsx_vertex_fetch.h` 无 PDB 条目但匹配编辑前快照；`rsx_commands.h` 无 PDB 条目，作为两侧共同 current header 记录哈希。缺失的 checksum 绝不视为匹配。冻结 reference C 和旧 SIMD header 的独立哈希另存。

对应研究日志：`artifacts/performance-research/selective-vertex-oracle-20261113-01/runs/{native,native-frozen-headers,native-shared-header-attestation}`；结果依次 0、1、0。

## 构建、隔离与实际执行

冻结目录 `artifacts/vertex-compute-game-avx2-20261113-r18`：

- EXE SHA256 `278273432a7cd45f82fa04bc96ba632ddbc1795738af3b892f9bd879ffb66443`
- PDB SHA256 `002442519045ed4b445670ea8c40e861e9a6bc7259ac9d1e5e4e287889d50b1c`
- fetch COFF SHA256 `e11fa6fbd3d02e20cbaf567b1e6abc28e99ed268ac250d80f7e625d76f163399`

r17→r18 CMake cache 仅 `PORT_RSX_VERTEX_SIMD False→True`。另外确有上文 fetch/helper 与 backend startup log 源码修改，不能称为纯 flag 对照。5个 observer 实际对象中只有 backend 不同，main/GCM/sysprx/timer 对象与 r17 相同；几何4项与 r17/r10 相同。原时钟、kick wait、1x 及60Hz tick 保持，未通过游戏加速制造帧数。

实际 fetch 编译命令恰有一个 `-DRSX_VERTEX_FETCH_SIMD=1`，包含 SSSE3 参数，manifest 保存命令证明哈希。`selective-vertex-fetch-object-20261113-01` 冻结实际对象及 `rsx_fetch_attrib` 反汇编，含5个 PSHUFB、无硬件 half 转换。完整 EXE 反汇编13,398,015条，AVX512候选0；这不等于已在所有目标CPU或DLL路径上验证。

`selective-vertex-off-20261113-01` 使用实际 r18 fetch flags，对冻结 r17/r18 C 去除 SIMD 宏后预处理，原始输出字节完全相同（230,696 bytes，4,878条非空行）。宏使用 `defined(...)`，定义为0仍会启用，故此处必须完全去除宏。该检查仅适用于 fetch TU；backend 有明确的一次启动日志修改。

原生5对象、Ninja、cache、构建/配置日志见 `selective-vertex-native-build-20261113-01`；owned stage 为 `port/ds-ignition/probe-freeze-vertex-compute-game-avx2-20261113-r18`。旧 r17 冻结和普通预览 EXE 保留。

## 三小游戏与栈证据

全部使用冻结 r18、SpuFloatRz1、VertexSimd1、120输出上限、内部3840×2160、1x。这里的120是上限设置，不是实测唯一游戏帧结论。

| 冻结 cohort | 功能 | 选定请求匹配 | 捕获到准备PUT值 |
|---|---|---:|---:|
| selective-vertex-hc-20261113-01（vxa） | 原生布局、运动与暂停通过 | 453 | 453 |
| selective-vertex-tr-20261113-01（vxb） | 原生 course、输入与窗口通过 | 593 | 593 |
| selective-vertex-so-20261113-01（vxc） | 原生时钟、phase、unit、暂停通过 | 604 | 593 |

HC/SO 私有 PROFILE 前后哈希保持；TR 没有等价的 PROFILE hash 断言。三项均未写 guest memory。所有 native session/stdout/stderr、私有输入、测量和原始 JSONL 已归档；没有靠观察画面给出回归通过。SO 的11个准备PUT值未被walker快照捕获，实际消费PUT已前进，精确 marker/EA/context/IOcursor 对应仍完整，缺失的观测时间不能填0。HC另有4个 consuming PUT 前进记录。请求/PUT/Present 都不能直接当唯一游戏帧。

HC 额外启用标题时钟观察和 native 栈采样，真实 walker TID6648，在实际 StopWatch 窗口内631快照，pre-render365。叶 `rsx_fetch_attrib`160、half SIMD8、float SIMD6，表明两种新路径实际被游戏执行。实际 EXE/PDB及源MD5绑定，非叶 PC-1 修正，原始symbolizer输入/输出和源码片段均冻于 `selective-vertex-pre-render-stacks-20261113-01`。最大 suspend1.8996ms，采样有扰动和偏差；这些数量不是CPU时间百分比，也不能与 r17不同次样本直接比较收益。

## 下一步与保留条件

三次主机 screen 均 failed，当前没有有效 A/B，不声称提升百分比或4K120达成。新重叠判定、分量判断和 selector 成本可能抵消 SIMD 收益，仍需实测。主机稳定时优先用同一冻结 r18 EXE 的 runtime0↔1，统一原生场景、1x、尺寸、kick/RZ设置，关闭栈与额外诊断，交替多轮；保留全部失败和负收益。

独立复核脚本 `scripts/verify-selective-vertex-simd.py` 重放三游戏的 frame/marker/submit 分析，重新计算真实采样窗口并校验源码/EXE/PDB/COFF/归档/存档/正式入口身份、关闭宏证明和两级暂存区。最终报告为 `artifacts/selective-vertex-simd-proof-20261113-final.json`。持续目标 active。

第一次最终复核因脚本错误要求 `/clang:-mssse3` 拼法而exit1；实际游戏命令是等效且已接受的 `-mssse3`。原失败日志、旧脚本快照保留，修正为核对实际独立参数后重新复核，不重跑游戏或改动已冻结运行产物。

第二次复核在导入冻结 scope analyzer 时发现相邻 latency helper 未列入本次游戏 bundle 的 selected source，exit1保留。原档案不补写；复核改为校验 current scope/frame 与各次冻结副本逐字节相同，并将 latency helper 与此前 r17 analyzer 冻结副本绑定（SHA256 `3408eb7b84cbaecc75e724567a1419bde4fe834d43c2e71c49ab22a91cc153d8`），新复核 bundle 明确收录这三个依赖。该遗漏影响离线重放来源的完整性，未改变原游戏执行或采集结果。

用户手动完成的一次额度重置已记录；自动使用0次，授权已关闭，不再自动消耗重置卡。
