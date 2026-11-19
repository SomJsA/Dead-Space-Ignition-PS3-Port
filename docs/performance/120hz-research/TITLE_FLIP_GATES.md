# 游戏 flip 等待与时间接口复核（2026-11-13）

本轮确认：已观察到的 HC 主循环确实走 GetFlipStatus 的等待路径，而当前默认 flip 完成通知按 60Hz tick 推进。CPU/SPU 提速之外，120 唯一游戏帧方案还需要解决这条路径的节奏约束。这里没有证明所有标题/分支都有统一 60 帧上限，也没有把任一计数当成唯一游戏帧。

没有重建或改变游戏 EXE、时钟、flip/FIFO 行为。本轮改动限于分析/验证工具、文档及 SDK 旧测试夹具的 VM 分配边界。目标 active，真实内部 4K1x 稳定 120 尚未完成。

## 原始指令、已编译源码和实际等待栈

使用冻结 r10 EXE SHA `05b88d4ea66a4a63ae618f1815a1919316ec60fcc80ae90400227df5e5e7a6f7` 及其对应 PDB，导出 PDB 中的源文件 MD5。7 个 PPU chunk、公共头，以及 r10 编译时的 main/GCM 源码均匹配；后两项使用帧来源实验开始前保存的版本，未拿 r11 增加诊断后的源码冒充 r10。当前 sysprx/guest_clock 实现也分别匹配 r10 PDB 校验值。

直接调用点有：

- GetFlipStatus import `func_00210308`，NID `72A577CE`；两个直接调用返回地址 `13E48`、`14134`，所在函数 `13D48`、`13F60`。
- 实际已采 HC PPU 线程 87584 的 native unwind 链包含 `func_00013F60 → lv2_syscall → sys_timer_usleep → guest_clock_sleep_us → precise_host_wait`。对非叶帧使用保存的返回地址减 1，定位调用指令，主要对应 PPU chunk 000 的第 5028 行。
- 用该测量同一 Stopwatch 的实际 10.1042967 秒窗口重放，551 个壁钟样本中有 328 个同时含该 gate 和 usleep。不同于旧分析按请求的 10 秒截取所得 546/约 325 的口径；不是采样结果变好，也不是 CPU 百分比或函数周期。

独立 Capstone 解码原始 ELF 的 `0x13F60..0x141B4`，149 条 PPC64 BE 指令完整覆盖，13 项定点断言通过。关键环为 `0x14130 bl 0x210308`、CR7 对返回值比较、`r11=141`、`r3=30`、非零时回跳 `0x1412C sc`。因此确为等待 flip 完成时反复 guest sleep 30 微秒，不是凭函数名猜测。

`this/config +0xE0` 的非零分支只跳过一次等待，读取 VBlankCount 后会清零。原始 `lbz/beq/stb` 也已独立核对。不能把它叫作现成的 VSync/解锁帧率设置，更不能反复强制置位当优化。

r11 两份实际日志中，请求全部记录为 in_fifo=1，通知全部来自 TickFlip/source0，DONE 全部 match。它们与上述 r10 native 栈来自不同运行，不能做逐帧因果拼接。GCM 还有初始化/PrepareFlip/SetFlipStatus 等状态写入口，完整标题路径与并发仍需审计。

## 时间接口：已证明和未证明的部分

从原始 ELF 的固定 TOC 槽 `0x27BEA4` 读取静态虚表 `0x271388`，确认以下描述符及 TOC `0x283D98`：

| 虚表偏移 | 代码地址 | 此轮证据 |
|---|---|---|
| 0x10 | 0x13D48 | 含另一处 GetFlipStatus 等待 |
| 0x44 | 0x13F60 | 已在实际等待栈观察到 |
| 0x14 | 0x12EBC | 调用 0x212368 / NID 8461E528 的时钟 getter |

该 getter 通过已校验编译源码的 sysprx 实现读取 `guest_clock_now_ns()/1000`，然后做整数微秒到毫秒换算并取低 32 位。它的时间推进来自统一 guest clock，而不是每调用一次固定加时。

