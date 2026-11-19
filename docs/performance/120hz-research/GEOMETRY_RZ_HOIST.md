# r10：封闭几何 leaf 的 RZ 入口判断（2026-11-13）

状态：当前源码的条件等价验证、实际专用路径执行和三款小游戏原生回归通过，整游戏性能收益待测。真实 4K、1x、稳定 120 个唯一游戏帧目标仍 active，未达成。

## 候选内容与身份

将已有 leaf8318 known-active C 专用体纳入当前 r9 基线，复用旧原型，不宣称发明了新算法。入口只判断一次已有 TLS RZ 状态和 LS 诊断开关；满足条件时，39 处调用使用相同的现有精确 RZ 算法（10 fm、28 fma、1 fnms），保留异常值修正。inactive 或诊断路径仍调用未改的原参考体，没有新增 guest 入口、image 或 kernel。

审查当前封闭 leaf 的 helper 集合与旧审计名单一致；没有 channel、double helper 或 guest call。当前 helper 头中 FP 控制/TLS active 的写入集中于 double 的 RN 封装，不在该 leaf 允许集合中。LS 诊断回调通过入口条件排除；尾部 SPU_RET 的调度与原生完整状态另行对照。

| 版本 | 冻结目录 | EXE SHA256 |
| --- | --- | --- |
| r9 基线 | artifacts/vertex-compute-game-avx2-20261113-r9 | 54503b78a094664d40b28a7b9a105629ff6b5d44524ebd1cd0f55ed6c2f46160 |
| r10 候选 | artifacts/vertex-compute-game-avx2-20261113-r10 | 05b88d4ea66a4a63ae618f1815a1919316ec60fcc80ae90400227df5e5e7a6f7 |

r10 PDB：`d583cc8eaff3812e94aa6492118a80948aad5883e8b2181b1b84188cc0e27fc5`。实际生成 C SHA：`60945c601f3d852acff8abfd424b7dbf67465cb35d33ad5fea6251c1dee6b97f`，与本轮独立测试版本逐字节一致，也沿用旧原型的生成形状；当前 helper SHA 通过 manifest 和测试报告绑定。

与 r9 的 PORT/SDK 选项差异仅 `PORT_GEOMETRY_LEAF_RZ_HOIST`。两端使用 RZ1，FORCE 关闭，SPURS memset reuse 和完整完成 LS 快照保留。r10 沿用 vertex-compute 研究构建名称，但实际玩法均为 CPU ControlClean、compute=0。

新增 builder 显式 `-ResearchGeometryRzHoist`，默认仍关闭。普通入口拒绝该研究构建；副本准备器验证四项生成文件和报告哈希；研究玩法拒绝 RZ0 配置。验证已确认 RZ0 在启动/创建输出前被拒绝，冻结 r9 副本仍可复核。没有覆盖正式版本或普通预览。

## 当前等价验证

- 生成器隔离/安全再生成 2 项测试通过，原始 lift 未改。
- 132,768 个向量输入、1,593,216 次独立整数参考及原动态路径对照通过，scope 恢复。
- 当前实际 LLVM O3 下，原生8318输入的 2 scope × 8 caller MXCSR × 5 control 组合，共80次完整 context/LS、调度和 MXCSR 比较通过。断言确认每次仅一次入口判断，inactive/诊断回退正确。
- 原生8770 entry/return：全部128 GPR、256 KiB LS、9 control及3个附加状态对照零差异，host FP 恢复；外部未捕获 channel 拒绝。

材料在 `artifacts/geometry-rz-hoist-20261113-01/{generated,replay-o3,correctness-o3}`。数字/guard EXE/PDB、生成 C/header、原始命令、对象、native stdout/stderr 均保留。生产候选未编译测试专用逐 leaf 计数器。

首次对象预检误按输出名寻找 `DSIgnitionProbe.dir`，实际 CMake target 为 `DSIgnitionRecomp.dir`；失败时尚未启动构建。空目录、预检原因保留，随后按真实路径冻结 r9/r10 对象及 Ninja 原始命令，位于 `native-objects-v2`。实际 r10 build 退出0，无源码漂移。

