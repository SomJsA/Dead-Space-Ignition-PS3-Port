> 2026-11-01 22:58: System Override 中央网格与单位已在实际最终画面恢复；根因为未处理 INLINE_ARRAY。SDK 605f3e0 + 344350c，7 项回归及旧源负对照通过；实际派兵输入有效，正在验证局末存档。详见 HANDOFF.md 顶部。

# Project State

更新时间：2026-11-01

## 目标

把 PS3 `Dead Space Ignition`（`NPUB30269`）通过 `ps3recomp` 静态重编译为
原生 Windows 程序，并用独立 VM 做隔离验收。

## 当前结论

**仍未通过原版画面对照与可玩性验收。** 已恢复部分原生几何和界面。 根因是几何 job 忽略 priority 表，
错误使用 SPU 0 的空输出 ring；现在按配置在 SPU 2/3 运行并发布编号。
已看到设备边框、赛道和技能 HUD；用户确认当前画面仍有较大差距。
已通过摇杆上下使红线到上缘/下缘的因果验证；通关/重试和后续关卡仍待验收。
20:45 用户已亲自打赢首场 Trace Route，原生自动保存并进入 Comic1_2；
四文件快照已恢复到独立 `first-win-verified`，散列及实际重启 Resume 落点 Comic1_2 均通过。
第二关 System Override 中央战场仍未显示。已修复 fragment 尾部翻页回退为立即翻页的
独立时序错误，回归及长测通过；仍需解决战场绘制。当前空场景 25–37 FPS 不作为完整玩法性能。
原生中文两句已清晰显示，采用狮尾快剪黑；全部翻译及生产默认字幕开启仍未部署。

已建立约 37–42 秒的内部输入自动复现、独立原生存档备份和恢复工具，
无需用户重复走到测试点。PPU O1、运行库 O2 和本机 SPU AVX2 已构建。
GPU release label 正确等待资源读完后，逐条提交曾降至 2–3 actual presents/s；
SDK `feca649` 批处理恢复约 13–19，但长时间运行仍停在未补写的 self-JUMP，
不能称帧率稳定或可玩。默认呈现上限 60。倍速仍为实验功能，
F6 循环 1/2/4×，F7 恢复，长片音画同步尚未验收。

- 游戏包、PKG 安装、ELF 解密、PPU/SPU lifting、构建均已完成。
- 可执行文件能启动并创建 1280x720 D3D12 窗口。
- 影片颜色已修复：`SCREEN_AS_TEX` 不再错误替换 1280x720 B8 luma 平面；
  `EaHd.bik`、`Blood.bik` 和章节过场均显示正确彩色画面。
- 正式 JobGuardNotify 会消费 owning chain 的 run gate 并启动 JobChain；
  正常 frame loop 不再依赖固定地址 watchdog 清 gate。
- `fp=0x2001` UI atlas 的 UNNORM 纹素坐标已按纹理尺寸缩放，标题菜单
  完整显示 `Ignition / Leaderboards / Multiplayer / Help & Options`。
- `PAD_FILE` 输入已验证：START 进入菜单，CROSS 选择 `Ignition`，并进入
  `Comic1_1.bik`。
- `Comic1_1.bik` 已完整播放，随后进入 `TRManual1.bik`；章节过场链路可推进。
- 教程后的 EdgeGeom SPU image
  `fp=0x21C3442AD039099A size=56320` 已从运行时 Miss dump 完成 lift，并注册为
  image `202`（689 个函数，0 unsupported）。
- image `202` 的 SPURS user event 已得到真实 `ENOTCONN` 应答，不再被静默
  丢弃；配套的 SPURS 私有 event queue/port 与 EventFlag event queue 也已创建。
- 教程影片已在 VM 窗口内显示，约 22-33 FPS；该数值不能作为正式玩法帧率。
- `JobGuard 0x11000D00` 仍会按空闲等待打印 20 秒超时，但已不阻止首次交互
  场景出现；后续继续核对 Job 退出条件和实际玩法输入轮询。
- 修正 SPURS job binary 的 LS staging：job 现在加载到链接期基址 `0x4000`，
  EdgeGeom 的向量循环从数亿次自旋变为正常返回；日志可见大量
  `job 0x11Dxxxxx exit status=0x1 pc=0x3FF00`。
- `PAD_FILE` 按虚拟手柄报告节奏递减 hold，避免强制正长度造成 drain 自旋；
  支持可控报告数的四轴输入，八项输入回归通过（工具 `86f6d18`）。
- 修复 FIFO 向后回卷 resync 遗漏 queued flip 的问题。`hack_1_1.hack`
  后主线程不再永久等待 `cellGcmGetFlipStatus()==WAITING`，可进入游戏内菜单。
- VP 纹理描述符从 5 个统一扩展到 RSX 的完整 16 个（`t0-t15/s0-s15`）。
  Debug Layer 先前报 `s15` 不在 root signature 中，导致一批 PSO
  `E_INVALIDARG`；现在相同场景不再报错，并显示正确的彩绘互动画面。
- 玩法场景 `PAD_FILE` 已被消费，日志出现
  `[cellPad] PAD_FILE press 0x4000`；菜单阶段和互动阶段输入链路均已恢复。
