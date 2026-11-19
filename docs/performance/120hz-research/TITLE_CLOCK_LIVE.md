# 实际渲染对象、时钟调用与毫秒差值路径

2026-11-13。目标仍为内部 3840×2160、1x、稳定 120 个唯一游戏帧；本轮是诊断与正确性进展，性能收益待测。既有 r9/RZ1 ↔ r10/RZ1 候选继续等待可比主机 A/B。普通试玩、正式入口及原始 PROFILE 不变。

## 结果与限制

两次实际 HardwareCrack 短回归均通过原生 4K、1x、固定布局、运动、暂停及私有 PROFILE 前后检查。使用 ControlClean、RZ1、120 cap、完整 LS 快照。主机稳定性筛选均 failed，不计算性能提升。额外观察器的 I/O/锁开销未测量。

| 冻结版本 | 实际 Stopwatch 窗口 | getter 读取 | 成功 Present | 已观测上层 LR |
| --- | ---: | ---: | ---: | --- |
| r13 | 10.0869948 s | 468 | 468 | 468 个 0，诊断限制 |
| r14 | 10.1147539 s | 466 | 466 | 全部 0x40D0C |

这些计数不是唯一游戏更新 ID。r14 的 978 次批次入口、466 次 FIFO/tick/DONE/request/Present，不能单凭数量相等建立逐帧因果链；465 个 Present 所在批次为空，也不能据此认定重复帧。

两次测量的已观测 guest 微秒增量/QPC 增量约为 0.9999999702 / 0.9999999901。只证明这个接口在这两个窗口的增量，不能外推所有物理、动画、输入或音频的时间步。

## 默认关闭的原生观察器

沿用 `PORT_RSX_FRAME_LINEAGE` 默认 OFF 的研究构建，不增加普通入口。`ppu_sysprx.cpp` 在原来的 `guest_clock_now_ns()/1000` 返回表达式之后记录原参数、guest TID/LR、返回微秒；对已审查的 getter LR 0x12ECC，读取本线程栈上 SP+0x80 的原始大端 saved LR。`sys_timer.c` 对 LR 0x14134 的等待每 256 次采样一次对象 R31、配置 R30 和等待参数，不改变 sleep、flip、VBlank、控制流或 guest 内存。

r13 误把 `ppu_vm_size==0` 理解为无内存，导致 saved LR 全零。主程序实际在 backing 完整 32 位 arena 后用 0 表示关闭普通大小检查。r14 对已知 getter 使用更窄的 512MiB 上界及减法边界检查，并以每 256 次 getter 一条的上下文元数据记录 SP/VM size/接受标志。实际窗口两个样本均 size=0、flags=15，非零 saved LR 与时钟事件同线程绑定。没有对零值猜测调用方。

本轮沿用 JSONL create-new/PID/nonce、64KiB 缓冲、约半秒 flush、约64MiB上限。事件12/13/14是时钟/等待/上下文观察，不是帧身份。观察器关闭时先返回，避免诊断读取无效指针。

## 编译集成与失败保留

r12 初次把 sysprx 的 source property 放在 SDK 目录；但它通过 INTERFACE source 编译在可执行目标目录，实际只有四个 TU 收到宏。首次原生归档检查在启动游戏前发现，r12 冻结产物和错误 manifest 均保留，外部 rejection 标注失败，不覆盖修正。当前 prepare 拒绝缺少实际编译证明的 r12。

r13/r14 将 sysprx property 放在正确目录。构建器冻结前检查 Ninja 的五条真实编译命令：main、GCM、D3D12 backend、sysprx、sys_timer。证明摘要写入 manifest，prepare 核对摘要、五源名称/宏及观察器源码，再创建独立 owned stage。每次 native archive 保存完整 configure/build/Ninja 原始日志和五个实际对象文件。普通默认关闭构建与旧 r11 仍可准备。

