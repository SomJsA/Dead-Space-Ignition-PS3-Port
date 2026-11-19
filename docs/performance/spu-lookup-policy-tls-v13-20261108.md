# v13：SPU lookup policy TLS 缓存（2026-11-08）

v13 在 v12 基础上只改解释器回跳的策略读取：`SPU_DISPATCH_CACHE` 与 `SPU_LOOKUP_ADDRESS_FILTER` 在每个 host worker 首次读取后放入 TLS。原先每条未提升指令都读取一次进程级原子值；现在稳态是普通 TLS 读取。环境策略仍是进程启动后固定，resolver 顺序、cache key、guest 状态、DMA 和调度语义未变。

- EXE SHA256：`ec53407b9919996f86879c2803385ccf926f711e44e2b1f12c9e4f5b42e053a6`
- PDB SHA256：`98bb4df12f35727aeb5da6cfbd3ee7a1cf29cfc88140d0d4b136c15a5884db37`
- `spu_channels.c` SHA256：`a644f12a9867e612a81020368cbecde0ea42ac322027c5ed1098d99b6d7fc1e5`
- 动态内核 manifest SHA256：`1db3c09efea8979b13af9db3ca60269fa56f9289ed63e68197d8ac524c74ceaf`

## 正确性

address-filter oracle 三种模式各 393,272 次检查，0 失败；解释器/编译回跳、嵌套返回和 step hook 114 个案例全部通过。NID、HLE、SPURS 回归测试继续通过，Ninja 重建成功。

## 隐藏真实游玩烟测

每款 20 秒，内部 3840×2160、`D3D12_IGNITION_SCALE=3`、cap60、1x、`SPU_FLOAT_RZ=1`、`SPU_MFC_LOOKUP_CACHE=1`、`DSIGN_GEOMETRY_EXTRA=1`。这不是 A/B，也不是正式验收。

| 游戏 | 中位 FPS | 最低窗口 | 1%低代理* | Present 最大间隔 | GPU mean 中位数 | GPU 最大 |
|---|---:|---:|---:|---:|---:|---:|
| HardwareCrack | 35.00 | 34.00 | 34.00 | 56.006 ms（2 次 >50 ms） | 1.769 ms | 10.591 ms |
| TraceRoute | 59.00 | 40.35 | 40.35 | 52.352 ms（1 次 >50 ms） | 1.295 ms | 8.870 ms |
| SystemOverride | 60.00 | 58.00 | 58.00 | 18.088 ms（0 次 >50 ms） | 1.087 ms | 6.170 ms |

\* 20 个一秒窗口不足以计算正式帧级 1% low；这里仅报告最低采样窗口。v13 的 SO 轮没有长 Present 间隔，但它与 v12 不是同一时段，不能据此宣称因果改善。

正式入口未切换，音频继续暂停，v5 仍是当前候选。v13 等待电脑空闲时与 v5 做相邻交替的三款真实游玩测试。
