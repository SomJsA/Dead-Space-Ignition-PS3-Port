# Toolkit Patches

`tools/ps3recomp` 固定在上游 commit
`4e8f3ca87a3e1d87bb83b8b7e9348fe2685cd514`。本目录记录本项目对 toolkit 的
最小改动，便于之后重新克隆时恢复。

## 0001-cellspurs-lfqueue.patch

内容：

- 按公开 CellSyncLFQueue BE ABI 初始化 `CellSpursLFQueue`；
- 实现 `_cellSpursLFQueuePushBody`；
- 维护 push reserve/commit、ring entry 和 coherence；
- 唤醒 SPU / IWL waiter；
- 记录 Spurs instance 到 Taskset 的映射；
- 修正 `CellSpursJobGuard` 的 128-byte BE guest 布局；
- 限制 SPURS 热路径日志输出；
- 增加 event-flag、PPU thread 和 SPU gate 诊断；
- 发布 GCM driverInfo、handler mask 与 ISR event queue；
- 支持 watchdog 打印 guest call chain。

应用：

```powershell
git -C .\tools\ps3recomp apply `
  ..\..\patches\0001-cellspurs-lfqueue.patch
```

重新生成：

```powershell
git -C .\tools\ps3recomp diff |
  Set-Content -Encoding utf8 .\patches\0001-cellspurs-lfqueue.patch
```

