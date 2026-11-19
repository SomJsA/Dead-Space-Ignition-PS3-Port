# VM Testing

## 隔离规则

- 只操作 `vm/winbox-dsignition/` 副本。
- 不启动共享基线。
- 不复制 ISO/assets。
- 不在 Git 中保存 VM 磁盘、凭据、VNC 密码或 guest token。
- 需要回滚时先打项目自己的 snapshot，不使用共享基线快照名。

## 已经处理

- 源 VM 无运行实例时复制。
- 未复制 lock 文件。
- 修改 displayName。
- 删除旧 MAC，让 VMware 重新生成。
- 关闭 VNC。
- 通过 Git archive 同步固定提交到 guest。
- 在 guest 内安装 ps3recomp Python 依赖并应用 LFQueue 补丁。

## 已验证

- SSH 主通道：`192.168.92.143`。
- guest 系统：Windows，Python 3.12、Git 可用。
- VS Build Tools 位于 `C:\BuildTools`；CMake、Ninja、LLVM 23.1.4 已安装。
- `ppu_loader` 在 guest 内输出：
  - 3033 个 OPD 描述符；
  - 2467 个唯一函数；
  - 278 个导入，21 个库。
- 四个分析 JSON 与主机 SHA-256 完全一致。
- VM 内完整构建成功，生成 `DSIgnitionRecomp.exe`（105,894,400 字节）。
- VM smoke test 复现：
  - 9 个 unresolved NID；
  - `cellSpursEventFlag(0x0052B580)` 持续等待；
  - 无 `dispatch MISS`。
- VM smoke 日志：
  `artifacts/vm/guest-smoke-20261031-233744.*.log`

## 无桌面限制

SSH 启动的进程处于 session 0：

```text
[D3D12] adapter: Microsoft Basic Render Driver (VRAM 0 MB)
[D3D12] ERROR: CreateSwapChainForHwnd failed (0x887A0022)
```

因此 VM 可以验证构建、PPU/SPU 启动和死锁，但不能在 SSH 会话里验证真实
D3D12 画面。视觉验收需要恢复交互登录/console 会话。

## 当前交互登录状态

- `AutoAdminLogon=1`
- `DefaultUserName=dsh`
- `DefaultPassword` 缺失
- 自动写入凭据被工具策略阻止，因此需人工登录一次

## 仍待处理

- VMware Tools 的 guest IP 查询当前不可用，但 SSH 已可连接。
- guest console 没有登录用户，agent 截图/键鼠不可用。
- 在 guest 内安装 clang-cl、Ninja、CMake、VS Build Tools。
- 在 guest 内完成构建与黑屏复现。

