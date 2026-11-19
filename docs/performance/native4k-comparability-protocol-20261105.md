# 多项目并行时的性能证据口径

用户确认本机同时运行大量项目。开发和正确性验证继续；不关闭项目、不改游戏亲和性或电源计划，不把不受控负载下的一两对 FPS 差值当作代码的确定收益。

## 本轮新增记录

`measure-probe-scene.ps1` 在截图及计时前预热一个只读计数器；窗口内约每 200 ms 读取 `GetSystemTimes`、`GetProcessTimes`、`QueryProcessCycleTime`，同时记录原生 QPC 和每次查询耗时。不会暂停或枚举其他项目的线程，也不读取其他项目内容。

- 系统 CPU 忙时间：kernel + user − idle；kernel 包含 idle。游戏 CPU 由进程计数取得。
- 估计后台 CPU：系统忙时间减游戏 CPU，再除系统总 CPU 时间。该估计也包含测量辅助进程和系统服务，不代表某一个项目。
- 游戏 CPU ms/Present 和原始 cycles/Present 作为辅助观察；周期数不换算成秒，也不能消除频率和缓存争用的影响。
- 计数按 QPC 与精确 20.000 秒窗口的重叠比例裁剪。原始样本保留，计算属于该短采样间隔内均匀累计的近似。
- 本机为 32 逻辑处理器、单 processor group。多 group 系统会标为受限，不把 `GetSystemTimes` 某个 group 的数据称为全机数据。

API 定义依据：[GetSystemTimes](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getsystemtimes)、[GetProcessTimes](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getprocesstimes)、[QueryProcessCycleTime](https://learn.microsoft.com/en-us/windows/win32/api/realtimeapiset/nf-realtimeapiset-queryprocesscycletime)。这些计数不能证明每个核心承受的争用相同。

## 配对规则

每款独立测试，新 profile、相同对应存档、相同 shader cache/preload、指定 4K/cap60/1x 与全部运行开关。A/B/A/B 与 B/A/B/A 交替使用，平衡先后顺序。顺序反向不替换既有窗口。

对每个紧邻的 A/B 配对，预先定义一个**标注规则**：估计后台 CPU 均值相差超过 2 个百分点，或 p90 相差超过 5 个百分点，标为 `large-aggregate-cpu-mismatch`。所有窗口及其 FPS/长帧都保留，不因有利或不利结果删除。未检测到该差异，只能称“未发现明显的总量差异”，不能称已控制负载。

历史没有窗口内计数的轮次标为 `not-recorded`。不从轮前/轮后的两个快照回填推断窗口内负载，不把不同时间段的最佳成绩直接互比。

## GPU 与帧时间

继续按原生 QPC 统计真实游戏内 Present、最差滚动一秒、最慢 1% 完整帧区间、p99、直方分桶、≥50 ms 长帧及跨窗口边界长帧。Present/统计查询、累计 GPU 同步等待单列。

单独的 `GPU_BATCH` 日志是选择性输出，会遗漏部分短于 10 ms 的批次。结合 `FRAME_GAP` 中已经完成的前一批次时间戳，按批次 ID 汇总；只有两次 Present 之间每个批次都有时间戳时才报告完整观察到的 GPU 执行总和，缺失覆盖单列。该总和不包括队列空闲或主机唤醒时间，也不是整帧墙时间的 CPU/GPU 分解。

后台项目的 GPU、内存和缓存活动仍未被完全控制。长帧发生在 Present 或等待中可以帮助定位，但不能单凭调用位置把原因归给驱动、后台项目或本次改动。

## 晋升条件

源码/二进制冻结、正确性与实际游戏状态校验先通过。存在小游戏回退、负载变化无法区分、或长帧证据矛盾时，保持实验隔离，继续收集反向重复配对与诊断证据，不晋升预览。只有三款均有可重复的改善且无长帧回归，才考虑新的性能预览；正式入口和音频问题维持用户现有约束。