- Debug/validation 运行的首个互动场景约 1-3 FPS。早期 Profile 的“无
  validation”标签有误，已用工具 `85f407e` 和 launcher 显式关闭修正。
  VM 是 WARP 软件渲染；正式场景帧率仍需优化，不能以轻场景代替验收。
- 输入映射已按 RPCS3 `Default.yml` 固化到 `docs/CONTROLS.md`，可用
  `scripts/padctl.ps1` 按 `cross/circle/start/down` 等名称写 `PAD_FILE`。
- 主机与 VM 测试全程保持窗口化，未使用独占全屏。
- 已补齐 SPURS class-1 taskset/task ABI 与 `cellVoice` 通知 API；当前导入表
  的 unresolved NID 已清零。
- 已修正 IWL event flag owner 与多 taskset 的 LFQueue 路由；Bink worker
  不再被错误唤醒到其他 taskset，`0x002A3A00` 已能正常完成 wait/wake。
- 独立 VMware 副本已启动，SSH 主通道可用。
- VM 内已复跑 PPU loader，四个分析 JSON 与主机逐字节一致。
- VM 已安装 VS Build Tools、CMake、Ninja、LLVM；构建依赖已齐。
- VM 交互桌面、自动登录、guest agent 和窗口化 D3D12 视觉测试已恢复。
- 已定位此前 `Luminance` 首次 notify 缺失的上游死锁：资源 LFQueue 尚有工作
  而全部 SPU consumer 睡眠。CreateTaskset 固定 wid=0 且未发布 guest
  WorkloadInfo.data，SPU IWL 转交唤醒找不到目标。
- 工具 `3600b17` 已为 taskset 分配真实 workload 身份并同步 guest/SPU context。
  修复版首次运行加 3 次独立进程重启均完成真实 guard notify 并进入影片，
  无强制 EventFlag/gate/定时补信号。
- `vm-launch-port.ps1 -NoAutoPress` 可关闭周期 CROSS/START，避免玩法测试被
  自动暂停干扰；正式玩法状态推进和无 validation 场景性能仍需单独验收。
- 工具 `d3ed47c` 真正接入 buffered FP 常量，并保存每 draw 的 FP code；
  修正“code hash 忽略常量而 shader 仍写死 literal”的缓存错配。87 项 FP
  回归通过，VM 该轮 validation 未记录 error/corruption 或 PS 编译失败。
- 实验性 `-PersistentDisplay` 保留不同 guest display GPU 资源，按 flip
  选择 surface。影片和标题可走正常合成，绕开旧 movie-direct 地址特例。
- 禁用自动投影 fallback：本游戏合法的 c0..c4 也用于 UV，不能因 c00=0
  替换成 vkcube 投影。两个 launcher 已设置 `VP_NOFIXPROJ=1`。
- 玩法 RT `0x028D0000` 已有完整发光线路、轨迹、障碍和粒子；最终窗口的
  玩法面板仍未完整显示。这是当前首要图形阻塞。已出现真实 Hack Failed /
  Restart，重试可重新产生场景 draw；玩家方向轨迹改变尚未验收。
- VM 的 7-9 render batches/s 样本多在等待 WARP GPU fence；含部分和空
  batch，不能当作最终可见玩法更新率。

## 关键路径

| 内容 | 路径 |
|---|---|
| 原生 exe | `port/ds-ignition/build/DSIgnitionRecomp.exe` |
| 解密 ELF | `game/work/NPUB30269/EBOOT.ELF` |
| 运行日志 | `artifacts/` |
| 私有 VM | `vm/winbox-dsignition/` |
| 正式启动脚本 | `scripts/run-port.ps1` |
| 工具仓库 | `tools/ps3recomp/` |

## 当前可视证据

- 移植版正确彩色影片：`artifacts/port-colorfix2.png`
- 移植版完整标题菜单：`artifacts/port-unnorm-menu.png`
- 移植版 Ignition 章节过场：`artifacts/port-comic1-1.png`
- VM 窗口化首次交互 trace：`artifacts/vm-eventack-gameplay.png`
- 同一 trace 的小图：`artifacts/vm-eventack-gameplay-small.jpg`
- LS job 基址修复后的首关背景：`artifacts/lsbase-gameplay.png`
- 5 单元 PSO 修复后的首关帧：`artifacts/tex5-final.png`
- Flip 修复后进入游戏内菜单：`artifacts/flipfix-240s.png`
- 16 槽修复后的正确互动场景：`artifacts/tex16-scene2.png`
- 玩法阶段 CROSS 输入后帧：`artifacts/tex16-after-cross.png`
- RPCS3 窗口化参考：`artifacts/rpcs3-reference-windowed-current.jpg`
- 菜单 manifest：`artifacts/menu-cap/frame_00/manifest.txt`

这些文件位于被 `.gitignore` 排除的本机 `artifacts/`，不是 Git 资产。

## 验收口径

只有同时满足以下条件才可标记“可玩”：

1. 启动后出现可识别的游戏画面，不是纯黑帧。
2. 主线程进入稳定 frame loop。
3. 输入事件能驱动菜单。
4. 日志中目标 event flag 由游戏/SPU 实际置位，不依赖 `SPURS_EF_FORCE`。
5. 能在独立 VM 复现。
6. 首次交互场景能接收玩法输入并推进状态。
7. 正式互动场景达到可操作帧率，而非仅菜单/轻场景流畅。