| 版本 | EXE SHA256 | PDB SHA256 |
| --- | --- | --- |
| r13 | ceaca684769cd69ac18b7329e04ede6a62884fdf566410939b637acfc390e6c8 | 见冻结 manifest |
| r14 | 5a9c824ef11a6be85cc236d5859d3869692e7724ee804c9dca72dcdc43765a33 | c0f282943cf1f10dfd09a268157afc6cb4b6a1ce7d0a0110bebc2447af57d491 |

r14 ISA 解码13,397,670条、0个AVX512候选。几何四项生成文件与 r10 相同；本轮没有新的几何算法性能成果。r13/r14 包含额外诊断，不能与 r9/r10 计时作收益 A/B。

## 运行时对象与调用链

cohort 在暂停前/后已验证阶段、计时窗之外串行执行只读 Probe 命令。通过活跃 trace 完整前缀摘要、同一 PID/nonce、最近事件选取 R31/原 r3 对象，并保存 object/vtable/OPD/config 原始字节、会话身份和摘要。没有并发 IPC 读、guest 写入或额外输入。多次读取不是原子快照。

两次实际对象均 `0x0FEFFCE8`，运行时 vtable `0x271388` 的完整 0x60 字节与原始 ELF 一致：+0x10→0x13D48、+0x14→0x12EBC、+0x44→0x13F60；OPD 的 TOC 为0x283D98。配置对象0x28C228的+0xE0均为0，暂停采样对象+0x64/+0x65均为0，+0x30的VBlank差值为2。这只说明这些采样点，不是所有玩法状态。

r14 getter 的 saved LR 全部0x40D0C，当前实际 native PDB MD5重新绑定7个PPU块及header；编译源码处是 `func_00040CDC` 中 vtable+0x14 的间接调用。原始 ELF 独立 Capstone 解码0x40CDC..0x40D50共29条，12项关键断言检查 CR7/CR6、bctrl、无符号比较及对象写入。这个函数实现：

```c
delta_ms = previous_ms != 0 && now_ms > previous_ms
         ? now_ms - previous_ms : 0; // uint32比较
object_plus_8 = delta_ms;
object_plus_C = now_ms;
```

首次值0、相等、倒退和低32位毫秒回绕会把这次差值置0。65,705组边界/确定随机算术记录检查通过；这是差值算术检查，不是完整PPU替换 oracle。r14暂停前/后原始对象读得 delta_ms=21/20。静态父边为 renderer vtable+8→0x13880→0x40CDC；本次 trace 没有证明更上层所有调用边，也没有证明所有物理消费者。

## 正确性与证据

精确抽取生产 sys_time 函数体，实际 LLVM-O3 的 OFF/ON 两模式共220组完整 PPU context/guest memory 比较通过；覆盖关闭观察器的无效指针、零大小完整映射、栈边界、时钟返回和TLS等待采样，ON另8项等待检查。最初缺生成头文件和包含整个模块造成无关链接未解析的失败均保留；单函数 oracle 与完整游戏链接/运行证据分开陈述。

真实原生日志 fixture 五个进程、259项预期成功、22项错误证据拒绝及64MiB上限检查通过。三项启动前 guard 拒绝及 r12 缺编译证明拒绝通过。分析使用每次运行冻结的 decoder，防止后来新增事件字段改变旧结果。

主要目录：`artifacts/title-clock-hc-20261113-01/02`、`title-live-clock-analysis-20261113-01/02`、`title-live-delta-20261113-01`、`title-clock-observer-correctness-20261113-01..04`、`title-live-lineage-fixture-20261113-01/02`、`title-clock-native-build-20261113-01..03`。实验命令、负载、失败与源快照均在 `artifacts/performance-research`。独立复核入口 `scripts/verify-title-clock-live.py`，最终摘要 `artifacts/title-clock-live-proof-20261113-final.json`。

用户已手动完成额度重置；已验证剩余100%、卡0。自动客户端只读到恢复后的额度，没有提交 consume RPC；自动消耗0次，一次性授权已关闭。不把 goal token 当账户额度。

下一步继续核对 +8 毫秒差值的真实消费者、request→FIFO marker→后端消费的同一 token，之后再设计默认关闭的完成通知/VBlank解耦候选与独立调度 oracle。目标保持 active，尚未达到原速唯一游戏帧4K120。
