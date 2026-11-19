# Bring-up 记录

## 已完成链路

1. RPCS3 `--headless --installpkg` 安装本体。
2. RPCS3 `--decrypt` 生成 `EBOOT.ELF`。
3. PPU loader / lifter：7482 个入口，7 个分块。
4. 3 个静态 SPU ELF lifting。
5. `clang-cl` + Ninja 首次构建。
6. 修正 VFS 根与 `PARAM.SFO` title ID。
7. 实现 `_cellSpursLFQueuePushBody`。
8. 通过 workload-info 映射唤醒 IWL taskset。
9. 捕获并 lifting 2 个 raw SPURS job module。
10. D3D12 窗口、RSX clear/draw 和 guest shader pipeline 跑通。

## 踩过的坑

### RPCS3 GUI 安装卡 0%

主窗口的 “Loading games” 和 PKG 安装对话框互相等待。不要继续等 GUI；
使用 headless 安装，日志会明确输出 `Successfully installed`。

### VFS 根不是游戏目录本身

模板根据 ELF 路径向上剥三层。必须建立：

```text
<root>/PS3_GAME/USRDIR/EBOOT.ELF
```

并设置 `PS3_VFS_ROOT=<root>`。否则所有资源和 shader 都会找错。

### Title ID 仍是 BLES00000

模板的 `main.cpp` 没有像新版 `boot_main.cpp` 一样读取 `PARAM.SFO`。已加入
`cellGame_init_from_paramsfo()` 调用。

### LFQueue 初始化与推送缺失

`_cellSpursLFQueuePushBody` 原本 unresolved。依据公开的 PS3DK libsync ABI：

- queue 是 128 字节 BE 控制块；
- `size/depth/buffer/direction/init` 字段必须初始化；
- PPU 生产者在锁线内保留 push index、复制 entry、发布 commit；
- ANY2ANY 的 waiter pack 在 `+0x04`；
- IWL waiter 要通过 workload info 映射到 taskset 后发送 task signal。

实现后 SPURS tasks 从永久 `WAIT_SIGNAL` 变为约 16 ms 循环执行。

### 运行时 job module

`SPU_DUMP_MISS` 捕获两个 raw code blob：

- `92894C6E6A67B429`，784 B；
- `EBB69DFE67342B90`，1024 B。

它们没有 WWS header，不能交给 `lift_jobmods.py` 当普通 jobmod 处理；已用
`wrap_spu_elf.py` + `spu_lifter.py` 手工 lifting，并按真实 fingerprint 注册。

## 当前结果

最新 smoke run：

- D3D12 1280x720 初始化成功；
- 5 组 RSX draw；
- 3 个 guest fragment pipeline 就绪；
- 2 个运行时 job module 均执行并返回；
- 无 `dispatch MISS`；
- 9 个 NID 仍 unresolved。

但实际可玩性验收**失败**：

- 正常音频路径进程响应，但客户区纯黑；
- 主线程持续等待 `cellSpursEventFlag(EA=0x0052B580, pattern=0x0001)`；
- `SPURS_EF_FORCE=1` 能强行推进等待，但只是 A/B 诊断，不能解决问题；
- `PS3_NO_AUDIO=1` 可绕过该等待，窗口标题显示 `FPS≈156, draws=0`，仍是黑屏；
- 因此“D3D12 初始化成功、提交过 draw”不等于“游戏可运行”。

日志：

- `artifacts/ds-ignition-run-20261031-221049.stdout.log`
- `artifacts/ds-ignition-run-20261031-221049.stderr.log`

## 剩余 unresolved NID

| NID | 名称 |
|---|---|
| `0xC2ACDF43` | `_cellSpursTasksetAttribute2Initialize` |
| `0x4A6465E3` | `cellSpursCreateTaskset2` |
| `0x8ADADF65` | `_cellSpursTaskAttribute2Initialize` |
| `0xE14CA62D` | `cellSpursCreateTask2` |
| `0x1D344406` | unknown |
| `0x9197915F` | unknown |
| `0x2A01013E` | unknown |
| `0x35D84910` | unknown |
| `0x7E60ADC6` | unknown |

接下来先补 4 个已命名的 SPURS v2 API，再对照 RPCS3 日志定位 4 个 unknown。
不过当前优先级最高的是 `0x0052B580` 的完成信号链，因为它直接决定启动画面。

