# Private Test VM

项目私有 VM 目录由 `.gitignore` 排除。基线凭据、私钥、VNC 口令和 guest token
不得进入 Git。

## 当前副本

```text
vm/winbox-dsignition/winbox-golden.vmx
```

已修改：

- `displayName = "winbox-dsignition"`
- 删除继承的 `ethernet0.generatedAddress`，由 VMware 重新生成 MAC
- `RemoteDisplay.vnc.enabled = "FALSE"`
- 已从副本 VMX 移除继承的 VNC 口令和 key 字段
- 未复制 `assets/` 和 ISO

## 已验证

- `vmrun` 启动成功。
- NAT DHCP 分配 `192.168.92.143`。
- SSH 使用基线私钥登录成功。
- VMware Tools 尚未提供 `getGuestIPAddress`，IP 从 DHCP lease 解析。
- 回滚 `clean-baseline` 后 console 仍停在无人登录会话，因此 guest agent
  和截图不可用；当前 VM 验收仅走 SSH，不把交互桌面测试算作通过。
- 已从提交 `46e6bc3` 同步源码到 `C:\HLEIG-src-46e6bc3`。
- 已安装 Python 依赖并复跑 loader；分析 JSON 与主机哈希一致。
- 已同步提交 `fb75fce` 到 `C:\HLEIG-src-fb75fce`。
- 已在 VM 内完成 clang-cl 构建并通过无桌面 smoke test。
- SSH session 0 无法创建 D3D12 swapchain，视觉测试仍待交互桌面。
- VM 当前已正常关机。

## 使用

```powershell
.\scripts\vm.ps1 -Action Start
.\scripts\vm.ps1 -Action IP
.\scripts\vm.ps1 -Action SSH -Command "hostname"
.\scripts\vm.ps1 -Action Stop
```

私钥路径通过 `DSH_VM_KEY` 覆盖；默认读取基线 `assets` 中的私钥。私钥内容
不会写入本项目。

