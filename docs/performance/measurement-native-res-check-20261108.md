# 4K 测量链日志校验修正（2026-11-08）

窗口模式支持加入后，`[NATIVE-RES]` 行会在 `scale=3` 后记录 `window=<w>x<h> mode=<mode>`。`measure-native4k-candidate-ab.ps1` 和 `measure-native4k-nid-ab.ps1` 已从旧的整行字符串匹配改为验证 guest/output/scale 和 `geometry_rasterization=1` 关键字段，避免把合法的 3840×2160 测量误判为失败。

本次只修正验证器，没有启动真实 Gameplay 或 A/B 测量。
