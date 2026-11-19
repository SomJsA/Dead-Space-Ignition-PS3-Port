# 冻结 r8/r9 独立启动与 HC 对照准备（2026-11-13）

状态：两条独立冻结路径和原生功能验证通过，性能收益待测。目标仍 active：真实内部 4K、1x、稳定 120 个唯一游戏帧，尚未完成。本轮没有新游戏构建或 native C 修改。

## 独立身份

原 cohort 要求 mutable build EXE 和当前源码匹配，改完 r9 后无法正确运行旧 r8。现在增加显式 `-UseFrozenExecutable`，默认路径仍保留原来的要求。

`prepare-frozen-research-build.py` 校验原冻结 EXE/PDB、完整 CMakeCache 选项、ISA 审计与所选源码副本，再复制到项目内部的专用 Probe 目录。已存在目录必须逐项身份相同；损坏或中断目录会被保留并拒绝使用，不覆盖。源码路径不能越出原冻结树。复制后的 EXE/PDB/cache/manifest 绑定在 `frozen-build.json` 中，后续启动再次校验。

| 版本 | 专用目录（port/ds-ignition 下） | EXE SHA256 |
| --- | --- | --- |
| r8 | probe-freeze-vertex-compute-game-avx2-20261113-r8 | 176940ef084fd35b0499bee982ad3e0e64e64b8de3ab81fb131d9af36b020782 |
| r9 | probe-freeze-vertex-compute-game-avx2-20261113-r9 | 54503b78a094664d40b28a7b9a105629ff6b5d44524ebd1cd0f55ed6c2f46160 |

研究请求记录 `executable_origin=owned_frozen_artifact_copy`、原 artifact、manifest/副本身份哈希、源码验证范围和当前工作区差异。r8 明确记录 CMake、builder、spurs_job.c 三处差异；r9 当前所选源码一致。**不把当前工作区当成 r8 的构建来源。**

cohort 归档后核对实际进程 EXE 路径、EXE/PDB 哈希和 SPURS 编译选项；`start-local-probe.ps1` 新增记录 memset 构建位。两份构建的 PORT/SDK 选项差异仅为 context reuse 和新增的 memset reset，r8 两者关闭，r9 两者开启；完成 LS 快照均保留。

## 身份校验的反例

最终测试包 `artifacts/frozen-spurs-identity-tests-20261113-02`：16 项覆盖，含 1 个正例与 **15 个拒绝反例**。覆盖输入/副本 EXE、PDB、cache、manifest、源码损坏，cache 选项改变、错误 ISA/二进制审计、不完整审计、路径越界、stage 名越界和中断副本。确认拒绝后不覆盖已有内容。正例验证显式记录当前源码差异及重复准备的身份不变。

测试只用少量合成字节，从未运行或 symbol 化。合成 stage 在验证后移入各自 artifacts 证据目录，不混在真实项目 Probe 中；首轮测试材料也已归档。源码副本和原始命令/日志保留。首版 pair JSON 把全部 16 项笼统命名为 rejection_cases；最终 JSON 明确区分 16 项覆盖与 15 个拒绝反例，旧派生报告保留。

## 实际 4K1x 玩法

| 版本 | Profile | 记录包 |
| --- | --- | --- |
| r8 | hc-stress-120-vfa-20261113 | frozen-spurs-r8-hc-20261113-01 |
| r9 | hc-stress-120-vfb-20261113 | frozen-spurs-r9-hc-20261113-01 |

均使用独立冻结副本、ControlClean、内部 3840×2160、1x、120 cap、10 秒窗口，无栈采样；固定六反射板布局、运行、前后暂停通过，私有 PROFILE 前后不变。独立复核还要求两个起始 PROFILE 哈希和 placement plan 相同。原始 native 读数、backbuffer、测量/CPU/QPC、输入、存档 watcher 和进程日志均归档。

共同实际环境：geometry leaf=244、dynamic kernel=2、SPU_FLOAT_RZ=0、compute=0、validate=0、debug=0、IQ 缺席。r8 没有 reuse 标记，r9 出现 memset/retained worker 初始化标记；该标记仍不是完成 job 计数。

起测前 10 秒 host screen：平均忙碌 **54.5404%**，范围 6.9809 个百分点，标准差 2.0；门槛要求平均不超过 20%，因此失败。两个游戏记录的 host screen 也失败。这里证明独立路径可用和原生功能，不宣称 FPS 收益，不是有效的交替 ABBA，也未证明前台唯一游戏帧。

## 独立复核与下一步

[最终机器证据](frozen-spurs-pair-20261113-final.json)：474 项文件哈希通过，包括原/副本 EXE-PDB-cache、冻结源码、实际进程身份、原生玩法、相同环境与 PROFILE、测试和保护清单。记录 `frozen-spurs-pair-evidence-20261113-01/runs/verify-final` 退出 0，无源码漂移。

正式发布、v2/v5、merged 普通预览和原玩家 PROFILE 身份不变；两仓暂存区空。所有本轮 Probe/采样器已退出，无新图片读入上下文。

待主机条件允许，用 `run-vertex-compute-game-cohort.ps1 -UseFrozenExecutable` 分别选择冻结 r8/r9，使用新的三字母 Suffix 和新的 OutputDirectory，保持同场景和环境，做交替 A/B。不要重建或覆盖这两个副本，不把两次功能运行的 FPS 差额当作收益。

同时继续 SPU 热点分析：两份实际日志均为 `[spu-x86-rz] requested=0 active=0 mxcsr=00001F80`，与上轮 x8_trunc0/narrow 热点一致。现有 `spu_float_mode_enter` 已支持显式 `SPU_FLOAT_RZ=1`，每次 run 进入 scope，并在返回/longjmp 落点离开；下一候选应先复查全状态、嵌套、双精度和宿主 FP 状态恢复，再单独验证该路径。保持 FORCE 关闭，不复用旧混合候选的收益结论，也不改变普通入口。
