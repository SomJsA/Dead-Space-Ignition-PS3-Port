# r19实际时间步消费者（2026-11-13，未改游戏程序）

本轮是查明120唯一帧前置条件的进展，持续目标active。后来用户要求便携包，已单独交付r19，同一EXE不改时钟/调度。

从r19 HC真实native栈重放actual StopWatch窗口，PPU TID82700观察到
`13F60 → 40B94 → 10E1C → 10338 → 1024C`，其中315个样本是这条纯guest链，另外10个包含GetFlipStatus stub。
不是CPU占比。最初脚本只匹配无签名函数名，没有匹配`func_...(struct ppu_context *)`，exit1保留；修正后绑定PDB MD5/PC-1并保存13个源码位置。

随后找到原始链：renderer vtable+8 →13880→40CDC写object+8毫秒差值；全局getter40CD0从TOC-7500取全局槽，返回该对象。
3EB68在虚调用更新之后直接调用36064；36064读取该getter返回对象+8，转为单精度，参与步进数量/余量计算。
全局槽2C89A0，步进配置28C63C，时间状态2C7580；转换常数为1000。
原ELF静态配置初值50Hz/scale1/max4，但初始化408B4明确`li r3,60; bl 36174`，该setter同时写配置+8与时间状态+18。
不能拿静态50当运行帧率或硬上限。生成C物理定义可能含return后其他入口的块，解释以原始PPC范围为准。

独立Capstone审查accessor、accumulator、update entry、main loop、rate setter和60初始化。
最终静态原始指令/定点断言和8份实际编译函数来源保存在`artifacts/title-delta-consumers-static-20261113-03`，实际r19 PDB MD5绑定。
初次探索性static命令遗漏新脚本的selected-source采集；后在独立bundle显式冻结脚本重放为02，再加数学/初始化指令断言为03，原记录保留。
live-plan三版字节相同；真实采集使用已绑定02计划。

只读采样扩展到HC/TR/SO的测量窗外、原有暂停核验之后；没有新EXE、guest写入或额外输入。
三小游戏前后共6个采样点均证实：全局clock pointer=0x0FEFFCE8，与选择到的运行renderer相同；rate60、scale1、flag4=1、max4。
原始clock/config/time-state/TOC二进制及拥有PID/stamp/EXE/SHA的读取回执完整保存。
raw字段`last_count18`只是采集器早期命名，setter证明+18为配置频率的另存值（样本为60），不是“上一帧实际步数”。

在健康有限正值下，原始单精度指令表达：period_ms=1000/rate；accum=delta_ms+old_remainder；
N=trunc((accum*scale)/period_ms)；remainder=accum-N*(period_ms/scale)，再将N限幅。
flag4非零时上限取config+10（实测4）；否则上限为time-state+18的三倍。
实测scale1/rate60时对应16.666…ms固定量子；time-state+30另保存delta_ms/1000。
限幅发生在余量更新后，长停顿时可能舍弃超限步骤；不能仅看统一时钟1x就外推所有物理更新都无丢时。
这些公式不是完整PPU替换oracle，没有据此重编码或改Hz。

各次独立多地址读取不是原子快照；暂停的是玩法，renderer/timer仍继续。因此不能把同一phase的clock delta、N、余量当成同一帧的因果序列。
配置60不证明所有物理/动画/input消费者，也不等于60个唯一画面。帧来源/内容身份仍未闭合，不能把getter/Present计数或重复/插值输出叫作120唯一帧。

三游戏原生4K1x功能/暂停验证通过，HC/SO私有PROFILE哈希保持；TR无等价PROFILE hash断言。host均failed，不计算速度收益。
目录`artifacts/title-delta-{hc,tr,so}-20261113-01`及`artifacts/performance-research/title-delta-games-20261113-01`。
下一步应取得实际步进消费与提交内容的同帧身份，区分固定step、每次渲染及其内容，然后再设计默认OFF的完成通知/VBlank解耦候选。
不跳过GetFlipStatus，不强写120或改变统一clock来伪造目标。
