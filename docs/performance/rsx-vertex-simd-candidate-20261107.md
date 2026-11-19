# SSSE3 顶点属性解码候选（2026-11-07，未做游戏 A/B）

用户要求先继续寻找和应用优化，真实游玩 A/B 留到电脑空闲时统一测试。本轮没有启动任何三款游戏窗口。

新候选在之前已冻结的 NID + SHUFB + 几何叶 RZ 候选上增加了 **精确 SSSE3 float32/half 解码**。运行时需要 `D3D12_VERTEX_SIMD=1`；旧候选、标准 NID-only 和正式 v5 均未替换。

- 候选：`port/ds-ignition/build-ab-nid-shufb-rz-vtxsimd-ready-20261107`
- 候选 EXE SHA256：`bc2c593d4a57e41967f041672e243c2d92001d1a8959d5e8d1e7fd461c6a8f8b`
- 候选 PDB SHA256：`923701fbb1b30b08a1df45b4142f0d9f0b3dd87333140319f9bba981363049b7`
- CMake：`PORT_RSX_VERTEX_SIMD=True`
- 运行时：`D3D12_VERTEX_SIMD=1`
- 组合候选原有 RZ 生成源码 SHA256：`60945c601f3d852acff8abfd424b7dbf67465cb35d33ad5fea6251c1dee6b97f`

## 正确性

已有 SSSE3 测试覆盖全部 16 字节对齐、float32/half 的 1–4 分量、随机位模式和页尾保护内存，共 **8,388,616 次**公共 fetch 对照，通过。标量路径仍可由运行时开关关闭。

## 固定输入成本

`artifacts/rsx-vertex-simd-cost-20261107-c/report.json` 是 400 万次/格式的固定输入成本筛选，不是游戏帧率。结果：

- float1：+13.685%
- float2：−4.094%
- float3：−12.312%
- float4：−9.258%
- half1：−1.658%
- half2：−9.745%
- half3：−35.573%
- half4：−53.222%

这个结果包含运行时 SIMD 选择的原子读取。float1 的回退风险已保留在记录里，没有用平均数掩盖。历史诊断中的顶点统计主要出现 float3、float4、half2、half4；该统计来自旧 probe 日志，只用于解释选择依据，不用于证明当前三款小游戏收益。

## 应用与边界

CMake 构建只给 `rsx_vertex_fetch.c` 增加 SSSE3 编译选项；没有修改 PPU lifted 单元。候选完整链接成功。测量脚本现在从 manifest 读取 `runtime_flags.D3D12_VERTEX_SIMD`，标准/参考构建没有该 flag。

标准 NID-only：`ca861dc060e693b5dbe2e48b835246e0dd615b8ac0315311ca0eb104e76d8de5`。正式 v5：`b7f1ddc4c24bc5260990dc50c3c66febd6f8d904a3cc90476e80c8b7e1c06c80`。两者身份未改变。VP 常量去重、LS 快照池、vertex plan、batch fetch、MASK_INPUTS、LOCAL 地址旁路和 image2 内核扩展均未启用。

后续空闲时只做三款分别的新 profile、每轮精确 20 秒真实游戏 A/B，保留 1% low、最差一秒、帧时间分布、长帧、GPU/Present/同步和负载标记。当前不称性能通过、不切换正式入口、不打包预览。