原 reciprocal 常量 `0x20C49BA5E353F7CF`、mulhd、算术右移 7、减符号项等价于有符号微秒除以 1000、向零截断。以 `M=ceil(2^71/1000)`、余差 152 及 `2^63*152 < 2^71` 的界限证明整个 int64 返回单位成立；另保存 131,147 项边界/确定随机输入与结果，原始二进制记录及 SHA 留档。此证明只覆盖返回单位，不覆盖完整 PPU/XER/栈/回调状态的替换等价性；没有据此重编码该函数。

这仍不是所有 physics/动画/input 时间步的证明。静态基类虚表不等于运行时对象已核验；哪些虚调用者将毫秒差用于哪些更新、VBlank 派生字段有无其他消费者，仍需实测状态与数据流证据。

另冻结 7,482 个物理定义的直接调用/尾调用图及 14 个选中函数。图省略间接/虚调用，且 lift 中可能有数据误识别的块；例如无直接调用边的巨大 `00212468` 含貌似 timebase 的代码，不能凭静态 helper 出现就推断真实时钟路径。此图仅用于导航。

## 当前原生 GCM oracle 与测试修复

复用现有 `test_gcm_flip_stream.c`，直接包含真实当前 GCM 实现，并在 Windows LLVM O3 构建运行，22 项检查全部通过。覆盖 FIFO 中 label/flip 的顺序、未执行 marker 时不能完成、已执行 marker 的完成、较新未 flush 请求、重同步、无 phantom completion、直接 flip 只完成一次及 clear-state 重置。它使用缺席图形后端的夹具环境，不是实际 GPU/全流程验收。

Windows 包装夹具补齐三个无图形世界的链接依赖：driver-info bringup、display buffer 注册、reservation trace；没有 mock 掉 FIFO、flip 状态、通知或时钟逻辑。

发现旧测试只分配 injection base 后 64KiB，而当前 Init 会访问 driver-info 的 `base+0x31000`。第一次补齐链接依赖后，旧夹具在 Init 后异常退出，未取得异常栈；不能将其表述为已由崩溃栈证明的唯一根因。测试分配改为既有 `VM_HLE_INJECT_SIZE` 完整保留窗口后，22 项全部通过。其余旧检查逐字保持，生产 GCM `.c` 哈希与冻结 r11 一致。原始失败 EXE/PDB/编译与运行日志保留，成功版本增加明确 native exit code。

## 留存的失败与证据目录

- 本机 LLVM 无 PPC target，原始 objdump 退出 1；改用已安装 Capstone，未下载工具。
- Capstone 初次断言误把比较/分支的默认 CR0 当作实际 CR7，失败保留，显式 CR7 后通过。
- 旧测试缺三个链接依赖、随后分配窗口不足导致的原生失败均保留。
- 时钟源码审查初次使用 Windows 默认 GBK 解码失败，改为明确 UTF8/替代错误字符；原始字节的编译 checksum 验证不变。

主要目录：`artifacts/title-flip-gates-20261113-01`、`title-flip-gates-ppc-20261113-03`、`title-time-paths-20261113-02`、`title-clock-interface-20261113-02`、`title-gcm-oracle-20261113-03`。实验父链和所有命令原始日志在同名 `artifacts/performance-research` 下。

`scripts/verify-title-flip-gates.py` 重新校验这些证据、源字节、原始 ELF、编译 PDB 身份、数学记录及旧测试唯一改动，并验证正式/merged/r9/r10/r11/原 PROFILE 身份。最终结果 `artifacts/title-flip-gates-proof-20261113-final.json`。本轮无新游戏运行/截图，不以不稳定主机或不同窗口数据比较提速。

下一步优先取得当前运行的逻辑更新时间步/对象身份，以及 request→FIFO marker→后端消费的精确对应，再设计完成通知与 VBlank 分离的研究候选及调度 oracle。直接跳过 GetFlipStatus、改 60Hz 为 120Hz 或仅提高 Present cap 均不足以满足原速唯一游戏帧目标。既有 r9/r10 性能候选继续等待合格主机交替 A/B，目标保持 active。
