# v12：解释器统计诊断编译期移除（2026-11-08）

v12 是独立的私有性能实验二进制。它保留 v5 的 NID 缓存、image2 原生函数和 v10 的 WAIT_SIGNAL 快路径/默认关闭 WAIT_TRACE；新增改动只针对解释器统计诊断：普通构建不再在每条解释器指令上调用 `interp_stats_on()`，统计代码通过 `PS3RECOMP_SPU_INTERP_STATS_DIAGNOSTIC=ON` 编译开关保留给分析构建。

## 身份

- EXE SHA256：`380fca918308764e8b884620dabe5e3171b440e3aec017f094a71d89ac3cdae7`
- PDB SHA256：`74f041e10a5d360a2adf0eeb2f019be3ff8e40809fa982dce88c4bb9e42a351d`
- `spu_interp.c` SHA256：`fb849038f6f7d695eee02e26785dd87f9868fafec1fac5cefc6c7e7c7741b2d9`
- 动态内核 manifest SHA256：`1db3c09efea8979b13af9db3ca60269fa56f9289ed63e68197d8ac524c74ceaf`
- `PS3RECOMP_SPU_INTERP_STATS_DIAGNOSTIC=OFF`

## 受控隐藏游玩烟测

三款各 20 秒真实游戏窗口，4K 内部渲染、`D3D12_IGNITION_SCALE=3`、cap60、1x、`SPU_FLOAT_RZ=1`、`SPU_MFC_LOOKUP_CACHE=1`、`DSIGN_GEOMETRY_EXTRA=1`。不是 A/B，也不是正式验收。

| 游戏 | 中位 FPS | 最低采样窗口 | 1%低代理* | Present 最大间隔 | GPU mean 中位数 | GPU 最大 | 错误 |
|---|---:|---:|---:|---:|---:|---:|---:|
| HardwareCrack | 35.47 | 34.45 | 34.45 | 59.923 ms（3 次 >50 ms） | 1.672 ms | 10.435 ms | 0 |
| TraceRoute | 59.00 | 52.00 | 52.00 | 113.823 ms（1 次 >50 ms） | 1.509 ms | 8.090 ms | 0 |
| SystemOverride | 60.00 | 17.00 | 17.00 | 674.234 ms（2 次 >50 ms） | 1.068 ms | 7.760 ms | 0 |

\* 测量只有 20 个约一秒窗口，因此这里的“1%低代理”是最低窗口，不等同于正式帧级 1% low。SO 的 674 ms 间隔和 17 FPS 窗口说明当前机器负载下仍有明显长帧；不能把 v12 描述为稳定改善。

已有 NID、HLE、SPURS 正确性测试继续通过；正式入口未切换，音频继续暂停。v5 仍是当前候选，v12 只作为后续空闲机器同一时段交替测量的实验版本。
