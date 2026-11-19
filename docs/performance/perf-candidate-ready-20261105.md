# 2026-11-05 收尾：已应用到待测性能候选

用户要求先收尾并应用，待电脑没有其他项目占用时再启动真实游玩帧率测试。当前已经完成候选构建、源码冻结、回退备份及标准构建恢复；没有启动新的游戏进程或性能窗口。

候选组合：**每线程 16 槽 NID 缓存 + 精确 SHUFB 主机字节序实现 + 既有封闭几何函数 8318 的 RZ 入口判断**。VP 常量去重和 LS 快照池继续隔离，其他否决路线没有重新启用。既有 baseline 的 dynamic kernel/geometry 设置保持原样，没有新增 image2 内核扩展。

- EXE：`port/ds-ignition/build-ab-nid-shufb-rz-ready-20261105/DSIgnitionProbe.exe`
- EXE SHA256：`16625b4f7a540d586d638a7df36a71c25494f02a1ced645e41fc78576486db99`
- PDB SHA256：`2231dc605d460c2c57211a9a211371f4589ce19602dbb9ac9a1761ab5a98b605`
- 已验证生成 C 的 SHA256：`60945c601f3d852acff8abfd424b7dbf67465cb35d33ad5fea6251c1dee6b97f`
- 构建及未来 A/B 身份：`artifacts/perf-candidate-wrapup-20261105/build-identity.json`
- 回退备份：`artifacts/perf-candidate-wrapup-20261105/pre-apply/`
- 源码快照、根工程/SDK 补丁：`artifacts/perf-candidate-wrapup-20261105/`

## 应用与校验

新增默认关闭的 CMake 开关 `PORT_GEOMETRY_LEAF_RZ_HOIST`，SHUFB 开关也保持默认关闭。只在这份候选中两者同时开启。构建脚本提供 `-SpuShufbHostOrder` 和 `-GeometryLeafRzHoist`；Probe 的构建元数据会记录两者。

RZ 生成器默认仍拒绝覆盖现有证据。CMake 专用的再生成仅允许未修改且哈希匹配的已知生成目录；2 个原型隔离/再生成测试和 4 个既有生成器测试均通过。实际 CMake 生成源码与已通过约 319 万次数值比对、80 组状态对照和真实 HC8770 返回回放的版本逐字节一致。

编译范围检查确认：RZ 开关只作用于既有几何单元；SHUFB 作用于 14 个 SPU/runtime 单元，没有附加到 PPU lifted 单元。候选完整链接成功，EXE/PDB 哈希已经冻结。本轮没有增加游戏帧率结论。

标准 NID-only Probe 已恢复原始 EXE/PDB：`ca861dc060e693b5dbe2e48b835246e0dd615b8ac0315311ca0eb104e76d8de5`；关闭两项实验后重新构建的 `.text` 为 `8b0de881d8f6a2add493bc2b8f55ecb3c48d80c1d822237488a95d98057fe4ae`，与原 NID 基准完全一致。标准 cache 两项开关均关闭，源码与基准对应。

正式 v5 EXE 仍为 `b7f1ddc4c24bc5260990dc50c3c66febd6f8d904a3cc90476e80c8b7e1c06c80`，正式入口未切换，音频问题继续暂停。此候选没有晋升为预览，更不代表最终验收。

## 用户通知空闲后再做

使用上述 manifest 中冻结的旧 v5 与新组合候选；NID-only 也保留为可选的中间基准。三款分别使用新 profile、两对相邻交替 A/B，每轮精确 20.000 秒实际游玩，原生 3840×2160、scale3、cap60、1x、RZ1、MFC lookup cache1、geometry extra1；不能计入教程、菜单或过场。

仍记录窗口内负载、均帧、最差滚动一秒、1% low、完整帧时间分布、跨边界长帧、GPU 完整批次覆盖、Present 和同步等待。所有轮次保留，负载差异作标注，不挑有利窗口。只有三款真实游玩证据支持改善且没有长帧回归，才考虑新的性能预览。

现有执行脚本为 `scripts/measure-native4k-nid-ab.ps1`，显式传入此 manifest 和新的报告前缀（建议 `native4k-ready-ab`）；三个 Case 分别为 HardwareCrack、TraceRoute、SystemOverride，Series 必须选未使用的 1–2 个小写字母。**本轮不执行这些命令，等待用户通知电脑空闲。**

## 2026-11-07：新增 SSSE3 顶点解码候选

基于新版渲染热点 `rsx_fetch_attrib`，已将仓库中逐字节等价的 SSSE3 float32/half 解码加入新的独立候选；运行时 `D3D12_VERTEX_SIMD=1`。8,388,616 次公共 fetch 正确性对照通过，固定输入成本按格式记录于 `artifacts/rsx-vertex-simd-cost-20261107-c/report.json`。新候选 EXE SHA256 为 `bc2c593d4a57e41967f041672e243c2d92001d1a8959d5e8d1e7fd461c6a8f8b`；标准 NID-only 与正式 v5 身份保持不变。该候选尚未做三款游戏 A/B，详见 [SSSE3 候选记录](rsx-vertex-simd-candidate-20261107.md)。

## 测试脚本收尾

`measure-native4k-nid-ab.ps1` 现在从完整 manifest 读取 `D3D12_VERTEX_SIMD`，会校验子进程实际收到该开关，并在每次运行后恢复调用方的 scale、geometry、snapshot pool 和 SIMD 环境变量。当前仍未启动任何新的真实游玩窗口。
