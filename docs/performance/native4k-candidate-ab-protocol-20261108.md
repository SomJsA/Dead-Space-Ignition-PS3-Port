# v26 真实 4K A/B 测量入口

`scripts/measure-native4k-candidate-ab.ps1` 已准备好，但本轮不执行。它固定同一机器时段内相邻交替四轮 reference/candidate，每轮由 `gameplay-stress-cohort-20261102.ps1` 恢复对应小游戏 checkpoint，进入真实 Gameplay，采样 20 秒。

电脑空闲时应追加 `-RequireIdleHost`；入口会先运行 20 秒主机门槛，若平均忙碌度、范围或标准差不达标则拒绝启动游戏，并把门槛 JSON 写入最终报告。

每轮会强制并记录：3840x2160、cap60、1x、`SPU_FLOAT_RZ=1`、`SPU_MFC_LOOKUP_CACHE=1`、`SPU_DISPATCH_NEGATIVE_CACHE=1`、`DSIGN_GEOMETRY_EXTRA=1`、`DSIGN_GEOMETRY_LEAF=180`、1ms frame-gap、GPU timestamps、Present stats、真实 stress input 和二进制 SHA256。结果可直接交给 `scripts/analyze-native4k-ab.py`，该分析分别输出 HC/TR/SO 的 FPS、1%低帧、最差一秒、长帧、GPU batch、sync/wait 和背景 CPU 记录，不合并跨游戏平均值。

示例（电脑空闲后再执行）：

```powershell
./scripts/measure-native4k-candidate-ab.ps1 -Case HardwareCrack -Series v26a `
  -ReferenceExecutable port/ds-ignition/build-spu-image2-33348-36498-36e58-20261108-v5/DSIgnitionProbe.exe `
  -CandidateExecutable port/ds-ignition/spu-image2-33348-36498-36e58-20261108-v26/DSIgnitionProbe.exe
```

TR 和 SO 使用相同命令，将 `-Case` 改为 `TraceRoute` 或 `SystemOverride`，每款游戏分别保存报告。完成两款/三款前不切正式入口，也不称验收通过。