## 前端参数与代码生成

用 Windows 命令解析器选择确切 leaf 编译命令，再以 clang-cl `-###` 只检查 frontend。r9/r10 几何单元都为 LLVM `-O3`。顺带确认当前 clang-cl 的 CL `/O2` 和显式 `/clang:-O3` 算术配方也都映射为 `-O3`。

因此上一轮将两种写法称为两个实际优化级别不准确；已在 [RZ 复核记录](SCOPED_RZ_RECHECK.md) 更正。旧原始输出/JSON保持，其 O2/O3 标签是参数配方，不能当作 LLVM 两级覆盖。

| 实际对象中的函数 | 指令数 | active TLS 符号的字面 relocation 提及 |
| --- | ---: | ---: |
| r9 reference | 8,132 | 2 |
| r10 保留 reference | 8,132 | 2 |
| r10 专用 active | 4,154 | 0 |
| r10 dispatch | 34 | 1 |

这是静态代码观察。参考体含不同执行分支，不能把指令条数比值当作执行指令比值、周期或 FPS；TLS 字面引用数也不是全部运行时 TLS load 次数。原始 driver/argv 和选定符号反汇编存于 `codegen`，没有将长汇编读入会话。

完整 EXE ISA 审计：13,396,766 条解码指令，AVX-512 候选0。EXE/PDB、cache、生成文件、所选源码和 GPU shader 均冻结。

## 实际 4K1x 玩法与采样

HC/TR/SO profiles 为 `hc/tr/so-stress-120-vha-20261113`，各10秒、实际内部3840×2160、1x、120 cap、geometry244、dynamic2、RZ1、CPUclean compute0/validate0/debug0/IQ缺席。HC固定六反射板/运行/前后暂停，SO clock/active phase/unit counts/暂停及私有 PROFILE 不变；TR course前进/暂停/stress input均通过。TR不扩张成对 PROFILE 哈希声明。实际 backbuffer 与所有 speed 样本复核通过。

归档 `artifacts/geometry-rz-hoist-{hc,tr,so}-20261113-01/session`，含进程/EXE/PDB/环境、native状态、输入、原始图片、CPU/QPC、存档 watcher与日志。三组 host screen均failed，不是有效交替A/B，不晋升。

HC SPU TID44104：CPU9359.375ms/平均0.9263核，653壁钟栈样本，实际专用 leaf **42** 个 inclusive/leaf 样本。其余叶样本：LS acquire60、shufb38、LS read35、jg_wait29，RZ active getter仍20。Renderer TID81796：平均0.7546核、646样本，fetch187/frame_clock77/GPUwait73；PPU约0.3974/0.0155核。

SPU最大采样暂停10.9904ms、renderer11.499ms、一个PPU13.6855ms，扰动超过120FPS帧预算，必须保留。样本包含等待，不能从不同时间窗口的 r9/r10 CPU或样本差额推收益。

[最终机器证据](geometry-rz-hoist-20261113-final.json)：**806项文件哈希**独立复核通过，`geometry-rz-hoist-evidence-20261113-01/runs/verify-final`退出0、源码无漂移。正式/v2/v5/merged/原 PROFILE及冻结r9身份不变，两暂存空，所有本轮Probe/采样器结束，无新图读入上下文。

## 后续

主机允许时，r9/RZ1 对 r10/RZ1 做同场景交替A/B，保持 snapshot、compute、debug等配置一致；原型旧约-6.86%局部周期不是整游戏收益。

同时应优先补最终目标的帧来源证据：当前 `evaluate-120hz-target.py` 明确只量 Present cadence，`unique_game_frames_proven=False`。先追踪 title 更新/guest flip、RSX命令边界、renderer消费与Present之间的关系，区分模拟帧、原生渲染帧和呈现次数，并验证重复Present、空队列、同帧多批次等反例。不能只加一个计数器便标成120个唯一游戏帧，也不能改变时钟/速度凑数。

性能代码后续仍有 LS/shufb/vertex fetch 热点可审查；保持所有权、字节序、wrap、诊断与FP状态契约，禁止为去除开销跳过完整LS清零、快照或内存安全边界。目标继续active。
