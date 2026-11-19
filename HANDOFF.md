## 2026-11-14 深度别名路径已接入 Android 探针

Vulkan engine 增加 `depth_as_color` 直转纹理路径，绕过深度写 guest 后再次纹理解码；当前场景日志已不再出现 `depth guest fallback`。新探针 APK SHA256 `0F99F6324BF8820D290A63C2628EBD96E0634B2CDBB0522FC11B7C5A81AE71F9`，仍是 960x540 性能探针，未替换 1280x720 发布候选。目标保持 active。
## 2026-11-14 Android ARM64 AOT / 30 FPS 目标推进

已确认 Android host offscreen 960x540 可用，而 guest `cellVideoOut` 仍为 1280x720；运行日志出现 `[rsx engine] register-file draw engine up (960x540)`。960x540 探针 APK：`artifacts/android-touch-20261114/DeadSpaceIgnition-perf960-aot-probe.apk`，SHA256 `3EAF4BC69768B9E34B3CE75DDA9E768923FC4253310234BD5E4D6B216E29D45C`。Android profile 的热点集中在 `rsx_texture_decode`、深度回写和 SPU MFC 路径，证明降分辨率不是唯一瓶颈；已在 Android 编译期固定 `SPU_INTERP_DECODE_CACHE_FORCE=1` 与 `SPU_MFC_LOOKUP_CACHE_FORCE=1`，运行时同时启用对应 cache。ARM64 AOT 路线和 x64 共用 lifted C/IR 的说明见 `docs/ANDROID_ARM64_AOT_PLAN_20261114.md`。平板已恢复原始存档并停在 Launcher，性能采样开关已关闭；30 FPS 与材质一致性尚未宣称通过，目标保持 active。
## 2026-11-14 阶段性收尾：平板已交还

已移除 Android 临时诊断元数据并重建干净候选 APK；设备已安装候选包、恢复原始 PROFILE.DAT（SHA256 `16C24A2F02C00F1FD6A45266B77D91B592510B74138F6894ADF636CD8671B932`），当前停在 `.LauncherActivity`，临时 pass dump 目录已清理。显示一致性门状态不变：System Override 观察通过，Trace Route 和 Hardware Crack 仍待后续材质/颜色修复。
# Dead Space Ignition Port Handoff

## 2026-11-14 最新：Android FIFO park grace 修复进入候选

当前 Android APK `artifacts/android-touch-20261114/DeadSpaceIgnition-unified-launcher.apk` SHA256 `7B60DF99E00562A0C6D868D16FC4C45E51C3A13248DF4FE13D9CACECA80EE3CA`。Android 入口默认 `GCM_PARK_GRACE_MS=5000`；Hardware Crack `hack_1_5.crack` 在 90 秒前台观察内不再触发 FIFO jump-park 重同步或 recycle，完整棋盘约 2–3 FPS。粉色覆盖/材质颜色仍与 PC 不一致，所以三游戏显示门仍未完成。关闭 batching、纹理绑定 miss、正向颜色反馈和 0x85 remap 对照均未解决偏色，实验代码已撤回。

## 2026-11-14 最新：Android/PC 测试候选包与 Hardware Crack 阻塞定位

两端候选包已整理并保留稳定哈希：Android `artifacts/android-touch-20261114/DeadSpaceIgnition-unified-launcher.apk` SHA256 `7B60DF99E00562A0C6D868D16FC4C45E51C3A13248DF4FE13D9CACECA80EE3CA`；PC `artifacts/pc-test-candidate-20261114/IgnitionLauncher.exe` SHA256 `0C4607B959E7B93131706E5B7DEEBB4576A676AEE2437EB3245D006E18C264C9`，ZIP SHA256 `2E045DC7EB0BB71A4D3BC9250126100D1820F07FFBE49F224AB48EAE07BECB80`。PC 启动器自测通过，Android 启动器已安装、日志导出/存档恢复通过；设备当前 Launcher 前台，原始 PROFILE.DAT SHA256 `16c24a2f02c00f1fd6a45266b77d91b592510b74138f6894adf636cd8671b932`。

三游戏门禁仍未完成：System Override 观察通过；Trace Route 外框材质/颜色与 PC 参照帧不一致；Hardware Crack 有粉色覆盖/约 0–2 FPS。一次性诊断确认 image-202 `0x0BC0C` 已注册并在运行时命中，解释器回接原生函数成功；主要阻塞转为 RSX FIFO `jump-park` 重同步、坏包和 watchdog。Android-only 64 KiB→16 KiB FIFO 追赶阈值实验仍在约 2 秒后重同步，已回滚。零 `put` 停车保护曾短暂推进到完整棋盘约 3 FPS，但约 30 秒后仍 recycle/watchdog；配合 `ceqbi/gbb/clz/lqx` 微步未形成有效游戏帧，全部回滚。详细验收见 `docs/ANDROID_PC_CANDIDATE_20261114.md`，目标保持 active。
纹理追踪进一步排除 Vulkan guest callback 的 compressed/dummy texture 路径：Hardware Crack 运行没有 `[vktex-compressed]`/`[vktex-off]`，目标画面由 draw-engine 路径产生；追踪日志 `artifacts/android-touch-20261114/qa-hc-texture-trace-runtime.log`，代码已移除。
draw-engine 绑定追踪也没有 `[engtex-miss]`，目标 draw 的纹理句柄存在；日志 `artifacts/android-touch-20261114/qa-hc-engtex-trace-runtime.log`，追踪代码已移除。剩余问题集中在 guest/FIFO 停滞或颜色反馈状态。

## 2026-11-13 续接：Android 探针通过，v3 启动配置已修正

用户明确要探索“当前工程移植到安卓”。完成设备实测及真实NDKr29 ARM64探针：Android14/API34、SM6225/Adreno610、Vulkan1.1.128；4GiB+64KiB稀疏地址空间和Vulkan1024word填充/等待/回读通过。SDK原样NEON整数两阶段、浮点4M随机+2M边界+2M零操作数通过；仅同头scalar参考，非整款游戏等价。修main.cpp非Windows热键编译错误，并新增PS3RECOMP_RSX_VULKAN入口分支；ARM64 null/Vulkan对象符号及Windows语法通过。完整Android配置仍缺SDL2，尚无APK/游戏运行或FPS。后续优先Android SDL2/glslang和最小APK/窗口生命周期，720p1x三玩法功能优先。详 [Android实测与缺口](docs/ANDROID_PORT_EXPLORATION_20261113.md)，证据android-port-probe-20261113-03与android-entry-preflight-20261113-01。

上轮未收尾问题已处理：v2小球试玩实际GPU compute=1（缺省启用），旧元数据false及旧文档“GPU关闭”错误，原包不改。107条presents/s统计54.4均值/59中位/25条<50/最长连续8条，加载到下一关范围含非玩法，不能作CPU优化AB。新v3默认显式RSX_VERTEX_COMPUTE=0，独立Start-GPU-Experiment.cmd设1；同冻结r19 EXE/PDB，v2最新UserData存档seed哈希保持。ZIP1912067109 bytes/SHA4b1aa8689c366ffd3eb2bde85828676e9f13c6f449d2274bbb4619f80a658443。verification-04通过1843文件迁移/隐藏boot/导出；03把未初始化producer误当失败原留，04如实记录未初始化，仍待实际玩法日志证明关闭，不伪称新三玩法回归。详 [试玩分析与v3](docs/performance/TRACE_ROUTE_PLAYTEST_20261113.md)。新main源码未重建进v3二进制；两暂存未动，PC4K120未完成。


## 2026-11-13 最新：用户要求r19全优化便携包，已打包/迁移/隐藏启动通过

本轮progress，持续目标active。交付 `artifacts/DSIgnition-AllOptimizations-r19-20261113-v2.zip`，1911999845 bytes/1.78GiB，SHA `6f95f9ff013619b96eaaad35be7aad859c5284710f9fbb2fd2978515a4763988`，旁有zip.sha256。已有同名解压目录，Start-Game.cmd入口。仍精确r19 EXE e0108468…199a73，未重编HLE；bin重命名Play，DebugSymbols留原PDB。用户明确要求的专用playtest，不改普通launcher保护或release.json。默认窗口1280x720/内部4K/1x/120输出cap；全已回归CPU/SPU组合，lineage/GPU compute/采样/自动输入/内存探针环境清除，诊断编译仍在但运行OFF。

包括全资源/固件/运行库/字体cue/cache、前次merged lighting存档seed及原PROFILE备份，首次到本包UserData后独立保存。原始/正式/旧版本/试玩源PROFILE保持；源试玩PROFILE SHA648cb1…df43b0。WindowsPS5.1.26100.9444在实际ZIP中文+空格+&重定位路径验证CRC/SHA1837文件、污染环境隔离、25秒隐藏boot、日志导出及immutable复核通过。没有开可见窗口。首包因GetFileHash缺失失败保留；v2用.NET无模块依赖。最终验证 `artifacts/portable-relocation-verification-20261113-02/report.json`，充分日志在portable-all-optimizations/portable-verification研究bundle。详 [便携包说明](docs/performance/PORTABLE_R19_20261113.md)。用户问预计提升，已说明相对上次试玩0–10%低置信度规划预估，可持平/回退，非有效AB结论。用户试玩时避免编译/新基准干扰，不杀/接管其Play进程。

此外未改EXE推进了真正120的时间步证据：[实际delta消费者](docs/performance/120hz-research/TITLE_DELTA_CONSUMERS.md)。旧r19 HC实际PPU82700原窗链13F60→40B94→10E1C→10338→1024C（315纯链+10含stub），PDB+PC-1；首脚本漏带类型签名regex而失败，typed版通过。40CD0全局clock getter→36064 accumulator读取renderer+8；原静态50被初始化408B4 li60→36174覆盖。独立原PPC/29定点断言/8函数来源/TOC计划02与最终03全存。三新HC(dta)/TR(dtb)/SO(dtc) native4K1x通过，6个测量窗外只读采样均globalclock FEFFCE8=renderer，Hz60/scale1/max4；raw+回执全存，HC/SO私有PROFILE保持、TR不外推。读取非原子，raw last_count18实为配置频率副本60，不能当上帧N。实际步进/渲染内容同帧关联与VBlank解耦仍待证，不标120完成。静态首探索漏新脚本selected采集，02正确冻结重放后03加完整FP及init断言；失败/来源限制保留。

当前mutable/stage仍r19，普通/正式/原存档与两暂存保持，无新图（累计约1.16MB）。手动重置一次授权关闭、自动0。持续目标未完成。

## 2026-11-13 最新：r19 严格FP归一化整数SIMD

本轮为progress，目标active，真实4K1x稳定120唯一游戏帧未证。当前mutable/owned stage r19，EXE `e0108468223b6d3f8f84dae3d06951a2f3d32d5d2e085c31f1a2301705199a73`，PDB `7d8464e139aeefc828660786a944c5b9a45d3144e295774af05f3f707156dc0b`。普通预览、r18冻结、正式入口/原PROFILE保持，无新图（累计约1.16MB）。手动额度重置已记录，自动0次、一次授权关闭。

见 [r19完整记录](docs/performance/120hz-research/PACKED_NORMALIZED_VERTEX.md)。默认OFF新 PORT_RSX_VERTEX_PACKED_SIMD（需base SIMD+Clang），UB/S1仅2..4、runtime1、不重叠且precision masked时packed divide；单分量/alias/precision unmasked走标量。首版输出位同但MXCSR 1FA0→1FA1，实际COFF两处分母填充高槽被优化为0，0/0多invalid，oracle01/02失败原存。函数/标量fallback块严格FENV约束后03通过，04扩到其他5异常mask全部32组合。最终263168全状态/25211840密集，其中新8421376UB/S1输入、12288 masked组合、27648真实precision陷阱组（82944实际异常调用）、源960+目标960保护页；正常/NOFREQ/typed及旧alias反例保持。reference冻结r17C/legacy独立header，共享header来源限制同r18，勿把无PDB条目当匹配。

r19实际COFF6 packed divide全4槽分母非零，负对照2处含零。cache只新增packed=True；五observer对象全同r18，几何同r10；fetch8PSHUFB/无硬件half，EXE13398114ISA/0AVX512。去除新宏、保留base宏后r18/r19预处理7121非空规范行同，raw差1byte（非raw同）；首off检查相对路径错误保留，绝对路径02通过。普通入口/缺base预构建guard通过。

HC(vya)native passed但初校验因session白名单漏记新flag exit1，未重跑/未改原session/result，按同EXE/PDB+frozen actual compile proof离线校验通过并记原字段缺失；新TR(vyb)/SO(vyc)原session已记录flag且命令通过。三游戏4K1x/selector1/不写guest memory，HC/SO私有PROFILE哈希保持、TR不外推。scope 510/609/604，SO仅592观察到准备值、12advanced/missing保留。所有host failed，禁止收益结论。

HC walker58944真实窗639/pre379、max suspend.3636ms，实际PDB/源MD5、PC-1绑定新S1 helper1个叶样本；UB暂无叶采样确认，勿据此否认执行。样本不是CPU占比。全部冻结/失败/原始日志与最终proof `artifacts/packed-normalized-proof-20261113-final.json` 保留。下一步有效AB应r18 SIMD1↔r19 SIMD1且相同诊断关闭/场景；r19 runtime0会同时关闭float/half，不能隔离新增整数收益。持续向真实4K120推进，不标完成。

## 2026-11-13 最新：r18 选择性顶点SIMD正确性与三游戏通过

本轮为progress，目标active；真实4K1x稳定120唯一游戏帧仍未证明。当前mutable build/owned stage为r18，EXE `278273432a7cd45f82fa04bc96ba632ddbc1795738af3b892f9bd879ffb66443`，PDB `002442519045ed4b445670ea8c40e861e9a6bc7259ac9d1e5e4e287889d50b1c`。普通试玩、旧r17冻结、正式发布与原PROFILE保留。无新截图，累计约1.16MB。用户手动重置已完成，自动使用0次、一次授权关闭。

详见 [选择性SIMD记录](docs/performance/120hz-research/SELECTIVE_VERTEX_SIMD.md)。默认OFF PORT_RSX_VERTEX_SIMD，float/half2..4及未知float fallback仅在runtime1且源/输出不重叠时使用原整数SSSE3 helper；单分量/重叠保持标量。原分频/解析/default/诊断消息保持，不恢复此前退化的prepared plan。旧SIMD alias反例实证复现，新guard保留标量顺序。backend仅多一行startup requested/actual日志；真实fetch编译命令+prepare强校验，普通入口和旧r17 SIMD1 prelaunch guard通过。

最终严格oracle03：263168完整状态、16777792密集位解码场景，每例runtime0/1；27984alias、11472masked、576源保护页+576目标保护页，三进程各16MXCSR，正常/NOFREQ/typed四消息对均通过。reference r17 C冻结；旧helper独立相邻include。oracle01语义通过但header搜索来源缺口写note；02缺PDB declaration header checksum而KeyError exit1；03仅formats.h有旧PDB MD5，其余共享header明确记录无checksum，不外推。全部尝试保留。

三游戏HC(vxa)/TR(vxb)/SO(vxc)均native4K1x passed，启动actual1，选定请求453/593/604；SO仅593/604准备PUT值被捕获，11advanced未捕获保持missing，HC另4advanced。完整frame/marker/scope离线重放。HC/SO私有PROFILE哈希保持，TR无等价断言。三host failed，不能收益AB。HC栈采样有扰动，walker TID6648实际窗口631/pre-render365，fetch160/halfSIMD8/floatSIMD6；用实际PDB与source MD5绑定，证明路径执行，非CPU百分比，max suspend1.8996ms。

r18↔r17 cache仅SIMD False→True，但有明确fetch/helper/backend日志源码改动；五observer对象仅backend不同，main/GCM/sysprx/timer同；几何同r10。实际fetch对象另冻含5 PSHUFB、无硬件half转换；EXE ISA13398015条/0AVX512。宏OFF必须不定义（defined0仍ON），实际flags下冻结r17/r18 fetch原始预处理230696bytes完全同。native5对象、fetch对象、Ninja/cache/日志、PDBdump、stage全存。

最终proof `artifacts/selective-vertex-simd-proof-20261113-final.json`；后续稳定主机下同一r18 runtime0↔1且诊断/栈均关闭做有效交替AB，收益未测前保持独立实验。当前性能目标不可标complete。

## 2026-11-13 最新：r17 FIFO 唤醒候选与实际 pre-render 热点

上一轮r15是progress；本轮默认OFF实际等待候选、r16提交/walker观察、原生oracle、三小游戏4K1x回归及真实热点亦为progress。目标active，真实唯一游戏帧4K120未完成。普通试玩/正式/原PROFILE保持，两暂存空，无新截图（累计约1.16MB）；手动额度重置授权已关闭，自动consume0次。

SDK原已有cellGcm_fifo_kick_wait（通用启动器用、本项目主loop仍Sleep），本轮PORT_RSX_FIFO_KICK_WAIT默认OFF，仅main等待点选择原API，timeout仍1/2ms，next_tick仍16666667ns/60Hz，guestclock/flip/队列/几何不改。r16为Sleep诊断基线，r17启用kick等待；完整cache仅该flag False→True，共同选定源码/几何4项一致，5原生对象仅main不同；COFF r16直接kick调用0、r17恰1，另有main实际宏编译证明+prepare核对+普通入口隔离。不能自动晋升或称4K120。

当前可变build/owned stage为r17：冻结EXE efc1e3909f42bef47cb57bb09ea95a4b3873b66bbf16f7940747cc43375a2662，PDB bb3e44b9ce89e73fff66f9b831fcadbcb3ddc5dc3f2c1589dd83a4e94716b092；r16 EXE d496335e9ad5b2c3b8c5f41a72ecaa29fe63bf99e2f3f7a669728a2967181f0b，PDB9c379f85eaa096f89e2ca88e8a2a25d1f0ceacaf8665b051e2f9fed2cc94c14d。两者ISA13397916/0AVX512，几何同r10。源/EXE/PDB/Ninja/5对象均冻。

新增事件17 wrapper begin、18原walker PUT读取/acquire后快照、19end、20已知E0384的A2O成功准备值（EA/IOoffset/control/context），默认OFF FrameLineage仍5TU，无生成PPU修改/全VM写hook。原ELFE0350..E03A8独立22PPC/13断言：GetControl、sync、A2O返回E0384、E0390 storePUT；r16/r17实际PDB MD5重绑PPU000/生成注册/GCM/main。旧C若干NID注释不准，以实际注册单元为准，原文件另冻。准备值与首次相同PUT观察均不是唯一PUT store身份或精确发布时间。

r16 HC原生4K1x布局运动暂停/私有PROFILE通过，但首scope过强地要求准备PUT=最终消费PUT而exit1；原失败保留，不重启。3样本先看到准备值、后PUT前进、下次walker才读marker。现按真实token/EA/context/IOcursor+20及完整多pass核对，离线复核460请求通过，3个advanced PUT全留。r17 HC454、TR604、SO606请求全部scope/marker对应，4K1x原生功能通过；HC/SO有私有PROFILE前后哈希，TR只证其nativecourse/输入等，勿外推存档验证。所有host failed；R17HC另加栈采样，与R16配置不同，禁止拿这两次作收益AB。

首次TR vsc在prefix采样从30.086s/course159.1165到33.751s/course188.3181（gap3.665s，phase0）越过目标160上界180，exit1原样保存，独立冻结session/log/prefix/privatePROFILE，state未改pass；同参数fresh恢复vse重试通过。R16分析失败/TR首失败不可丢。

真实kick API0/1共18事件/状态检查，每进程再跑SDK原22；只读submit helper64完整ctx+禁用无效指针/null/低32打包；GCM实际logger SDK22/5drains；17坏证据/负QPC/advanced PUT多pass正例；3prelaunch guards均通过。实际flags宏0时r15/r16 GCM预处理477313 tokens相同，原3MB文本仅磁盘。

r16墙钟request→ready p50 .0031ms、ready→首次相同PUT .98875ms、观察PUT→marker17.98425ms、处理起点→首非空批次12.49045ms、首批次→marker5.4453ms，不是CPU%。r17HC真实marker确定walker21656、实际Stopwatch窗，642栈样本中370在pre-render时间并集，leaf rsx_fetch_attrib192、upload_tris_vp_ix28、cellGcmResolveIO13。PDB MD5绑定源行、nonleaf PC-1，原CSV/symbolizer输入输出/局部源冻结；采样max暂停.6578ms、含等待偏差，不当CPU占比或提升。

最终 `artifacts/fifo-submit-kick-proof-20261113-final.json`，详 [FIFO_SUBMIT_KICK_WAIT.md](docs/performance/120hz-research/FIFO_SUBMIT_KICK_WAIT.md)。下一步围绕真实CPU fetch/格式/地址解析热点设计等价native fast path，覆盖endian/default/inline/frequency/映射边界/NaN/FP环境；旧GPU snapshot复制和低复用缓存反例仍在。kick候选待同配置可比主机AB；全physics/dt、唯一更新/GPU内容与完成调度仍缺，不以cap120/重复Present完成目标。

复核补充：SO606条中595有首次相等PUT快照，11条PUT已前进而未捕获中间准备值，marker/context/IO与消费仍完整。首总复核错误要求606个准备值都可见而exit1，失败留；新增unobserved-PUT正例，缺失时间保持None/不入595项分布，不用0补。HC460/454和TR604的准备值都被观察。没有重跑SO或改原trace。

## 2026-11-13 最新：r15 精确 FIFO 标记身份与提交等待跨度

上一轮r14是progress；本轮默认OFF标记身份、真实SDK oracle/预处理等价、实际4K1x HC和流水线跨度证据亦为progress。目标active，唯一游戏帧4K120未完成，不complete/blocked。普通预览/正式/原PROFILE保持，两暂存空，无新截图（累计约1.16MB），自动卡消耗0次，一次性授权仍关闭。

当前可变build/owned stage为r15，冻结EXE SHA7c4bbe7324835af86515f07caaeb229a357b9577d62532e2b95ffccc81c5e13e、PDB8845d8af7f9c2bedfc15c10f1fc0a0ab3a178be924ff13281c129f0943aae5ac；ISA13397772/0AVX512，几何4项hash同r10。默认OFF FrameLineage内，事件15在真实marker store后、ctx->current发布前记录EA/word/context/queued，返回event seq通过局部out参数到request.d；事件16记录原始decode EA/word/get/put，再与同线程FIFO_REACHED核对。没有修改PUT/flip/ticker/guest内存语义。5 actual编译命令与对象/原日志冻结。普通入口仍排除诊断构建。

实际HC ControlClean/RZ1/完整LS snapshot/120cap/4K1x/布局运动暂停私有PROFILE通过。10.1741425s窗口487个request/write/read/reached/tick/DONE/成功Present，全部marker精确对应，487tick/DONE前均观察对应marker读取。全trace7978写/请求、7977读，无未匹配或未消费覆盖，最后token172604退出尾部未消费且窗外，原样保留。host failed，不作性能AB/帧率收益。request/marker/Present仍不是唯一模拟/GPU内容身份；pending-take到内容还缺闭环。

真实SDK22检查OFF/ON各通过（没有改原检查），ON真实logger5写3匹配读1外部手写/2未消费，均不强配。20项坏证据拒绝、合法同EA同buffer复用、窗外尾部正例；首反例错误文本预期被更早覆盖拒绝抢先触发的失败保留，修正测试文本未放宽验证器。2启动guards拒绝r14/未收集r15，未创建输出/游戏。实际GCM编译flags仅宏改0，r14/r15预处理477313 C tokens相同（两份约3MB文件只留磁盘），证本轮默认OFF代码消失，不证ON无开销。

新关键：request API→marker decode p50/p90=18.2606/19.91894ms，decode→tick1.8088/2.1361，tick→DONE0.0068/0.0115，DONE→nextgetter0.5471/0.57346。同线程非空批次在request→decode期间重叠时间并集p50=5.1592ms；不是CPU百分比，不能相减中位数归因。487组getter前后中间均另有1次读取，跨度p50=41.371ms跨流水线操作，严禁报成单帧周期。第二版明确0相邻getter对；原第一版探索结果保留。QPC区间、端点扫描并集与标准库分位数独立复核。

最终 `artifacts/flip-marker-proof-20261113-final.json`，见 [FLIP_MARKER_IDENTITY.md](docs/performance/120hz-research/FLIP_MARKER_IDENTITY.md)。下一步优先追marker写后guest flush/PUT发布可见性、walker入口和消费前同步/调度，分清18ms跨度；尚不能仅靠改ticker断言120。+8毫秒delta的全physics消费者仍未证，60Hz/1x语义保持。r9/RZ1↔r10/RZ1可比主机AB仍待，不用r15额外诊断计时作收益AB。

## 2026-11-13 最新：r14 实际对象、时钟调用与毫秒差值路径

目标仍 active，真实4K1x稳定120未完成。本轮是默认关闭诊断/正确性进展；r13/r14两次实际HC均通过4K1x、布局/运动/暂停/私有PROFILE检查，host failed，不作性能收益AB。普通试玩/正式/原始PROFILE保持；无新截图（累计约1.16MB），两暂存空。用户已手动重置，验证100%/卡0，自动consume0次，一次性授权关闭。

当前可变build及owned stage为r14，冻结 `artifacts/vertex-compute-game-avx2-20261113-r14`：EXE SHA5a9c824ef11a6be85cc236d5859d3869692e7724ee804c9dca72dcdc43765a33、PDB c0f282943cf1f10dfd09a268157afc6cb4b6a1ce7d0a0110bebc2447af57d491。ISA13397670条/0AVX512。几何四生成hash与r10相同，不算新增C性能收益。r9/RZ1↔r10/RZ1仍是待可比主机AB；额外诊断r13/r14不可与其作收益AB。

sysprx原时钟表达式后观察r3/TID/LR/guest微秒，已知getter12ECC读取own SP+80 savedLR；timer仅LR14134每256次采样R31/R30/等待参数。所有在PORT_RSX_FRAME_LINEAGE默认OFF内，不改时钟/睡眠/flip/guest写入。r12初放sysprx source property在SDK目录错误（INTERFACE source实际属于executable），Ninja仅4TU，在游戏前归档失败发现；冻结r12原样保留，prepare现在拒绝缺compileproof。r13/r14正确五TU main/GCM/backend/sysprx/sys_timer实际宏命令+对象/原日志冻结，builder冻结前强检查且prepare验hash。

r13完整回归但468个getter savedLR=0，因本项目ppu_vm_size=0表示完整32bit backing，而初观察器当无内存。r14按已知getter/512MiB窄上界及减法检查修复；两个实际window context均size0/flags15。测量10.1147539s内466个getter全部savedLR40D0C，runtime对象0xFEFFCE8，clock增量/QPC约0.9999999901；r13窗口10.0869948s/468次约0.9999999702。这只证明接口增量，不是所有physics/dt或唯一帧。

两次前后暂停阶段只读对象/vtable/OPD/config，串行且在计时窗外，同PID/nonce/trace前缀摘要绑定。完整vtable271388的0x60字节同原ELF：+10→13D48、+14→12EBC、+44→13F60，TOC283D98；config28C228+E0=0、采样flags64/65=0、VBlankdelta2。读数不是原子整体快照。r14对象+8的毫秒delta前后21/20。

重新用r14实际PDB MD5绑定7PPU+header，LR40D0C位于func40CDC的vtable+14间接调用。原始ELF独立Capstone29指令/12断言，明确CR7旧值为0与CR6无符号now>old；object+8=(old!=0&&now>old?now-old:0)，+C=now（uint32ms），65705算术记录通过。这不是完整PPU替换oracle或全physics证明；静态父vtable+8→13880→40CDC，上游实际边未由此trace证明。

生产sys_time精确函数体LLVM-O3 OFF/ON共220完整context/guest memory检查、ON8等待采样检查；完整游戏集成另证。最初缺生成头/整个模块无关链接失败留。真实logger fixture5进程/259预期成功/22错证据拒绝/64MiB上限，3启动guard+r12proof拒绝通过。r13/r14原trace/对象bytes/日志/负载/失败都保存。独立复核 `artifacts/title-clock-live-proof-20261113-final.json`，详见 [TITLE_CLOCK_LIVE.md](docs/performance/120hz-research/TITLE_CLOCK_LIVE.md)。

下一步核对+8毫秒差值真实消费者和request→FIFO marker→后端消费的token，再设计默认OFF完成通知/VBlank解耦及调度oracle；不通过跳过wait、改E0、加速时钟宣称达标。主机不稳继续独立正确性研发，不blocked/complete。

## 2026-11-13 最新：实际 flip 等待路径、毫秒时钟接口与原生 GCM oracle

上一轮r11帧来源是progress；本轮原始PPC/PDB源码绑定/实际等待栈/clock单位证明，以及修复旧测试并跑真实GCM22检查亦为progress。目标active，真实4K1x稳定120未完成，不complete/blocked。无游戏EXE重建/运行/截图，无运行时代码/时钟/flip语义改动，普通试玩与正式存档身份保持；现可变游戏build仍r11，不用r11计时作收益AB。

关键约束：实际HC r10 PPU线程87584在func_00013F60中GetFlipStatus轮询后sleep30us，旧native栈重放非叶returnPC-1主要关联PPU000第5028行。按同Stopwatch实际10.1042967s窗口551样本中328含gate+usleep；旧546/约325是请求10s截窗，不转CPU百分比。PDB MD5绑定7PPU cpp+header、r10编译main/GCM历史源码，及当前sysprx/guest_clock；EXE仍r10 SHA05b88d4e…、PDB匹配。两个GetFlipStatus direct LR13E48/14134，所在13D48/13F60。r11日志请求全部in_fifo1/tick source0/DONE match，但不同运行不能逐帧因果合并，不证明全路径上限。

原始EBOOT的13F60..141B4用Capstone独立解码149条/13项断言，核对syscall141、30us、CR7比较与回边。+E0非零只是跳过一次等待并清零，不是解锁帧率设置。原LLVM无PPC target失败、Capstone首次默认CR0错断言失败均留。

原ELF TOC槽27BEA4→静态vtable271388：+10→13D48、+44→13F60、+14→12EBC。clock getter12EBC→212368/NID8461E528→编译匹配sysprx guest_clock_now_ns()/1000，reciprocal有符号us/1000向零截断再low32ms，M=ceil(2^71/1000)、excess152、2^63*152<2^71覆盖全int64返回单位，131147边界/确定随机记录通过。只证返回单位，不是完整PPU替换等价或所有physics/dt消费者证明；未改游戏getter。运行时对象/虚调用及VBlank派生字段消费者还缺证据。第一次脚本默认GBK读源码失败保留，显式UTF8/替代错误字符后通过；raw字节MD5绑定不变。

静态图7482物理定义/14函数冻结title-time-paths-20261113-02，只是direct/tail导航，含潜在数据误lift（如巨大的00212468无direct caller），不把helper出现当实际clock路径。源文本很多非UTF8注释，解析需errors=replace，保留raw哈希；不要打印整张图/节点/大文件。

复用SDK test_gcm_flip_stream.c Windows实际LLVM-O3包含当前GCM，22检查通过，EXE7ce48067c6862ba15ee111f7ff073a5da205082ab8eb56d3ccb50b33d29b8f6c。先缺三个无图形链接依赖，Windows wrapper补driver-info/display-register/reservation-trace空实现（不mock控制）。旧测试只给injectbase+64KiB，Init driver-info访问+0x31000确定越界；补stub后旧VM在Init后异常退出，无异常栈，不能说栈已证唯一根因。唯一SDK编辑是test allocation改既有VM_HLE_INJECT_SIZE+注释，其余检查逐字保持，生产GCM SHA3ee6097a…与r11冻结一致。成功nativeexit0/22checks，所有初失败EXE/PDB/raw日志留。无游戏重跑。

证据目录title-flip-gates-20261113-01、title-flip-gates-ppc-20261113-03、title-time-paths-20261113-02、title-clock-interface-20261113-02、title-gcm-oracle-20261113-03。最终独立hash复核 `artifacts/title-flip-gates-proof-20261113-final.json`，见 [TITLE_FLIP_GATES.md](docs/performance/120hz-research/TITLE_FLIP_GATES.md)。正式/v2/v5/merged/原PROFILE/r9/r10/r11身份保持，两暂存空，游戏/fixture/采样器无存活，无新图（累计约1.16MB）。C盘约71GiB。

下一步不再假设单纯CPU/SPU提速即可破当前路径60Hz完成节奏。优先当前运行的时间步/对象身份及request→FIFO→后端消费token对应，再研究完成通知与VBlank分离、独立调度oracle；直接跳过等待、重设E0或改ticker120可能破坏原速/队列，不据此宣称120。r9/RZ1↔r10/RZ1仍等待可比主机AB，同时可继续独立native热路优化。保持目标active。

## 2026-11-13 最新：r11 帧来源诊断与两份实际 HC 日志已复核

本轮是有实质进展的帧来源/测量正确性研发；目标 active，真实4K1x稳定120未完成，不complete/blocked。r11是额外诊断，不能与r9/r10计时AB；数学/几何生成内容未变，不算新C性能收益。普通试玩及正式身份保持。

冻结 `artifacts/vertex-compute-game-avx2-20261113-r11`，EXE SHA `08c15a0c4cc3bb479c2ca76d52bca76e472418ca723414891a8db8e71c21119f`，PDB `bef790c8e6c4547c2bd2948d87a719c539dcb9155b31ca4214df0fbed68b9787`。相对r10 PORT/SDK唯一差异新增PORT_RSX_FRAME_LINEAGE=True；几何4项生成文件hash一致。ISA13397548条/0AVX512。可变build现r11，owned stage probe-freeze-vertex-compute-game-avx2-20261113-r11；r9/r10冻结均在。

默认OFF ResearchFrameLineage/PORT_RSX_FRAME_LINEAGE，源码局部定义仅main/GCM/backend3TU，Ninja实际命令确认。日志有host call/batch TLS父子ID、pending消费事件、request/FIFO到达、tick/DONE、batch reason、真实Present HRESULT+QPC。request→FIFO token/title更新身份/GPU持久资源因果链尚未证明；不把任何counter当唯一游戏帧。60Hz时钟、flip/FIFO规则不改，现有app调用计数注释已纠正。64KiB缓冲/约半秒flush/约64MiB上限+limit标记，CREATE_NEW+PID+32hex nonce，native截图checkpoint批次末flush，写错/上限只关观察器且分析拒绝不足覆盖。额外I/O/锁开销未量化。

实际LLVM-O3 standalone真实logger fixture，禁用/无效nonce/不覆盖文件/上限/2worker+main TLS、嵌套、无Present、空/重复/失败/无来源Present等通过。最终04 fixture5进程/259预期成功/22项错证据拒绝；03及02/01旧日志全保留。3launch guards在输出/启动前拒绝，合成fixture无EXE且不当游戏证据。完整native build/configure/Ninja命令及3对象冻结 `artifacts/frame-lineage-native-build-20261113-01`。

两次HC实际4K1x/120cap/10s/RZ1/FORCEoff/CPU ControlClean/memset reuse+完整LS快照，固定布局/运动/暂停和私有PROFILE前后通过。归档 `artifacts/frame-lineage-hc-20261113-01/session`、`...-02/session`，profile vla/vlb。实际Stopwatch窗10.0734119/10.1809024s，975/1023批次入口、461/501成功Present；其中459/501的Present所在批次draw记录为0，但461/461与501/501相邻成功Present间均有同线程非空批次入口（sync514/522）。先前批次可写持久画面，故空不等于重复、批次入口也不等于GPU完成或唯一title帧。第2窗口begin/end1023/1022边界穿过batch，整个trace末尾1个open batch如实保留，窗口覆盖完整。原JSONL11143711/11352372bytes，103483/104542events；不转FPS/提升。

保留两次整条cohort exit1：首个分析器误要求generic scene_verified（native另报告），次个误以最后周期样本9.971s作测量结束。现绑定native报告PID/stamp/EXE/PDB/测量名/截图/统计，结束用同一Stopwatch cpu_window_seconds；fixture覆盖样本早于结束仍有效。抽出validate-vertex-compute-cohort.ps1，后续cohort复用；两份原生通过日志分别离线exit0，RZ/memset/trace身份也通过，未重启第3次。旧失败、旧分析不覆写。首次总复核误写snapshot目录selected（实际files）读阶段失败保留，修正后首896hashes通过；最终含原失败/native对象/docs复核 `artifacts/frame-lineage-proof-20261113-final.json`，见 [FRAME_LINEAGE.md](docs/performance/120hz-research/FRAME_LINEAGE.md)。两真实game/构建host failed，其余insufficient，不晋升。

正式/v2/v5/merged/原PROFILE及r9/r10 EXE身份保持。两暂存空，所有game/sampler结束，无新图（累计约1.16MB）；C盘约64GiB，保留失败/冻结数据，不擅删历史。此轮无token预算/goal complete操作。

下一步：优先追真实title更新与WaitFlip/GetFlipStatus/回调调用点，以及前序sync批次写持久显示资源→Present消费；需要独立状态/调度oracle后才能改节奏。当前只证实60Hz通知源码与约60Hz clock事件，未证明title硬上限或120可达。主机允许再r9/RZ1↔r10/RZ1交替AB，不用r11做收益比较。可继续LS/shufb/fetch原生热路，但保留内存/字节序/wrap/诊断/FP契约。

## 2026-11-13 最新：r10 封闭 leaf C 专用体已构建并实际执行

上一轮RZ当前复核/基线对齐属于progress；本轮将已有C原型纳入r9基线、当前状态验证、独立r10构建及三游戏/真实专用路径采样也是progress。目标active，真实4K1x稳定120未完成，不complete/blocked。普通试玩原本RZ1，后续对照两端必须RZ1，不把该开关算新收益。

冻结r10 `artifacts/vertex-compute-game-avx2-20261113-r10`，EXE SHA `05b88d4ea66a4a63ae618f1815a1919316ec60fcc80ae90400227df5e5e7a6f7`，PDB `d583cc8eaff3812e94aa6492118a80948aad5883e8b2181b1b84188cc0e27fc5`。唯一PORT/SDK选项差异Hoist；RZ1/FORCEoff/memsetreuse/完整LSsnapshot/CPUclean保持。生成C SHA `60945c601f3d852acff8abfd424b7dbf67465cb35d33ad5fea6251c1dee6b97f`，与独立测试版本及旧原型形状一致。复用已有算法，不夸成新发明。

builder新增默认OFF `-ResearchGeometryRzHoist`，普通入口拒绝，prepare模块校验4项生成文件/report，cohort拒绝r10/RZ0且核对实际cacheflag。负例确认在launch/output前拒绝RZ0、冻结r9仍有效。r10没有生产测试计数器；原lift未改，入口单次TLS+无诊断判断后39调用（10fm28fma1fnms）用相同精确RZ算法，异常修正保留，inactive/diagnostic原reference回退。审查helper集无channel/double/guestcall；当前FP控制/TLS写点在double RN封装，不在允许集。

当前LLVM O3：1593216数值对照/132768向量input通过；80完整ctx/LS/schedule/MXCSR组合（2scope×8caller×5control）通过，断言guard_once及inactive/诊断回退；native8770全128GPR/256KiBLS/9control+3状态0diff，host FP恢复，外channel拒绝。原型隔离/安全再生2tests通过。`artifacts/geometry-rz-hoist-20261113-01/{generated,replay-o3,correctness-o3}`全留。

确切Ninja对象名是DSIgnitionRecomp.dir，初次误按输出名Probe.dir预检失败时build未启动，空目录和reason留档；正确对象/命令存native-objects-v2。保存的命令含完整依赖，`inspect-geometry-hoist-codegen.py`只选真正leaf那一行，用Windows argv解析+clang -###检查，未执行编译。r9/r10实际LLVM-O3。**更正上轮编译级别说法：当前clang-cl /O2配方也映射LLVM-O3，显式/clang:-O3同级，不能声称LLVM O2/O3两级覆盖。** SCOPED_RZ_RECHECK.md已更正，旧原始JSON保留按配方理解。
生产对象静态reference两版均8132指令/active符号字面relocation2，专用4154/0，dispatch34/1，不能换算周期/FPS或全部TLSload。ISA13396766条/0AVX512，EXE/PDB/cache/生成源/所选headers/scripts/shader全冻。

HC/TR/SO实际4K1x/120cap/10s/RZ1/compute0/validate0/debug0/IQ缺席/geometry244/dynamic2全部native通过；profiles `hc/tr/so-stress-120-vha-20261113`（旧HC v ha是cap60，因此本轮cap120不同）。HC布局/运动/暂停及SOclock/active/unit/暂停/私有PROFILE保持；TRcourse/暂停/input，不虚称其有成对PROFILE哈希。归档 `artifacts/geometry-rz-hoist-{hc,tr,so}-20261113-01/session`。
HC SPUTID44104 .9263核/653壁钟样本，专用active实际42，LSacquire60/shufb38/LSread35/jgwait29/activegetter20。RendererTID81796 .7546核/646样本fetch187/frameclock77/GPUwait73；PPU .3974/.0155核。maxsuspend SPU10.9904/renderer11.499/PPU13.6855ms，超过8.33ms预算，不能用CPU或样本数差算收益。三host failed、非有效AB，不晋升。

最终独立806hashes，`geometry-rz-hoist-evidence-20261113-01/runs/verify-final`exit0/source unchanged；见 [GEOMETRY_RZ_HOIST.md](docs/performance/120hz-research/GEOMETRY_RZ_HOIST.md)。正式/v2/v5/merged/原PROFILE及r9身份保持，两暂存空，全部game/sampler结束，无新图（累计约1.16MB）。

**下一步兼顾目标关键缺口**：主机允许再r9/RZ1-r10/RZ1交替AB；主机忙不要空等，可优先追帧来源。已看evaluate-120hz-target.py:137/138，仅Present cadence，unique_game_frames_proven仍硬false。先读实际title更新/guest flip→RSX命令边界→renderer消费→Present链，区分模拟/原生渲染/Present，验证重复Present、空队列、同帧多batch反例，再设计低开销日志，不能随便加flip计数就标120唯一游戏帧、不改游戏时钟。代码热路仍LS/shufb/vertexfetch；若做closed leaf LS优化，先查spu_context.h读写字节序/wrap/诊断/所有权与回调，不能省安全边界、完整LS清零/快照。保持目标active。

## 2026-11-13 最新：scoped RZ 当前 O2/O3 复核、三游戏与基线对齐

上一轮冻结启动/身份与native双运行是progress；本轮当前math/scope/native状态、O3闭环、三游戏与实际热点及基线纠正也是progress。目标active，真实4K1x稳定120未完成。无新游戏EXE或native C算法修改，仍冻结r9 SHA `54503b78a094664d40b28a7b9a105629ff6b5d44524ebd1cd0f55ed6c2f46160`。

**关键纠正**：普通merged入口调用start-interactive-ball，后者本来就SPU_FLOAT_RZ=1。旧研究cohort默认0，不能把新研究开关RZ1算作新native优化收益。本轮确认/冻结该入口证据 `scoped-rz-baseline-alignment-20261113-01/source-initial`。研究CLI兼容默认0，但今后性能比较两端应显式 `-SpuFloatRz 1`。普通入口未改；FORCE仍OFF。

已复用旧测试复核当前helpers（SHA3e24b75d…，与旧58c68…不同）：O2四套math，其中exact446,840,832 lanes0diff，另外4M随机+2M边界+2M零operand向量；真实runtime scope mode0 483/mode1 531=1014项，8callerMXCSR×5path×3threads，正常/halt/nested/常量FMA/双精度及caller sticky/TLS恢复。4M组13double操作=52M0diff+2 FRDS定向。原生8770全部128GPR/256KiBLS/9control/3附加完整状态调度0diff，host FP恢复、外channel拒绝。

当时按CL/O2和显式LLVM-O3区分配方，新增 `recheck-scoped-rz-o3.ps1` 重编同输入7EXE/8runs；每实际cc1最后-O3并记录driver，以上math/scope/double/native再通过，EXE/PDB/对象/日志全冻。后已证实当前clang-cl两种配方都实际LLVM-O3，不能算两级覆盖。没有声称oracle与游戏每个TU全部flags相同。174项runtime/include/所选scripts/fixtures/生成geometry源码冻 `artifacts/scoped-rz-source-20261113-01`，SDK tracked HEAD/diff与r9 build-after相同。不是完整游戏源码包。

同一r9独立frozen副本 **RZ1** / CPUclean compute0/validate0/debug0/IQ缺席/geometry244/dynamic2/memsetreuse+完整LSsnapshot，HC/TR/SO实际4K1x/120cap/10s通过；profile `hc/tr/so-stress-120-vra-20261113`。HC固定layout/运行/暂停、SOclock/active/unit/暂停/私有PROFILE保持；TRcourse/暂停/input，不虚称其有成对PROFILE哈希。`rz-mode-validation.json` 核对actual requested1/active1/mxcsr0000FFC0，拒绝FORCE/模式不符。

HC SPUTID38348 CPU9171.875ms/.9055核，654壁钟样本，maxsuspend1.4927ms：LSacquire52/RZactive48/geometryreference46/LSread44/shufb40/jgwait33/job31，x8_trunc0/narrow均0叶样本。RendererTID85648 .7497核/646样本 fetch193/GPUwait76/frameclock72；PPU约.3825/.0231核。仅路径/热点定位，不由不同主机窗口样本数换算FPS或函数CPU百分比。三host均failed、不晋升。

独立最终证据1031 hashes，`scoped-rz-evidence-20261113-01/runs/verify-final` exit0/source unchanged；见 [SCOPED_RZ_RECHECK.md](docs/performance/120hz-research/SCOPED_RZ_RECHECK.md)。正式/v2/v5/merged/原PROFILE身份不变，两暂存空，game/sampler全结束，无新图（累计约1.16MB）。

**下一步做实际C候选，不再把已有RZ1重新当收益**：已读 `geometry-rz-leaf-prototype-20261105.md`，既有leaf8318 known-active入口hoist有39浮点替换（10fm/28fma/1fnms）、约319万比较、80ctx矩阵与native8770、8对局部周期筛选中位约-6.86%，仍非FPS。当前RZ1有48active/46reference样本，适合重验。先读 `scripts/prototype-geometry-rz-leaf.py`（AUDITED_HELPERS与再生成保护）、`scripts/fixtures/geometry-leaf-rz-known-active.h`、`scripts/test-geometry-rz-leaf.ps1`/prototype测试，查scope/callback契约，重跑当前O3数值/80ctx/nativeoracle；再给builder显式研究Hoist开关构建隔离r10。当前PORT_GEOMETRY_LEAF_RZ_HOIST默认OFF，merged builder列requiredOff；不要偷改默认或启用FORCE。基线保持r9/RZ1、快照/CPUclean等一致；主机忙继续正确性/诊断，允许再AB，不标complete/blocked。

## 2026-11-13 最新：冻结 r8/r9 独立路径已可用，主机仍不合格

上一轮r9实现/状态oracle/三游戏属于progress；本轮新增独立启动、身份拒绝测试和两次实际native验证，仍是progress。目标active，真实4K1x稳定120未完成。本轮无新游戏EXE或native C修改，r8/r9 SHA保持176940ef…/54503b78…。

新增 `scripts/prepare-frozen-research-build.py`，原frozen EXE/PDB/cache完整选项/ISA/所选源码副本逐项校验，复制到 `port/ds-ignition/probe-freeze-vertex-compute-game-avx2-20261113-r8`、同名r9。副本有frozen-build.json，不覆盖已有或中断副本。cohort显式 `-UseFrozenExecutable` 才使用它，默认仍检查mutableEXE/current源码。请求归档原artifact、身份sha、验证范围和current source差异；r8准确记录CMake/builder/spurs_job三项，r9所选一致。实际进程EXE/PDB路径/hash、reuse/memset编译位复核，start-local-probe新增memset位记录。

16项身份校验 = 1正例+15拒绝反例，最终合成材料 `artifacts/frozen-spurs-identity-tests-20261113-02`，从未执行，合成stage全部归档到artifacts。覆盖输入/副本损坏、cache语义、ISA、路径越界及中断保留。原始首版pair JSON字段笼统称16rejection，最终JSON已准确区分16/15，旧派生报告保留。

独立r8/r9 HC profiles `hc-stress-120-vfa-20261113` / `...vfb...`，均实际4K1x/120cap/10s/ControlClean/无栈采样/geometry244/dynamic2。固定六反射板布局、运行/前后暂停通过，私有PROFILE不变，两份起始PROFILE哈希和plan相同。原/副本native源、cache、实际process/PDB、raw状态/CPU/QPC/输入/图片/日志全归档 `artifacts/frozen-spurs-{r8,r9}-hc-20261113-01/session`。两build的PORT/SDK差异只有reuse和新增memset。

host起测平均54.5404%、range6.9809pp、stddev2，平均20%门槛failed，两个游戏host也failed。只作启动/功能验证，非有效ABBA，不比较FPS，不晋升。独立最终JSON校验474hashes，`frozen-spurs-pair-evidence-20261113-01/runs/verify-final` exit0/source unchanged；[FROZEN_SPURS_PAIR.md](docs/performance/120hz-research/FROZEN_SPURS_PAIR.md)。正式/v2/v5/merged/原PROFILE身份不变，两暂存空，游戏/sampler结束，无新图（累计约1.16MB）。

下一步主机允许时可直接用两冻结副本交替AB（新Suffix/OutputDirectory，不能覆盖）。主机忙时不空等：本轮确认两份实际 `[spu-x86-rz] requested=0 active=0 mxcsr=00001F80`，SPU_FLOAT_RZ=0。优先复查现有显式SPU_FLOAT_RZ=1 scoped路径及全状态/嵌套/longjmp/双精度/宿主FP恢复，然后隔离验证是否减少x8_trunc0/narrow热路径；不启用FORCE或旧混合候选、不改普通入口。研究目标继续active。

## 2026-11-13 最新：r9 显式 memset SPURS 复用，正确性通过，性能待测

目标 active，无预算上限，真实4K1x稳定120未达成。本轮新增默认OFF的 `PORT_SPURS_JOB_REUSE_LS_MEMSET`，只改 SPURS 管理路径，沿用旧三LS缓冲/TLS heap ctx/busy-OOM fallback，完成LS快照ON。旧discard候选不晋升；普通builder明确关闭reuse+memset，普通入口拒绝context reuse实验。

冻结r9 `artifacts/vertex-compute-game-avx2-20261113-r9`，EXE SHA `54503b78a094664d40b28a7b9a105629ff6b5d44524ebd1cd0f55ed6c2f46160`；EXE/PDB/cache/源码/shader/生产spurs_job对象保留。ISA13,392,898条，0AVX512；对象无DiscardVirtualMemory引用。与r8共同所选native源码仅spurs_job变化，GPU路径与shader不变，ctx头未改。

实际Windows runner三模式 default/discard/memset：原37项均pass；64代入口/完成态全LS及架构字节一致（物理LS内嵌存储/pointer身份除外），状态SHA `427183c98bc6201eaf1ae1858bbb327e9f493aed0989786cffdee2fe21d936ad`。验证上一快照全字节寿命、嵌套外层整个ctx/LS保持、MFC release与reservation unregister、LS/ctx/fallback OOM和busy释放、同时存活两worker的ctx/LS/TLS mbox隔离；快照发布刻意串行，不能声称全局view/handle并发读安全。新路径discard0，旧70。
最终fixture `artifacts/spu-job-memset-oracle-20261113-03`，记录 `spu-job-memset-oracle-20261113-01/runs/oracle-03`。oracle-01编译/Fo参数错误，02及最终03通过；失败日志保留。

三实际玩法全pass，r9 **ControlClean**（compute0/debug0/IQ缺席、geometry244、内部4K1x、10秒）：HC/TR/SO profiles分别 `hc/tr/so-stress-120-vhe-20261113`。归档 `artifacts/spu-job-memset-{hc,tr,so}-20261113-01/session`。HC固定六反射板/运行/暂停及SOclock/active/unit/暂停/私有PROFILE不变；TRcourse运行/暂停与输入通过，不虚称其报告有成对PROFILE哈希。三host全failed，非FPS AB。
HC SPUTID86800 CPU10015.625ms/.9935核，655壁钟栈样本中LS acquire50（49在memset，spurs_job.c:223），job23；x8_trunc0 50/x8_st33/x8_narrow32/RZactive28。RendererTID93400 .5843核，643样本frame_clock188/fetch153/GPUwait61。另PPU .3038/.0201核，其中一PPU最大采样暂停29.2306ms；SPU .5748ms。只说明热点变化，不由r8/r9不同窗口推FPS/函数CPU百分比。

证据 [SPURS_MEMSET_REUSE.md](docs/performance/120hz-research/SPURS_MEMSET_REUSE.md)，独立JSON校验902 hashes，`spu-job-memset-evidence-20261113-01/runs/verify-01` exit0/source unchanged。首acquire日志只代表worker初始化尝试，不是job计数或分配成功计数。正式/v2/v5/merged/原PROFILE保护身份不变，两暂存空，游戏和sampler全退出，无新图（累计约1.16MB）。

下一步先为冻结r8/r9各建身份可复核的独立CPUclean路径，当前cohort要求current source与mutableEXE match，不能直接拿已改工作区冒充r8。主机允许再相邻交替AB；否则继续SPU叶热点的等价C优化/状态oracle。保持r9实验，不关快照、不跳LS清零、不加游戏速度，不结束目标。

## 2026-11-13 最新：普通 CPU 路径成为优化起点，LS reset 模型通过

目标 active，无预算上限，真实4K1x稳定120未完成。上轮与本轮均实质progress。本轮**无新游戏EXE/生产C改动**，仍冻结r8 SHA `176940ef084fd35b0499bee982ad3e0e64e64b8de3ab81fb131d9af36b020782`。
native所选源码与r8逐SHA保持，完成LS快照ON、SPURS context reuse OFF。正式v2/旧v5/merged e4bf6235…/原PROFILE身份不变，两暂存空，全部game/sampler/helper结束，无新图片（累计约1.16MB）。

**改正优化方向的重要数据**：之前主要优化实验GPU准备里的安全复制，未证明胜过原CPU路径。本轮新增明确无debug模式并采集两条路径。
`RuntimeClean` = compute1/VALIDATE0/debug0/IQ变量缺席；`ControlClean` = compute0/VALIDATE0/debug0/IQ缺席。
backend D3D12_DBG显式strcmp0关闭；IQ按getenv存在判断，字符串0仍会开启，cohort必须移除。归档器现在要求实际stdout Debug layer disabled，拒绝enabled/unavailable/含混和残留IQ；旧诊断仍要求enabled+IQ。
Control报告明确legacy_cpu_without_debug_layer、compute disabled，无shader错误字验证声明；RuntimeClean仍shader error word，无fullVB/debug。8项scope回归含冻结r8旧诊断正例通过。

| bundle | mode | profile |
| --- | --- | --- |
| vertex-runtime-clean-hc-20261113-01 | RuntimeClean / shared / StackSamples | hc-stress-120-vhc-20261113 |
| vertex-cpu-control-clean-hc-20261113-01 | ControlClean / StackSamples | hc-stress-120-vhd-20261113 |

均同r8、内部3840×2160、10s窗口逐样本1x，native反射板布局/运行/暂停/私有PROFILE通过；host全failed、采样短暂停/hidden，**不是FPS AB**。
GPU RuntimeClean渲染TID100452 CPU8937.5ms/0.8851核，643样本safe-copy220，其中payload捕获链162/index链58；SPU TID71624约0.769核，jg_wait156/652。SRV未进其前几位，不能照以前debug样本直接做SRV缓存。
CPU ControlClean：SPU TID67844 CPU9937.5ms/0.9785核，653壁钟样本中spu_run_spurs_job97（76 leaf-line在spurs_job.c:696完成LS memcpy）、context_init40、x8_narrow33、x8_trunc0 33等。
CPU renderer TID14628 CPU5171.875ms/0.5092核，644样本frame_clock206（main.cpp:370 Sleep）、rsx_fetch_attrib127、GPUwait70、render_frame33、srv_write27。PPU约0.2862/0.0154核，多precise_host_wait。
这些不是函数CPU百分比，也不证明两组速度差。**当前先做原CPU路径SPU管理/LS/几何优化；GPU仍研究，别继续只围着新增安全复制转。**

**旧工作需先看，不能盲开context reuse**：research-merge-20261112.md记最新ABBA约-68%，旧v23-v26用DiscardVirtualMemory，完成快照仍保留。v24/v26已有三LS缓冲、外部LS初始化、TLS heap context和重入busy fallback；不要重写已有机制或关闭快照。
源码spurs_job.c:172..240 acquire；当前private pool用Discard，ctx_init_external_ls跳过内嵌LS；完成时直接s_job_ls_view指向当前buffer，下一job选择不是view的buffer；默认路径仍完整ctx memset+256KiB copy。

新独立模型 `scripts/fixtures/test-spu-ls-reset-model.c`，实际ctx初始化器+mock staging，对比baseline完整clear/copy、三缓冲discard、三缓冲memset。
包 `spu-ls-reset-model-20261113-01/model`；EXE/PDB冻结，SHA `ddeaf35b2aea8f5be21472998c275ca22549e27bdef020ddbb2ce6f4d66847ce`。
256代正确性：完整LS、除物理ls指针/内嵌未用LS身份外的架构prefix/suffix一致，旧快照跨prepare/mockjob不变，外部ctx内嵌LS始终0xA5未触碰；context大小268848B。
独立timing仅mock staging，不执行SPURS/MFC/geometry，不做全byte验证；每行3000次，64/192KiBfootprint，正反两轮。
64KiB baseline10.603/10.773ms，discard106.196/103.922ms（48000/48004 page faults），memset5.389/5.635ms（0 faults）。
192KiB baseline13.787/14.556ms，discard165.655/165.301ms（144000 faults），memset9.678/9.729ms（0 faults）。
仅机制数据，不证明旧回退全部原因或游戏提速。GetThreadTimes粒度导致部分0或大于短wall的CPUms，保留原cycle/wall/fault不要拿CPU0当免费。discard_calls含16warmup，计时/fault差值不含；fallback0。

**下一步最直接可做**：为现有context/LS reuse增加显式memset reset候选，保留三缓冲完成快照与heap/busy fallback；不要继续使用discard作为默认新实验，也不以关闭SPURS_JOB_LS_SNAPSHOT换速度。
需要真实spurs_job栈/重入测试（已有runtime/spu/tests/test_spurs_job_stack.c旧37项覆盖）、真实job全LS/GPR/control/输出mailbox/MFC/coherence清理/前snapshot在下一job期间可读、OOM和多worker所有权。模型不是这些已通过的证据。
构建接口当前 build-merged-performance-preview.ps1 强制SpursJobContextReuse=false且requiredOff校验包含该选项，若新做实验须显式switch/manifest隔离并维持普通入口拒绝，不能默改所有预览配置。PORT_SPURS_JOB_CONTEXT_REUSE只对spurs_job.c编译定义，可能可增量，不必重生成全部SPU。
建议先新增独立reset mode（编译或严格启动配置），旧discard路径仍可作研究control；默认普通构建仍OFF、snapshot ON。新候选做普通CPU ControlClean真实4K1x，再择机受控AB，保留旧r8所有身份。

VM安全读取审计：vm.h commit/protect、spu_dma.h direct demand commit、ppu_loader.cpp direct保护修改分散，committed bitmap不是readable/guard权限保证，没有启用权限缓存或不安全memcpy捷径。别为实验GPU优化先冒这个风险；原CPU SPU热点更优先。

独立证据 **`docs/performance/120hz-research/native-path-baseline-20261113.json`，528哈希**；验证器 `scripts/verify-native-path-baseline.py`。
最终 `native-path-baseline-evidence-20261113-01/runs/verify` exit0、源码无漂移；文档 `NATIVE_PATH_BASELINE.md`。记录器6项、PS/Python parse、scope8项均通过，实际两组native/source/binary全原始日志已冻结。
本轮所有run均退出0。唯一游戏帧/前台扫描输出/稳定120继续未证，不要晋升GPU实验或把模型时间换算FPS。目标保持active。

## 前序 r8：独立零 job 余量预检 + 剩余热点

无预算上限目标 active，4K1x稳定120未完成。本轮实质C实现、冻结r7独立差分和真实HC回归，无子代理，无新增图片读取（链累计约1.16MB）。
最新冻结 `artifacts/vertex-compute-game-avx2-20261113-r8`，EXE SHA `176940ef084fd35b0499bee982ad3e0e64e64b8de3ab81fb131d9af36b020782`。
PDB/CMakeCache/所选完整源码/shader/ISA齐全，13392668指令、0AVX512；r7原编译日志已在build-07/compiler-logs保留。
原正式v2/旧v5/merged普通预览e4bf6235…/原PROFILE.DAT身份不变，根与SDK暂存空，游戏/采样器/本段helper命令已全停。普通入口继续拒绝研究包。

新 API `rsx_vertex_batch_fresh_budget(batch,packet,caller_job_room)`，只在原packet/raw/index预算可容纳之后，对**独立非空run**检查global job余量/硬MAX/额外CPU回退余量是否为零。
空draw可成功；continuation必须绕过该判断，全部key可已缓存，0新job仍可成功。不能用vertex_count>job_room拒绝一般draw。
producer把原CPU room计算移到run_begin前，保持原-1边界；先精确预拒绝，再原begin/append/完整CPU接管。新增RUN fresh_job_rejects/fresh_cpu_room_rejects；preflight_rejects仍包含此前初始配额拒绝。
packet/decoder/executor/safe-copy/backend/shader与r7全SHA一致，generic batch去掉唯一新增helper文本后整文件与r7一致。r8仅调度/日志改变，无需重跑r7全格式/硬件oracle。

`vertex-fresh-job-budget-20261113-02/oracle` 编译冻结r7 batch.c独立TU对照，8192组有效shared packet序列：994新global0、496caller0预拒绝、1498初始预拒绝、2475成功、1980晚失败（这些分项不覆盖continuation初始失败，别强加总）。
247组0job/global+caller均0 continuation成功、36742首次缓存位检查，后续源payload故意变化；742零余量空packet成功。prefix/全部早拒绝存储/hash/count发布/回调/guard均保持。
硬job MAX、invalid counts/null metadata边界也检查。单测EXE/PDB冻结，SHA e7d548d0…。

r8实际新跑仅HC两组（不要把旧r7 TR/SO/fallback写成r8新验收）：

| bundle | 模式 | profile |
| --- | --- | --- |
| vertex-fresh-game-hc-20261113-01 | Validate / shared / 60cap | hc-stress-60-vha-20261113 |
| vertex-fresh-game-hc-runtime-20261113-01 | Runtime / shared / 120cap / StackSamples | hc-stress-120-vhb-20261113 |

两组内部4K、10秒窗口逐样本1x，native反射板布局/运动/暂停、私有PROFILE前后SHA通过。诊断日志下界967次VB检查/115458424jobs0差异，实际GPUdraw370911/CPU229368，4633次自然接管。
诊断fresh_job42314、全部预拒绝42880、算术避免11240734720B清表、仍141192空run；raw578/job188127/捕获失败0。initial raw与job可在少量cont中共存，勿按计数简单互减补因果。
Runtime fullVB checks/jobs=0，实际GPU756390/CPU499196、2049接管；fresh_job75752、预拒绝75752、避免19857932288B清表，仍340822空run，raw0/job418623。
**新事实**：r7空run并非全是严格job0；r8仍有大量非零小余量不足以容纳本draw unique的晚失败。不要写“清表浪费已消除”，也不要用索引总数当unique。
累计量包括启动/布置/暂停（启动可4x）及后来物化/回收的GPU准备，都是日志下界，不是十秒FPS/净带宽。host全failed，不横比r7/r8原始耗时/帧率。

Runtime真实栈 `vertex-fresh-game-hc-runtime-20261113-01/stacks.json`，symbolize使用匹配冻结r8 EXE/PDB，四线程、最大暂停0.565ms，原始CPU/栈/QPC/module/暂停/输入文件全归档。
渲染TID6504窗口CPU8937.5ms/0.8863核，624样本leaf safe-copy175、render_frame65、srv_write_ex54、vcomp_upload_inner52、append37。
SPU TID27788 CPU6968.75ms/0.6911核，jg_wait195/654壁钟样本，spu_run_spurs_job54、spu__x8_trunc0 36、context_init24等。PPU TID103512约0.22核，多precise_host_wait；TID100836约0.0201核。
采样包含等待/会短暂停线程，计数不是CPU百分比。Runtime仍debug/profiling/hidden，SRV驱动CreateShaderResourceView成本可能受debug影响，下一步必须先看明确无debug模式，不凭此直接改descriptor缓存。

独立机器证据 **`docs/performance/120hz-research/vertex-fresh-job-budget-20261113.json`，503文件哈希**；验证器 `scripts/verify-vertex-fresh-evidence.py`。
最终 `vertex-fresh-evidence-20261113-01/runs/verify` exit0，源码无漂移。说明 `FRESH_VERTEX_BUDGET.md`。
默认OFF真实库重编/五object冻结，lib SHA82543e41…，旧capture EXE不重链；记录器6项、PS/Python parse、差异、普通入口PrepareOnly拒绝r8通过。
本轮没有失败的native/gpu/game验证，阶段未作新人工截图判断。已有r7 QA不能自动写成r8同帧像素证明。

**下一步优先级**：

1. 明确新增关闭D3D12 debug的Runtime采样模式/参数，维护归档器debug_scope与checks=0断言，保留现有诊断模式；同r8 EXE可做功能/热点检查，不能伪称新的干净AB。查getenv判定，字符串0可能仍启用，必须核对实际启动日志。
2. 记录job失败时有效room直方图（global/caller取min、参考数分布），再考虑仅紧余量时有界distinct-index预判，或更便宜的hash清理；不要给所有成功draw再做一次昂贵完整去重。
3. 仍有fresh job0在copy indices/构metadata后才被识别，理论可前移但会改变拒绝分类和计划/读取计数，须独立正确性与日志契约；该子集仅约75k，别忽略剩余340k晚失败。
4. 实际hot path仍safe-copy/plan/append与SPU几何；先生产配置的证据再选更大收益改动。新增唯一游戏帧来源，继续保持guest时间1x与旧发布/存档，择机同EXE交替AB；目标保持active。

## 前序 r7：真实栈定位与共享源范围

无限预算目标 active，真实4K1x稳定120未完成。本轮有实质 native C 实现和真实游戏/硬件证据，无子代理。
最新冻结 `artifacts/vertex-compute-game-avx2-20261113-r7`，EXE SHA `846ce8fa88640cb38f3693f4c71c8ffe527903ea2453aa3ab4d14e7a37c8f118`。
EXE/PDB/CMakeCache/完整所选源码/shader头/ISA齐全，13392603指令、0AVX512，800B GPU ABI与shader头相对r6完全相同。
可变build仍复用vertex-compute-game目录，r1..r7独立冻结；r6原编译日志已放build-06/compiler-logs。普通入口继续拒绝，原发布/预览/玩家存档SHA保持，两暂存区空，游戏/采样器/本段helper命令均终止。

**先有实际热点证据**：`vertex-runtime-stack-hc-20261113-01`，同r6 `067ffa41…` 非诊断4K1x HC、120cap。
4个真实snapshot-stack-unwind线程，最大暂停0.6147ms；渲染TID87244窗口CPU9062.5ms/0.8984核、631栈样本中189首应用帧在rsx_vertex_snapshot_copy。
SPU几何TID85368约0.663核，另两条PPU多见precise_host_wait。采样含等待、会短暂停线程，不是CPU百分比/FPS。
采样器自检通过，EXE d226406d…/PDB已冻结；完整CSV/QPC/CPU/module/暂停时间/原始输入归档204文件。
分析器新增 --frozen-executable，在可变build转r7后仍用冻结r6 EXE/PDB重放，gaps内全部符号帧和leaf计数一致。
旧inclusive列表相同计数项受set顺序影响，现改为按(-count,name)稳定排序；stacks.json/stacks-frozen.json/stacks-canonical.json都保留。

**新C接口** `rsx_vertex_shared_plan` / `rsx_vertex_packet_make_shared_plan/capture_shared_plan` / `rsx_vertex_batch_run_append_shared`。
旧make_plan/capture_plan/builder函数体完全未改（验证器逐源码前缀比r6），旧API仍byte-identical。共享type/magic独立，不能混用合同。
只合并同location、同source offset模4、严格重叠的连通范围；不读gaps、不合并仅相邻范围、不推测跨location物理别名。
属性first_element/stride/frequency/source_bytes/format/max_vertex/defaults不变，仅raw offset重排；每group末尾32B零尾部。
**共享child内部未用尾部可能是邻近非零源字节**，但所有读区间初始化且可寻址，解码器mask后原值不变。切勿把它描述为每属性独立零尾部。
metadata-only规划，完整canonical membership/coverage/alignment/overflow检查先于callback；配额/去重先于直接捕获；失败保持run/hash/counts/prefix。
同步draw源生存期/连续物理映射/ReadProcessMemory边界保证沿用，没有一般guest并发写证明。连续256块首次缓存、整run/整帧CPU接管和fence/graphics消费不变。
producer支持PREPARE_MODE=shared|planned|legacy；r7私有默认shared，wrapper仍默认planned，实验命令必须显式 -PrepareMode shared。编译默认OFF。

CPU共享与旧separate两模式各267802顶点/17139328 u32分量0差异。共享10类坏group/模式、7个预算/别名零回调拒绝、晚第二回调失败/回滚、三256块首值通过。
额外显式transitive、strict adjacent、mod4、location、inline、紧配额及非零child padding。旧separate packet/raw/batch逐字节仍相同。
GPU硬件共享normal/nofreq/runs三组37385refs/20875jobs/2392640流分量0差异，三组各4类GPU负例、guards/debug正常，实际NVIDIA4318/9861。
包 `vertex-shared-plan-20261113-02/{cpu-shared,cpu-separate}` 与 `gpu-vertex-shared-20261113-01/oracle`；共享CPU/GPU EXE/PDB分别冻结，未把旧real-capture复用冒充新布局硬件测试。

**r7 六组实际4K1x回归通过**：

| bundle短名 | 模式 / prepare | profile |
| --- | --- | --- |
| vertex-shared-game-hc-20261113-01 | Validate / shared | hc-stress-60-vgu-20261113 |
| vertex-shared-game-tr-20261113-01 | Validate / shared | tr-stress-60-vgv-20261113 |
| vertex-shared-game-so-20261113-01 | Validate / shared | so-stress-60-vgw-20261113 |
| vertex-shared-game-so-fallback-20261113-01 | FrameFallback / shared | so-stress-60-vgx-20261113 |
| vertex-shared-game-hc-runtime-20261113-01 | Runtime / shared | hc-stress-120-vgy-20261113 |
| vertex-shared-game-hc-planned-20261113-01 | Validate / planned | hc-stress-60-vgz-20261113 |

三共享诊断3996次完整VB检查/176159106jobs0差异、实际GPUdraw1756547/CPUdraw353538；同EXE planned控制另1028次/104812339jobs。
HC共享诊断成功追加raw省9953622948B/payload省9870829412B/复制省2587298次，同一成功集合raw减约28.73%，不是FPS。
HC共享Runtime raw省20684944600B/payload省20522044280B/复制省5090635次；max_group86416B，capture_failure0。
共享移除了HC raw限制：诊断raw_reject0/job_reject185087，Runtime raw0/job406698；planned控制仍raw243795/job0。
**新明确热点**：job满后独立非空draw仍run_begin+空rewind。Runtime empty_rewinds403839，setup863.004ms、rewind261.224ms（计时嵌套不可叠加），此前r6的初始packet/raw/index预算检查不涵盖fresh-run job0。
所有计数覆盖启动/布置/暂停（启动可4x），包括后续CPU接管/回收的成功GPU准备；不是10s窗口独特帧、GPU上传量或净带宽。host全failed，不横比r6/r7原始时间/FPS。

独立证据 **`docs/performance/120hz-research/vertex-shared-capture-20261113.json`，1736哈希通过**；验证器 `scripts/verify-vertex-shared-evidence.py`。
最终 `vertex-shared-evidence-20261113-01/runs/verify` exit0、所选/跟踪源码均无漂移。说明 `SHARED_VERTEX_CAPTURE.md`。
默认OFF真实runtime重编，冻结lib db3c7a49…与packet/batch/decode/executor/copy五个object，旧capture EXE未重链；记录器6项、语法/差异、普通入口PrepareOnly拒绝r7通过。
QA六图合成1536×1368/285568B，已看一次，无明显破图，非旧版像素对照。目录 `vertex-shared-game-qa-20261113-02`；首次helper误取begin/end对象，空旧目录/failure.json保留。
本链图片文件累计约1.16MB，无413；不要重复看原4K图，也不要用2M+tokens当字节报警。

**下一步**：

1. 优先消除fresh非空run在job余量0时的必然失败清表。必须独立预检，不把同一判断塞进通用append：continuation即使0job room也可能所有索引命中旧cache，应继续成功。可用冻结r7 C对照、非空/空draw、重复key、CPU房间约束、失败前缀/接管进行证明。
2. 重新采样共享后非诊断真实renderer/SPU，查看剩余snapshot/plan/append、SRV写入与SPU几何热点。不要只围着GPU格式helper转，也别把quota调大当已测性能。
3. 后续可研究0新job continuation跳过无用payload，但这会改变packet/run/draw元数据与rewind合同，需独立API和完整证明，不能直接省掉capture后照常发布未初始化packet。
4. 同EXE planned/shared功能对照已通过；待主机适合再交替AB。补唯一游戏帧来源，Present/batches/guest flip都不能未经追踪当unique game frame；目标仍active。

## 前序 r6：直接捕获、配额预检与完整计时

无限预算目标仍 active，真实内部4K、1x稳定120未完成。无子代理；本段没有看新图片，原r4+r5缩图约0.88MB，勿重复读全屏BMP。
**最新冻结** `artifacts/vertex-compute-game-avx2-20261113-r6`，EXE SHA `067ffa41d9555d43d933d5a0a9f071b01f39fe652c408fcaacba186a33f85c28`。
PDB/CMakeCache/所选完整源码/shader头/ISA齐全，13391510指令、0AVX512；可变build仍同目录，r1..r6均独立保留，r5编译原日志已另存build-05/compiler-logs。
默认OFF与普通入口拒绝不变；正式v2、旧v5、merged预览e4bf6235…和原PROFILE.DAT哈希均保持，两Git暂存区空。所有游戏/本段helper命令已终止。

r5 `65bd816f…`：新增 `rsx_vertex_packet_make_plan/capture_plan`，纯metadata规划后，batch完成配额/去重才直接捕获未发布raw尾部。
旧builder与同EXE `RSX_VERTEX_COMPUTE_PREPARE_MODE=legacy` 保留；默认planned。现有800B packet/GPU shader/raw布局/每属性32B零尾部均不变。
预算拒绝零payload回调，晚回调失败保持run/hash/counts/committed prefix；同步draw源生存期、不可重入和别名合同仍适用，不能宣称一般guest写同步。
CPU两模式267802顶点/17139328 u32分量零差异，7个零回调拒绝+1个晚失败/模式、256索引continuation首次值通过；旧共享batch硬件四组也通过。
r5五组HC/TR/SO/整帧fallback/HC legacy通过，2769哈希；另HC Runtime通过，关闭逐位诊断、checks/jobs=0，120cap不证明120唯一帧。

r6原生C `rsx_vertex_batch_packet_budget` 与append共享初始packet/raw/index判定。renderer只提前拒绝独立draw，省去run_begin/空rewind各128KiB清表。
continuation不跳过原append/整run CPU接管。不要按总索引数预判unique jobs。成功run仍清完整表；job/table的晚失败仍正常事务回滚。
独立差分链接冻结r5 batch.c而非新实现自比：8192组，2185提前拒绝、2486晚拒绝、2428成功、2731continuation；输出与已提交前缀一致，提前拒绝整个存储不变。
新增fixture首次缺vm_base链接定义失败已保留，仅修fixture。planned原corpus再次零差异。

**r6五组实际4K1x功能回归全部通过**，profile如下：

| bundle短名 | 模式 | profile |
| --- | --- | --- |
| vertex-budget-game-hc-20261113-01 | Validate | hc-stress-60-vgo-20261113 |
| vertex-budget-game-tr-20261113-01 | Validate | tr-stress-60-vgp-20261113 |
| vertex-budget-game-so-20261113-01 | Validate | so-stress-60-vgq-20261113 |
| vertex-budget-game-so-fallback-20261113-01 | FrameFallback | so-stress-60-vgr-20261113 |
| vertex-budget-game-hc-runtime-20261113-01 | Runtime | hc-stress-120-vgs-20261113 |

三诊断会话下界3667次完整VB检查/142920394jobs零差异，实际GPUdraw1539498、CPUdraw410470；SO整帧回退实际CPUdraw1039047、GPUdispatch0。
HC诊断raw拒绝256573，其中246833独立预检+9740接管，empty_rewinds0，算术省清表64705789952B；Runtime独立预检466211、省122214416384B。
这些计数是整会话累计，含启动/布置/暂停（启动可4x），不是10秒1x窗口的unique帧、带宽或FPS。所有host仍failed/insufficient，不作AB结论。
新增RUN日志setup_ms/rewind_ms/takeover_ms/upload_ms；upload含snapshot/setup/append/takeover而不含init，takeover包含其rewind，不能重复相加。
planned把源I/O从snapshot移到append；横比单阶段无效。Runtime无fullVB诊断但仍debug/profiling/hidden，不是正式生产benchmark。

独立证据 **`docs/performance/120hz-research/vertex-budget-preflight-20261113.json`，1289哈希**；验证器 `scripts/verify-vertex-budget-evidence.py`。
最终命令 `vertex-budget-evidence-20261113-01/runs/verify-final` 退出0、源码无漂移。前两次验证器的TR schema/相对路径处理失败也完整保留。
主报告 `PLANNED_VERTEX_CAPTURE.md`。r5主证据 `vertex-planned-append-20261113.json` 保留；该报告原先核对的current源码哈希是当时r5，别在r6拿旧验证器要求current=r5。
归档器现在复制全部profile-measurement-*原始输入；r5 Runtime旧报告不改，外部172份输入补冻在budget-evidence/r5-runtime-inputs-02。
另一个首次补冻目录保留，是验证器路径失败后的产物，不作最终报告。新r6归档分别180/276/146/146等文件，native BMP头确认实际4K；没有新增人工r6画面对照结论。
默认OFF实际runtime重编并冻结lib+objects，旧capture EXE未重链接；记录器6项、PS/Python parse、两仓targeted diff、普通入口PrepareOnly拒绝r6通过。

**下一步优先级**：

1. 先看非诊断完整upload/guest/SPU CPU热点。CPU-only timeline没有调用栈，render_frame外时间不能直接当顶点准备。r5 Runtime抽到的19个gap中GPU batch约2.086ms、prior fence0.029ms，仅排除这些样本中它们是全部长gap来源，不是全帧GPU结论。
2. raw32MiB已确认是HC容量压力；24个旧真实draw的重叠范围估算HC24.05%/TR25.93%/SO46.91%，见vertex-source-overlap JSON。只是小样本，尚未实现共享布局。
3. 若做共享raw，新增独立布局API/合同，不能破坏现有plan byte-identical保证；同location/同offset模4/严格重叠才可合并，重证尾部32B、首值缓存、所有格式/频率/舍入/回滚与GPU边界。
4. 成功小run的稀疏hash清理可能继续减少写入，需独立证明碰撞链、事务失败和run所有权；不要随意扩job/table容量。
5. 补guest游戏唯一帧来源。当前120评估器仍unique_game_frames_proven=false；guest flip计数也不能未经追踪就当唯一模拟帧。继续保留普通预览，择机同EXE compute0/1交替AB；主机不稳继续可独立研发。

## 前序 r4：实际游戏 compute 接线完成诊断回归

本轮有实质进展，目标 active，真实4K1x稳定120未完成。默认OFF `PORT_RSX_VERTEX_COMPUTE` 已真实接入renderer；不是新可玩发布。
最新冻结 `artifacts/vertex-compute-game-avx2-20261113-r4`，EXE SHA `40f217f4a4bd2817daf68fe1f85f3e69a48ab9fa213e42bdde6f37974a051e57`。
PDB/CMakeCache/生成shader头/所选完整源码也冻结，13390152指令/0AVX512。build仍复用 `port/ds-ignition/build-vertex-compute-game-avx2-20261113`，
但版本r1/r2/r3/r4均另存，旧编译日志另存各build实验 `compiler-logs`；不能用可变build替代冻结包。

新源码 `rsx_d3d12_vertex_producer.inc`，包含于backend的s_ix缓存定义之后；前置函数原型和frame bindings在s_d3d之后。
每GPU run保留旧CPU VB/IB偏移/预留洞；record增加vertex_compute/compute_range。实际容量失败时完整物化当前run、seed原stamp/slot、rewind尾部再续原CPU。
frame_prepare在Reset后graphics setup前，整批拷到slot并record；render循环逐draw切VB/IB，GPU用全局IB+BaseVertex0，CPU原局部IB+offset。
Execute后立即submitted自有fence，再原pending label wait/retire；帧/clear reset只清producer，不丢提交lease。
单host owner合同继承原renderer；实际端口FIFO与present入口来自frame_clock，不把它推广成多线程renderer API保证。
容量：2slots，4096packets、32MiB raw、131072 jobs、1M indices，run hash16384项（至多8192不同key/run），单packet raw4MiB/count≤4096。
原CPU stamp/slot双分配部分失败的重试也修正了：不能仅检查stamp非NULL后继续用NULL slot。

初期HC01在启动前漏DiskCache被拒绝，HC02/03/04光标未移动而失败；全部result/日志/私有profile/partial-session保留，不能计作通过。
r3在32个batch的snapshot12467.287ms中VirtualQuery12359.603ms（约99.1%）。单draw权限缓存仍昂贵，MFC已提交位图不能当可读权限证明。
新增 `rsx_vertex_snapshot_copy.h/.c`，以有界当前进程ReadProcessMemory合并校验+复制；全读才成功，不跨draw缓存权限，不触发guest VEH需求提交。
保留 `RSX_VERTEX_COMPUTE_COPY_MODE=query` 作同二进制研究控制，默认readprocess。原始BE索引先复制到独立scratch、倒序原地展开，避免16→32覆盖。
copy包01通过4096正例/10负例（guard不清除、未提交页不提交、VEH0fault），02补了从r4真实源码抽取的循环512组16/32和3个wide-key拒绝，源码SHA绑定r4。
额外报告 `vertex-snapshot-copy-20261113.json`，包 `vertex-snapshot-copy-20261113-02`（冻结单测EXE bce710b3…）。

最终实际游戏：HC05 `hc-stress-60-vge-20261113`，TR01 `tr-stress-60-vgf-20261113`，SO01 `so-stress-60-vgg-20261113`，
SO整帧回退 `so-stress-60-vgh-20261113`。四组各10秒窗口、实际4K/1x，native运动/暂停/布局或单位状态通过；进程已全部停止。
三个GPU会话最后日志累计下界4049次完整VB对照/166382827jobs一致，实际GPUdraw1700604，混合VB切换55953；HC自然run接管3005。
SO forced fallback2880次、dispatch0、实际CPUdraw1041936。含回退会话总CPUdraw1422734。
这些计数覆盖启动/布置/暂停/测量，启动可4x，不能当1x窗口顶点数/唯一帧或相除算FPS；终止前未collect的尾部提交不包含在下界中。
D3D12 info queue实际开启，日志0severity0/1，有severity2 clear-value警告。无一般live guest同步/完整流程/音频/设备故障/正常关闭验收结论。

机器汇总 `docs/performance/120hz-research/vertex-compute-game-20261113.json`，复核2033哈希；验证器 `scripts/verify-vertex-compute-game.py`。
实际状态图6张合成 `artifacts/performance-research/vertex-compute-game-qa-20261113/actual-gameplay-montage.jpg`（368729B）已看一次，无明显破图；勿重复看原始4K BMP。
另看过旧partial HC transition缩图137242B，只是未完成证据，不能用于验收。会话本段图片约0.51MB，无413，不以tokens判断体积。
默认OFF编译 `vertex-compute-default-off-20261113-01` 冻结runtime lib3341e0fd…与4个native objects，旧capture EXE2eb5229c…未重链接；
普通预览PrepareOnly拒绝研究包测试与记录器6项回归通过，原发布/预览e4bf6235…/原始PROFILE.DAT哈希保持，根与SDK暂存仍空。

所有host idle screen仍failed/insufficient；四组均隐藏私有Probe，前台扫描输出未验收。当前GPU会话用VALIDATE=1，额外CPU expected/CPU hole shadow/全量GPU poison/readback会严重影响FPS，不能报收益。
完整阶段文档 `GPU_VERTEX_RENDERER.md`，后续应继续优化实际路径：

1. 先细分HC的batch_rejects（最后210538）为raw/job/index/packet/table原因；目前只聚合计数，别直接假定都同一种容量。
2. 以可证明的边界预检减少已可判定失败后仍构包/复制的浪费，保留整个run CPU接管，不能拆256索引块；容量策略不应随意丢draw。
3. 研究合并同packet重叠interleaved源span，保留location、频率、first_element、舍入和完整原值。注意data_offset目前必须4对齐、每span32byte尾部/zero保证，先读契约再改；仅修改布局也要重跑CPU/GPU oracle。
4. 在同一r4 EXE上可用VALIDATE=0测试真正非诊断路径，但现wrapper固定Validate会设1，需明确新增Production功能模式及相应archiver条件，不能把checks0的错误模式冒充诊断通过。
5. 仍保持编译默认OFF和普通预览拒绝。择机做同一冻结EXE RSX_VERTEX_COMPUTE=0/1交替AB、真实4K1x/唯一帧/尾帧；主机不稳继续代码和oracle，不停目标。

## 2026-11-13 GPU executor、尾部接管与编译审计

持续目标 active，真实4K1x稳定120仍未完成。新 `rsx_d3d12_vertex_compute.h/.c` 已硬件通过，但未从游戏backend调用。
包 `d3d12-vertex-compute-20261113-04/oracle`，冻结EXE `65746ec3…`；20提交/18个同list真实indexed graphics消费，
178052引用/11395328分量0差异，debug0错误；219API拒绝、4gate忙检查、12复用、15过期lease、生产者改写与2个GPU负例后修复均通过。
独立整数RT重建/完整VB哨兵/145文件哈希通过；01 C COM GetDesc写法、03 Windows small宏冲突仅编译失败，保留全部日志/decision。
模块调用合同和未故障注入分支见 `docs/performance/120hz-research/GPU_VERTEX_COMPUTE.md`；实际游戏shader/live同步仍待验证。

新增 `rsx_vertex_batch_run_rewind` 与 host run.raw_begin，仅在未结束run精确处于当前尾部时撤回；此前packet/raw/job/IB保持不动。
`vertex-tail-takeover-20261113-01` 两模式各36拒绝与前缀hash通过；16组中途失败物化/播种后回收尾部、让后续GPU packet复用的测试通过。
657409格式case与267802动态引用仍0差异，933490次fenv/MXCSR不变；冻结接管EXE `04eafdf0…`。
独立证据 `vertex-tail-takeover-evidence-20261113-02` 209哈希通过，机器报告 `vertex-tail-takeover-20261113.json`。
evidence01只因外部compiler不能relative_to工作区而清单标注失败；修正允许外部绝对路径，decision与原输出保留。

实际runtime build02已重编并冻结lib/3个objects，lib `c387985f50cd36d367d1790b877992640167e3f63c388b4f750a75f97410dd34`。
build目录仍 `port/ds-ignition/build-vertex-packet-capture-avx2-20261113`；**仅lib更新，DSIgnitionProbe.exe仍旧2eb5229c…，不能拿它说包含新模块**。
冻结副本在 `vertex-runtime-build-20261113-02/build-check/frozen-runtime`，不要依赖可变build里的lib。01旧lib也已冻结保留。

修正PORT_PERF_O3在clang-cl的参数拼写到/clang:-O3；只改runtime选项，没有改PPU -O1策略（CL语义实际Os）。
审计12driver case + 实际CMake Debug ON=O3/OFF=O0、RelWithDebInfo ON=O3均编译native object通过。
当前优化预览原本/O2→LLVM O3，旧/新RelWithDebInfo完整cc1 argv相同，不算提速。审计01错误假设/O2→LLVM O2的反证保留。
配置包 `optimization-driver-audit-20261113-02` / `runtime-optimization-config-20261113-01`，细节 `COMPILER_OPTIMIZATION_AUDIT.md`。
本轮主机门槛failed/insufficient；没有A/B结论，没有启动游戏、改暂存、正式入口、原存档或可玩预览。无活跃exec会话。

下一步应直接推进默认OFF的真实renderer接线，避免继续添加与接线无关的离线设施：

1. `PORT_RSX_VERTEX_COMPUTE`、build-port开关、probe元数据/实验入口，普通预览拒绝选实验EXE。可信shader嵌入构建，不能依赖任意工作目录文件。
2. `rsx_d3d12_backend.c` 的 upload_tris_vp_ix / d3d12_draw_indexed 接原ix_can_continue规则。每run预留旧CPU VB/IB空间（偏移仍推进），保存其GPU全局range和CPU预留位置。
3. CPU stamp/slot与回退keys scratch在接受GPU run之前分配。严格限制原key<1<<20、MAX_VERTICES/VP_MAX_INDICES、first/count溢出及原源物理连续语义；不够则走旧CPU。旧loop在n到MAX后连重复key也拒绝，GPU可保守留1slot，边界由旧路径处理。
4. run_append容量/packet失败时，先从owned batch物化当前整个run到预留CPU洞，keys播种原stamp/slot，翻转旧record为CPU；run_rewind回收当前batch尾部，再原CPU续接失败chunk。不能分开256块绘制。单个GPU run元数据需跨回调保留。
5. 某帧slot全忙则将每个GPU record从owned batch分别物化到其CPU洞；依靠预留与预分配保证已发表前缀有回退位置。GPU IB全局job+BaseVertex0，CPU IB局部+旧vb offset。
6. render_frame Reset后、graphics setup前prepare/record一次，同list后续消费；逐draw按GPU/CPU切VB/IB，不能沿用ib_bound一次绑定旧IB的假设。record改变compute/PSO，随后正常恢复graphics。
7. ExecuteCommandLists后立即submitted，再pending label wait/retire。collect旧lease确认结果后才重用slot；现有外层wait不能取代collect。Signal失败隔离资源并关闭后续实验路径。
8. clear/sync/帧和parity边界统一结束run/reset batch；init/shutdown处理模块。实际隔离全量构建/ISA与HC/TR/SO4K1x功能验证，再择机有效交替A/B。保持默认入口不变。

## 2026-11-13 自有快照 CPU 回退

本轮为 progress：新增 `libs/video/rsx_vertex_decode.h/.c`，纯整数位解码、packet.raw_base 重定位、批量 VB/局部IB/原keys 物化。
不借用 VM/GCM、无 fenv 控制依赖；预先检查所有 job/索引，失败不写目标。输入两阶段全程不可变、输出与 batch 分离。
657409 格式 case 完整文件匹配原 CPU；两频率模式267802引用/17139328分量一致；16 个连续流中途容量失败接管仿真通过。
三方回放四组冻结 GPUbatch 42137引用/2696768分量、1032范围一致，累计934522次fenv/MXCSR检查不变，119项文件哈希独立复核。
当前 CPU包 `vertex-materialize-cpu-20261113-01`（冻结97bb3799…），回放包 `vertex-materialize-replay-20261113-02`（冻结1f590dca…）。
回放01仅编译脚本 /TP+/Fo 参数冲突失败，未计入正确性，日志与decision保留。最新机器报告 `vertex-materialize-20261113.json`。
库与接管仿真尚未接入游戏，没有启动游戏、改发布/预览/原存档或暂存；4K120 未完成，目标 active。
下一步实现可复用 D3D12 compute executor：有界slots、准备/录制/提交/fence生命周期，再在默认OFF renderer实验接 compute→VB 和CPU回退。
实际接线仍要保留 ix_can_continue 的准入、完整未结束run缓存播种、混合VB/IB、clear/sync/帧切换/label退役。
详细约束和原始证据路径见 `docs/performance/120hz-research/CPU_VERTEX_MATERIALIZE.md`。

## 2026-11-13 原生 C batch / continued run

上一轮真实捕获后的本轮为 progress：新增 `rsx_vertex_batch.h/.c`，批量自有快照、首次索引去重、全局 jobs/IB，
并保留原渲染器连续 256 索引块的首次值缓存和一条聚合 draw 的三角形流。失败保持 counts/已提交前缀，续接 hash 部分插入会回滚。
CPU 最新03两模式 267802 引用 / 17139328 分量重建零差异，每模式 24 个预期拒绝；完整续接/回滚/改写源测试通过。
GPU 最新02的 normal/nofreq/runs/real 四组及 16 次 GPU 负例通过，guard/debug 正常；真实 24 包 4752 引用→2472 jobs 重建零差异。
独立 Python 重算映射、来源、draw plan、raw 读回和 337 项哈希通过。原预览/发布/原始存档保持，未启动游戏，未提交暂存。
包 `vertex-batch-cpu-20261113-03`（冻结 `9b82bd44…`）和 `gpu-vertex-batch-20261113-02`（冻结 `cb0c09f2…`），报告
`docs/performance/120hz-research/vertex-batch-20261113.json`，细节 `GPU_VERTEX_BATCH.md`。
仍未启用可玩 GPU 路径，4K120 未完成，目标 active。下一步先做自有快照的 CPU 物化回退，再接 compute/VB 和 fence 资源环。
重要：256 不是 3 的倍数，run 中途容量失败时不能随意分开 draw/切 CPU；要保留整个未结束 run 的缓存值和索引边界。
源码检查发现 GCM draw 同步回调后推进 FIFO，D3D12 label 延迟至 submit+wait 后退役；仅作接线候选依据，不是完整 guest 同步证明。

## 2026-11-13 真实 draw 捕获与离线 GPU 对照

持续目标保持 active。默认 OFF 的 `PORT_RSX_PACKET_CAPTURE` 仅加入独立诊断构建，普通预览拒绝选择此构建。
HC 六反射器 / TR Gameplay 入口 / SO 确认后，实际 4K、1x 各捕获 8 个新 indexed run，24 包 / 4752 索引引用 /
304128 分量在实际 GPU 上零位差异，guard/error/debug 均正常；postcheck 未见源/索引/映射变化，仍不是一般同步证明。
故意源写入负例精确检出 1 个分量差异，16/32 位索引切片和已有目录保护通过，前两次 PS5 harness 失败完整保留。
诊断游戏 EXE `2eb5229c…` / PDB / 配置在 `vertex-packet-capture-build-20261113-01` 冻结；普通预览仍为 `e4bf6235…`。
数据位于 `real-draw-packet-capture-20261113-01`、回放和完整会话归档在 `real-draw-packet-replay-20261113-01`。
最新报告 `docs/performance/120hz-research/real-draw-capture-20261113-r2.json` 复核 669 项文件哈希。
已停止三个自建 Probe，没有玩家游戏进程；发布选择、旧 release、预览和原始玩家存档原哈希保持。
本次 host 门槛均失败且诊断回放有并发，不使用 FPS/QPC 宣称收益。GPU 渲染路径未启用，4K120 未完成。
下一步按实际去重映射建立 GPU jobs/完整结果重建，再考虑有界批处理、回退与 live guest 生命周期。
详细约束和路径见 `docs/performance/120hz-research/GPU_VERTEX_CAPTURE.md`。

## 2026-11-13 draw packet CPU/GPU oracle

持续目标仍 active，未完成 4K120。新增实验 C 库 `libs/video/rsx_vertex_packet.h/.c`，还没有 backend 调用点。
CPU 真正 normal/nofreq 两模式合计 267802 顶点、17139328 分量零位差异；第一版假双模式已记录覆盖不足。
实际 GPU packet 两模式合计 34313 顶点、2196032 分量零位差异，三类错误 mask、完整 VPSlot、输出哨兵和 debug layer 都通过。
最新包 `artifacts/performance-research/gpu-vertex-packet-20261113-04`，EXE `dcb69bbe…` / PDB 冻结，110 个文件哈希已复核。
下一步是编译开关隔离的真实 indexed draw 捕获；不能从合成快照推断 live guest 写入同步或 FPS。
捕获位置、回调约束和计划见 `docs/performance/120hz-research/GPU_VERTEX_PACKET.md`，尤其保留物理连续解析语义。
已有默认预览和原始存档保持原值；本轮没有启动游戏、修改游戏逻辑或宣称实际提速。

## 2026-11-12 持续研究授权与 GPU 格式 oracle

当前 chat 已建立无预算上限的性能/原生重编码持续目标。主机不稳时继续实现与正确性工作，
A/B 可延后；完整规则见 `docs/performance/120hz-research/CONTINUOUS_RESEARCH.md`。
实验记录器逐次保存源码、命令、原始输出、退出码和主机计数；120 评估已补实际 4K、身份、速度和采样长度核验。
GPU 格式 oracle 最新 04 在实际硬件 657,409 case / 2,629,636 分量零位差异、零哨兵改写、零 D3D12 错误。
包位于 `artifacts/performance-research/gpu-decode-format-oracle-20261112-04`，EXE/PDB 已冻结。
未接入游戏或宣称提速；下一步做 draw 级 packet、地址/频率/写入可见性和真实 draw 差分。
已有原研究约 51.78 FPS 实为 720p，详见 `docs/performance/research-merge-20261112.md` 勘误。
默认合并预览仍为 e4bf6235…；窗口默认 1280×720 逻辑尺寸、内部 4K。正式发布与玩家存档保持原值。

更新时间：2026-11-05



## 2026-11-05 二次优化：geometry入口+O3，HC 41.7、TR 58.7、SO 59.9

- 新候选 `build-release-perf-rz-o3-standard-20261105/DSIgnitionProbe.exe`，EXE **b7f1ddc4…**，PDB **674ec60f…**；保留标准扩展音频守卫内核，不启用合并image2内核或LTO。runtime `-O3`，并显式设置 `DSIGN_GEOMETRY_EXTRA=1` 注册既有8个image202补充入口（BC0C/BC44/D1CC/FE8C/FEB4/FF00/FF14/FF2C）。
- 同配置两轮各20秒、1×、cap60：HC均 **41.663**/最差一秒 **38.39**，TR均 **58.675**/最差 **40**，SO均 **59.85**/最差 **57**。相对上一版36.032/58.400/59.929，HC约 **+15.63%**、TR约 **+0.47%**、SO约 **-0.13%**；相对原4K v2，HC约 **+52.73%**、TR约 **+9.26%**。
- TR一轮出现唯一一次 **50.29ms**间隔，Present仅0.352ms、GPU1.335ms；其余五轮无>50ms。不能将此包写成全程零长帧或三款稳60。
- LTO（HC35.487且3个长帧）、预准备顶点计划（HC36.973且1个长帧）、`D3D12_MASK_INPUTS=1`（HC37.45，配合plan为37.8）和扩大范围image2合并内核均实测后拒绝。实际收益来自geometry补充入口与runtime O3，标准音频内核未改。
- 画面重新核对：六张开始/结束真实游玩帧，汇总 `artifacts/4k-performance-o3-geometry-montage-20261105.jpg`（294,766B）。权威 `docs/performance/native4k-performance-o3-geometry-20261105.json`，ISA 13,361,021条、AVX-512候选0。
- 独立入口 `Play-Ignition-4K-Performance-Preview.cmd` 已切到v5预览包 `optimized-play-release-perf4k-o3-geometry-v5-20261105`；4K/60/窗口/键鼠/独立profile/37资源/730 seed/限幅器PrepareOnly通过。正式`Launch-Ignition.cmd`仍为v2，音频未针对新EXE重验。

## 2026-11-05 原生4K三款游玩性能：HC 36.0、TR 58.4、SO 59.9 FPS

- 本轮只统计小游戏真实游玩关卡，排除过场和教程影片。每个场景内部按1280×720基准做3×原生几何重光栅化和屏幕后处理，backbuffer实际为3840×2160。
- 新候选 `build-release-perf-rz-expanded-20261105/DSIgnitionProbe.exe`，EXE **075f171d…**，PDB **2b428711…**；AVX2/FMA、runtime SIMD、作用域SPU浮点RZ、扩展音频守卫内核、MFC查找缓存均开启。链接指令13,361,021条，AVX-512候选0。
- 同配置两轮各20秒、1×、cap60：HC均 **36.032**/最差一秒 **32.48**，TR均 **58.400**/最差 **39**，SO均 **59.929**/最差 **57**。六轮>50ms帧间隔均为0。
- 对照正式4K版 b129ccad… 的 HC **27.278**、TR **53.700**、SO **59.900**，本轮分别约 **+32.09%**、**+8.75%**、**+0.05%**。不能据此宣称三款稳60；HC仍明显低于60。
- 画面复核使用六张真实开始/结束游玩帧：HC激光反射板推进、TR赛道前进、SO棋盘单位交战。汇总图 `artifacts/4k-performance-gameplay-montage-20261105.jpg`，287,856B。
- 顶点SIMD、预准备顶点和宽 `image 2` 内核均已实测后拒绝：顶点SIMD两轮无净增益，顶点计划HC降至33.046，宽内核虽能在真实关卡触发但不提高HC。
- 权威证据 `docs/performance/native4k-performance-rz-expanded-20261105.json`；冻结构建/ISA/六轮分析分别在 `artifacts/perf-rz-expanded-*`。
- 独立预览入口 `Play-Ignition-4K-Performance-Preview.cmd`，release `optimized-play-release-perf4k-rz-expanded-v4-20261105`；4K/60/窗口/键鼠、独立profile、37中文资源、730 shader/PSO seed和限幅器环境PrepareOnly通过。音频未针对此EXE重验，正式`Launch-Ignition.cmd`仍选v2未切换。

## 2026-11-04 启动器、原生4K和音频修复已交付待试听

- 入口 `Launch-Ignition.cmd`，默认原生4K/60上限/窗口/键鼠，支持720/1440/2160、无边框全屏与Alt+Enter、改键、可选实验鼠标相对摇杆。默认鼠标关闭。
- `launcher/release.json` 选择 `optimized-play-release-audio-fixed-4k-v2-20261104`，冻结EXE b129ccade…；旧版本保留。v1是中间元数据候选，v2将Git绑定JSON规范为LF后重新通过同一严格发布门，二者程序相同。
- 原生任务扩展编译33348..36E58（入口36498），逐调用全15120字节校验，外部37DB0实时解释，改变代码则回退。原始默认manifest未改；显式新manifest位于port/ds-ignition/dynamic-kernel-expanded.json。
- 同EXE关闭编译两密集窗约59%精确源静音、最长48ms；开启后标记/无标记4K/关闭混音峰值诊断4K三轮各两窗全部0，无设备underrun/drop/输出满幅削波。最终听感和长时全流程仍待用户验收。
- 启动和新密集交战两份原生快照，AVX2 reference/compiled全LS/128GPR/控制字段零差异；发布门错EXE/缺密集oracle/启用仍有空块三项负例均拒绝。ISA 13,200,257条指令，0个AVX512候选。
- 同程序三类各20秒真实输入/运动/暂停与六张4K原生帧通过：TR均53.7最低33、HC均27.278最低26、SO均59.9最低59。隐藏native presents，不称稳60/低配/前台扫描输出。
- 六种启动设置通过。实际沿C#使用的Windows PS5入口载入可见4K窗口，41.27秒观察到hack_1_4.hack，mode2启用；自测游戏与备份助手已join，final native save preserved。未点击C#按钮；后段可见场景未目视核对，不能作为额外游戏FPS证据。
- 12个完整旧/新发布EXE/PDB身份复核通过；原始用户checkpoint CRC通过。没有残留自测游戏；无全局按键注入。追踪关每次新副本，其他分支独立继续，原存档不覆盖。
- 权威：docs/performance/guarded-audio-fix-20261104.md / .json，audio-fixed-native4k-gameplay-20261104.json，audio-fixed-4k-v2-release-20261104.json，native-launcher-final-checks-20261104.json。
- 根源码修复e7a84da；SDK e9bac23（包含41ebdb3的4K/PC输入）。完整状态见ACTIVE_WORK.md。下面历史诊断保留，不代表当前版本仍未修复复现空块。

## 2026-11-04 用户音频试听未通过：交战时存在限幅前源块静音

- 用户确认音频预览只小幅改善；出兵后交战/死亡时背景系统音仍卡顿、互相覆盖。不能宣布声音问题修好。
- 手动session 20261104-203651-426已自行退出；watcher确认最终保存，20:42:04自动快照校验通过。未操作或覆盖用户进度。
- 四轮独立隐藏复现均完成并回收游戏/输入/watcher：基线30、cap60、源块诊断30、QPC节奏实验30。
  quiet段没有精确立体声静音，dense段仍约四至五成静音；设备underrun/drop与最终满幅样本均为0。
- SDK新增AUDIO_MIX_STATS下的只读audio-source计数：读取到全零guest源块，常同时存在其他非零ring槽。
  尚不能据此断言生产者延迟或索引错误；快照非原子，也需与原版区分主动静音。
- cap60未消除问题；QPC固定消费候选也未消除，已移除实验实现。旧发布、启动入口及限幅策略均未替换。
- 分析器新增连续精确静音时长/次数与源块计数，兼容旧录音；fixture可显式比较30/60上限。
  权威证据 docs/performance/audio-source-silence-investigation-20261104.json。下一步追踪guest PCM写入/通知与read slot的相位，先证明迟写、漏通知或错误槽位再修。


## 最新音频修复：独立AVX2预览已准备，后台已回收，未打开前台

- 新入口 **Play-Ignition-Audio-Preview.cmd**，`optimized-play-release-audio-preview-v1-20261103`，EXE **c32dc46d…**，SDK **dac64aa**。
  1×/cap30，独立profile **optimized-audio-preview-v1** 从人质派兵SO2B1关前档 **0c155cdf…** 起；字幕ON，37中文资源/730预加载对象及旧视频标签保留。
  原用户各路线通关档保留；该入口只是便于试听的独立测试进度，不代表用户通关档回退。PrepareOnly和父环境还原通过；未打开可见游戏。
- 同程序off/on两密集段硬截断占比 **1.8991%/0.9162% → 0/0**；AVX2新包复测原始混音约2.75倍满幅，最终输出峰值0.9990001、满幅样本0。
  R2-R5已完成并join各自游戏/输入/存档助手；各音频窗口无underrun/drop/nonfinite。DSP增加256帧约5.333ms输出延迟，不改变guest时钟。
  实际音效抢占/漏播等听感仍待试听，不能据PCM界限判为全声音问题已解决。
- 新包三类各20秒原生输入/运动/暂停检查通过：HC均27.85、SO30、TR30 FPS，各本段>50ms间隔0。不是稳30/60/120结论，也不是低配实测。
  13关键checkpoint、51文件（含37中文、XLSX/ELF及5旧包EXE/PDB）核对通过；五旧包启动准备与音频环境隔离/还原通过。
  权威 `docs/performance/system-override-audio-clipping-fix-20261103.json`，发布manifest `docs/performance/audio-avx2-preview-v1-release-20261103.json`。
  可复现音频fixture `scripts/fixtures/system-override-audio-diagnostic.ps1`；旧测量文件只读保留，不覆盖重跑。
- 仍待：人质 **hack_2b_2.crack** 后台自主通关、性能候选Normal/OtherGames、全流程汉化/图片视频覆盖及低配实测。
  人质首个breaker方案未清除目标格即退出，不改库存/客体内存；所有本轮自有原生进程已回收，当前无前台会话。

## 最新：前台已由用户关闭；代理接手两分支光线关，另查派兵爆音

- 用户已授权：代理后台打光线关，前台可由用户另走剧情；随后用户自行关闭前台，要求后续光线关也交给代理。
  旧段落“前台游戏保持运行/不另开Probe”已被本次授权和实际退出取代，禁止据旧PID重启或操作用户窗口。
- 通关范围纠正：代理曾自主打赢并重放HC `hack_1_5.crack`；TR/派兵的胜利来自用户，整条剧情与全分支仍未完成。
- 分支前TR档f42680ac…已归档；用户“照明故障”对应实际 `comic2a_1.bik` / `hack_2a_1.crack`，
  新分支档 **7623c3c6…** 在 `manual-win-20261103-201145-lighting-branch-before-autoplay-20261103-202430-644251.zip`。
- 前台按用户要求两次重载分支前存档，最终profile **manual-prebranch-20261103-202612** / session20261103-202615-089。
  用户改走“人质事件”，实际 `comic2b_1.bik` / `hack_2b_1.tur`；20:34:55原生保存胜利，之后实际加载 **hack_2b_2.crack**。
  两份胜利/交接快照PROFILE均 **2452d6b8…**，4文件/manifest/双checksum/字幕ON一致；20:36:23 watcher确认游戏自行退出、最终存档已保全。
  `artifacts/branch-and-hostage-saves-verified-20261103.json`记录4份分支快照完整路径与hash；人质派兵关前档 **0c155cdf…** 可用于音频复现。
- **21:47代理已自主打赢照明故障第一光线关hack_2a_1.crack**：全程1×、隐藏V5原冻结EXE50696164…、内部PAD，原生保存后加载comic2a_2.bik。
  独立profile **hc-lighting-autoplay-f-20261103**，新PROFILE **e2ea112e545d8c97bd62f84560606278bf75f4d1676a0b73fb2730e0f831c708**；
  三份ZIP各4文件/manifest/双checksum/字幕ON通过。最终命名lighting-first-win-verified的快照为20261103-214819-011280，完整路径/hash在
  `docs/saves/lighting-failure-first-native-win-20261103.json`；后续该分支应从这份新档的独立副本继续，不能退回旧7623…档。
  11件合法元件/3分光器，最后放6,5混色器；标准计划 `scripts/fixtures/hc-hack-2a-1-reflector-plan.json`。
  原作光束点确认红光需从镜阵row1进入；新增 `inspect-probe-hardware-rays.ps1` 只读原生Laser点列，不重写光线模拟。
  A-E失败方案、计时重置和C的8方向组合均保留；C/D/E/F协调器均terminal并join各自Probe/watcher。本次通关不代表全路线或新AVX2候选性能验收。
  `play-probe-hardware-crack.ps1`支持type7/Circle移除，重载计数保护、输入后重取元件指针及身份校验，显式开关才允许指定前台session并存。
- 用户报告 **hack_2b_1.tur大量派兵时音效堵塞/爆音**。R1原V5及R2默认关闭的新preclip诊断均已完成并回收各自进程。
  R2正常优先级、1×/cap30，密集派兵原始PCM峰值 **2.749308**、downmix/mixed **2.748248**，最终PCM满幅样本 **3.22321%**；
  quiet窗口无满幅样本，三窗口均underrun/drop/nonfinite=0。证据 `artifacts/so-hostage-audio-diagnostic-r2-analysis-20261103.json`。
  本轮确认的是浮点混音超出1后被现有输出硬截断，不能据此称修复了音效队列或排除所有听感问题；requested port level=1。
  SDK **4e9f82d**加默认关闭AUDIO_MIX_STATS，**dac64aa**加默认关闭AUDIO_PEAK_LIMITER=1；256帧lookahead/150ms恢复/双声道同增益。
  **4,819,763**项信号检查通过，quiet流延迟一块后逐位一致；5.333ms输出延迟，不改变guest消费/通知时钟。
  候选冻结 `artifacts/audio-limiter-frozen-build-20261103.json`，EXE **27c50544…**；同程序off/on对照已完成，AVX2独立预览见顶部，旧入口未切换。
  人质分支的 **hack_2b_2.crack** 仍待后台自主解决；其2452…用户通关档已保全。AVX2新候选三类30帧/其它游戏回归也仍待完成。
  不使用Computer Use、不再新增inline图像、不覆盖各路线存档；后台通关和性能优化仍未全部完成，本轮优先修复新报告的音频问题。

## 历史记录：用户手动通关（该前台已由用户关闭，以顶部状态为准）

- **最新20:18：用户已打赢本次追踪关**（实际加载hack_1_4.hack）。原生watcher20:18:38捕获新PROFILE，20:18:58另做user-tr-win快照。
  新PROFILE SHA **f42680ac02b0ff26b6168fc154a1004001b606c1092ec2b526a9536962da0e27**，与基线不同；
  两ZIP各4文件/manifest哈希/PROFILE双校验一致且字幕ON，校验时live存档一致。游戏未停止，watcher继续自动保全后续保存。
  权威 `docs/performance/manual-tr-win-20261103.json` 记录两份完整checkpoint路径与hash；后续测试优先从本次新进度的独立副本开始，不要退回旧checkpoint。
- 用户明确要求“我需要打赢，来启动一个”；2026-11-03 20:11已打开现有AVX512 V5游玩版，窗口化、1×/cap30，字幕ON。
  本次从第四次通关后的原生checkpoint86da5962…复制到新独立profile **manual-win-20261103-201145**，原存档/发布未覆盖。
- session **20261103-201148-990**，`artifacts/optimized-play-current.json`：游戏PID65524、watcher41612已在启动后正向确认运行；
  watcher日志watching/files4/checksum_ok=true，DISPLAY30/speed1x。PID以后须重新核对路径和session，不能仅凭旧PID操作。
- 用户负责输入/通关；**游戏退出前不另开Probe/性能压力测试、不发PAD输入、不停止此游戏**。继续优化目标仍active，可做不干扰试玩的整理。
  新存档由watch-native-saves.py稳定性/双校验后自动打包到save-checkpoints；用户报“赢了”时优先核对并保全新checkpoint。
- `play-optimized.ps1`新增可选PlayProfile，仅覆盖独立存档名称，原入口默认不变；本次PrepareOnly验证profile/原始hash/环境隔离后才启动。

## 最新：x86 SPU浮点候选已实现，激光关同程序ABBA约提升25.1%，尚未晋升

- 新性能目标仍 **active**；用户本轮要求阶段性报告，未暂停或取消优化。无 Computer Use、无前台游戏启动。
- SDK **5ef24ad**：新增默认关闭的 `SPU_X86_FLOAT_RZ`，仅AVX2/FMA；运行还需 `SPU_FLOAT_RZ=1`。
  SPU进入/正常返回/halt/嵌套保护完整MXCSR和TLS；double/frds临时RN，保留denormal；输入异常和FLT_MAX边界走精确修复。
  CMake `PORT_SPU_X86_FLOAT_RZ` 默认off，public launcher/packager明确拒绝实验构建，旧发布/入口未替换。
- 两模式各四套oracle通过，每模式 **446,840,832 lanes** 零差异；真实scope **1,014项**、三独立线程，
  double隔离 **52,000,000操作**/两FRDS定向检查零差异。真实几何捕获：128GPR、256KBLS、9控制字段与3额外分支零差异，
  实际scope active=1且宿主状态恢复。初版逐操作读CSR微测11.5ns已弃用；TLS版1.7ns/原约5.7ns仅是微测，不能换算游戏FPS。
- 冻结 `build-release-avx2-scoped-rz-profile-20261103`：EXE **ad9ee71b…**、PDB **a2f813bb…**；
  13,310,131条指令扫描零AVX-512候选。可变 `build-release-probe` 当前AVX2/runtimeSIMD/scopedRZ编译on，512/VBMI/inline均off。
- 同一EXE、原私有存档、1×、cap60、激光旋转30秒，模式 **0/1/1/0**：
  - HC60ab off：均 **30.2013** / 最低一秒29 / >50ms间隔2；HC60ac on：**37.8097** / 36 / 0。
  - HC60ad on：**35.0840** / 32 / 0；HC60ae off：**28.0700** / 25 / 1。
  - 组均 **29.1357→36.4468（+25.0935%暂定）**。各轮原生布局/旋转/暂停与存档检查通过；无挂起栈采样。
  两轮on无长帧不等于修复偶发Present等待，仍不能称稳30/60或推断12100+2060表现。
- 完成：分析器接受3个真实旧/新scene，拒绝5种模式元数据损坏；五旧包PrepareOnly与父SPU_FLOAT_RZ恢复通过，实验打包在写入前拒绝。
  四原始checkpoint/双校验、XLSX、五旧EXE/PDB、37中文资源、字体/cue/730seed、ELF、四私有HC存档复核通过。
  本轮全部自有原生游戏、CPU采样、存档监测与测试协调器已terminal；最后HC60ae状态stopped。
- 权威 `docs/performance/avx2-scoped-rz-native-provisional-20261103.json`。
  下一步运行 `scripts/fixtures/avx2-scoped-rz-cohort-20261103.ps1 -Phase Normal`（三类30帧），
  再 `-Phase OtherGames`（SO/TR mode0/1 cap60）；本批新标签当前均未占用。Headroom已完成，不要覆盖；只有显式ResumeVerified才复用并重新验证完整scene。
  旧AVX2 V1和AVX512 V5入口、字幕/字体/汉化表与资源保留。完整图片/视频汉化和低配实测仍未完成。

## 历史：无DXGI查询的Present观测与x86浮点实验前置计划

- 本目标仍active。SDK **fc3a79c** 新增 `D3D12_PRESENT_STATS=2`：仅记录原Present返回/窗口状态，
  不调用GetLastPresentCount/GetFrameStatistics；1仍为旧统计模式，其它值默认off。未增加Present/等待/重试/跳帧。
  mode2显式stats_queried=0和not-called哨兵，解析器不把它们当API失败或有效统计，旧日志兼容。
- C oracle **100项**、解析器7项（实际C输出两模式、4种损坏拒绝、原生旧日志）通过。
  冻结 `build-release-present-return-only-profile-20261103`，EXE **4ce7043f…**，仍为先前AVX2 runtime SIMD CPU配置；
  13,157,765条指令扫描无512候选。各旧冻结与用户发布未动。
- 同一新EXE完成SO30s/t/u/v，模式 **0/2/1/0**，无线程挂起，均/低均30、无>50ms；两轮off也未复现。
  mode2采30个S_OK、DXGI查询0、统计结果为空；mode1采29个S_OK/有效统计。不是修复，也不能证明查询与旧停顿有因果关系。
  所有本轮自有游戏/采样/监测协调器已terminal；最后SO30v stopped。证据 `present-return-only-native-provisional-20261103.json`。
- 旧SO30q的独立CPU采样也有>50ms空洞（最大338.394ms），长Present内部没有新的线程状态观察。
  当前执行进程的只读Job查询ControlFlags=0，不是完整父Job审计；未改系统设置。现有证据不能区分调度与驱动等待。
- 两个**仅artifacts**浮点原型（延迟TwoSum、并行减法回算）各4套校验/446,840,832 lanes零差异，未改SDK helpers。
  延迟原型普通fma+fm微测ABBA：原5.8/5.7ns，新5.5/5.4ns；另一个单次5.7ns，均不足以当FPS收益或晋升。
  math测试驱动支持限定artifacts内的header override并记录实际SHA。证据 `avx2-fma-prototypes-20261103.json`。
- 下一步优先评估SDK**已有ARM** SPU_FLOAT_RZ进入/退出保护在x86上的实验移植：原生float计算、完整MXCSR恢复、
  double仍RN/保留denormal、常量折叠/指令移动保护、FLT_MAX溢出保守回退，必须逐位校验和return/halt/nested/thread测试。
  当时尚未实现x86作用域；现已按顶部记录完成候选实现与HC对照。具体约束与后续验收在 `docs/performance/avx2-optimization-next-20261103.json`。
  当前没有新发布或入口切换，不能称稳定30/60，12100/2060仍未实测。

## 新目标已设为 active：AVX2 稳帧与 CPU 性能自主优化

- 用户最新授权“设置新目标并自主推进”；get_goal 当时无目标，已新建 active 目标，未指定 token_budget。
  优先正常30帧的长帧与激光关CPU吞吐，再评估60/120余量；仍禁止 Computer Use、前台干预及覆盖用户存档/旧发布。
  下方 paused 记录为历史状态，不能据此停止新目标。
- 原冻结 AVX2 EXE2d98093b… 的 tr30q 已完成 PresentStats=1 诊断：平均/最低1秒均30，无>50ms间隔；
  采样Present/FrameStatistics均S_OK，Present最大7.493ms、统计查询最大0.006ms。本轮未复现，不是长帧修复。
- 原 EXE 的 hc60w 调用栈诊断已结束：几何 reference/caller 与解释器 spu_step/decode/float 是明确热点；
  栈采样短暂挂起线程，27.7fps仅诊断数据，不与无挂起基线冒充性能对照。四个采样器均已结束。
- 新候选仅开启 PORT_SPU_RUNTIME_SIMD，AVX-512/VBMI/inline仍off，SDK源码不变。
  冻结 build-release-avx2-runtime-simd-profile-20261103，EXE0d1f30aa…，身份和ISA报告在artifacts/avx2-runtime-simd-*。
  四套数学/指令helper/estimate校验通过，446,840,832 lanes零差异；链接13,157,744条指令，无512候选。
  可变 build-release-probe 当前 runtime SIMD=on；各用户版/旧冻结目录不变。
- fixtures/avx2-runtime-simd-cohort-20261103.ps1 已完成11轮：hc60x(off)/y(on)/z(on)/aa(off) 同批ABBA，
  组均 **28.1265→30.5428（+8.5909%暂定）**，单轮波动明显，不能当可靠提速；SO60w/x约59.63/59.97，TR60w/x约56.09/55.15。
  正常30：HC30s **29.8903/低29/无>50ms**，SO30q **29.0333/低14/8个>50ms**，TR30r **30/低30/无>50ms**。
  **稳定性未通过，不晋升、不切换入口。** SO七次Present约78～215ms，另一次296.882ms间隔Present仅0.419ms，需分别分析。
  所有11轮及原TR诊断/HC栈诊断已结束；额外 SO30r 无DXGI查询、4线程栈采样也已结束，均/低30且无>50ms。
  后者没有复现，不能当修复或无挂起性能对照。当前没有本轮原生游戏/采样/监测进程仍在运行。
  下一步需要无DXGI getter、无线程挂起的返回/窗口状态观测模式，区分诊断扰动和真实长Present。
  四原始checkpoint PROFILE/双校验、XLSX、两用户EXE、37资源、11私有存档和原入口/launcher/packager复核通过。
  权威 docs/performance/avx2-runtime-simd-native-provisional-20261103.json。测试允许1～3字母批次标签，避免覆盖旧profile。
  分析器可显式选择冻结manifest/ISA报告并验证runtime模式；旧参数默认仍核对原AVX2冻结版。

## AVX2 启动提示已加入（最新优先）

- 用户要求未发现 AVX-512 时提示兼容模式及性能影响。AVX2 入口检查 F/VL/VBMI/VL 的 CPU/OS 可用性，
  不满足时显示：“未检测到本游戏所需的 AVX-512 支持。将使用 AVX2 兼容版，性能可能有所下降，部分小游戏更明显。”
  控制台停留3秒后自动启动，无需确认；完整支持时不显示。当前 AVX2 包仍固定运行 AVX2，不自动切换旧 V5。
- PrepareOnly 仅输出 CPU 支持与提示文本元数据，不展示提示、不等待、不启动游戏。
  CLR 隐藏512时兼容包提示元数据通过，旧V5仍拒绝；本机支持512时无提示，四旧包正常 PrepareOnly 通过。
  证据 `docs/performance/avx2-startup-notice-20261103.json`；发布说明同步。未重跑数学或游戏性能，无新FPS结论。
- CPU 仍执行重编译 PPU、部分重编译/解释 SPU 及几何任务，GPU 通过 D3D12 绘图；AVX2/512 都是CPU指令。
  性能瓶颈包括 CPU 执行/同步及部分 Present 等待，不能称整个游戏纯CPU软渲染，亦不能把现有批次差值全部归因于指令集。

## AVX2 兼容性修复已提供，后续发布必须注明（最新优先）

- 用户要求兼容 i3-12100 + RTX2060 等主流配置，并将 AVX2 支持列为发布特性。
  **此前 FPS 均来自 9950X + RTX4090 D，不是目标配置实测。** V5 确实要求 AVX-512，但移植不必依赖它。
- 新手动入口 `Play-Ignition-AVX2-Preview.cmd` → `optimized-play-release-avx2-preview-v1-20261103`。
  EXE **2d98093b…**，PDB **63a0ff32…**；要求 SSE4.1/AVX2/FMA，不要求 AVX-512。
  独立 profile `optimized-avx2-preview-v1` 已复制 V5 存档，双校验及字幕 ON 通过；1×/cap30/窗口化。
  37 中文资源、狮尾快剪黑、10 条视频标签草稿、509 shader + 221 PSO 开局加载均保留。
- `package-optimized-play.ps1` 后续默认 CpuTarget=avx2，要求明确关闭 AVX-512/VBMI/runtime SIMD/inline，
  并提供匹配 EXE 的 ISA 扫描报告；旧 512 包需显式选择。launcher 按 manifest 区分，旧包默认仍是 avx512。
  **发布文案已写入 RELEASE_NOTES.md**：无需 AVX-512、需要 SSE4.1/AVX2/FMA，不能混淆兼容性与性能承诺。
- 两套原生数学 oracle 通过，精确 fixture **446,840,832 lanes** 零差异；链接 EXE 扫描
  **13,158,758** 条指令，无 AVX-512 候选。CLR 隐藏 512 时新包 PrepareOnly 通过、旧 V5 正确拒绝，
  只是启动判断测试，不是 CPU 仿真。五个新旧包 PrepareOnly / 父环境恢复 / 37 资源核验全部通过。
- 六个隐藏原生测试已退出：cap60 平均/最低1秒为 HC **33.4763/31**、SO **58.639/56**、TR **55.6497/38.42**；
  cap30 为 HC **29.6843/28**、SO **29.9719/29**、TR **29.6667/20**。偶发 >50ms 间隔仍存在，未达性能验收。
  TR 一次间隔294.355ms包含 Present261.606ms，prior fence0.021ms，不能全归因于 AVX2 算术。
  如恢复整体优化目标，下一步对同一冻结 EXE 的长 Present 开启既有 HRESULT/statistics 诊断；当前没有新测试在跑。
- 可变 `build-release-probe` **现为 AVX2 配置，512/VBMI/runtime SIMD/inline 均 off**，不要依据旧段落当作 V5。
  各冻结目录、V5 EXE/入口、四个原始 checkpoint、XLSX、资源/字体/cue/730 seed 校验均通过，未自动启动用户窗口。
  权威 `docs/performance/avx2-compatibility-native-provisional-20261103.json` 和 `avx2-compat-preview-release-20261103.json`。
  目标面板此前返回 paused，未被代理恢复/完成；本次只收尾用户新增的硬件兼容性修复。
  完整图像/视频汉化、低配实测、稳帧优化和自主后期通关仍未完成。

## 三类 V5 的 60/120 上限实测已完成（最新优先）

- 同一用户 V5 EXE **50696164…**、1280×720、1×、隐藏窗口，每类每档 30 秒压力；没有 Computer Use。
  数字是**平均 / 最低 1 秒统计值**，不是瞬时最低或 1% low：
  - Trace Route 激烈转向/道具：cap60 **56.94 / 36**，cap120 **57.5333 / 41**。
  - System Override 连续派兵：cap60 **59.9667 / 59**，cap120 **60 / 60**。
  - Hardware Crack 持续激光旋转：cap60 **41.4524 / 38**，cap120 **41.5517 / 38**。
- 六窗均未记录 >50ms 间隔；只代表这些片段，不代表全流程前台稳定。SO 两档各有最多 **18 个移动单位**，
  总实体峰值 59/61；原生时钟与 QPC 读样区间吻合，误差边界约 ±0.6%，没有观察到逻辑加速。
- 设 cap120 没有得到 120fps。frame_clock 的虚拟 VBlank 仍按 16666667ns 推进，未为凑 FPS 改游戏时序；
  外循环也能处理 pending flip，因此不要武断说整个引擎永远硬锁 60。
- 权威 `docs/performance/gameplay-caps-v5-20261103.json`，原始汇总 `artifacts/gameplay-caps-v5-20261103.json`。
  六个新私有 profile 存档未变；原始四个 checkpoint 的 PROFILE/双校验、XLSX、V5 Play EXE 与 37 资源复核通过。
- 所有本批 3 shadow + 4 ABBA + 3 normal + 6 cap 游戏/采样/存档监测协调器均已退出；最后 tr120a 状态 stopped。
  **日常入口仍 V5、1×/cap30**。目标面板本次查询为 paused（不是代理调用 update_goal 所设），不要擅自恢复或标完成。
  后续仍需优化追踪关波动、激光关吞吐，及继续完整图像/视频汉化与自主后期通关。

## SPU 解释器内联缺席检查：未测得性能收益，保持关闭

- SDK **0ea2025**：`PS3RECOMP_SPU_INTERP_ADDRESS_INLINE` 编译默认 off，运行还需
  `SPU_INTERP_ADDRESS_INLINE=1` 与原 `SPU_LOOKUP_ADDRESS_FILTER=1/shadow`。
  在解释器原重入点直接检查同一地址位图，保留注册 acquire 发布、4 个 pending-residency 检查、
  image/stop/step-hook 顺序和未知/未对齐地址回退；编译有项目 lookup hook 时整个 view 禁用。
- 实际 Windows object 验证过滤 helper 已内联，view getter 只有 1 处重定位；不改变 guest 状态/速度/画面节奏。
  影子模式仍走原 resolver。离线 **573** 项（15 轮各 393272 registry 检查 + 558 handoff）通过，
  新 parser 接受 3 个有效并拒绝 5 个损坏/不足配置；四个旧入口 PrepareOnly 清除新开关并恢复父环境。
- 冻结 `build-release-inline-address-profile-20261103`：EXE **220b3cbc…**，PDB **c7b22c1d…**，
  身份 `artifacts/spu-inline-address-frozen-build-20261103.json`。
  三类 hc30p / so30n / tr30n 影子模式原生时钟/旋转/派兵/转向道具/暂停校验通过，
  保守下限 **5,027,921,920** 个 inline 候选经原 resolver 检查，未见 mismatch。
- **未晋升**。同一个冻结 EXE 已完成 cap60 hc60q(off)/r(on)/s(on)/t(off) ABBA：
  关闭均值 **39.502**，开启 **38.7065**，两组 >50ms 均 0；本轮没有收益，不把约 -2% 小样本差异当因果回退。
  cap30 hc30q / so30o / tr30o 均值均 30，最低分别 29/30/30，>50ms 均 0。没有新证据或具体修改就不重跑这套实验。
  当时 `build-release-probe` 的实验编译开关缓存为 on；此后 AVX2 兼容性构建已显式关闭 inline，
  当前配置见顶部。不可覆盖各冻结目录或拿实验 EXE 替换用户 V5。
- 权威 `docs/performance/spu-inline-address-native-provisional-20261103.json`；
  分析器 `scripts/analyze-spu-inline-address.py`；7 轮 Present 分析已过，采样结果/统计均 S_OK，查询最大 0.008ms。
  没复现旧长 Present，不声称旧问题已经修复。

## SO 按键与暂停采样已落盘，尚无自主胜利（最新优先）

- 新增 `probe-system-override-controls.ps1` 和固定冻结 EXE 的 `fixtures/so-controls-cohort-20261103.ps1`。
  6 个独立隐藏 profile 完成 28 项按钮/左右摇杆观察；暂停前后原生时钟、数量及抽样单位位置一致。
  Cross/Circle 后分别读到 slot3 原生 vtable **2739C0 / 273A00**，不通过净数量或未知字段猜生成结果。
- 两肩键、扳机、方向键与左右摇杆没有改变本次检查的 raw root+4DC；**这不能证明该字段就是入口选择，
  也不能据此认定这些按键无效**。后续应读实际控制对象/入口对象布局。
- `inspect-probe-system-override.ps1 -StaticEntities` 只读 28 个静态对象的 **32 字节共同前缀**及地图字节候选。
  早期 f 批次 0xC0 原始窗口可能含相邻堆对象，禁止把静态对象 +40/+66/+67/+A8/+B0 当 owner/类型/血量。
  g 批次已验证收窄后的读取；前缀可见类别 0/1/2 各 1/2/25 个对象。
- c 批次 600 份 PAD 报告未耗尽，松键确认撞上脚本 15 秒 admission 截止；同期 DISPLAY 持续 30，
  **属于输入驱动超时证据，不是游戏卡死**。改为 60 报告后四个面键的配对暂停观察通过。
- e 批次同时 Cross+Circle 短按 **232 次 / 121.334 秒**，没有 Comic1_3 跳转、没有新存档；
  不重复这套盲策略。所有 7 个游戏/监测协调器均结束，用户窗口未操作。
- 权威 `docs/saves/system-override-controls-20261103.json`；4 个原始存档成员 SHA 与双校验、
  已交付 XLSX **375873B / 5dbebe12…**、V5 EXE **50696164…** 六项保护核对通过。
  未替换正式入口，没有本轮 FPS 提升结论，完整图像/视频汉化和自主后期通关仍在推进。

## Present返回/统计诊断已验收，旧长帧本轮未复现（最新优先）

- SDK **c25349b / 2f1df86** 新增默认off `D3D12_PRESENT_STATS=1`，只在原Present前后取QPC，
  返回后采`GetLastPresentCount/GetFrameStatistics`及自有窗口状态。记录S_OK/遮挡/其它成功/失败四类累计计数。
  每秒、状态变化、Present>=10ms或尝试间隔>=50ms输出详细记录；查询耗时单独计。
- 不加DwmFlush/GPU工作/fence/等待/重试/跳帧，不改交换链/vsync/tearing；失败getter输出显式invalid，
  不拿未初始化值或0当有效结果。帧统计可能滞后/不可用，不通过两个独立计数相减捏造queue depth。
- 原生C oracle **74项**：默认off不查询、不额外Present、分类守恒、查询限频、失败写脏数据仍invalid通过；
  analyzer读真实oracle输出并拒绝4种损坏记录。scripts/test-d3d12-present-diagnostics.ps1与analyze-probe-present.py。
- v2冻结EXE **2aba41d10643ccb79a4407fe576795711fa3ed64252f0477388706eea0e06aba**，
  `build-release-present-diagnostics-v2-profile-20261103`，身份artifacts/present-diagnostics-frozen-build-v2-20261103.json。
  第一版98957d…只用于格式类型修订前冻结，实际native用v2。
- hc30m默认off：无任何新diag记录。hc60p开启30秒 **39.1247/低37/无>50ms**，
  hc30n/so30m/tr30m开启三类压力均 **30/低30/无>50ms**，旋转/派兵/转向道具与前后暂停校验通过。
  各inner summary段S_OK分别1113/888/892/860，遮挡/其它成功/失败均0；不是全30秒精确计数。
- 初次FrameStatistics=DISJOINT，之后成功并有正SyncQPC；四测量窗内sampled统计均S_OK，查询最大 **0.014ms**。
  **没有复现旧157～190ms Present/256ms长帧，不声称其已修复，也未晋升诊断EXE。**
  日志本身开销未单独量，只有选中隐藏窗口/关卡证据；不作前台scan-out或全游戏稳帧证明。
- 权威 `docs/performance/present-diagnostics-native-provisional-20261103.json`，含5轮/default-off、源码/EXE散列、
  原始计数与Microsoft主文档。V5仍50696164…；四入口PrepareOnly都清除诊断继承且恢复父环境，37资源不变。
- 本轮所有5个native/采样/构建exec均terminal。下一步派兵关按键/生成点/方向的只读状态验证，
  避免重复20261102两轮无native胜利的盲混派/固定cycler-corruptor波次。
  初步静态定位SO vtable2725d8的update91178、控制处理90398/90ba8；只作为导航，尚不把未知字段硬命名。
  源TEXT确认病毒消耗并恢复能量、可以更改释放方向、power spike需按住；按钮PUA需实际对照。
  汉化全量图像/视频、后期自主胜利与长时前台验收仍未完成，目标active。

## V5：SPU地址缺席过滤已验证并接入预览（最新优先）

- **当前入口V5**：`Play-Ignition-Shader-Preview.cmd` → `optimized-play-release-shader-preview-v5-20261103`。
  EXE **506961642dbb6e84de850d6d13a3f1a789a6d0cbba9a430d2d46b0c747d6b00c**，
  SDK实现 **9365b7e**；测试驱动后续 **32770f7 / 8d6f750**。旧V4/V3/两个旧正式入口均保留。
  独立profile `optimized-shader-preview-v5`，1×/cap30/窗口化，14份保护检查通过；未自动启动可见窗口。
- SDK默认off **SPU_LOOKUP_ADDRESS_FILTER**，V5 manifest显式1。8KiB位图涵盖所有镜像注册过的对齐LS地址；
  只有全局不存在的地址快速返回NULL。先执行项目hook；匹配的pending resident验证仍走原流程，
  镜像选择/通配符/后注册/非对齐及越界地址仍保持原解析语义。没有替换任何guest指令、解压或数学运算。
- 离线三模式各 **393272检查**，114组真实解释器/重入/嵌套返回/project与step hook通过。
  `tools/ps3recomp/tools/test_spu_address_filter.py --out <新路径>` 可WSL复现117组合；
  新驱动已让预期失败dump写临时目录，旧root spill保留在artifacts/spu-address-filter-oracle-20261103/handoff-fatal-spill-ls.bin。
- 三类k轮shadow逐次和full resolver比较，**保守累计下限7851737088次，零差异**。
  计数按thread记录但日志无tid，使用每进程最大计数作下限，不伪称精确总量；包含boot/setup，shadow FPS不作性能依据。
- 同冻结程序HC cap60 off/on/on/off **37.7693 / 39.8933 / 44.12 / 40.4577**，
  组均39.1135→42.0067（**+7.3969%暂定**），>50ms记录off14/on1。只有每组2次、旧轮有Present停顿，
  不能宣布全游戏可靠提速或长帧已修。三类l轮开启且无shadow，各30秒 **均30/低30/无>50ms**，native运动/暂停检查通过。
- V5保留V4的 **509 shader+221 PSO开局加载、37汉化资源、10视频补充标签**（cue3129f728…）。
  精确V5数据+同字节Probe别名联合验：持有730对象，DANGER源帧529早于旧first540，825字形像素零差异。
  本次加载4.824秒不是固定保证；仍无前台人工目视/全关卡穷尽声称。
- 启动器现在显式保存/恢复新设置的全部5个SPU变量，修复原先“父环境本不存在的变量可能残留”的问题。
  四入口×unset/inherited共8例通过；无启用模式证据的包在写输出前拒绝。
  V5清除VERTEX_PLAN/CHECK/GPU诊断继承；额外顶点预处理、dynamic kernel、负查找缓存、MFC lookup缓存仍off。
- 权威 `docs/performance/spu-address-filter-native-provisional-20261103.json`、
  `docs/performance/shader-video-address-preview-v5-release-20261103.json`；10轮明细在artifacts/spu-address-filter-native-verified-20261103.json。
  所有本轮native/编译/WSL/test/watchers句柄均terminal，交接前再用当前进程确认。
- 新独立image2诊断仍以0x36800页为主、入口36E58；旧文件名audio/edge不证明该代码语义。
  下一步针对Present返回值/实际呈现统计和非Present长帧取证；不要跳帧虚报FPS。
  旧inline kernel已证明没有整体FPS收益，保持off，除非有新证据才重试。
  完整图像/视频汉化、后期TR/SO自主胜利存档和长期前台验收仍未完成，1000万目标保持active。

## V4 合并开局加载与视频逐帧覆盖修正（最新优先）

- **入口已切V4**：`Play-Ignition-Shader-Preview.cmd` → `optimized-play-release-shader-preview-v4-20261103`。
  仍用已验收 **2d435da7…** EXE / SDK **d6950e0**，不是下节实验CPU优化；1×/cap30/窗口化，独立profile
  `optimized-shader-preview-v4` 从V3复制，13份保护检查通过。旧V3/两个旧正式入口/用户原档/XLSX均保留。
- V4同时包含 **509 shader + 221 PSO** 开局加载、37原生汉化资源和10条补充视频标签。
  新cue SHA **3129f728cf6e6e76c7a398ca5493e36f788d1732d6f5d99cfa28435312983c5e**。
  中文仍狮尾快剪黑、英文原字形；不重编码原BIK、不声称已生成中文PKG。
- `audit_movie_boundaries.py` 对10个草稿区间及前后2秒逐帧解码：1853关联、**1769唯一源帧全部OCR**；
  20个区间首末帧与独立`select(n)`解码JPEG逐字节一致，零基源帧号无错位。
  7条有OCR阳性落在旧区间外，`extend_movie_cue_coverage.py`只向外延长区间，总共改 **10字节**，
  字形RGBA/译文/影片身份不变；13项Python回归、158项真实C++解析/选择检查通过。
- **时码仍草稿**：OCR阳性包络不是精确可见边界，不识别不能证明文字不存在。
  两处PSYCHE仍乱码、裁切诊所牌未完整转写；1769帧之外并未逐帧穷尽，不把全量视觉汉化标complete。
- 原生新增区间验证：DANGER在源帧 **524 / 533** 已显示“危险”（旧first540，新518），
  两次各825个不透明字形像素与预期 **零差异**，无新inline图/无前台目视声称。
  第二次用V4精确数据+同字节Probe别名并同时预加载，确认持有730对象；5.166秒是本次耗时，不能保证启动耗时。
  `total=1460/skipped=730`来自对730文件shader/PSO两遍扫描，不表示730个对象失效；实际509+221成功。
- `package-optimized-play.ps1 -FrozenBuildManifest`现在验证旧冻结EXE/PDB/Cache身份并写实际旧source commit，
  避免拿当前SDK提交冒充旧EXE。错误冻结身份/缺字体均在输出前拒绝。
  初次沙箱LOCALAPPDATA字体路径失误的半包保留为`*-v4-incomplete-font-path-20261103`，最终包使用实际Swei路径。
- 权威 `docs/l10n/movie-frame-coverage-20261103.json`、`docs/performance/shader-video-preview-v4-release-20261103.json`；
  PrepareOnly已确认37文件/预加载/视频变量，未自动开启可见窗口。所有本轮Probe/OCR/编译任务均terminal。

## SPU清理锁候选与仍存在的Present长帧（最新优先）

- SDK **3ebacc7**：仅owner已停止执行且coh_listed=0的ctx免注销全局锁；已注册ctx仍加锁等待所有通知完成。
  三处stack job结束路径去掉重复MFC释放，保留注销后的单次释放。审计policy/raw/thread/job生命周期。
- Windows/POSIX一致性各454项、SPU peer78、MFC558、job stack24、drain75通过；
  新并发PPU通知/ctx反复分配注销释放场景另跑 **5轮ASan各454通过**，无悬空访问/泄漏报告。
- 新冻结EXE **ab1e0a0048036072cf47eb20589fd5e796c5007e99f1e2db52bde85dddd7ea61**，
  `build-release-spu-cleanup-profile-20261103`；三个i轮30秒压力均30/低30/无>50ms，native状态/暂停通过。
- HC cap60旧/新/新/旧：**40.2247 / 37.3613 / 40.416 / 34.743**，1×，无暂停采样；
  末轮旧版13个>50ms，最大256.76ms，多次Present157～190ms而匹配当前GPU批次约0.015～0.017ms。
  最大长帧不能由已量的Present/sync解释；没有证明单因果，不能以均值+3.75%宣布优化可靠。
- **CPU实验版尚未晋升试玩入口**；权威`docs/performance/spu-cleanup-native-provisional-20261103.json`。
  下一大热点：旧真实栈82152线程在`spu_0001_at_0023FF80_spu_func_000070EC`下的解释器/可用lift查找。
  先独立诊断entry/owner/LS，再考虑翻译缺口或减少无效lookup；不能跳过resident验证或项目hook。
- 汉化全量图片/视频、后期TR/SO自主获胜与长时前台稳定性仍未完成，1000万目标保持active。

## 顶点按draw预处理：正确性通过，帧率收益未成立（最新优先）

- SDK **89c587f / f09dcb6** 增加默认off `D3D12_VERTEX_PLAN=1`：indexed triangle draw提前整理属性/常量/解码器/频率规则，
  guest数据及IO映射仍逐元素实时解析，其他draw路径未改。`D3D12_VERTEX_PLAN_CHECK=1`逐顶点和原scalar路径按位比较。
- 匹配实际SSE4.1、ffp-contract-off编译选项的离线oracle：normal/NOFREQ共 **768000顶点、49152000分量零差异**，
  覆盖所有格式/大小、mask边界、inline、映射改变、32位溢出和四种舍入。normal微基准1.849～2.268倍仅是读取函数收益。
- 冻结v2 EXE **1340d91fa1f4d15d3cdf585b0bcc52511bca6f124928bab2f034651a5721e061**，
  `build-release-prepared-vertex-cpu-check-profile-20261103`；身份见artifacts/prepared-vertex-frozen-build-v2-20261103.json。
- 三类g轮全量native oracle共 **614608982顶点零差异、fallback=0**（包含启动/布置阶段累计值）。
  g轮HC均29.683/低28.54，SO/TR30/低30，均无>50ms。h轮不运行checker，三类各30秒 **均30/低30/无>50ms**；
  旋镜/派兵/转向道具与前后暂停的native状态校验通过，只是隔离隐藏窗口和所选关卡，未声称全程稳30。
- HC cap60同EXE、1×、无暂停采样，off/on/on/off：**36.273 / 36.4583 / 32.283 / 35.6597 FPS**，
  off均35.9663，on均34.3707；两组各一次>50ms。渲染线程由native tid/window_tid确认，CPU/帧估算18.926→16.569ms（-12.46%），
  但总体FPS **未证明提高**，SPU两个线程仍接近一核。不要当作FPS修复发布，实验选项继续默认off。
- 首版HC e轮checker误读write-combined upload memory，约5FPS且布局输入失败，**未作为成功试验**。
  f09dcb6改为普通CPU缓存内比较后单向写upload；旧AVX2/多复制reference微基准也已淘汰，以v2为准。
- 权威 `docs/performance/prepared-vertex-native-provisional-20261103.json`，十轮明细/身份核验在
  artifacts/prepared-vertex-native-cohort-20261103.json，可用scripts/analyze-prepared-vertex-cohort.py重算。
- 三个现有试玩入口均显式清除VERTEX_PLAN/CHECK继承；PrepareOnly注入两个实验变量验证清除、37汉化文件与父环境恢复通过。
  入口EXE/原档未替换，V3仍是上一节已发布的开局730对象加载版本。本轮所有上述窗口已停止。
- 下一步SPU任务结束清理：当前有候选源码，原子/DMA/任务栈/唤醒五组回归已通过，尚待原生游戏验收；不要提前发布。
  汉化图像/视频全覆盖和后期TR/SO自主获胜仍未完成，1000万目标继续active。

## 完整FP截取修复与原库扩展开局加载（最新优先）

- 本轮实际修复/验证/九轮native证据，目标继续active。SDK **d6950e0** 把FP容量提至8192，
  **只复制完整程序实际字节数**，保存长度供hash/常量/decompile；不按8KB整块复制。
  原库13份4128～4544字节FP现在完整保存；缺END/末尾缺常量拒绝，branch控制字段不再误认CONST。
  guest扫描上限裁到32位地址空间末尾，仍信任解析出的shader地址，不是逐页commit检查器。
- 470份原始去重FP的完整字节/hash/常量均一致，470种截断输入均拒绝；真实4544字节程序与末尾常量保护页通过。
  旧FP decompiler原生87项通过；554份全库D3DCompile通过，和此前完整输入HLSL/DXBC **0差异**。
  `verify-fp-snapshots.py`、`test-fp-snapshots.ps1`；证据artifacts/fp-snapshot-corpus-20261103.json及fp-snapshot-guard-20261103。
- 新冻结 `build-release-fp-snapshot-profile-20261103` EXE **2d435da7f13f6fe8c33c116c736eec7f65ce8018f74821ffb42fd255f769863f**，
  PDB/源码SHA见artifacts/fp-snapshot-frozen-build-20261103.json。SDK d6950e0、root main未改。
  显式选中draw的capture现在能输出selected-fp.ucode.bin，但普通最终帧常draws=0，尚未用匹配FP filter完成live raw验收。
- **原库基础变体已实际变成预加载recipe**：`expand-rtsc-shader-seed.py` 按实际b1布局/完整source+options+compiler key生成。
  475种基础HLSL中167份与已观察recipe和DXBC逐字节一致，新增308份；最终 **509 shader+221已观察PSO=730对象**。
  全509份独立D3DCompile再验证0差异，原生启动约0.83秒且持有730对象。没有猜测生成PSO，也不声称所有draw变体都覆盖。
  `artifacts/rtsc-expanded-seed-20261103`为冻结种子，runtime另目录；超过2048对象/64MB key限制均未触发。
- 三类各30秒b/c/d九轮：b有真栈采样，HC29.9177/低28/一长帧，SO30/低30，TR28.9645/低3.97/三长帧。
  **c暖缓存+仅CPU时间线，d扩展种子+仅CPU时间线：两组三类均均值30，无>50ms**，最低桶29～30。
  所有native阶段/clock/旋转/course/暂停校验通过，九轮没有FP截取拒绝。d作为预览候选的三类证据。
- b的1761.829ms不能称锁等待：17个render快照在NtDelayExecution+0x14/SleepEx+0x91，即frame_clock的Sleep后返回点；
  不能证明是一次持续Sleep。采样器该段报告340.1733/114.433/102.232ms暂停；另168.274ms包含D3DCompile和磁盘写。
  c/d同时去除暂停采样且缓存更完整，**未隔离单一原因**，不宣布其他GPU/Present停顿全修。以后FPS验收优先不用Suspend采样。
- 权威 `docs/performance/fp-snapshot-native-provisional-20261103.json`，含九轮、真实源码/bytecode比较与seed hash。
  普通Play会清除D3D12_GPU_TIMESTAMPS/FRAME_GAP诊断继承。
  cap60 HC同扩展缓存/无暂停采样旧/新单对照 **35.8897→37.1183 FPS**，两轮无>50ms；次数不足，不能宣布可靠性能增益。
  全11个本轮native窗口和全部编译/分析exec已terminal。还没改CPU SPU/顶点路径，勿宣称其已优化。

- **新入口已切V3并PrepareOnly通过**：`Play-Ignition-Shader-Preview.cmd` →
  `optimized-play-release-shader-preview-v3-20261103`，EXE 2d435da7…，source root **0edbdc9** / SDK **d6950e0**。
  `docs/performance/shader-preload-preview-v3-release-20261103.json`是发布身份；独立profile `optimized-shader-preview-v3`，
  从旧shader-preview复制648cb1e…，730种子与Swei字体df140c929…独立复制。未自动启动可见游戏。
  两个旧正式入口PrepareOnly也通过。启动器三个配置均验证37汉化资源/1×/cap30/renderer env。
  package需要Play命名；新建`build-release-fp-snapshot-play-20261103`，Probe→Play字节相同，原冻结3文件未动。
  PDB重命名后llvm-symbolizer仍能独立解析frame_clock。失败且未发布的初始包保留在`*-incomplete-seedkind-20261103`。
  最终种子是 `artifacts/rtsc-expanded-release-seed-v2-20261103`：canonical verified kind且保留原库基础变体coverage，
  早期release-seed目录的默认Observed coverage不适用于新增308份，别拿它作为最终发布来源。
- 下一步继续CPU热点/主机输入轮询及后期自主推进，先区分真正游戏工作与暂停采样的影响；
  当前视频/图像汉化覆盖和完整分支验收仍未完成，目标不complete/blocked。

## GPU批次时间戳、完整同步计时与CPU余量（最新优先）

- 上轮原库提取是progress，本轮也有实际代码/真实GPU/四个native窗口证据；1000万目标仍active，未complete/blocked。
- SDK **0616c7a**：默认off `D3D12_GPU_TIMESTAMPS=1`，主render list前后各一个timestamp，
  仅在现有GPU fence确认完成后Map；不新增提交/Signal/等待，不复用pending查询，不跳过Present。
  `[GPU_BATCH]`保留batchID/提交与采集QPC；`[GPU_TIMING]`是进程累计值（含boot），不是纯测量窗口均值。
  `D3D12_FRAME_GAP_MS`另补所有内部drain与frame-advance的sync/Signal/event-arm/wait耗时，旧prior_fence仍保留旧含义。
- 真实GPU oracle v2复制并核对524288字节、时间戳约0.025632ms、frequency1GHz；默认off/未完成不采集/不复用通过，
  **debug_layer=1、info_queue=1、debug_errors=0**。`scripts/test-d3d12-gpu-timing.ps1`，证据artifacts/gpu-timing-oracle-20261103-v2。
- 新冻结 `build-release-gpu-timing-profile-20261103` EXE **8771c238dbc431bbed966bc297a21d6930e3112346b66ed5cfb00e6a8a2dd2ea**，
  PDB及源码SHA见 `artifacts/gpu-timing-frozen-build-20261103.json`。SDK0616c7a，root源main与F171一致。
- 同冻结+410已知shader/PSO种子、1×、异步三个测试文件通道、CPU时间与真栈：各30秒cap30，
  **HC a29.9853/低29/无>50ms；SO a30/低30/无>50ms；TR a29.968/低29/一次54.964ms**。
  HC旋转、SO原生clock/active/派兵计数、TR转向道具/course与前后暂停校验通过，隔离profile未覆盖原档。
- TR长帧当前GPU batch9347仅 **0.017408ms**，sync6.299ms/Present0.432ms；不能据此解释全部耗时。
  真栈渲染+6.5314ms在fence，+36.4827ms在srv_write_ex；worker同时job/interpreter/coherency执行。
  全窗口渲染线程最大采样暂停11.4379ms；采样本身会影响，未证明单一根因。老1.3秒Present/0.9秒GPU同步仍未解决。
- HC cap60余量试验仍1×，30秒 **均33.4643/低29.56/三次>50ms**；GPU累计最大2.204672ms。
  CPU最热线程约0.97/0.89/0.69核，真栈热点为SPU geometry/interpreter与rsx_fetch_attrib/read_vp_vertex。
  栈次数含等待，不是CPU百分比。与旧37FPS轮环境/采样不同，不能直接宣布性能回退。
- `scripts/analyze-probe-gpu-timing.py` 用冻结EXE身份和native QPC关联，兼容wrapper/scene报告；缺字段保留unknown，
  原reader的CRLF末字段gpu_pending被漏读已修，旧报告不改，analyzer从同QPC原始行回填。TR以*-gpu-analysis-v2为准。
- 权威 `docs/performance/gpu-timing-native-provisional-20261103.json`；TR/HC60的*-unwound-gaps.json存完整真栈。
  全部游戏测试/采样/分析exec已terminal；没有可见新窗口/inline图，正式三个入口/XLSX/汉化资源未改。
- 原库继续有新证据：按实际backend b1布局后，**167/200**已观察HLSL可与原库转译结果逐字节匹配（62VS+105PS）。
  `artifacts/rtsc-observed-source-overlap-20261103.json`，只是现有recipe源字节等同，多raw可共用buffered源，未导入新PSO。
- **下一步优先修一个原库覆盖缺口**：13份原始FP超过当前4096字节snapshot，最大4544，inline常量最多73（小于128容量）。
  `artifacts/rtsc-snapshot-bound-audit-20261103.json`；完整离线编译通过，但当前native采集可能截断，未证明测量场景用了它们。
  先审计FP_SNAPSHOT_BYTES所有读写/keys/边界再扩容并回归；随后优化上述CPU路径，检查不曾注册的job是否可免coherency注销锁，
  必须先证明ctx所有权/生命周期和原子语义。继续扩展真正exact-key预加载，不能把554raw当554完整PSO。

## RPCS3格式借鉴、原库完整提取和554程序原生编译（最新优先）

- 用户问“着色器能从rpcs3抄作业么”；已重新读官方 `rsx_cache.h`、`CgBinaryProgram.h/.cpp`、VKGSRender。
  RPCS3的raw RSX+完整状态、开局分阶段编译、异步编译配解释器均可参考；VK/GL驱动二进制不能直接加载到D3D12。
  **本轮没有复制RPCS3代码**，独立实现其公开Cg格式的本游戏适配；解释器/异步后备尚未实现。
- 新 `scripts/extract-rtsc-shaders.py` 逐条解析三份原始库；保留不透明80/96/112字节外层header，拒绝未知/歧义/越界布局。
  VS49库137条、PS86库798条、PS87库446条，合计1381条；全部逐字节重建原库，三份SHA不变。
  去重为 **84 VP+470 FP=554份原始程序**（Cg完整blob558份，额外元数据可能不同）；文件名数字不是程序条数。
  VP转LE供现有decompiler，FP保留原始guest字节序；Cg输出/深度控制及VP入口slot保留。
- `scripts/build-rtsc-shader-oracle.ps1` 编译实际SDK两个decompiler的离线DLL；
  `scripts/verify-rtsc-shaders.py` 调用它们和System32/d3dcompiler_47.dll：**554/554成功，0指令数差异、0 TODO标记**。
  生成475种不同HLSL/DXBC，均只留隔离artifacts。`test-rtsc-extraction.py` 真实库重建+9种损坏/不支持输入拒绝通过。
- 权威 `docs/performance/rpcs3-rtsc-native-provisional-20261103.json` 包含源码/原库/证据hash和限制；
  详细证据 `artifacts/rtsc-extracted-20261103/manifest.json`、`rtsc-native-compile-20261103/report.json`，oracle构建manifest也已留存。
- **这不是554份完整PSO，也不是554对200的直接覆盖比较**：离线用默认2D纹理/无顶点纹理/branch bits0；
  真实draw的纹理、alpha/blend/depth/MRT/顶点格式等完整状态未恢复，外层header仍不透明，编译成功不证明像素等价。
  新库未灌进正式缓存或启动器；现有预览仍是已验证200 shader+210 PSO开局预加载。没有声称本轮提高FPS。
- 下一步捕获新编译时的raw程序与完整live state，逐字节匹配本库，生成真正兼容backend key的变体/PSO后扩充种子。
  GPU/Present等待仍按下节计划独立追踪。原游戏/存档/37汉化文件/XLSX/三个入口均未改，本轮未启动游戏窗口。
  SDK仍7b5636a未改；1000万目标active，未完成/未blocked。

## 三类真栈覆盖、文件轮询后台化与仍待追踪的GPU等待（最新优先）

- 本轮是明确进展，1000万目标继续active；未complete/blocked。禁止CUA/可见窗口操作/新inline图片仍有效。
- 已把真正StackWalk64/CPU时间采样接到SO与HC；新 `probe-profiling-io.ps1` 选前4繁忙线程，
  补实际Present线程（若有日志）与最早创建线程，包含PPU主线程；在原生暂停校验后启动、恢复后测量，结束严格等helper退出。
  SO g/h/i连续三个30秒30/低30无>50ms，但j仍95.559ms；不能只选通过轮。
- **j根因直接证据**：渲染线程5个快照在截图marker `fopen`（render_frame6787），PPU主线程在
  PAD_FILE admission清空文件的`fopen`（cellPadGetData1022）；均位于ntdll `Nt/ZwCreateFile+0x14`。
  这些是内部测试通道，不等于普通手柄玩法也有相同文件IO；原273ms/174ms事件没有被追认成这一原因。
- SDK新提交 **7b5636a**：`PAD_FILE_ASYNC=1`、`RSX_CAP_ASYNC=1` 默认off，后台worker打开/读取/清空或删除文件，
  游戏线程只peek/ack固定mailbox。保持原文件admission/有效报告次数/空读不消耗/摇杆/无效输入/非0端口语义。
  `host_file_mailbox.h` 有有界join，静态owner storage在未完成IO时保留，避免超时后复用。
- 原生真实cellPad对照：sync/async各 **56个正报告，每个间插200次drain**，按键/摇杆/默认40次/无效轴/端口/ClearBuf一致。
  原主线程fopen **2416→0**，worker17；日志 `artifacts/async-file-pad-oracle-20261102-driver.log`。
  WSL真实旧cellPad九case（drains/default/ports-clear/physical/pressure-sensor/axes/always/other-inputs/no-host）全通过。
- 第一份冻结 **91665861…** 是PAD/截图异步、内存仍在render线程。SO k/m30秒30/低30；
  同程序off轮l均值27.1471/低3.43，HC f异步仍26.4428/低0.74且最长2312.259ms，不能声称全修。
- Root另加默认off `DSIGN_MEM_ASYNC=1`：只读、非原子内存快照放控制worker，默认保留旧render-poll位置。
  最新冻结 **f1710ff33933d4e1492e86dc8364b82639c4f97fb17bef094cac06083356077b**，
  PDB **e6ba99d2c336d751fc3a0f17f3b28fb81dbf1491af8cb4f32314542ea95f7171**；SDK7b5636a，main SHA c8a8dca3…。
  `build-release-async-debug-memory-profile-20261102` / `artifacts/async-debug-memory-frozen-build-20261102.json`。
  fixture `-AsyncFileControls` 现在同时设置三开关（旧916程序不支持第三个，旧轮记录按当时有效配置解释）。
- 最新HC g / SO n / TR u **各30秒均值30/最低桶30、无>50ms**，各4真栈线程+全线程CPU；
  有真实激烈输入/派兵峰17/转镜、原生暂停和阶段校验，存档不变。只是三个短窗口，**不是全游戏稳定性验收**。
  普通Play入口/已冻结预览FDC5未换成这一调试程序；XLSX/汉化资源也未动。
- **另一类真实长等待仍未解决**：SO l1299.697ms里Present本身1266.252ms，78真栈在
  `NtGdiDdDDIPresent+0x14`；905.123ms事件57快照在GPU同步API（wait_for_gpu_impl1608附近），
  218.643ms又有USER32/uxtheme。旧`prior_fence_ms`仅部分边界，不能据0.018ms排除内部GPU等待。
  不要把全体停顿归因文件或着色器。隐藏swapchain的合成/驱动/宿主活动影响尚未分离，前台人工验收未有。
- 权威 `docs/performance/diagnostic-file-waits-native-provisional-20261102.json` 包含12轮和15个渲染长帧的真栈摘要；
  生成脚本 `artifacts/summarize-diagnostic-file-waits-20261102.py`（不提交大artifacts）。j/l/k/m/HCg/SOn/TRu完整unwound文件均在artifacts。
- 下一步先补全内部GPU同步耗时计数（别只测Present后的fence），配QPC绑定的GPU状态采样分析长等待；不修改OS驱动/全局设置，
  不用跳过Present来虚报稳定帧率。随后继续.rtsc/RSX原始shader提取，以及全量图像/视频文本与后期关卡自主通关。
  一次只读GPU快照为RTX4090 D/617.14/18%/10164MiB已用（49140MiB总量），仅当时全局值，不是长帧时的因果证据。

## 真正开局预加载、启动器空变量与速度热键卡顿（最新，优先于旧节）

- **1000万目标仍active，远未完成，不要complete/blocked。** 用户追加问RPCS3能否借鉴，已读官方
  `rsx_cache.h`/VK后端：有raw `.vp/.fp`与完整pipeline metadata，能探索转译/参考分阶段预编译；
  Vulkan/OpenGL二进制不能直接当D3D12缓存。本地未找到填充的RPCS3 raw缓存；发现游戏自带三份`.rtsc`，
  容器尚未解析，文件名49/86/87不代表已证明的数量。研究 `docs/performance/rpcs3-shader-reference-20261102.json`。
- SDK **a3b166e**：真正开局枚举已知recipe，先加载/必要时重编译shader，再预创建完整PSO并持有引用，
  游玩按完整key直接返回内存对象。进度窗口可泵消息/关闭，中文用私有Swei字体，GetTextFace已验证；
  隐藏测试未做前台人工视觉验收。默认off，`D3D12_DISK_CACHE`+`D3D12_SHADER_PRELOAD=1`显式启用。
- v2稳定key包含实际编译器DLL身份、完整HLSL/选项与所有PSO状态/根签名，兼容v1recipe。
  早期`&D3DCompile`拿到了EXE导入跳板，错误把EXE当编译器；已改GetProcAddress解析实际DLL。
  编译器不同时在开局重编译HLSL并把旧PSO的字节码映射到新字节码；驱动拒绝blob则重建。
  原生测试v8覆盖预加载RAM命中、模拟编译器变化、取消、错误根签名、损坏/截断、默认off等通过。
- 当前真实编译器为System32/d3dcompiler_47.dll，signature **5ab47c8c7044dd010000000000404700**。
  干净种子 `artifacts/shader-preload-current-seed-20261102` 为 **200 shader+210 PSO**；
  新200 shader原生重新编译0差异，oracle `artifacts/shader-preload-real-compiler-oracle-20261102.json`。
- 预加载冻结v3 **d9c0221d…** / PDB **02dca2cb…**：TR q29.95/低28、仍104.069ms；SO e30/低30无长帧；
  HC d29.928/低28、仍90.041ms。已知guest shader/PSO无新创建，不能据此排除其他编译路径或OS因素。
- **重要新根因证据**：r轮捕捉366.619ms，渲染线程连续23个真实栈停在
  `GetAsyncKeyState→poll_guest_speed`。但r同时受到下面的空变量问题影响（FP被关闭、PSO0、调试输出暴增），
  **整轮渲染/FPS验收无效**；仅保留这次键盘API阻塞的栈证据，别当正确游玩的帧率对照。
- **启动器真实缺陷已修**：PowerShell传`$null`到SetEnvironmentVariable时在本环境生成空字符串变量。
  Native `getenv("FP_OFF")`等按存在即启用，导致FP_OFF/VP_DUMP等被无意开启，旧PrepareOnly的`-not value`检查漏报。
  新 `Set-NativeProcessEnvironment` 明确Remove-Item删除、保留真正空字符串；Play/Probe/AB/replay恢复全部使用它。
  `test-native-environment.ps1`复现旧缺陷，四个原生getenv测试通过；修后PrepareOnly回到FP_OFF/VP_DUMP/FP_FORCE都真正不存在。
  Probe另记录实际存在的renderer变量；压力fixture拒绝关键override（包括空值）。
  r生成的32个新BMP/DDS已移到`artifacts/tr-stress-30-r-invalid-environment-spill-20261102`，保留原有未跟踪vp_dump文件、不提交。
- Root `main.cpp` 新速度控制worker承接100ms文件IO和仅前台F6/F7轮询；渲染/FIFO线程只读Interlocked mailbox。
  隐藏/NoHost/NoKeyboard场景不读桌面键盘。新冻结 **fdc5eeb5195a8e9ba30b269afe0983bfc6497e5eacec0a0c9a9b5c225d114637**，
  PDB **9758a82345c701f4238ced8af67f98413ced8da4670d8aea3040c13294a77f08**。
  TR s40秒 **30/低30、无>50ms**，116shader/133PSO全RAM命中；日志确认hotkeys=disabled。
  但SO f29.2633/低20出现273.028ms等，**仍有别的卡顿，不能声称稳定性全修复**。HC e20秒30/低30、无>50ms，93shader/108PSO全RAM。
- 预览入口 `Play-Ignition-Shader-Preview.cmd` 指向已冻结并PrepareOnly验证的
  `optimized-play-release-shader-preview-v2-20261102`；EXE FDC5、PDB9758，source_root **bd5623e** / SDK **a3b166e**。
  `docs/performance/shader-preload-preview-v2-release-20261102.json` 是最终发布证据，
  `speed-control-worker-native-provisional-20261102.json` 是三类游玩证据。V1初始包保留为历史，source_sdk_commit指向预提交，别作为最终权威。
  独立`optimized-shader-preview`档，来源optimized-play/648cb1e…；410种子复制到自己的shader-cache，字体Swei SHA df140c929…。
  两个原正式入口及新预览PrepareOnly都通过；随后原生getenv确认FP_OFF/VP_OFF/FP_FORCE/VP_DUMP/隐藏/NoHost都不存在。
  `artifacts/shader-preview-protected-check-20261102.json`核验六个保护hash：旧dbad/9929EXE、375873B XLSX及三个648cb1e…profile未变。
  正式dbad/9929两个旧入口、XLSX和用户三次原始通关档仍保留。未自动开启任何可见游戏窗口。
- 本轮全部已知测试session均已退出；早期失败fixture保留，最终v8及三类FDC5 cohort完成，无遗留测试会话。
  下一轮优先给SO大量派兵加同等真实栈/CPU长帧对齐，追273ms剩余停顿；再探索.rtsc/RPCS3原始缓存导入。
  汉化本轮未改，完整图像/视频和全分支人工验收仍未完成；勿因新预加载已可用就complete目标。

## 1000万新预算、着色器缓存与开局加载（最新优先）

- 用户明确重设 **1000万 token**。已新建 active 目标，仍包含三类小游戏稳定性和完整汉化，未完成/未blocked。
  最新追加：把已采集的着色器/管线变成开局“加载着色器”环节；正在实现真正预创建与持有对象，不能拿首次使用时读磁盘冒充开局加载。
- 新冻结 `build-release-disk-cache-profile-20261102`：EXE **4f4a7fb613e15f959aee098beace85f9b06bf288c5cc1d765d15a3f23341e923**，
  PDB **7d7f72e73b8cfe49528698830ee32b1afb0a3aec520091a25e9c726dcc8ddbae**。
  SDK `D3D12_DISK_CACHE` 默认关闭；指定已存在绝对目录才启用。缓存完整HLSL/编译选项和完整PSO状态/根签名字节，
  文件名hash之外还逐字节核对完整key，限制长度、检测损坏、原子发布；驱动拒绝PSO缓存时回退普通创建。
  目前只是首次用到时读取，**尚无开局预加载UI**。正式两个Play入口、EXE、存档与汉化XLSX未切换。
- 新 `probe_stack_sampler.cpp` 是真正StackWalk64回溯：仅短暂停线程来复制context/最多64KB栈，恢复后再回溯，
  除所复制的栈外只准读取模块映像，最多64帧；自测让被采样线程退出后仍恢复三层fixture调用链。
  TR i/j两次独立窗口的四次>50ms长帧，实际渲染线程栈都出现 **vp_get_vs→D3DCompile** 和 **vp_get_fp_pso→驱动编译**。
  这是这四次的直接线索，不能据此解释此前174.526ms长帧。
- 热缓存TR l：116 shader hit、0 compile，133 PSO hit、0普通PSO，仍出现 **104.537ms** 停顿、最低27桶；
  随后热缓存n（4线程真回溯）均值29.99/低29.53、无>50ms。**未证明所有停顿解决，不能只选n报喜**。
  同一新冻结程序off轮m为29.97725/低29.53、两次50～52ms；cold轮k两次约56ms。
- 三类缓存累计 **200份着色器**，独立离线原生D3DCompile重编译逐字节对比 **0差异**；另210份驱动PSO。
  SO首次新场景缓存c均值29.884/低27.16，随后热d **30/低30、无>50ms**；
  HC首次b29.909/低29，热c **30/低30、无>50ms**。均真实内部PAD压力/原生阶段和暂停校验、独立档不变，仍非前台人工验收。
- 原生缓存测试cold/warm/驱动拒绝后回退/warm复验/默认关闭/目录不存在六种通过；
  两个测试shader与原生编译逐字节一致，16种状态变动、根签名/指针重定位/损坏/截断/完整key保护通过。
  初版测试的corrupt分支错误期望shader重编译（实际应命中）导致assert，已修正测试，失败日志保留，不是运行时缓存错误。
- 权威 `docs/performance/shader-cache-native-provisional-20261102.json`；native test v3、
  `artifacts/d3d12-cache-all-three-native-shader-oracle-20261102.json`；i/j/n真栈对齐文件均在artifacts。
  `scripts/analyze-probe-stack-gaps.py`/`verify-d3d12-shader-cache.py` 可复现分析。
- 下一步：开局枚举已知完整recipe、验证编译器/设备/根签名及完整状态，再预创建并持有原生shader/PSO，
  游玩时直接取已创建对象；显示可响应的窗口化进度。新场景首遇仍需补录，不能声称200份已覆盖全游戏。
  当前v1 key包含构建时间；若改为长期稳定key/兼容旧recipe，必须仍核对完整HLSL/所有PSO状态和编译器身份，不能盲复用。

## 后续稳定性诊断与缓存试验（本节优先，仍未解决长停顿）

- 用户要求继续优化稳定性；本轮有原生诊断、运行时改动与真实测试进展，目标未完成、未标blocked。
  禁止Computer Use/新inline图片；继续只用隔离PAD与存档，正式入口、XLSX和用户进度未改。
- SDK新提交 **7463cf0**：默认关闭的 `SPU_DISPATCH_NEGATIVE_CACHE=1` 可缓存NULL查找，
  使用原有完整context/registry/residency标记。必须先经过完整resolver验证pending代码，
  后续DMA递增residency并重新验证。Linux真实thread-start/解释器/驻留回归五配置各172项通过。
  `D3D12_FRAME_GAP_MS=50` 另可记录成功Present调用间隔和当前pacer/Present、上次栅栏/标题耗时；
  是诊断边界，不是GPU扫描输出时间。默认关闭，未改变游戏逻辑或生产默认。
- 新冻结Probe **942df59cb4448a3596ad7632e8cf2891a5ebf4169b831a0a0b4dbbb7cc78ec6a**，
  `build-release-negative-dispatch-profile-20261102`，PDB **47585fbc…**；与A856的记录构建选项无差异。
  所有本轮记录仍1×/1280×720/mode180/FP1/decoder-cache1，新增开关均在session.flags记录。
- **已捕捉真实174.526ms长帧**：`tr-stress-30-f-20261102-measurement`，40秒窗口course54→315、phase0，
  均值29.87775/最低桶26；最长间隔当前pace0、Present0.323ms、prior fence0.046ms、title0ms，
  render/window线程均720。不是据日志直接宣称GPU、pacer或标题栏导致。
  该间隔CPU查询显示线程720约0.327核、忙线程36264约0.694核；100ms状态快照出现DelayExecution。
  **尚未得到完整阻塞栈/根因，未声称修复。**
- NULL-cache-on的TR40秒g轮均值29.9645/最低29、最长53.920ms；但随后cache-off的h轮
  （带三线程指令采样）也均值29.964/最低29、最长58.757ms，所以不能把差异归因缓存。
  h采样覆盖了真实Present线程，长帧附近单次暂停约0.06～0.11ms；栈首可见vsnprintf、
  SPU线程spu_lookup_memoized/xe_cxflt等，另一线程jc_signal_done。
  external_caller是启发式地址、**不是完整unwind**，不要据此断言jc_signal_done就是根因。
- HC60旋转同冻结程序首对照：NULL cache off **32.173FPS/低28/2.9194核**，on **33.5435/低31/2.8729核**；
  最高间隔71.744→88.461ms，未证明稳定性改善。SO大量派兵cache-on为29.9765/低29.53、峰值17单位，原档未变。
- 另查到已有默认off的 `SPU_MFC_LOOKUP_CACHE`，修复原测试driver漏链guest_clock后，
  实际Linux守护页/生命周期/迁移/多owner DMA测试三模式各100683项通过，十万次查找锁数100000→0。
  但HC60第一次on35.063FPS、随后off重放36.6435FPS高于on；**收益不可靠，仍保持默认off**。
  不要把微基准锁数降低直接当作游戏提速或已消除长帧。
- 新 `sample-probe-cpu.ps1` + `probe_process_cpu_sampler.cs` 单进程查询所有线程GetThreadTimes，
  无Suspend/Context/ReadProcessMemory；40～43线程查询均0失败。可用QPC与native FRAME_GAP对齐，
  ThreadState/WaitReason是约100ms更新的快照，不是每5ms独立状态。
  原指令sampler可到60秒、CSV新增suspend_ticks；分析器区分CPU-only与暂停采样，5个分析测试通过。
- 受限环境CIM不可用，Probe默认改为run-port直接持有子进程、写PID/EXE SHA/launcher manifest，
  stdout/stderr原始字节异步写文件；常规交互run-port分支未改。`LegacyLogPipeline`可用Toolhelp核验父PID做对照。
  raw与旧pipeline均有20秒无低谷的结果，不能证明旧管道导致卡顿。早期raw4KB缓冲pilot c导致多条DISPLAY
  同时到达，拒绝CPU分桶对齐；已改为无托管缓冲的async FileStream。b为CIM启动失败，保留失败资料。
- `scripts/fixtures/gameplay-stress-cohort-20261102.ps1` 可选新Executable/NegativeCache/MfcLookupCache、
  FrameGapMs、CpuTimeline、InstructionSamples、Seconds（TR至40秒）与TargetCourse。
  下一轮可用新profile如 `tr-stress-30-i-20261102`，`-Seconds 40 -TargetCourse 50 -CpuTimeline -InstructionSamples`
  配942冻结程序/FrameGapMs50，争取捕捉>100ms等待的完整线索；别重用旧profile或误操作正常Play。
  也可先记录CPU拓扑/负载与单CCD亲和性对照来排除主机调度波动；不能未经验证强推缓存。
- 权威汇总 `docs/performance/stability-cache-diagnostics-provisional-20261102.json`，包含十个新原生cohort、
  两个无效pilot、860项回归及MFC守护页日志。上一轮fixture证据注明git_revision=ad648aa以便旧版本复现。
  本轮未动37中文资源、375873B XLSX（5dbebe…）、dbad/9929正式EXE及两个648cb1e…正式存档。

## 三类小游戏压力帧率与缓存对照（本节优先）

- 用户明确要求测实际激烈操作：TR连续大幅转向并使用道具、SO大量派兵、HC连续旋转反射器。
  六个新隔离原生游玩窗口均为1280×720、1×、约20秒；冻结Probe **A856…** / PDB **CA6529…**，
  mode180/FP1/vsync0，**实验中decode-cache1**。正常入口/EXE/profile没有切换到这个实验配置。
- DISPLAY统计段速率算术均值 / 最低统计段：

  | 场景 | cap30 | cap60 |
  | --- | --- | --- |
  | Trace Route 激烈转向/道具 | **29.278 / 17** | **53.311 / 21** |
  | System Override 大量派兵 | **29.8765 / 29** | **59.55 / 58** |
  | Hardware Crack 连续转镜 | **29.8755 / 29** | **37.361 / 33** |

  这些最低值不是单帧耗时/1%low；不能据20秒窗口声称全程稳定。
- TR两轮首尾均phase0，course约163→299、167→295；左右极限转向54/73次，
  boost/firewall库存均[2,2]→[0,0]。**短停顿仍未修复**。cap30低谷17的日志附近0新增PSO MISS，
  outside recording有0.72秒的20-batch报告，GPUwait约0.01秒；PACE最大overshoot仅0.579ms。
  不能直接归因着色器、GPU、pacer或某条SPU指令；下一步需把真实掉帧与线程CPU/等待对齐。
- SO两轮持续四个按键轮换，控制约24秒（107/116次输入，含测量尾段），原生slot3单位峰值均17，
  含其他类别的总单位峰值58；不要把58都叫派兵。30帧轮防御列表25→18，确有战斗与单位销毁。
  world_state130=1/root_phase478=6及原生时钟运行/暂停均验证，原生存档仍272fce0e…。
- HC实际搭6镜、37格占用、故意少最后一镜；连续Cross转动所选原生镜子，54/56次输入，
  角度记录覆盖约38°到135°，四只自动反射器运行/暂停也核验。收尾回到原始计划，原档仍648cb1e…。
  cap60早期pilot因恢复镜子时未等角度插值完成被拒，加入700ms等待后的独立重放60-b通过；
  **最终表不用那个失败pilot**。当前60帧压力性能瓶颈是HC，TR另外有明显短时掉帧。
- 新 `stress-probe-input.ps1` / `probe-stress-io.ps1` 是唯一隔离PAD写入者，测量期间持续输入，
  结束并确认控制器退出后才暂停；HC读回角度，SO读回单位计数，TR核对道具库存与阶段。
  `profile-probe-trace-route.ps1` 新增StressInput/SkipThreadSamples；本次六窗都未用SuspendThread采样。
  可复现入口：`scripts/fixtures/gameplay-stress-cohort-20261102.ps1`，须用PowerShell7从根目录、选新的私有profile运行；
  例 `-Case TraceRoute -Profile tr-stress-30-b-20261102 -MaxFps 30`。正常Play出现时拒绝/停止自己的测试。
- 另外补完decode-cache的SO/HC off→on→off CPU对照：SO **1.2481→1.0824→1.2182核**，
  on比两次off均值低12.22%，off漂移2.40%；HC **2.6080→2.4131→2.4676核**，
  表面低4.91%，但off自身漂移5.38%、原生装饰不确定，**不能把HC降幅全部归因缓存**。
  三轮均约30帧；与前节TR的6.02% CPU对照共同保留，未修改SDK/生产默认值。
- 原版参考视频ffprobe为1920×1080 H264、30000/1001，但录像帧率不能证明原机目标/全程稳30。
  30是移植入口当前上限，不是已证明的原版硬上限。额外SO cap60连续计时检查：
  原生23.5163秒对应QPC范围23.2866～23.7548秒，速率约0.990～1.010；只证明此SO窗口无倍速，
  **不等于三类60帧时序和整关已验收**。
- 权威汇总：`docs/performance/three-minigame-stress-fps-provisional-20261102.json`，
  另有`hardware-crack-native-decode-cache-provisional-20261102.json`、
  `system-override-native-decode-cache-provisional-20261102.json`。保留失败pilot、原生最终帧与SHA。
  全部自己的Probe、PAD helper及存档watcher均结束；无Computer Use、无新增inline图片、无新通关声称。
  正式两个profile仍648cb1e…；V2/视频预览EXE仍dbad…/9929…；XLSX仍375873B/5dbebe…。

## 后续 Trace Route 原生状态、掉帧采样与解码缓存对照（本节优先）

- 本轮未改正常试玩入口/EXE、XLSX、37中文资源，也未新增通关；SDK仍d62068d。
  从上一轮HC新档 **86da5962…** 建独立TR副本，实际进入 `hack_1_4.hack`。
- **仍有未解决的短停顿**：`artifacts/tr-later-validated-playing-20261102.json` 的19个DISPLAY桶
  速率算术均值25.6211，最低5.16；该最低桶实际约1.94秒，不是精确1秒。
  匹配PACE计数估计完整报告区间时间平均约24.53 FPS，覆盖不严格等于测量边缘20秒。
  原生course **165.0316→300.4435**、首尾phase0；低谷0新增PSO MISS，录制外时间1.19/2.02/1.00秒，
  GPUwait只占一部分。**原因未证明，没有声称修复**。后续受控采样没有复现此低谷。
- 新 `inspect-probe-trace-route.ps1` 每次从原生manager链重新定位，不复用旧帧地址。
  TR root vtable2726F8、world=root+440、十个Trace指针world+7AB4；
  2729B8与中途可出现的2728C8共用9C298/9C5B4基类。+424纵向、+428横向、+4DC=1本机控制，
  +4E0记录原生阶段；库存原生读取器A688C访问+CD8..D10。
  world+71F0 **不能当暂停/玩法验收标志**，坐标快照也非原子快照。
  早期名为racer-candidate的raw文件实际是world+7204的赛道物体，别拿它当玩家数据；
  `.hack` 的可变结构还未完整解析，物体type也未按英文字符串表顺序确认。
- 新 `profile-probe-trace-route.ps1` 链接启动后应立即调用；它等待实际course160，
  核验phase0并暂停，比较原生坐标至少0.4秒不动，再确认恢复后实际移动。
  只有首尾仍phase0的窗口才纳入游戏性能。**不能只凭Stage Gameplay或PauseAtTarget断言已游玩/暂停**。
  开场有效course可为 **-16**；已过目标或结算phase2应拒绝。
  两个早期pilot分别采到了结算状态、被负坐标边界误拒，均保留且不作性能证据。
- `sample-probe-thread.ps1` / C# sampler 新增ready sidecar、QPC时间线与GetThreadTimes累计CPU，
  原RVA/heuristic-caller文件保留；CPU来自kernel+user的100ns计数差，**不是指令样本百分比**。
  `measure-probe-scene.ps1` 同时记公共QPC起点。新 `analyze-thread-timeline.py` 对齐，
  12份真实线程时间线CPU计数均成功，和独立ProcessThread窗口差<0.035核；4个分析器测试通过。
- 同一冻结 **A856 Probe/PDB CA6529…**、原档86da…、1×cap30/mode180/FP1：
  正常行驶窗口 **29.95 FPS**；Circle+Square后库存[2,2]→[1,1]，窗口 **29.9765 FPS**。
  两窗均是实际course约160后的运行阶段，只是隐藏最终backbuffer/诊断采样，前台验收仍pending。
- CPU热点已绑定正确PDB：主忙线程为spu_step、spu_decode1、spu_lifted_lookup、spu__fma_any；
  次忙线程有workload_content_hash和几何8770，渲染线程有rsx_fetch_attrib。
- **解码缓存off→on→off实测**，三个20秒窗口FPS **29.95→30.0→30.0**，
  整进程平均CPU **1.8217→1.7120→1.8216核**，on比两次off均值低 **6.02%**。
  最忙线程 **0.8556→0.8028→0.8600核**。仅隔离进程设SPU_INTERP_DECODE_CACHE=1，
  **没有修改用户默认配置**；需补另外两类小游戏及更长窗口，不能外推成全面提速或消除掉帧。
  Linux实际解码/缓存1000万比较（两worker、代码替换、PC冲突）与两种模式的interpreter handoff均通过。
- 新 `play-probe-trace-route.ps1` 是有时限的中心线/库存加速试验，按PAD报告数控制短脉冲。
  一次47.891秒/50观察到了course637.2604、原生phase2，没有PROFILE变化或胜利确认；
  **不能称自动驾驶已通关**。长Reports120不能被HoldMilliseconds提前打断，别再用它精细转向。
- 权威汇总 **docs/performance/trace-route-later-timed-provisional-20261102.json**，包含采样、时间线SHA、
  CPU对照和无效pilot。所有自己的Probe/采样helper/watchers已结束，无Computer Use或新inline图片。
  两正式profile仍648cb1e…；正式V2/视频预览EXE仍dbad…/9929…；XLSX仍375873B/5dbebe…。
- 下一步：先补decode1在SO/HC真实玩法的CPU/正确性验证；再考虑是否用于独立实验入口。
  分派缓存只保存非NULL结果也是热点，但 **不能直接缓存所有NULL**：full resolver会校验pending
  resident_code字节，失败返回NULL有后续重验语义，必须保留这些副作用并做shadow/失效测试。
  更完善的TR避障、原生新通关、原短停顿、视频逐帧/图片汉化与前台长期验收仍未完成，目标active。

## 接线小游戏自主过关、复现与新存档（本节优先）

- 隔离 profile `hc-fourth-autoplay-20261102` 从第三关原档恢复，正常v5 HDD、A856 Probe，
  **内部 PAD_FILE 七个反射器实际接通 `hack_1_5.crack`**；无 guest 写入、胜利标记修改或影片替换。
  原生写 PROFILE.DAT 并切换到 `softwarehack/hack_1_4.hack`。
- 第一份新备份 `artifacts/save-checkpoints/hc-fourth-autoplay-20261102-autosave-20261102-144354-017476.zip`，
  zip SHA **9afce9ffd819fa0ca23432c24fb60e47553e28833b3e7a1d2599ffddc666cd17**，
  PROFILE SHA **d927bd5524e19a07fa9dff19c14587da3a69ad00991cc0ecb8c776c108e6b4f8**。
- 再从不变的第三关快照建立 `hc-fourth-replay-20261102`，完整计划 **26.605秒/29输入**，
  七处光标、type2及当前角度全部原生读取确认；稍后再次原生存档并切换同一TR关卡。
  新zip `hc-fourth-replay-20261102-autosave-20261102-145302-037854.zip`，
  SHA **4bcd5b732e5f4aa6901f4ec896532cb06123fab50a8a333c77e7d85d99c3aa74**；
  PROFILE **86da5962107e892957bbebd69424d36b2373c1ca15d7cd74b03798eee5d3388f**。
  两档2048B/version19/payload500/双checksum有效；不同游玩耗时会令完整SHA不同，进度words一致。
- 该重放档另恢复到 `hc-fourth-resume2-20261102`，**20.15秒冷启动直接加载 hack_1_4.hack**，
  无Comic，目标处速度已复位1×，profile SHA仍86da…；自有Probe随后停止。
  新 `start-local-probe.ps1 -Stage Story -AllowDirectGameplayResume` 显式接受这种续档；
  不带此开关时发现直接玩法会明确退出并finally复位1×，不再一直按Start等待不存在的剧情。
- 接通前的六反射器复杂光路：30.194秒 / **30个样本全部30 FPS**，平均CPU **2.5854核**，
  1×/cap30/mode180/FP1。原始 `artifacts/hc-fourth-six-mirrors-20261102.json`。
  **仅隐藏原生最终backbuffer样本，前台/长期验收仍pending；本次没有新增renderer优化补丁。**
- 新工具 `tools/ignition_gameplay/hardware_crack.py`：44B头、52B有效part记录、按count截取，
  共27份v7解析成功，3份v4原样保留；1_5的31个有效坐标与原生网格全部一致。
  原EBOOT factory0x82BDC/jump0x82D20证明type2=TwoSidedMirror、10=AutoReflector；
  文件尾容量数据不能算有效零件。+0x24是原作角度，**+0x30才是当前旋转角**。
- 新 `read-probe-memory.ps1` 只读自有隐藏Probe；`play-probe-hardware-crack.ps1` 从原生state链定位HC，
  校验原ELF/实际crack SHA、每步光标和元件角度，只允许hc-隔离profile/1×。
  七镜方案 `scripts/fixtures/hc-hack-1-5-reflector-plan.json`；须配owner-bound save watcher观察最终通关，
  计划脚本本身只声称输入/状态已验证。错误关卡SHA在创建trial或输入前拒绝；PS解析0错误。
- 初次角度观察误读+0x24的失败raw evidence保留，修正后完整复现通过；首次Story-only冷启动
  把直接TR当未达剧情而继续按键，已用上面的显式direct-resume开关修复并冷启动验证。
- 权威证据 `docs/saves/hardware-crack-autoplay-native-20261102.json`，含两zip与PROFILE SHA、
  完整冷启动session和FPS边界。原三份通关档、optimized-play与optimized-video-preview均未覆盖；
  两正式profile仍648cb1e…，XLSX仍 **375873B/5dbebe…**。localization/等用户文件未修改或提交。
- 所有自有Probe/Play/Recomp/cdb/save watcher已退出。没有Computer Use或新inline图片。
  用户目前没空前台验收，不再催促；已有独立进展，目标保持active。下一步可从新TR档继续自主推进，
  以及定位HC瞬时卡顿/更复杂关卡；图片重绘、视频逐帧时码和全分支长期验收仍未完成。

## 14:14 视频机翻预览入口就绪（优先于以下历史）

- 新入口 **Play-Ignition-Video-Preview.cmd**，默认 **Play-Ignition-Optimized.cmd 仍为原V2**。
  新冻结目录 `artifacts/optimized-play-release-video-preview-20261102`，Play EXE
  **99290a08dde46bf90fbe9c457af263060cbca7c4c967ca2393a50fbcdd7c4833**，cue **d71b18c3…/4067904B/10项**。
  来源 native root **e16f58b** / SDK **d62068d**，仅改output name重新链接，log只有 `[1/2] Linking`。
- 新预览仍1×/cap30/mode180/FP cache1/vsync0，37原生中文资源逐项SHA通过。
  `optimized-video-preview` 首次从 `optimized-play` 原生快照复制，此后独立保留与owner-bound备份。
  两profile当前均 **648cb1e…**，2048B/version19/500B payload/双checksum有效；原档未覆盖。
- PS5.1→PS7.4+ 预检通过；父FP_FORCE/VP_OFF/PAD_NO_HOST及cue/synthetic注入测试后环境恢复。
  预览只启用真实草稿字幕（ALLOW_DRAFT1、ALLOW_SYNTHETIC0），原V2仍不加载图层。
  错字幕SHA在创建profile前拒绝，合成fixture被packager拒绝，均未启动普通游戏。
- 将**完全相同9929字节**复制为项目内Probe别名，独立第三关档/原片段替换fixture，实际显示首个真实ID字幕，
  抓最终backbuffer；**4,793个不透明字形像素0差异**，测试后停自有Probe。
  `docs/l10n/video-preview-delivery-20261102.json` / `docs/performance/optimized-play-video-preview-build-20261102.json`。
- **e16f58b** 已将CPU字幕缓存改为进程持有，避免frame线程仍活时静态vector析构；frozen Probe
  `build-release-movie-overlay-owned-profile-20261102` EXE **a856a56a…** / PDB **ca652922…**，真实字幕复测0差异。
- 同一a856、相同原生初始档、默认关闭图层：TR20样本均值 **29.602**、SO **30.0**、HC **27.7635**。
  各窗口均1×cap30，开始/结束原生movie active均0；用户前台/手工验收仍pending。
  HC因比旧采样低，补相同存档/4秒warmup/一次Cross的旧f193→新a856→旧f193：
  均值 **28.560→27.7915→28.5545**，中位 **28.785→30→29**。
  新窗口两bin为15.05/8.65，期间Present/GPU等待增加且0PSO MISS，**原因未证明**，不能称持续性回退或明确提速。
  `docs/performance/movie-overlay-owned-regression-provisional-20261102.json`，下一步定位瞬时停顿及更复杂接线状态。
- 所有私有试验与save watcher均已结束；没有新通关，三份用户通关zip保留。
  V2 EXE仍 **dbad0394…**，XLSX仍 **375873B / 5dbebe…**，`localization/`等用户本地文件未提交。
  **预览是补充视频标签、时码仍草稿；未把英文原画写成中文BIK/PKG，图片重绘及逐帧覆盖未完成。**
- 用户目前没空前台试玩，别再催促；仍有独立工作可推进，目标active。禁止Computer Use、禁止当前会话再inline载图。
  当前mutable build-release-probe OUTPUT_NAME是DSIgnitionPlay，未来build-probe会仅改名再链接。

## 13:18 视频中文显示层已原生跑通（优先于以下历史）

- SDK 新 **d62068d** 为默认无 provider 的可选 RGBA 合成层；只在最终 present 绘制，
  screen-copy 先保留未叠字的游戏图，资源最多32页/64MiB，不改游戏纹理或内存。
- 根新增 `movie_overlay.cpp` / `movie_cues.hpp` / `build_movie_overlay.py`，仅显式
  DSIGN_MOVIE_CUE_FILE 开启；校验原 EBOOT SHA，要求 persistent display。
  中文狮尾快剪黑30px，英文直接复用原字幕FONT **E834FAFE** 的字形和advance。
  原视频和XLSX均不改；这是PC补充文字层，不能称中文已写进BIK或PKG。
- **10真实译稿 / 1保留原工作室标志**，数据 `artifacts/l10n-movie-overlay-draft-20261102/movie-cues.bin`
  **4067904B / d71b18c34e7fcd6659e6d33437ef96d4e0a9cdcd9988c544f3492689491e252c**。
  初始时间来自2fps采样，**仍需逐帧校对**；编译与运行默认拒绝草稿，实验须显式ALLOW_DRAFT1。
  probe-fixture.bin单独保存合成测试，须另ALLOW_SYNTHETIC1，不混入真实10译稿。
- 冻结实验Probe：`build-release-movie-overlay-profile-20261102` EXE
  **ddb922314ecfecc04db9b8b3b630eee3cc3551f11795cadd2b0b4281075fa352** / PDB **a64b25ab…**。
  三关通关档隔离副本，8份原视频复制到测试HDD续播槽，**10条均实际解码、按帧定位、暂停、抓最终backbuffer**。
  **22,101个不透明字形像素逐字节一致**，0严重D3D12调试消息；9条OCR读出文字，短“49区”未识别，待人工。
  这不是正常剧情解锁或新通关；所有profile SHA仍648cb1e…，没有新增胜利。
  总结 `docs/l10n/native-movie-overlay-provisional-20261102.json`，完整cohort证据见其evidence。
- 合成测试原生OCR读出中文和 F.Delille，alpha公式MAD **0.417** / 不透明字形0差异；
  暂停1×→2×最终BMP逐字节一致，越过区间key1→0后原区域MAD **1.527**，无文字残留。
  Windows clang-cl和Linux GCC实际数据解析/选取各 **158检查**；Linux C17 stub Werror通过；既有Python19测试通过。
- 新 `stage-probe-movie-substitution.ps1` 只复制原BIK到独立测试目录；
  `advance-probe-movie-cue.ps1` 依据实际handle身份推进，校验启动时cue SHA，若普通Play出现就停自己的试验。
  全部cohort已complete并停止自有Probe；不使用Computer Use，不继续inline载图。
- 普通 **V2包仍dbad…，未加入此实验**，现有37资源和XLSX未覆盖。用户前台验收继续pending，总目标active。
  下一步整理显示层CPU缓存的进程退出寿命，再做默认关闭/原生游戏回归；图片英文重绘和视频逐帧边界仍未完成。

## 12:23 原生视频时钟、两处对帧及后续关卡（优先于以下历史）

- 用户回复目前没空前台试玩，若实在无法继续可标记阻碍。**前台验收记 pending，目标仍 active**，
  当前还有独立离线/隐藏 Probe 工作可做。不得把未试玩写成验收通过；不要求用户立即参与。
- 根仓库 **14e39aa** 已提交下节布局审计和 DDS 回封；本节只读观察器/影片对帧及证据待本次提交。
- 找到原生播放器 manager **0x002C6F10**（TOC 0x27C408）；active+8、handle+0xC、pause+0x10。
  handle 的 width/height/frames/frame/previous/rateNum/rateDiv/fileBytesMinus8 在 +0/+4/+8/+C/+10/+14/+18/+28。
  **只用于 SHA 9b912b… 的 EBOOT**；观察器另核对 Probe SHA 与启动时记录的 DSIGN_MEM_TRIGGER，禁止对正常 Play 使用。
  `scripts/inspect-probe-movie-clock.ps1` / `tools/ignition_l10n/movie_clock.py`。
- 45 BIK 原文件头组合均唯一，可从原生 handle 识别电影。Comic1_4：1280×720 / 1527帧 / 24/1 / 长度-8=31823160。
  1× 实测23.846和24.192帧/秒；暂停1344不变，包括2×请求；Start恢复后2×约48.836。
  **剧情暂停要 Start 恢复，Cross 没有恢复该状态**。结束后 active0/handle0，不能继续显示旧译文。
- `compare_movie_frame.py` 保存原视频附近参考帧，比较最终 backbuffer 的 RGB/通道校正/边缘。
  两处暂停采样字段 **1344/1343→原视频零基1342**，**113/112→零基111**，三指标均同一最优。
  RGB MAD **2.498 / 2.202**，runner-up7.097/2.742；第二处实际 pause flag1。
  即冻结时最接近 `frame_number-2` / `previous_frame_number_raw-1`；**尚未证明所有运行中异步队列状态**。
  不加载新图到本会话、不称新人工目视核验；仍未接入中文视频绘制层，11候选的逐帧出入点也待核。
  摘要 `docs/l10n/native-movie-clock-20261102.json`；19项回导/纹理/时钟测试通过。
- 同一 dbad… V2 字节从第三关原生档继续 Comic1_4 后实际进入 **hardwarecrack/hack_1_5.crack**。
  1×cap30/mode180/FPcache1，40秒/41样本均值 **29.7805**、中位30、25–31，CPU约2.332核。
  原生档SHA仍648cb1e…，没有新通关或新存档；`docs/performance/hc-fourth-level-v2-provisional-20261102.json`。
- 自有56324、10496、49484及最后对帧 Probe均已停止；最新 session **20261102-121702-453** 应为 stopped。
  用户 V2 EXE/37汉化资源/XLSX均未改动，三份用户通关zip保留。后续工作仍不得操作用户普通游戏窗口。

## 11:57 原生布局审计与图片 DDS 回封（优先于以下历史）

- 新 `tools/ignition_l10n/scene_bindings.py` 对 35 个英文源包及中文 build06 审计通过：
  1,903 TEXT / 994 TEXT 对象，TEXT/FONT/SCIS 绑定和 OBJS/KFRM/SCNE 均保留。
  1,055 条未被初始对象直接绑定的 TEXT 仍保留，不能当作无用文本删除。
  KFRM 浮点字段未证明为电影时间码，不能直接套用已有剪辑版时码。
- 新 `texture_pages.py` 可导出原生非字体 BC1/BC2/BC3 单层 DDS，再写回**独立新目录**中的 STZ 或 DAT/REL/GPU。
  不改尺寸、图像键、布局、字体或 RELO；校验原包和伴随流散列、DDS 格式/长度及页范围。
  **整页图集的其他图标也在同一 DDS 内**，字体页禁止导入；尚未执行图片文字重绘或视频导入。
- 当前中文 35 份资源加共用 paassets.dat：36 个包检查，32 包 / 71 页无改动回封**所有流逐字节一致**。
  STZ、DAT 各一次隔离单字节合成修改，仅指定纹理字节变化；PTEX/RELO 和其他字节保持一致。
  7 个纹理测试加既有 7 个 XLSX 导入测试共 **14 项通过**。
  追踪摘要 `docs/l10n/native-layout-and-texture-import-20261102.json`，完整证据 `artifacts/l10n-texture-roundtrip-20261102/`。
- XLSX 仍 375873B / **5dbebe…**，没有重写用户编辑。可玩 V2 包和玩家存档未改动，未启动游戏或使用 Computer Use。
  原来的前台试玩反馈问题仍待用户方便时回复；所有新图片只留盘，不增加本会话 inline 图片。
- 后续优先：将已校对图片文字重绘后通过上述通道导入；视频需证明原生播放时序后再挂载。
  不能把“回封通道完成”写成“所有图片/视频已汉化”。总目标仍 active。

## 11:30 V2 优化汉化可玩包已准备（优先于以下历史）

- **根目录 Play-Ignition-Optimized.cmd 现在指向 V2**，仍未自动打开用户前台。
  `artifacts/optimized-play-release-v2-20261102/DSIgnitionPlay.exe` SHA
  **dbad03944e3c9d9057a90944f9fd6c7c6c48395e67c4616279292e648b92f7ff**；PDB
  **ce33ae4999beca8739edcc705ff5c250c64633699ed4a4a6262e4af794640f52**。
  原7b2678…包保留；源码构建点 root7aa8fbd / SDKfe40e15。manifest在 docs/performance/optimized-play-build-v2-20261102.json。
- 默认 **1×、cap30、mode180**：固定VBMI + caller4/jobenv16/direct32/precise128，FP env cache1，vsync0。
  wide/decode/workload/kernel opcode hook 均编译关；没有放开帧数或加速游戏逻辑。
- 三类相同 Probe 二进制 **f193114e…** 的隐藏候选采样：TR15样本均值 **29.7333**、HC30样本 **29.675**、
  SO21样本 **30.0**，中位数均30。CPU约 **1.39 / 2.67 / 1.16核**；SO同PID关闭/开启/关闭约2.32/1.16/2.26。
  仍需前台、后续完整游玩及新手工画面核验，不能称整个目标完成。
  证据 `optimized-v2-native-validation-20261102.json`；新的图只留盘/数值/OCR，不继续inline载图。
- Play为仅改output name重新链接，log只有link；将**完全相同dbad字节**复制为项目内Probe别名，
  已隐蔽启动、读取第三关原生档并实际 Begin play: Comic1_4.bik，抓最终backbuffer后停止。
  最新 session **20261102-110359-616 / PID104328** 已 stopped；没有Probe/Play/cdb/编译进程残留。
- profile仍 **optimized-play**，SHA **648cb1e…**，未覆盖原玩家档或三份通关zip；owner-bound checksum备份仍启用。
  PS5.1入口可发现PS7.4+，普通桌面PATH预检通过，37资源逐个SHA核对通过。
  子进程会清理renderer调试覆盖；FP_FORCE/VP_OFF/hidden/no-host注入的PrepareOnly测试通过，父环境恢复。
- 最新XLSX仍 **375873B/5dbebe…**，未重写：outputs/ignition-l10n-movies-20261102/Ignition_英文汉化校对表.xlsx。
  1,903正文/1,723机翻/708原人工参考；参考稿E/F回导修复为8a4144c，主表、候选页和37游戏文件一致性复核均通过。
- 当前 CMakeCache 的 OUTPUT_NAME 是 **DSIgnitionPlay**；未来 build-probe 会将其改回Probe再链接，
  无须重编PPU。保持用户V2冻结目录独立，别在正常Play运行时改动它。
  调试RVA另冻结 `build-release-precise-candidate-profile-20261102`（f193+配套PDB），勿用旧/新PDB混配。
- 下一步：等用户方便时做前台试玩反馈；继续完善后续关卡/资源覆盖和图片视频英文导入，不重跑两轮已失败的盲派兵。
  不使用Computer Use；内部输入仅限独立Probe；正常DSIgnitionPlay不能被Probe工具操控。目标仍active。
## 10:41 编译参数修正、三类复测与回导修复（优先于以下历史）

- 根仓库 **8a4144c** 修复参考字幕页编辑回导（下面详述），SDK **fe40e15** 修复 clang-cl 传递 no-contraction 参数。
  当前 root 还有已测试的新 build/harness/launcher 变更，待本次检查点提交。目标 active，不自动打开用户前台。
- 所有 ignored `-ffp-contract=off`、`-finline-functions` 已按 clang-cl `/clang:` 方式转发。
  完整 runtime + PPU/SPU 单进程重建完成，build log 未再出现 ignored argument；不是直接假设这些 flags 生效。
  8770 实际 native entry/return 重放全128GPR、256KB LS、控制字段及3额外状态例 **全0差异**。
  `artifacts/geometry-caller-fixed-forwarded-oracle-20261102/report.json`，固定 VBMI / legacy RTZ / caller4。
- 三类正确 flags 的 Probe **13dac5c8b25f2c5d077bab0737fe6a9c540504a92a09e0aae00d5ecf33fccfb9**：
  HC30秒均值 **29.757**、中位30、29–31；SO30秒 **28.5253**、中位29、22.31–30.51；
  TR15秒实际值见 `forwarded-flags-native-provisional-20261102.json`。全部1×cap30、FP cache1。
  HC/SO 最终帧与旧核验棋盘数值比较；没有新目视，不称前台稳定30。SO仍需排查等待波动。
- fixed-options cross-build full→fixed→full **28.9145→29.805→29.781**，末基线近似开启，不能称明确收益。
  默认可单独编译出 opcode hook（`PORT_DYNAMIC_KERNEL_HOOK=OFF`），不删 target include，避免无谓重编译PPU。
  固定 VBMI build 的 geometry mode应为 **52**（4caller+16env+32stage）；VBMI编译固定开，无bit2 runtime。
- 冻结：`build-release-full-experiments-profile-20261102` EXE197f855…/PDB20afb6…；
  `build-release-fixed-options-profile-20261102` EXE3ef612…/PDB6af0ac…；
  `build-release-forwarded-flags-profile-20261102` EXE13dac5…，配套PDB/CMakeCache/frozen.json均已保留。
- **当前重新编入 precise sleep，exec64428**（只重建 guest clock + geometry，不重编PPU）。
  准备在新 fixed/forwarded 基线上 SO **52→180→52**（bit128）同PID测试，再测HC/TR。
  Probe97460已停止并WaitForExit；没有DSIgnitionPlay在跑。请先poll构建/核实进程，勿重复启动。
- SO自动推进两轮确实未赢：Mixed124次 /121.98秒、waves192次 /158秒，0新存档，profile仍272fce…。
  记录 `docs/saves/system-override-autoplay-trials-20261102.json`。三份用户通关zip重新核对SHA/原生双checksum全部通过。
- TR frozen build上下输入和中文暂停页已抓；zh-Hans OCR识别继续游戏/排行榜/帮助和选项/退出游戏。
  同时编译，故只算功能/OCR，不算FPS验收。`trace-route-fixed-input-provisional-20261102.json`。
- 汉化回导补齐**参考人工稿/原样式 E/F**，身份和原剪辑时码不可改；缺行/重复/公式/NUL/删除原稿拒绝。
  7个测试通过，当前工作簿实际708条参考零变化回导通过；不会改localization源文件或自动套游戏时码。
  1,903正文、708参考与全部15图片/145脚本/11视频可编辑字段一致；**37个暂存文件**与build06逐个SHA一致。
  `docs/l10n/continued-workbook-and-staging-verification-20261102.json`；XLSX仍375873B/5dbebe…，未覆盖。
- 新 `launch-optimized.ps1` 可由系统PS5.1查找真正PS7.4+（含已安装runtime），已PrepareOnly验证旧包和原存档。
  不再依赖用户桌面PATH碰巧有pwsh。play脚本新增选择release、显式FP cache/vsync/decoder及可选资源hash预检。
  当前CMD仍选旧包 **7b2678… / mode54**，未换新版本；新pack待三类/等待验证后做。
- 图片硬限制继续：不载图、不再增加inline图；所有新截图留盘/像素/OCR，手工视觉核验待补。
## 09:45 本轮复测、等待开销与第二类自动推进（优先于以下历史）

- 最新 SDK：**327f462**（exact workload snapshots）、**de8b196**（可选高精度 sleep）、
  **c725fe9**（可选 display pacing attribution）。根仓库上一节点 b25ed20；本轮记录和 harness 待本次提交。
- decode 与 FP env cache 组合首轮 +3.73%，复测 **27.805→27.1305→27.508**，未复现收益，
  packed decode 保持用户包 OFF。`rsx-combined-decode-native-provisional-20261102.json`。
- 1× cap60 单轮均值 **27.665**、范围24.61–29；提高上限未解决第三类瓶颈。
  新 `[PACE]` 实测大部分帧没有限帧等待。`hc-cap60-diagnostic-provisional-20261102.json`。
- 优化后代码散列仍有开销：新增默认 OFF 的 **bit64** exact workload cache，所有字节每次命中均比较，
  8个 owned snapshots/每个最多256KiB，共用原 mutex，OOM/超长走原路径，不跳过代码变化。
  Windows/GCC 均通过实际 cached fingerprint 路径、逐位变更、地址/长度重用、淘汰、OOM、guard page、
  8 worker共8192次并发读取并 runtime切换。native54→118→54 **23.624→23.7735→22.8615**，
  只约+2.28%、有环境波动，继续保持 OFF。`workload-compare-cache-{cpu,native-provisional}-20261102.json`。
- 新 **bit128** 高精度 guest sleep：Windows高精度 waitable timer，FLS负责线程/纤程退出时关句柄，
  失败回退原等待；单次最多10ms，1×/2×/4×客体时钟保持不变。Windows默认/启用两build及GCC timer测试通过；
  32退出线程的句柄92→92。短等待会比busy loop多睡，故不能仅凭CPU变少当作 FPS 改善。
  native54→182→54 **19.685→20.195→20.3005**，FPS无明确提升；主线程约 **0.95→0.22→0.95核**，
  总CPU约 **3.57→2.76→3.67核**。默认仍OFF，后续验证另外两类时序/输入。
  `precise-sleep-{cpu,native-provisional}-20261102.json`。
- 主机同期还有明显其他 CPU 负载，新窗口不与先前约28–29直接混算。Normal/BelowNormal/Normal
  **21.218→22.9285→21.367**，未通过提优先级改善；隐藏 Probe 保持 BelowNormal，用户入口默认不动。
- 模式扩展0..255：1leaf/2VBMI/4caller/8wide/16jobenv/32stage/64workload/128precise sleep。
  新模式setter检查build能力，measure记录实际优先级、stderr偏移及逐秒pacing字段。
- SO 从首关原生通关档恢复，当前build geometry54 / FP cache1 / decode0 / precise0，
  **20秒所有样本均30**，最终帧留盘并和旧完整棋盘、旧缺失图比较，人工核验仍待补。
  `system-override-job-opt-native-provisional-20261102.json`。混合派兵120秒未赢、未写新档，已明确记录失败。
- 现用 `play-probe-system-override.ps1` 尝试 Cycler→Corruption 分批进攻和轮换 spawn，严格隔离 Probe、
  1×、120/150秒上限、owner-bound native save watcher，不改胜利标记或存档内容。
  当前 **so-job-opt-waves-20261102** / exec **58833**，先 poll / 核实 `probe-current.json`，勿重复启动。
  新 trial `so-job-opt-autoplay-waves-02-20261102-report.json`，首轮失败 `so-job-opt-autoplay-01-20261102-report.json`。
- `PLAYING.md` 更新旧 VM/不可玩/未接汉化说明；XLSX仍 **375873B / 5dbebe…**，未覆盖用户编辑。
  user-play冻结包仍 **7b2678…** / geometry54 / 1×cap30，未加入上述新实验、未自动打开前台。
- 继续禁止当前会话载图；只做磁盘截图/数值比较/可选文件OCR（新增语言参数，默认en-US不变），
  不将新结果写成手动画面验收、前台稳定30或全游戏汉化完成。目标仍active。
## 09:06 顶点解码 / 渲染配置查询（优先于以下历史）

- 独立 user-play 包仍为下文 **7b2678…**，未自动启动，runtime geometry54 / 1× cap30。
  未把后续未经充分验收的新实验写进可玩包。优化 profile 已保留第三关 native 进度。
- 新计时策略对照 system→honor→system，均值 **27.9205→27.7695→27.1205**，无明确收益，保持默认。
  `docs/performance/optimized-timer-native-provisional-20261102.json`；Probe44276 已停。
- SSSE3 顶点 float/half 解码默认 OFF。Windows/GCC 各 **8,388,616** 个 public-fetch 对照通过：
  所有 half 位型、float 位型、16 对齐、部分 component constant 保留、紧邻 protected page。
  首版 variable-length memcpy 反而降到 **21.2175**，已明确标 rejected，未推广。
  改为 forced-inline 固定 2/4/6/8/12/16 字节有界读写，两边同一全量测试再次通过。
  修正版 native 0→1→0 **27.4785→28.452→26.3542**，末基线有低值，需复测。
  `vertex-decode-first-rejected-20261102.json` / `vertex-decode-fixed-native-provisional-20261102.json`。
- 既有 RSX 线程的 executable-section 外部栈样本又指出 PSO lookup 两处 getenv：
  `FP_FORCE_TEX0`、`FP_FORCE`（旧对应 line2561/2562）。新可选 first-use 缓存保留 presence/empty、
  texture hex filter、null draw 和拥有字符串等语义，Windows/GCC 各 **288** 案例一致。
  native 0→1→0 **27.6505→29.241→28.003**，约 +5.07%，仍属新画面人工复核待补的初步数据。
  `fp-env-cache-cpu-20261102.json` / `fp-env-cache-native-provisional-20261102.json`。
- 当前正测 **FP env cache=1 下修正版 decode 0→1→0**，Probe **50792**，session
  **20261102-090440-733**，exec session **76589**。请先 poll / 核实 PID，不能重复启动。
  geometry54、kernel0、vertex-mask0，文件 `probe-vp-decode-combined-20261102.txt` / `probe-fp-env-combined-20261102.txt`。
- 内部 harness 新增 **-BootSpeed 1/2/4**，默认仍1；仅 Story/Gameplay 有可观察复位点时允许。
  到目标立刻将隔离 speed file 原子写回1，异常/finally也复位，**不把4×带进 FPS 采样**。
  本次 BootSpeed4 约31.51秒到 Game asset，metadata speed_reset_to_one=true，实际 DISPLAY 已为1×。
  分支电影识别已覆盖 Comic2a_1 / Comic3d_5 / Comic1_6b。
- `set-probe-mask-inputs.ps1` 复用三个互斥选择：默认 VertexInputs、`-Decode`、`-PipelineEnv`。
  通用比较工具新增 `-Feature VertexDecode/PipelineEnv`；控制文件均校验独立 Probe 路径并等 native ACK。
  新环境字段 `D3D12_VERTEX_SIMD[_CONTROL]`、`D3D12_FP_ENV_CACHE[_CONTROL]` 已写入 session。
- **继续禁止在当前会话载图**，只存截图/比较像素并明确标人工核验未完成。所有新 native 报告都是
  provisional，不把约29的后台呈现率当作前台稳定30，也不缩小全目标。

## 08:44 暂存收益复测与独立可玩入口（优先于以下历史）

- 用户可双击根目录 **`Play-Ignition-Optimized.cmd`**；`scripts/play-optimized.ps1` 已 PrepareOnly
  验证程序散列、CPU ISA、中文资源路径和独立存档。**尚未自动打开前台窗口**。
  初次已将 first-win-verified 的第三关完整进度复制到 **optimized-play**；原档未修改。
  独立 PROFILE SHA **648cb1e86029d96731f7cea461b4d05d5575cd205f3aaf51ba17e78be1df43b0**。
- 只读备份 watcher 新增指定 session file 和 owner PID。真实 owner 子进程结束后 watcher 自动退出
  已验证；游戏结束前最后一次已变更 native save 会等待稳定后备份。旧手动会话参数保持兼容。
- 可玩包 `artifacts/optimized-play-release/`：DSIgnitionPlay.exe SHA
  **7b267857bf9dfd253f35ac962a50d98bc4abb3104b2aa2510c480febf990f8ae**；PDB
  **25c128e748e7062e94c21055b15125c693127bc9c6c898c5e8973fc151fa183b**。
  其 manifest 已复制到 `docs/performance/optimized-play-build-20261102.json`。
  默认 geometry=54（VBMI/caller/env cache/direct staging）、mask=0、kernel=0、1×、cap30。
  只选收益明确的主项；wide/leaf/kernel/vertex mask 仍不作用户默认开启。
- 直接暂存 native 对照：22→54→22，首轮 **23.9135→27.90→23.4275**（约 +17.87%）；
  复测 **23.7065→27.7005→24.2135**（约 +15.61%）。完整首尾图片仅保存/数值比较，
  新人工验收仍因当前图片预算超限待下一会话；未宣称前台稳定 30。
  `job-direct-stage[-repeat]-native-provisional-20261102.json`。
- 在新基线上，kernel 0→2→0 为 **27.6475→28.2615→28.0015**，只约 +1.57%；
  leaf 54→55→54 为 **28.0079→28.115→27.4085**，约 +1.50%。不能当明确改善，默认关闭。
  `kernel-after-job-opt-native-provisional-20261102.json` / `leaf-after-job-opt-native-provisional-20261102.json`。
- 新热点 98488 仍几何，98036 解释，89828 RSX。采样绑定冻结的
  **`build-release-job-opt-profile-20261102`**，不要拿新 PDB 解旧 RVA。
  顶点输入 mask 加入可选 `D3D12_MASK_INPUTS_CONTROL`（不设时无轮询），实际 shader signature 测试通过。
  新 native 0→1→0 **26.0395→27.7055→27.6515**，第一基线有低值，开与末基线几乎相同，保持 OFF。
  `vp-mask-after-job-opt-native-provisional-20261102.json`。Probe **37220** 已停止。
- 下一步继续验证新优化组合下三类完整游玩/计时表现；可重测当前 CPU 瓶颈是否已经受隐藏窗口计时影响。
  新 user-play 入口使用单独进程 **DSIgnitionPlay**，Probe 工具不会对它发输入或采样。
  当前没有前台游戏、没有备份 watcher、没有自有 Probe；后续启动先核实实际进程。

## 08:27 配置查询热点与暂存实验（优先于以下历史）

- 目标 active，继续无 Computer Use、无图载入。8:09 复核旧 Probe 26128 已不存在，未误当仍在运行；
  新隔离副本 88328 完成 wide-repair 对照后已停止。普通用户游戏一直无运行，未启动或改动。
- **wide-repair 无明显帧率改善**：6→14→6 均值 15.5405→15.40→15.15，约 +0.36% 噪声。
  CPU 正确性 Windows/GCC 各 446,840,832 通道、各 12,582,912 个 runtime/MXCSR 通道通过。
  SDK **65f8b61**；保持默认 OFF。`spu-wide-repair-cpu-20261102.json`、
  `wide-repair-native-provisional-20261102.json`。截图仅留盘/像素比较，新人工画面验收仍待新会话。
- 对应采样二进制已冻结 `build-release-wide-profile-20261102`（EXE 4f0873…/PDB eb61e8…）。
  89144 几何线程仍约 1 核，大量采样在 UCRT/VCRUNTIME。只读非侵入 CDB 已退出，栈定位
  `spurs_job.c:568` 的 getenv；外部栈扫描已过滤 executable PE sections，不能把早版 rdata 指针
  当调用者。新采样约 137/164 个候选回到 spu_run_spurs_job 的多处环境配置查询；非 CPU 时间比例。
- **SPURS 作业调试配置缓存出现大幅初步改善**：SDK **97948c7**，默认 OFF，几何控制 bit16。
  同进程 6→22→6 首轮均值 **14.789→23.646→14.9**；复测 **14.9→23.8365→14.95238**。
  相对两个合计基线分别约 +59.29%/+59.69%。1×、cap30；截图和 native ACK 全保存。
  **当前图片预算已超限，未载入新截图目视验收**；像素差与已核验同棋盘约 2.6–3.2/255。
  因而是 strong provisional data，不宣称前台或最终画面验收完成。
  `docs/performance/job-env-cache-native-provisional-20261102.json`。
- 缓存仅缓存 process 调试配置，文件 gate/trigger 内容仍每次访问。Windows/WSL 各 192,000
  并发读取通过；原/缓存作业内存布局各 24 检查通过。真实 gate 关闭→打开→关闭、执行
  `il r42,123`、一次性捕获真实 before/after 均通过，未伪造通道。Probe 79944 已停止。
- 后续 **直接暂存** 实验：用 ctx 自带已清零的 LS staging，省掉额外 calloc 和 256KB copy，
  保留同样的 descriptor/DMA/retained-LS/mailbox。SDK **33884f0**，默认 OFF，bit32。
  Windows/WSL 两边 cache0/1 × direct0/1 四组合，完整 before/after 256KB LS、128 GPR 相同；
  gate/原生客体指令/capture 均通过。`docs/performance/job-direct-stage-cpu-20261102.json`。
- 当前 **22→54→22 游戏对照正在运行**：统一控制值已扩展 0..63，bit1 leaf、bit2 VBMI、
  bit4 caller、bit8 wide、bit16 env cache、bit32 direct staging。注意这里 bit 数值不是位序。
  `artifacts/probe-current.json` 为当前会话；命令 exec session **26049** 启动并串行完成整个比较。
  请先 poll 该句柄/核实 PID，再继续，不因观察超时重复启动。当前已编译 direct+env+wide，
  runtime wide=0、dynamic kernel=0。下一步看暂存对照，若有改善再复测及接近 30 的组合。
- 新汉化表仍是下文 375,873 B / SHA5dbebe…，不覆盖用户校对；三份通关归档完整保留。

## 07:49 新汉化表与几何缓存（优先于以下历史）

- 新交付：`outputs/ignition-l10n-movies-20261102/Ignition_英文汉化校对表.xlsx`，**375,873 B**，
  SHA256 **5dbebe1212dcb912562044a60200486dad7281c8d91e62b4ebba81b9b307e57b**。
  已向用户给出链接；之后不可直接重导覆盖，应先严格导入用户当前编辑再合并。
  1,903 正文、1,723 初稿、708 人工参考及旧图片/脚本可编辑字段逐条保持，严格回导通过。
  新增视频英文 11 处，原 15 图片/145 脚本候选也保留；7 张表，新增及变更区域已渲染读图核验。
- 视频 **45 段 / 46.41 分钟**，按 **2 fps** 抽出 5,568 帧，去重 5,545 张全部 WinRT OCR；
  162 帧有拉丁词候选。门锁、危险、身份屏、PSYCHE DEVELOPMENT 等核对后列 11 处。
  裁切诊所招牌和蓝屏状态仍需人工确认；**不宣称逐帧穷尽，不声称译文已写回 Bink**。
  `docs/l10n/english-review-movies-20261102.json` / `artifacts/l10n-movie-audit-01/DELIVERY.json`。
  工具与表提交 **047751b**。旧表仍保留。
- 新几何 **8770 SIMD 寄存器缓存**：r0/r1 仍在 ctx；每个外部调用前发布、返回后重载，
  16 个显式出口及 SPU_RET 都发布。原始 lift 不动；默认 OFF，运行时 geometry bit4。
  真实 native 8770 输入/返回的 128 GPR、256 KB LS、9 控制字段全部零差异；
  另有 IRQ、嵌套调用、诊断回退 3 例，对整个 context + trampoline 零差异；所有通道访问直接失败。
  `geometry-caller-cache-wrapper-oracle-03/report.json`；最早 cache-oracle-01 fixture 只调 reference，
  **不能作缓存证据**；03 已调真实 public wrapper 且记录 cache=1。
- 可靠同 PID/EXE、1×、cap30、VBMI 保持开启的 **2→6→2** 复测：20 样本/窗口，
  **14.55→15.60→14.639**，相对合计基线 **+6.8896%**。中位 15→16→15，12 张首尾帧已读图核对完整。
  首轮 14.1125→16.05→15.05 含 6.9 低帧异常，完整保留，结论以复测为主。
  `docs/performance/caller-cache-native-ab-20261102.json`；仍不是前台稳定 30 FPS。
- 同 build 的 System Override 完整棋盘已读图确认，20 秒 cap30 全部 30 presents/s。
  measured 首尾只做与已看原生棋盘的像素比较，未另载入会话；`system-override-cache-20261102.json`。
  Trace Route 已进入资源并采 20 秒，final 帧留盘，**画面尚待下一会话目视核验**。
- 原生 Probe **14284 / 69348 / 34448 均已停止**，无普通游戏运行。当前 private EXE
  `d3d382728c6c6f5a63bce4dc678250391e70a46b0b6bca42cbfd1f3b1b0b95e1`，PDB
  `d37886d9b71894729324e98665126fb9b8eb5b2f5052924363bef8a8cfaf163b`。后续构建会更改。
- Session JSON 遇到瞬时文件锁后已改成 UTF-8 原子替换与 bounded retry。SO 的一次恢复只读 stdout，
  没读 stderr 而漏认已进入的 .tur；controller 到期退出后，手动修正 metadata，未改用户存档。
- **上下文卫生**：ctx_guard 实测当前 rollout 图片累计 **41.7 MB / 188 张**，不是此前估计的 17–19 MB。
  本会话已停止再载图。已有 compact，94.4 MB rollout 不能等同请求体，当前无 413，继续无图调试即可。
  后续画面人工验收应在新会话进行；不要因此误设 goal blocked/paused。截图继续只保存本地。
- 正在试验可选 **SPU_AVX512_WIDE_FIX**：以 binary64 RTZ + 显式 SPU pack 加速 exponent255 的慢回退；
  Windows/GCC 各 446,840,832 通道逐位通过，新运行时/MXCSR 矩阵测试进行中。
  **尚未接入游戏构建、无 native 性能结论**。SDK 这些新文件仍待后续验证提交。

## 07:16 恢复推进（优先于以下暂停和历史）

- 用户已说“继续”，600 万目标为 active。恢复时本机已无普通游戏或 Probe 进程；未操作用户窗口。
- 36498 内核外部 33348 调用改成实时解释器显式返回边界，03 CPU oracle 的 reference/compiled
  对完整 LS/GPR/控制字段零差异。首次接入的 lookup rejoin 会丢掉包含它的解释器帧，已弃用。
- 私有实验现在用 **SPU_INTERP_STEP_HOOK** 在原解释器循环内执行，保留 stop_lsa/调度槽/host_depth；
  默认 OFF。SDK 默认 32、step hook 40、两种 hook 同开 42 个边界案例及各 4 个 capture/filter 均通过。
- 真实游玩时的新参考对 `artifacts/dynamic-kernel-inline-native-01.*` 已捕获，depth=1、pending=0。
  实际 private wrapper 的 reference/compiled CPU 重放同样全部零差异，任何外部通道立即失败。
  报告 `artifacts/dynamic-kernel-inline-oracle-01/report.json`。
- **输入脚本修复**：单份 PAD report 有时漏收暂停/恢复，现改为 4 reports、550 ms 并等待菜单稳定。
  `hc-inline-pad-contact-20261102.jpg` 已目视核对游玩→中文暂停菜单→恢复，不能把旧超时都当内核失败。
- 可靠新流程同棋盘 0→2→0 各 20 样本：均值 **14.85→14.45→14.35**，中位 15→14.5→14。
  六张最终帧完整；相对合计基线约 **-1.03%**，**没有整体 FPS 收益**。解释器线程约 0.88→0.62 核，
  瓶颈仍在其它路径；保持内核默认关闭，不启用到普通游戏。前两份未完成比较均标不作为性能证据。
  详见 `docs/performance/inline-kernel-native-ab-20261102.json`。
- Probe **35020** 已停止。当前 mutable EXE `f1d2b4fe812ce02772e3f6421c83f2b505d2c2ff29cf00dc90c242e6eada5e01`，
  PDB `c076073ec2aebfb3b687c4aa6259b924cd9ebf64e54e293cffb065751187774a`；后续构建后不要拿它解旧 RVA。
- 英文汉化表和三份通关档均保留。视频清点 **45 段共 46.41 分钟**，含 8 个教程；
  `artifacts/l10n-movie-inventory-20261102.json`，视频画面英文核对尚未完成。
- 下一步：几何路径仍约 1 核，继续从 8770/8318 搬运与调用成本入手；同时补视频英文候选核对。

## 06:23 暂停交接（用户要求“收拾一下，等会继续”）

- **用户要求暂停**。自有 Probe **73480** 及 launcher **80040** 已停止；所有构建、CDB
  和测试进程已结束。普通用户游戏 **101072** 及正常 launcher **88240** 保留，未操作其输入。
  旧只读 watcher **14560** 已到期，无需误报为运行。清理记录：`artifacts/pause-cleanup-20261102.json`。
- 英文表交付仍是 `outputs/ignition-l10n-review-20261102/Ignition_英文汉化校对表.xlsx`，
  370,568 B，SHA256 `a42a8be282ff12a6468eb03031eeb13f63e660a0874b4e9430a1b5c554d36747`。
  1,903 原生英文 TEXT、708 人工参考；图片/脚本候选单列。文件已入 Git，未覆盖用户编辑。
- **第三关原生档启动接续已完成验证**：隔离副本实际读取 PROFILE.DAT 并接续 Comic1_4，
  最终 backbuffer 可见中文“看吧，没那么糟。”；`THIRD_WIN.json` 已更新。
  `docs/saves/third-win-boot-resume-20261102.json` 保存元数据；三份通关 zip 均保留。
- **VBMI 已做真实同棋盘对照**，同进程、同 EXE、1×、cap30，0→2→0 各约 20 秒。
  均值 **13.4905→14.2267→13.5238**，约 **+5.324%**，六张首尾最终帧均完整游玩。
  仍不是 30 FPS，更不能当作前台 FPS。`docs/performance/vbmi-native-ab-20261102.json`。
- 这份性能/热点采样的冻结二进制在 `port/ds-ignition/build-release-vbmi-profile-20261102/`：
  EXE `89ac578f386b6f4df0e8cdebd9f91bffd2de57a48afeb319ce6245e95cd9e172`，
  PDB `434dd85436fe1c8ad7ec75d710ce4c903e77eabba29c35624ae6ccfac64f37a1`。
  后续 mutable build 已变，不能用新 PDB 解这些旧 RVA。
- 新采样确认另一约 0.9 核线程仍运行 image 2 的高地址解释器，0x36800 尤热。
  旧名 `edge-inflate-interpreted` **不证明这是 inflate**；其中实际有大量 FMA/shufb。
  选取 **36498..36E58 共 2,496 字节**，外部 callee **33348** 保留实时解释。
- 当前 **`PORT_DYNAMIC_KERNEL` 实验未验收**，默认 OFF；private Probe 编译为 ON，
  但其 runtime **mode 2（新编译体）从未启用**。0=原分派，1=真实解释参考，2=待验新编译体。
  每次分派逐字节核对全部 2,496 字节及 image/IRQ/return 条件；不匹配继续旧解释器。
  SDK 可选 lookup hook 默认不编译，启用时覆盖 rejoin 和 indirect 两条路径。
  默认 32 种、hook 34 种边界模式及各 4 个 capture/filter 测试已通过。
  此 SDK 检查点提交 **9ce6c4a**；早前 VBMI helper 提交仍为 **0fa08e6**。
- **原生参考入口/返回对已经采到**：`artifacts/dynamic-kernel-native-03.*` 六份文件完整，
  before/after 代码均匹配 manifest，返回 37300，host_depth=0，return 的 trampoline=1。
  这是从隔离副本启动时的实际输入/输出，不能称为已过 CPU oracle 或 HC 性能验证。
  完整散列与待办：`docs/performance/dynamic-kernel-capture-pending-20261102.json`。
- 首两次捕获没有有效返回对，均已停掉。参考路径已改用显式 `spu_interp_run_until` 边界，
  并保留 SPU_RET 的 host_depth=0 转移约定。03 的 trigger 在启动前放置，成功采到。
  暂停页上 kernel 模式 ACK 可能因不再进入该核而超时；03 最后的 mode0 写入后即属此情况。

### 恢复后的第一步

保持普通用户游戏不动，先运行：

```powershell
scripts/replay-dynamic-kernel.ps1 `
  -Capture artifacts/dynamic-kernel-native-03 `
  -Generated port/ds-ignition/build-release-probe/generated_dynamic_kernel `
  -OutputDirectory artifacts/dynamic-kernel-native-oracle-01 -SpuVbmi
```

必须让 reference 和 compiled 两种均对真实 native after 的全 128 GPR、256 KB LS、
10 个控制字段和 trampoline 通过；任何外部通道访问必须失败，禁止跳过 DMA 冒充成功。
如果 compiled 卡在 callee 33348，检查生成 stub 的 bounded-drain 路径，不能略过它。
通过后才可用隔离 Probe、kernel 0→2→0 做同棋盘比较；先处理暂停页不能即时 ACK 的情况。
`measure-probe-simd-ab.ps1` 已增加 `-Feature Kernel`，但该分支尚未实际跑过。
全目标仍未完成：三类稳定 30 FPS、全路径字体、视频烘焙文字等仍需继续。

## 05:20 最新状态（优先于以下历史）

- **先交付英文汉化表**：`outputs/ignition-l10n-review-20261102/Ignition_英文汉化校对表.xlsx`，
  370,568 B，SHA256 `a42a8be282ff12a6468eb03031eeb13f63e660a0874b4e9430a1b5c554d36747`。
  原生主表 1,903 条、1,723 机翻初稿、708 条人工参考全部保持；旧 ui-v2 文件未覆盖。
  主表和候选页均已严格回导，ID/原文/散列校验通过，3 个导入保护测试通过。
- 新增图片英文核对 15 行、脚本英文候选 145 行、全目录覆盖 306 行。
  `audit_assets.py` 只读解析全目录 172 个资源容器，已清点目录内未发现漏提 TEXT；
  提取 364 个非字体英文/共用图像帧，去重 338 张，本地 WinRT 英文 OCR 全部跑通。
  SBN 仅扫描可打印 NUL 串候选，不把短字节噪声或内部查找键当作已证实可见文字。
  displayoptions/endofgame 共用 bytecode，索引别名已保留，不误判为两个独立代码块。
- 门禁 `LOCKED / ACCESS DENIED` 已读图核对并附中文初稿；磨损便签需转写。
  图片/脚本校对单独回导 JSON，**不冒称已写入游戏**；45 个视频烘焙文字仍待查。
  `docs/l10n/english-review-20261102.json` 与 artifacts 下 DELIVERY 保存完整范围与散列。
- 真实几何 **8770 入口和 native 返回**成对采集完成：`geometry-caller-8770-native-01.*`。
  原始函数与新 VBMI helper 的 Windows CPU 重放均对实际返回的全部 128 GPR、256 KB LS、
  9 个控制字段零差异，任何未采集外部通道读写立即失败；不能把有 DMA 缺口的旧 replay 当此证据。
- SDK 新 VBMI shufb 经过 GCC/Windows 全 256 selector × 16 位置及各 200 万混合/普通/特殊向量；
  Windows direct/runtime 均通过。仅在编译指定 AVX-512VBMI/VL 时启用，默认旧 SSE 路径不变。
  这是 helper/CPU oracle，**尚未测 VBMI 的原生 FPS**，下一步才接入私有 Probe 做同棋盘对照。
- 本轮英文表与工具提交 **44231d9**，SDK VBMI/helper 提交 **0fa08e6**。
- `PORT_SPU_RUNTIME_SIMD` 仅给 SDK interp/channels 加 SIMD；当前私有 build 开启，默认 OFF。
  该次 bounded 中位约 14，未逐帧验收，不作为改善结论。当前 mutable Probe SHA
  `75807c85727f8327bb548dc83e0807ccce2a3675e43317fee84101be1f042651`。
  原配套 PDB SHA `141bf431ac2bf6c97b7b35ebe4cbaac1c0e1c11015ee15683a6b975923a5c66b`。
- 所有自有 Probe 已停止，普通游戏 **101072** 保留。用户当前 PROFILE 与第三关快照散列相同，
  未改进度；只读 watcher **14560** 于 05:14 启动，约 06:14 到期，状态文件
  `artifacts/save-watcher-audit-current.json`。勿只看旧 launcher 的 watcher 字段。
- 全目标仍未完成：三类稳定 30 FPS、第三关档的启动接续、全路径中文字体、视频文字仍需推进。

## 04:20 最新状态（优先于以下历史）

- 自有 Probe **74328 已停止**；普通用户游戏 **101072** 保留，未操作或替换。
- 8318 的原始 C/H 和函数体按散列固定。新生成器仅在 build 里生成实验副本，
  以 SIMD 局部变量保留 r2–r79，6 个出口写回；r0/r1 原位置不动。诊断打开时走原函数。
  `PORT_GEOMETRY_LEAF_REGS` 默认 OFF；当前 private Release Probe 开启此编译选项，
  但运行时 `DSIGN_GEOMETRY_LEAF` 默认仍为 0。普通用户二进制未动。
- `geometry-leaf-8318-native-01.*` 为真实游玩现场；LS 模块与原 ELF 完全一致。
  Windows 全 128 GPR、256 KB LS、返回/中断/host_depth/实际 wrapper/诊断回退
  共 5 例零差异。78 个 u128 locals 很慢，改成原生 SIMD 后同一 5,000 次重放
  0.185771→0.147862 s。不能把这个 20.4% 内核降耗冒充 FPS。
- 同一原生棋盘关闭→开启→关闭各 20 秒：**均值 14.35→14.70→14.35**，
  中位 14→15→14。六张首尾最终帧已核对完整游玩；实际仅约 +2.4% 初步提升。
  `geometry-leaf-native-ab-report.json` / `hc-leaf-ab-*-20261102.json`。
- 运行时控制文件 `DSIGN_GEOMETRY_LEAF_CONTROL` 仅每 100 ms 检查一次，
  helper `set-probe-geometry-leaf.ps1` 校验 Probe PID/路径并等待 native eligible=1 ACK。
  Start 打开暂停，在 Continue 按 Cross 恢复，保持此前内部输入约束。
- 当前 binary SHA256 `d0a16e28ba323422cdc768ca75d627c2f57bfe99216ca1baab66e44432aa488f`，
  PDB `d528b4260938f0c61e22a64ef05ccbe589d60df08b536b2c4da982cdea78de4f`。
  旧 RVA 均有对应归档；不要拿当前 PDB 解旧地址。
- 下一热点 **8770** 约 701 C 行，条件调用 107F0（mailbox）和间接 callback，
  正常默认路径会调用 8318。不能直接当纯 leaf；先采它的入口及 native 返回状态，
  CPU 重放遇到外部通道必须直接失败，证明实际路径闭合后再处理调用边界寄存器同步。
- 汉化交付仍为 ui-v2 表，1,903 英文 TEXT/708 人工参考；图片/脚本候选及第三关
  归档开机接续依然待做。没有因本轮微优化缩小 600 万目标或标完成。

## 03:30 最新状态（优先于以下历史）

- 自有最终 Probe **56216 已停止**。普通用户游戏 **101072**（11/1 23:02:37 启动）
  始终保留，未替换文件、未发送输入。当前 probe-current 指向已测完停止的会话。
- 新 SDK 提交 **6868aa4**：精确 AVX-512 RTZ/SAE 浮点和可选 live decode cache。
  CPU 是 Ryzen 9950X，AVX-512F/VL 可用。Windows/GCC 各 446,840,832 通道
  加 800 万随机/边界/零值案例逐位一致。主机 MXCSR 不变，扩展范围仍走原实现。
- `build-release-probe` 当前为 RelWithDebInfo + `PORT_SPU_AVX512_RZ=True`，
  普通 `build/DSIgnitionRecomp.exe` 未动。入口脚本支持 `-SpuAvx512Rz` 并检查 CPU/OS。
  最终 Hardware Crack 两个完整游玩窗口各 20 样本，**中位 15，15–16**；首尾四帧已核验。
  早前发布基线中位 13，但随机装饰不同，只是初步改善，远未达 30，亦非前台 FPS。
- 最终 EXE SHA256 `61d88c77be52d73314a398a1245d4c7c6168fab4f8cf2461d479cd3275f08927`；
  PDB `579982d25b44839742f3cbaef47ebd36301c2866ecd1f53dd8c43ab11f8f0e21`。
  新二进制尚无独立复制归档；有 PDB 依赖的旧采样已经绑定相应冻结目录，不要误用。
- 解码缓存开/关都约 13，默认关闭。额外 lift、raw geometry、D3D12 输入掩码也仍为实验。
  详见 PERFORMANCE.md，不能把失败页/暂停页的呈现率当游玩性能。
- **内部输入注意**：Start 打开暂停；在“继续游戏”按 Cross 才恢复，Start 不负责关闭。
  第一份 timer 测量仍是暂停页，已标无效；最终同棋盘 timer 对照首尾完整游玩，均中位 15。
- 采样已定位几何 8318/8770；`sample-probe-thread.ps1` 验证自有 PID/TID，只读 context，
  短暂挂起后在 finally 恢复。`hc-playing-thread-*-symbolized.json` 绑定
  `build-release-cache-20261102`，与现 mutable release 不同，散列已记录。
- 汉化最新仍是 **ui-v2 校对表**（下文完整路径/散列），1,903 英文 TEXT，708 人工参考。
  `l10n-ui-v5-quit-confirm-native.jpg` 已实际显示修订后的中文退出进度警告；
  35 文件回封已过，其他五条修订和图片/脚本候选仍需逐路径确认。
- 三份通关归档全部保留；第三关快照的开机接续仍未验，不能标为已完成。
  下一步优先几何寄存器/搬运优化的真实现场对照，再测其它两类/第三关接续。
  C 盘可用空间约 1.7–1.9 GB，避免无意义重复复制 EXE/PDB，不删除用户原数据和通关档。

## 02:50 最新状态（优先于下文历史）

- 自有 Probe 80020 已停止；普通用户游戏 PID 101072 保留。只读 watcher 92356
  已于 02:10 到期，不再误报为运行。不要复用已停止 Probe 的 PID。
- 最新修订表 `outputs/ignition-l10n-ui-v2-20261102/Ignition_英文汉化校对表.xlsx`：
  1,903 条英文 TEXT、1,723 机翻待校对、180 保留，708 人工参考完整保留。
  只修正 6 条机翻 UI 记录；英文原文/ID/人工字段及已有非空备注均保持。
  严格回导通过；3 条空备注新增长文本编辑提示。旧交付文件未覆盖。
  SHA256 `53048baa8c974b252532c3ed73b0fc91639cecf1edf1b5ceb71c159195f87cd5`。
- 新资源 `l10n-native-build-06` / `l10n-hdd0-full-mt-ui-v5` 35 份文件回封重读通过。
  此版已原生进入 Hardware Crack；修订的失败弹窗还需实际出现后核验。
- 几何补充 lift、未压缩 ZIF/ZIG、D3D12 着色器输入掩码均已做实测，
  尚未证明能改善 Hardware Crack 约 13 的后台呈现率，保持实验开关。
  CPU 现场 replay、文件格式测试及 DXBC/顶点测试通过；详见 PERFORMANCE.md。
- 长时间挂到失败页的 30 presents/s 排除出游玩性能。新短窗口测量工具记录
  首尾原生最终帧、二进制/PDB 散列与明确环境参数，仍不等于前台 FPS 验收。
- 当前冻结的可符号化二进制在 `build-release-masked-20261102`，不要替换其 PDB。
  主线程采样偏等待/睡眠；SPU 动态高 LS 代码仍需继续追查，不要盲目按原 ELF lift。

## 后台发布配置与性能热点（01:23，优先于历史）

- **01:42 最新结果**：全部自有 Probe 均已自动停止；正常用户 PID 101072 与只读 watcher 92356 保留。当前 probe-current 指向已停止的 `20261102-013740-019`，不要复用其 PID 发输入。
- `SPU_INTERP_STATS=5` 的 9 份报告已保存 `hc-interpreter-stats-reports.json`。末两窗 22.6–23.6M interpreted steps/s；页热点 image 2 在 34000/36800 等处，入口热点 image **202**：BC0C/BC44/D1CC/FE8C/FEB4/FF00/FF14/FF2C（每 5 秒约 59–60K 次/入口）。统计是诊断，非无干扰性能测量。
- SDK 新增 `SPU_INTERP_CAPTURE` 可按上下文 IMAGE、代码 OWNER、PCMIN 筛选，输出 LS/GPR/JSON，一次且不改 guest 状态。**geometry 的上下文 image 本身为 202，不是 2**；第一次 IMAGE=2+OWNER=202 没匹配，正确用 OWNER=202、IMAGE=-1。实际保存 `geometry-202-interpreted.*`，PC BC0C，r0 D1CC，r1 18EA0。
- **关键证据** `geometry-202-capture-comparison.json`：LS 4000 起 56,320 字节与 `spu/jobmods-wrapped/spujob_21C3442AD039099A_56320.elf` LOAD 段完全相同，0 字节差异。上面 8 个入口在当前生成源码均没有函数定义；优先补静态 lift 入口，而不是跳过工作/伪造几何。
- 下一步查 `tools/ps3recomp/tools/spu_lifter.py`：支持 `--extra-funcs`、`--return-entries`、`--merge-chunks`、`--symbol-prefix`；FE8C 是现有代码的调用返回点。推荐生成独立补充模块/入口并仍注册在 image 202，保留原可用生成物作对照；原源码都在忽略目录，需把生成步骤与种子纳入 Git。尚未实施额外 lift 或查找缓存优化，别把诊断当成已提速。
- image 2 另抓 `edge-inflate-interpreted.*`：PC 36E58、r0 711C；原始 ELF 是 Edge Zlib。高 LS 34000/36400/36800 的 64 字节内容在静态 ELF 和低 LS 未匹配，是否运行时生成/另行加载待查。不要直接假定整体搬移后套旧 lift。
- SDK 实际解释器 handoff 16 模式、捕获成功/IMAGE/OWNER/PC 三类过滤均通过；dispatch-miss 与 fatal 场景通过。修复该旧测试缺少 guest_clock.c 导致的链接失败。Windows Release Probe 已构建并在真实游戏跑完相同边界。

- 根提交 `8049b95` 保存完整中文工具/字库/默认字幕/后台 Probe；SDK `1f245ea` 保存 hidden/no-host 隔离。后续发布构建、采样助手与本节证据已验证并另行提交；SDK `6be3f92` 保存解释器现场捕获与回归测试。根仓库最新提交以 git log 为准。
- 第二关 zip 已实际开机接续 `Comic1_3 → HCManual1 → Hardware Crack`，`SECOND_WIN.json` 的 boot_resume_verified 现为 true。第三关副本仍未开机验 Resume，不要混称已验证。
- Hardware Crack 后台最终帧 `hc-full-mt-native-final.jpg` 完整显示棋盘/光束，`hc-native-chinese-pause.jpg` 暂停菜单也已中文；未声称消除了用户所有显示异常。
- 独立 `port/ds-ignition/build-release-probe/DSIgnitionProbe.exe` 已构建并启动验证，不改普通 Debug 目录和用户进程。正常启动仍指向原 exe；尚未切默认。
- 同关后台计数 Debug 中位 9（20 样本，8–9），RelWithDebInfo 中位 13（30 样本，9–14）。两次随机装饰不同，不能归因全部 CRT，更不能当作前台 FPS 证明；仍未达到 30。基线/限制见 `PERFORMANCE.md`。
- `main.cpp` 新增 Windows opt-in PS3_SAMPLE 调用（C++ linkage 在 extern C 块外）；`analyze-native-samples.py` 以匹配 PE/PDB 离线符号化真实 RVA。采样会显著扰动性能，不能混入上述基线。
- 稳态 4,558 栈快照里 175 在 exe 内，热项含几何 image 202、SPU interpreter/decoder/lookup 与 RSX 属性读取；不能将含等待线程的采样比例冒称 CPU 时间百分比。
- 当前正在跑 `hc-interp-stats-20261102`、session `20261102-012325-594`，PID 90036（以 probe-current 为准），`SPU_INTERP_STATS=5`、关闭 PS3_SAMPLE，20 秒延迟后抓最终帧并自动只停 Probe。日志 `artifacts/hc-interp-stats-start.log`，后续读取该 session stderr 的 `[spu-interp]` 入口/页计数。
- 只读用户存档 watcher PID 92356，约到 02:10，`native-saves-20261102-monitor.jsonl`；正常用户 PID 101072 未输入、未重启、资源未替换。
- SBN 包索引已校验解析：前端 41 脚本 625 个 ASCII/NUL 候选串，存档 3 脚本 23 串，`l10n-sbn-index-audit.json`。含大量程序名/日志，仅排查归档，不是已确认可见文字，也没有盲改字节码。

## 全量中文回灌与独立后台验证（00:50，优先于历史）

- **更新 01:05**：STZ 外审计发现独立 `paassets_en.dat` 的 6 条 TEXT，其中 `SECURITY LOCKDOWN:` 翻为“安全封锁：”。已加入提取/构建/回灌。当前完整表为 **1,903 条 / 1,468 去重，1,723 条机翻、180 保留，35 份英文资源**，原 1,897 个 ID/原文/散列不变，26 条已有备注保留。
- 最新 XLSX `outputs/ignition-l10n-complete-20261102/Ignition_英文汉化校对表.xlsx`，SHA `e15241fa6542647e8282632caa6386f8201931c94c266f514090e1d7daa7ba70`，严格导回全部 1,903 条通过；旧两版都保留。规范 catalog 为 `artifacts/l10n-complete-text/catalog.json`。
- 最新正确构建 `artifacts/l10n-native-build-05`，HDD `artifacts/l10n-hdd0-full-mt-v4`；独立 DAT/REL/GPU 一起复制到实际 packetattack 目录（不能通过原始资源 junction 写入）。旧 build-04/v3 是可用的 STZ-only 版。
- 全新字幕 ON 默认档已实际启动并读入 PROFILE.DAT 2048 字节，直接进入 Comic1_1 并看到第三句及后续中文对白。`full-mt-default-on-contact.jpg` 为真实最终帧字幕区域，仅作内容验证，非性能证明。新档默认值、SFO 与游戏原生文件散列完全相同；4 项回归通过。
- 额外资源清单 `artifacts/l10n-resource-inventory.json`，非 STZ 字符串审计 `artifacts/l10n-other-formats-audit.json`。脚本 SBN 仍有日志/内部标识/可能界面字串待类型与调用核实；图片烘焙文字亦待专项检查，不能称全部视觉汉化完结。

- 英文 34 包、1,897 条已全部机翻建包；1,640 条实际内容变化。新 `fonts.py` 按原生字号追加狮尾快剪黑 BC2 页，并保留原英文字形、字距、控制图标及纹理字节。新帧 hash 递增，修正初版随机追加破坏查找顺序的问题。
- 当前正确构建 `artifacts/l10n-native-build-04`，隔离资源 `artifacts/l10n-hdd0-full-mt-v3`。build-01/02 与 full-mt-v1 是失败/废弃实验，不要使用；build-03/v2 是可用旧版。
- 最终 backbuffer 已实际见到中文对白“快点，该死！”、“已暂停”、主菜单、帮助/设置、字幕设置及保存警告。见 `artifacts/full-mt-native-*.jpg`；原片第一幕本身有电视雪花，原 BIK 已核对，不是字幕/电影解码出错。
- **不代表所有剧情分支/三种小游戏字体已逐路径加载验收**；build-report 的全量 native_load_verified 继续 false。
- On/Off 等 5 个短菜单词的机翻语境修正已进入 `draft_overrides.json`，仍未人工审定。新版 XLSX：`outputs/ignition-l10n-20261102/Ignition_英文汉化校对表.xlsx`，仍是三表、1,897 英文行和 708 人工字幕参考。全部条目已从新 XLSX 严格导回校验；旧交付文件不覆盖。
- 原生菜单开→关→开验证：PROFILE.DAT 字节 23 为字幕 bool；仅该字节及偏移 0、8 的求和字段变化，恢复开启后与原 ON 档逐字节一致。
- 新鲜未开始故事的原生档已采集，`initialize-native-profile.py` 生成与其完全相同的 PROFILE/SFO，只给新目录默认字幕 ON；已有/部分存档不动。全新默认档开机读取测试在独立 Probe 进行中，结果以 verification JSON 为准。
- 后台 `DSIgnitionProbe.exe` 使用独立存档/PAD/速度文件/HDD1，隐藏不激活、静音、`PAD_NO_HOST=1` 禁止读取物理手柄及发送震动。实际 HLE 9 模式测试通过。隐藏帧可验内容，不能充当前台 FPS 证明。
- `build-probe.ps1` 复用当前对象另链接 Probe，随后恢复 CMake 正常输出名，不覆写正在运行的 exe。`start-local-probe.ps1`、`send-probe-input.ps1`、`capture-local-probe.ps1` 提供自主推进与最终帧采集。不要调用会杀正常进程的旧 drive-local-test.ps1。
- 用户正常游戏 PID 101072 仍在运行；禁止重启、输入或覆盖其资源。当前 Probe 状态只读 `artifacts/probe-current.json`，不要用旧 PID。

## 600 万目标与英文 XLSX 交付（23:50，最高优先级）

- 用户新建 6,000,000 token 目标：汉化与三类小游戏全面优化。随后指定**先汉化提取、交 XLSX，只翻译英文**，性能优化后置。当前 goal active，绝未完成整个目标。
- 英文全量提取：34 个 *_en.stz，共 1,897 条 TEXT，1,465 条去重。全部 170 个语言包解析通过，32,890 个重定位字段校验通过；工作簿仅放英文，不混其他语种翻译。
- 机翻：1,722 条记录（1,445 条去重文本）已补齐中文初稿，175 条 Empty/数字/符号保留。Google 机器初稿与 Codex 机器补译/控制符修正混合，全部标为“待校对”，不冒充人工成稿。
- XLSX：`outputs/01a19513-88e9-7653-887c-35562d0fbad5/Ignition_英文汉化校对表.xlsx`。三表：游戏汉化表、已有人工字幕（708 条，剪辑版时码，不自动对齐）、提取核对（34 包）。最终散列/验收入口 `artifacts/l10n-export/DELIVERY.json`。
- 从最终 XLSX 重读校验全部 1,897 个 ID、原文、两项 SHA 与控制符通过，机翻 1,722、人工作稿 0；人工回填、错误原文、重复/缺失 ID、丢图标的负例校验通过。公式无错误，三表已渲染核对。长文本完整保存在单元格，可展开编辑栏。
- 自包含新工具 `tools/ignition_l10n/`：提取、机翻缓存、Artifact Tool XLSX 导出、严格导入、二进制格式解析。原有 localization/ 与旧提取脚本不改动、不误提交。
- 已通过长中文 TEXT 重建、STZ 重开与其他 chunk/纹理保留验证；**全量中文字库/原生加载尚未完成**。图片烘焙文字不属于 TEXT，不能称已 OCR。目标剩余：中文字库/PTEX 全量导入，字幕默认开，三种玩法显示与性能优化（Hardware Crack 用户报告约 7 FPS且显示异常）。
- 更正进程状态：23:54 单独查询确认 PID 101072 仍在运行，路径为项目 DSIgnitionRecomp.exe。先前混合 PowerShell 输出被误读成进程不存在；该判断撤销。不要重启或打断这个用户会话。三关通关 zip 和隔离恢复副本均保留。
- 禁止 Computer Use；内部 PAD 自主推进已获授权。不要打断用户正在操作的窗口。

## 第三关用户通关档已归档（23:15，最高优先级）

- 用户亲自打赢 Hardware Crack `hardwarecrack/hack_1_3.crack`，同时报告该关卡卡顿且显示异常；尚未捕获异常发生时的最终帧，不能声称第三关图形已修好。
- watcher 于 23:14:54 自动归档；另存 `first-win-verified-third-win-user-20261101-231547-022993.zip`，4 文件 SHA-256 与原生校验通过。
- 新恢复副本 `third-win-verified` 校验通过，入口 `artifacts/THIRD_WIN.json`；未重启验证 Resume 落点。
- 当前用户仍在本机游玩，禁止重启、发输入或替换正在使用的资源。二关归档与首关原始 zip 均保留。后台正在做汉化格式解析和全量表导出。

## 第二关用户通关档已归档（23:09，最高优先级）

- 用户已亲自打赢 System Override。原生日志写 PROFILE.DAT 并进入 Comic1_3.bik。
- 自动 watcher 已在 23:09:00 归档，另存独立命名 `first-win-verified-second-win-user-20261101-230924-299893.zip`，4 文件 SHA-256 与原生校验通过。
- 已恢复到**全新** profile `second-win-verified`，逐文件 hash 一致；`artifacts/SECOND_WIN.json` 记录入口。尚未重启验证 Resume 落点，不能把副本校验称为开机读取验证。
- 第一关原始胜利 zip 仍保留。当前用户继续在本机窗口玩；禁止重启/发内部输入。后台汉化工作照常，不修改正在运行会话的资源。

## 当前第二关已恢复完整画面（22:58，优先于以下历史）

- 用户将目标重新设为 5,000,000 tokens，当前只要求眼前 System Override 小游戏能正常玩；汉化全量机翻导入、人工表导出仍列为后续。
- **实际中央六边形网格已显示，单位能派出、移动、攻击**。最终呈现证据为
  `artifacts/system-inline-native-final.jpg`、`system-inline-mixed-units.jpg`，均来自移植程序真实 present-only GPU 抓帧，绝非教程参考。
- 明确根因：NV4097_INLINE_ARRAY (0x1818) 完全未处理。一份 200,000 方法 trace 有 25,284 个内联顶点字，原来全部丢弃；房间的 indexed/SPURS 几何不受影响，所以只看见房间和 HUD。
- SDK `605f3e0` 处理跨 FIFO packet 内联顶点，END 时通过普通 draw_arrays + shared vertex fetch 上传；不借用/覆写 guest RAM。测试 7 项通过，旧源负对照确实丢绘制；label 生命周期回归也通过。
- SDK `344350c` 保存本轮 fence 优化和定向 GPU 诊断、延迟 SPU interpreter gate，均默认关闭诊断。
- 当前 `20261101-225144`，profile first-win-verified。完整静止局面实测约 28–33 FPS；后续热缓存 60 样本中位 39，范围 24.61–44。当前上限 60，后续手动游玩会使用 30 上限避免过快。
- 已验证 Cross 派出红色病毒；Circle 派 Cycler 与 Cross 混合测试中。自动保存监测仍启用，目前未声称第二关通关；首关原始胜利 zip 始终保留。
- 诊断细节：`artifacts/system-override-debug-notes.md`，混合派兵已验证，未取得第二关通关存档。当前已重新以 30 FPS 上限开到这一关，自动脚本到位后停止输入，窗口交给用户；汉化工作只在后台读写文件。
- 禁止 Computer Use；内部 PAD 自动测试已授权。localization/ 和旧提取脚本仍是本地既有文件，禁止 git add .。

## 第二关与最新修复（21:42，优先于下文）

- 首关胜利档已实际重启验证：直接加载 Comic1_2，不必重打首关。
  `artifacts/FIRST_WIN.json` 已将 boot_resume_verified 置 true。
- 第二关 System Override (`packetattack/hack_1_2.tur`) 中央六边形战场仍空白，
  仅边框、技能 HUD 和少量单位红色轨迹显示。用户截图与 GPU 最终呈现一致。
  之前工具显示的完整六边形网格是从原始 SOManual1.bik 提取的参考帧，绝非移植成功图；
  已向用户澄清并道歉。后续任何参考图必须明确标为参考，不能当原生验收。
- 找到并修正可复现的翻页时序错误：gcm_flip_into_fifo 接近 fragment 尾部时
  因沿用通用 ring 的 4KB slack 返回失败，_cellGcmSetFlipCommand 回退立即翻页；
  旧几何未完成就提前放行，描述符随后复用。新 helper 对 fragment 保留 JUMP 字，
  空间不足先切片后排队；wait-label 变体同样保留 acquire，不能由调用者写 label。
  负对照在 near-full immediate flag 断言失败；新版三项场景及其他 GCM 回归全部通过。
- 旧现场 job/预留总数相等，但 2、35 或更多旧 hole 遗漏并在新 hole 重复执行；
  命令取出到分配 lane、以及 descriptor staging 内均未测到改写，不能盲加 prefetch。
  翻页修正后长测超过之前卡点，抽查旧 8000 预留零遗漏/重复，未再产生 self-JUMP park。
  这只验证该停滞修复，不代表第二关中央战场修好。
- PERF 新 GPUWAIT 计时表明旧 guest 项包含 recording 以外 GPU 等待；已改名 outside recording。
  移除无新 ExecuteCommandLists 时重复 fence 等待；当前空场景计数约 25–37 FPS，
  绝不可当作完整玩法性能。用户明确不接受 6 FPS，先以实际完整场景稳定 30 FPS 为目标。
- 当前正给 `rt 4eb0000` 定向抓帧：trigger 支持 rt HEX，且保留完整 offscreen 资源、
  当前 VP HLSL、最后一 draw 的顶点/索引/常量。最新 `drive-map-capture.log`、
  `local-debug-current.json`。当前无连续任务 provenance，减少诊断干扰。
- 禁止 Computer Use；只允许内部 PAD。新测试从 first-win-verified 接续，不覆盖原胜利快照。

## 首关胜利与原生进度档（20:45，优先于下文）

- 用户亲自打赢第一场 Trace Route；日志从 `hack_1_1.hack` 进入 `Comic1_2.bik`。
  当前窗口保留给用户，后续不得自行发输入或重启，直到用户要求继续接管。
- 原生 `cellSaveData` 已写 PROFILE.DAT，与启动前相比 22 字节变化；2048 字节
  的两项 BE32 求和校验通过。四文件快照：
  `artifacts/save-checkpoints/chinese-subtitles-on-first-win-user-20261101-204508-335599.zip`。
- 已将该快照恢复到全新 profile `first-win-verified`，4 文件 SHA256 校验通过；
  PROFILE SHA256 `272fce0e2bb227d4f500edbb89bffbf563cc65c80ba5103ac65d0b9a134709ec`。
  尚未重启验证游戏 Resume 落点；不要把文件恢复校验称为游戏读取验收。
  `artifacts/FIRST_WIN.json` 是入口。
- `watch-native-saves.py` 监测当前 session 原生存档，稳定 2 秒且校验正确后自动归档；
  session 更换后自行停止。当前输出 `artifacts/first-win-saves.jsonl`，只读监测，不发输入。
- 前一轮用户碰两个加速球后卡住，get=0x003A5350，仍是等待补写的 command hole，
  不限于 segment 尾部。该轮未出现新存档，现场 `artifacts/user-boost-stall.log`。
- 旧 store/bitmap provenance 会扰动锁与时序、降到约 6 FPS，已撤去。当前诊断改为
  `cellGcmAddressToOffset` 中在 PPU lr=0x1140A0、r31=start 时记录整段预留，
  仍为 LE14Q，source=3 是初始化前的预留记录，非实际写入证明；不修改 inline/coherency。
  当前 `hle-reservation.3.*.bin` / `hle-edge.lane*.bin`，尚未复现卡住，不能称修复。
- 帧率问题仍未解决；本机 RTX4090D 硬件渲染，不是 VM WARP。
  PERF 的旧 guest 项包括未计入 recording 的 GPU 等待，不能据此断言 guest CPU 90%。

## 最新进展（20:25，优先于下方历史记录）

- 用户已恢复任务，goal active，无预算上限；禁止 Computer Use，内部 PAD 自动推进已授权。
- SDK 新提交 `b286139` 修复 GPU 尚未读完资源就发布 release label；
  `feca649` 批量延迟发布，保留每个 token 的顺序。回归 7 项通过，旧版负对照失败 2 项。
  逐条 GPU 等待约 2–3 FPS，批量后约 13–19 actual presents/s；仍会卡住。
- 分段 FIFO 仍为未提交实验，仅 opt-in `GCM_SEGMENT_BYTES=4194304`。
  修复 flip 提前绕过分段回收的游标重置，fixture 旧版失败/新版通过，原生仍停滞。
- 约 25 万条缓冲 provenance 中，没有 descriptor 首地址等于卡点的执行记录；
  190.8 MiB guest RAM 与全部 live SPU LS/GPR 未找到该 EA 引用。
  但新定位到 PPU `func_00113E6C` 为同一 hole 每 128 字节写一次 self-JUMP，
  卡点可能在 hole 中部，因此上述首地址比较不能排除 job 填充不完整。
  不能凭此跳过命令或硬置 event flag。
- 正在追踪 self-JUMP 写入者：`RSX_SELFJUMP_PROVENANCE`，当前 LE14u64/112 字节记录，
  包括 EA/word、tid/source、caller 和 7 个 native stack 地址；仅 command segment 尾部。
  追加 4 个 u64 为 PPU r31/r29/r27/r30（hole start/end、descriptor、context）。
  第一轮遗漏关闭 lifted inline stores，零记录无排除力；已修正诊断开关并重测。
  第二轮（LE10Q）减慢至约 5–6 FPS，几分钟没有复现卡住；不能据此宣称修复。
  最新入口 `artifacts/local-debug-current.json`，驱动 `drive-selfjump-reservation.log`，
  停滞 `selfjump-reservation-stall.json`，分配 `selfjump-reservation.*.bin`，
  job 执行 `edge-reservation.lane*.bin`（LE8u32）。
- 中文两句清晰显示已验证；最新 atlas 保留全部 95 ASCII 原像素，BC2 而非 BC3。
  isolated HDD0 已安装；生产默认字幕 ON 尚未部署，profile 字段 475 未单变量验证。
- 所有最终画面抓帧使用 present-only；manifest 0 draws 可能是之前同步已提交，不能判黑屏。

## 暂停记录（已在用户明确“继续”后恢复）

用户需要占用前台，已停止本地 DSIgnitionRecomp.exe 与当前 run-port 启动器，
没有残留本任务 cdb；不再自动启动或发送 PAD 输入，等待用户明确继续。
当时已将 goal 设置 paused；现已按用户要求恢复 active。所有实验和调试数据已保留。

SDK 当前已提交：c2316c5 guard lifecycle、b692ff7 USER_COMMAND 顺序/GPU drain、
fa10bd7 最终呈现抓帧、39c46db shader/PSO cache。尚未提交的 SDK 实验包括
cellGcmSys.c 分段缓冲、spurs_job.c hole 诊断、test_gcm_segment_recycle.c 和runner修改。
根仓库尚有本次构建优化/驱动/存档脚本和文档修改未提交；有意保留原来的
localization/、提取脚本、gamedata/ 不暂存。

新增直接证据：image202 descriptor +0xDC 的 hole EA 的确会由 SPU job
替换自旋JUMP为0x00041740等绘制命令；旧未缓冲诊断约14万条记录全部完成
替换，但每次 fopen 大幅扰动时序（降到3FPS），不能拿该轮排除竞态。
已改为每lane持久缓冲FILE，最后一轮为 `drive-edge-hole-buffered.log`，
current.json 的 stamp/路径是准确入口。若恢复，先解析
`edge-hole-native-buffered.lane*.bin`（LE8u32/job），只输出摘要，避免长日志。
第一处真实未替换会落盘 unpatched.ls/.regs。观察到RSX停在旧self-JUMP，
但不能直接硬置事件标志/强行跳过当作修复。

原生中文两句已验证清晰显示；最新BC2-ascii探针保留全部95个原ASCII字形
像素，RELO不变。生产默认字幕On、完整翻译、其他小游戏、后期存档仍待推进。

## 当前用户约束与新目标（优先于旧记录）

### 当前未解决卡点（17:40，优先于下方旧日志）

- 根目标仍 active、无预算上限；未达成完整显示/稳定帧率/后续关卡存档。
- `b692ff7` 有序 USER_COMMAND + GPU drain 是已测试提交；`fa10bd7` 区分
  最终呈现抓帧和中间批次；原生中文两句已显示（下节）。
- 在原版录像对比后，仅可确认首关部分完整帧和上下摇杆使红线到上缘/
  下缘，以及原生暂停/选项曾真实到达；仍有缺层/套屏和后续停滞，不能
  宣称全流程画面正常。输入发送成功仅为 admitted，不能替代观察 UI。
- segment 方案仍是未提交实验：`GCM_SEGMENT_BYTES=32768` 会在 Boot
  卡住；`4194304` 能进关卡、经历32次back-JUMP而没有 resync，但约首关
  后几十秒仍停在未填 self-JUMP，get=0x007EB670，holeEA=0x107EB670。
  不可默认启用或称已修复。原生大小cmdSize=0xBFF000，不整除32KB；
  之前第一轮参数被拒绝实际仍走旧逻辑，那轮 A/B 无效。
- 停滞时两条 jc 都在 jg_wait；4个 guard 的 host pending=0,count=1，
  guest ncount也=1，无 SPU 直接 notify 未桥接的证据。不要盲加 bridge。
  EventFlag0x11000280 used=0x8000 是槽位位图；真实 slot0 waitmask 在+0x10，
  最新是0x0400，会轮转。旧日志把used或mode的0x8000当固定waitmask不可靠。
- 正在加直接证据：`SPURS_JOB_HOLE_PROBE=<prefix>` 对 image202 descriptor
  +0xDC 的命令空位记录执行前后。每lane输出LE8u32记录(jobEA,lane,holeEA,
  before,after,pc,status,stop)，第一次未替换self-JUMP会保存unpatched LS。
  当前运行 `artifacts/drive-edge-hole-probe-retry.log`，current.json是实时入口。
- PAD原子替换在 Windows 文件占用时也会抛 UnauthorizedAccessException；
  native-pad-io.ps1 已将它与 IOException 一并短重试。上一轮原子写失败
  导致驱动在Boot退出，不能当作几何测试结果。
- 最新探针 `artifacts/chinese-probe-bc2-ascii` 又保护了全部95个原ASCII
  字形的压缩块，逐像素校验通过，RELO不变；仅2条TEXT改变。isolated
  HDD0已安装此版。生产gamedata默认On还没部署；profile475字段未单变量
  确认。最近一次所谓“On-to-Off”操作实际在玩法中，diff为空，不是证据。

### 最新可复现成果（17:08）

- SDK 提交 b692ff7：USER_COMMAND 回调由错误合并改为有序队列；通知前
  D3D12 非呈现 flush+wait GPU。旧源码 5 条突发只交付最后一条，新测试
  10000 条突发、递归/并发泵、零参数以及 FIFO GPU barrier 全过。
- 同提交：持久 RT 模式禁用按尺寸猜测子视口纹理，避免把设备画面套进
  游戏屏幕。仍需长时间首关/其他小游戏比对，不代表画面已完整验收。
- 修正 PAD_FILE 写入竞争：native-pad-io.ps1 原子替换并重试文件占用；
  send-local-input.ps1 等游戏确认读取后再释放。旧一次 Set-Content 会偶发
  sharing violation，使自动驱动中止；驱动失败后不要再注入混合输入。
- 原生暂停、Help & Options、Settings、Subtitles 都已重新闭环验证。
  Subtitles 选 On 后须 Cross 确认，Circle 是取消并弹警告。
  `restored-native-test` 的原生 On 存档已备份，恢复到 `chinese-subtitles-on`，
  重启后能显示字幕，证明持久化有效。
- PROFILE.DAT 校验已推导并对两份原生文件验证：BE32 header=(总和,19,
  payload和,500)，payload 为 offset16 起500字节；payload和=所有 BE32
  的模2^32加和；总和=offset4起512字节 BE32加和。不是 CRC。On 这次
  原生保存变化了 payload 字节17、23、475，须再做 On/Off 单变量切换
  确认具体字段，不能先猜写。正常 gamedata 的 byte475 仍为0，默认On
  还没部署给正常启动路径。
- 原生中文两句已真正显示：D56F977A「快点，该死！」、7C32EE7F
  「搞定了，没那么难。」；字体狮尾快剪黑，英文原字形保持。
  证据 `artifacts/chinese-bc2-subtitle-strips.jpg`，运行stamp170559。
  修复点：(1) FONT glyph 第9个H是可绘制quad标记，非空格原字形全1，
  新字形写0会完全空白；(2) 字体纹理实际 DXT3/BC2，原生方法记录
  format=0x1C729（base0x87）；按 DXT5/BC3 写入会产生黑白点状字形。
  新 probe_ptex_subtitles.py 用显式4bit alpha BC2编解码，保留英文压缩块。
  仅两句是探针，未全量汉化；探针和原有提取/重包脚本仍保持本地未提交。
  当前 isolated HDD0 安装的是 `artifacts/chinese-probe-bc2/subtitles_proj_en.stz`。

### 验收纠正：以原版录像为准

最新（16:46 起）：发现 USER_COMMAND 完成回调错误合并。新测试在旧源码上
5 条只交付最后一条，6 项失败；新实现 5 条全部有序交付，10000 条突发/
递归泵/并发泵测试通过。新增 rsx_backend.sync，D3D12 非呈现 flush+GPU wait，
通知发布前消费完客体数据，与 RPCS3 #19549 的硬件验证一致。原生重放
20261101-164359 已持续推进到首关后半段，6 张实际呈现抓帧中未再出现此前
只剩发光边缘的帧；当前样本没有 LFQueue 满/几何 HALT。仍有 ring wrap
self-JUMP 恢复，尚不能宣称全流程修复。真实帧率后续 30 个样本中位约19.35，
40 FPS 是前期样本，不能当稳定帧率。正在验证可见操纵与逐段原版对照。

补充操作记录（2026-11-01 16:35 左右）：
- 默认新档字幕 Off，尚未完成 On 持久化；不能宣称两句汉化已显示。
- 新自动驱动通过增量日志、事件锁存、PAD 报告与中性释放确认，已再次约
  40 秒检测到关卡文件打开；这仅是加载证据。旧 tail 日志驱动会漏事件，
  进入关卡后仍周期按 Start，此前菜单自动操作和部分截图因此不可靠。
- guard 超过 20 秒退出已修为条件变量等待 + Shutdown 取消，21 秒续跑/
  Shutdown+Join 与 lane 回归通过；原生仍会卡在 LFQueuePush。
- 最新卡点：main 在 _cellSpursLFQueuePushBody，队列 0x11000200 满。
  RenderTask（ELF EA 0x24BB00，taskset 0x125DA000 task0）停在 WAIT_SIGNAL，
  对象为 EventFlag 0x11000280，slot0 waitmask=0x8000。该标志由 GCM user
  handler OPD 0x279D10 -> func_00107574 设置；它按对象 +0x44 计数器循环
  Set(1 << (counter & 15))，所以日志 bits=0x0080 等不是字节序错误。
- GCM self-JUMP park 默认仅等 50ms 就 resync 到 put，跳过的范围只补 fences/
  labels/flip，可能丢 USER_COMMAND 导致渲染任务永久等待。正在用
  GCM_PARK_GRACE_MS=1000 做 A/B；未确认根因，不可直接硬置事件位。
- 当前本机 CPU Ryzen 9 9950X，AVX2 可用。CMake PORT_OPTIMIZE_GUEST=ON、
  PORT_SPU_AVX2=ON、runtime O2；800 万浮点随机/边界/零值用例在 WSL 和
  Windows 都逐位通过。移到 VM 前需确认 AVX2 或 -SpuAvx2:$false 重建。
- 只用 CLI、内部 PAD_FILE、RSX 读回和非侵入 CDB -pvr，未用 Computer Use。
  CDB 必须 -netsyms:no -y <build>，避免符号服务器让目标长时间停止；
  .writemem 路径用 C:/...，反斜杠会被 CDB 当作转义而写错文件名。


用户明确反馈当前显示仍差得远，要求对照原版游玩视频。此前“原生完整
画面恢复”“转向已验收”的表述过早：目前只能确认几何命令和部分界面
恢复，画面正确性与玩法推进仍未通过。不要把下面的历史截图当作通过。
参考本地原版录像（用户已有素材），抽帧在 `artifacts/reference/`，
`reference.json` 保存视频路径；首关实际竞速约 2:35–3:15，教程 BIK
单独抽帧在 tutorial-*，两者必须区分。工具库存档 463a9ca 是阶段修复。
调试抓帧已增加 RSX_CAP_PRESENT_ONLY，避免把未呈现的中间批次当窗口。

后续新发现/待验收：PSO 256 项 FIFO 缓存会频繁失效，扩大并改 LRU、
精确 HLSL 字节码缓存和等价 PSO 复用仍在测试；不可宣称性能已修复。
另有 job guard 等待 20 秒后退出服务链的错误，暂停/菜单会触发；正在
增加真正的 Shutdown 取消及 21 秒等待回归。早先“音频队列导致卡死”是
未证实推断，已撤回。默认新测试档字幕实际为 Off，On 的持久化未验收。


- 用户禁止 Computer Use。**已明确允许 PAD_FILE 内部输入自动确认/跳片**，
  不需再问；需自主建立存档/配置复用和后续内容测试入口。
- 中文字体指定“狮尾快剪黑”，已安装 `SweiShearSansCJKsc-Regular.ttf`；
  英文可保留游戏默认。主任务仍是实际玩法缺画面，字幕进展不能代替可玩验收。
- 已创建无预算限制的 active goal；目标是玩法可见/输入改变状态、帧率节奏、
  默认字幕与汉化跑通。不要因当前阶段未完成就标记 complete。
- 本机 RTX 4090 D；旧“FPS”统计的是 render batches。新增待提交的真实
  `[DISPLAY] presents/s`、默认 `-MaxFps 60`、修正重复呈现与 60Hz tick。
- **几何输出的一个根因已修复，整体验收仍未通过**：几何链 priority 为 `00 00 08 08 00 00 00 00`，
  仅 SPU 2/3 的 ring 初始化；旧运行器忽略 priority，且只为 JOBCRT 模块写
  LS 0x1C8，Edge job 始终读 SPU 0 空 ring。现已选择合法 lane、同实例 job
  chains 互斥并为全部 job 发布编号。原生设备边框、赛道和技能 HUD 已部分出现；此前的转向/暂停验证
  受到错误自动输入干扰，需要重新验证；40000 条方法中有 543 indexed draws（此前为 0）。
  证据：`artifacts/job-lanes-native-small.jpg`、`native-steer-pause-small.jpg`。
- EA=0 的非零尺寸 DMA 输入段不能跳过，否则后续输入错位；专项旧实现
  失败 2 项，修正后通过。job/lane ABI 回归 24 项通过，两种链创建 API
  的选择回归通过；解释器显式 return boundary 回归通过。
- `scripts/drive-local-test.ps1` 已多轮自动约 37–42 秒进入首关，支持
  `-Stage Story|Gameplay`、`-Profile`、`-PauseAtTarget`、`-CaptureAtTarget`。
  `scripts/save-checkpoint.py save|restore` 使用原生文件，恢复必须新 profile，
  校验散列；旧 zip 和新 manifest zip 均支持。恢复档已被游戏读取；目前只有
  首关/设置存档，尚无后续进度。不是 CPU/RAM 即时存档。
- 临时 flat-view、文件 observer 和相关开关已移除，不能再复用旧直显截图
  作为完整修复证据。当前正式原生路径完整场景约 10–18 actual presents/s，
  Debug PPU guest CPU 约占 90%；`build-port.ps1 -OptimizeGuest -GuestObjectsOnly`
  在后台编译七个 PPU TU 的 O1 版本，完成后需常规 build 链接并重测。
- **汉化旧交接判断有误**：PTEX 是块序列，末尾独立 TEXT 块有 881 条 UTF-8 文本，
  FONT 有 201 个 Unicode 字形记录；已解析。`scripts/probe_ptex_subtitles.py`
  生成两句原生字符串和 14 个狮尾字形测试包，保留 RELO 和实际使用的 ASCII
  字形/压缩块。用户反馈两句未显示，**未验收**；PC 运行时叠加字幕和资源回填/
  PKG 两条路径都获用户认可。不能再称游戏资源没有原文或只依赖录像字幕。
- 隔离资源 `artifacts/chinese-probe-hdd0`，未改原始 D: 游戏目录；当前运行信息
  `artifacts/local-debug-current.json`。不要误提交本地游戏资源和 gamedata。
- SPURS job 202 的真正解释器 A/B 已完成，裁剪留下 60 个索引，未恢复
  画面；其本身不是根因。此前重入 lift 执行 0 条指令的初版结果无效。

## 本轮新增：操作速查与实验倍速

先看 `PLAYING.md`：完整键盘/XInput 映射、三个小游戏的中文规则与攻略链接。
方向键同时发送十字键和满幅左摇杆；游戏的 Cross 对应键盘 Z，键盘 X 是返回。
剧情原生跳过是两次独立 Cross；不要周期按 Start。

默认 1×，窗口聚焦时 F6 循环 1/2/4×，F7 恢复 1×。
工具提交 `583cce8` 修正 `PAD_NO_KEYBOARD=0` 误禁用键盘；
`82fc69b` 提供共享连续 guest clock、sleep/timer/SPU 接入和标题栏倍速显示。
宿主机用 `scripts/speedctl.ps1 -VM -Speed 2`，恢复用 `-Speed 1`。
两种 launcher 都有 `-Speed` 和 `-SpeedFile`；VM 默认 `C:\DSIgnition\port\speed.txt`。
倍速影响 guest elapsed clocks、SPU decrementer、sleep、周期 timer 和本项目 vblank；
不提高 WARP 渲染能力，未完成长片音画同步或真实玩法倍速验收。
SDK 默认仍为 1×，需重新配置 CMake 才能收集新 `guest_clock.c`。
本轮 `port-20261101-133319` 已恢复 1× 并进入 `hack_1_1`，最新三组正式
场景约 8.01/8.17/8.18 render batches/s，render_frame 占 95–98%，主要等 fence。

已读汉化会话 `01a192fe-edc9-7c32-bb6f-11fef35db017`。本地提取和外层封包完成，
170/170 往返与修改图集回读通过；尚未做修改资源的游戏内加载验收。
剪辑视频中文字幕不能直接套游戏时码，需字形/布局重建与分支时码对齐。
继续保留 `localization/` 和提取/封包脚本未提交，不混入本轮代码。

## 项目位置

- 工作区：`C:\Users\somjs\Documents\ChatGPT\HLEIG`
- 根分支：`codex/ds-ignition-bringup`
- 工具仓库：`tools/ps3recomp`，分支 `master`
- 游戏：Dead Space Ignition，`NPUB30269`
- 原生程序：`port/ds-ignition/build/DSIgnitionRecomp.exe`
- 私有 VM：`vm/winbox-dsignition/winbox-golden.vmx`
- VM IP：`192.168.92.143`
- VM 用户：`dsh`

## 当前有效证据

- 启动、EA/Blood/章节影片、标题菜单、`Ignition` 章节过场已验证。
- `hack_1_1.hack` 之后曾进入游戏内菜单：
  `Resume Game / Leaderboards / Help & Options / Exit Game`。
- 互动场景曾显示正确彩色画面，证据：
  `artifacts/tex16-scene2.png`。
- 菜单和玩法阶段的 `PAD_FILE` 都被实际消费，日志会打印
  `[cellPad] PAD_FILE press 0x4000`。
- 完整 RSX `t0-t15/s0-s15` root signature 修复后，先前
  `s15` 导致的 PSO `E_INVALIDARG` 不再出现。
- Debug/validation 场景约 1-3 FPS。早期 Profile 的“无 validation”标记有误：
  Debug 构建此前会无条件开启 debug layer，直到工具 `85f407e` 才支持显式关闭。
  不能用轻场景或教程影片代替正式玩法性能。

## 已修复但不要重复踩的坑

- SPURS job raw binary 必须从 LS `0x4000` staging。
- 未绑定 SPU user event 必须向 SPU 回写 `CELL_ENOTCONN`。
- B8 luma 平面不能套用 `SCREEN_AS_TEX`。
- VP shader 声明的 `rsx_tex[16]` 要求 SRV/sampler root signature 覆盖完整
  `t0-t15/s0-s15`。
- FIFO 向后回卷 resync 必须结算被遗弃的 queued flip，否则主线程永久停在
  `cellGcmGetFlipStatus()==WAITING`。

## 首次 Luminance notify 缺失已修复

工具提交 `3600b17` 修复了上游资源队列死锁。失败现场：LFQueue
`0x14DC4100` 还剩 1-2 项真实工作，但 5 个 SPU consumer 全部停在 WAIT_SIGNAL；
资源线程等 `EventFlag 0x002A3A00`，主线程尚未进入负责 notify 的
`func_001DA3C4`。此前 PPU 侧 queue-owner 映射只解决了 PPU 发出的通知。

根因：所有 CreateTaskset 都写 `wid=0`，且未发布 guest WorkloadInfo.data。
SPU IWL 的 consumer 转交唤醒从 guest 表读到 NULL。现在实例内分配不同 wid，
把 taskset EA 发布到 `spurs + 0xB00 + wid * 0x20 + 8`，并同步 LS
`0x1D8/0x1DC`。普通 workload 避开这些槽，销毁/实例退役时回收身份。

修复版首次运行及随后 3 次独立进程重启均出现真实
`JobGuardNotify(0x11000D00)` 并进入影片，未使用强制 EventFlag/gate/定时补信号。
五项 SPURS 针对性回归与 Windows Debug 构建通过。

## 当前待验收

正式互动场景的可操作帧率、完整 HUD/trace overlay 和一次可验证的玩法状态推进。
`TRManual1.bik` 的约 22-33 FPS 属于教程影片，不能记作正式玩法性能。
使用 `-Profile -NoAutoPress`，通过 PAD_FILE 手动推进；周期自动 CROSS/START
会在玩法中反复暂停。不要只凭 guard 空闲超时或空帧 FPS 判定阻塞。

最新明确边界：`0x028D0000` 的玩法纹理已有完整发光线路、轨迹、障碍物和
粒子，但最终 display 仍主要显示手持设备背景，缺少完整玩法面板。
当前应优先追踪这张纹理的主场景消费者/合成命令，而非再次修 SPURS 首次
notify 或假定所有材质都未光栅化。证据：
`artifacts/nofix-rt028d-small.jpg`、`artifacts/capture-persistent-nofix/`。
真实游戏已出现 `Hack Failed / Restart`，CROSS 可退出该界面并重新产生场景
draw；尚未证明方向输入能改变玩家轨迹。不要把失败/重试或 pad 日志当作通关。

工具 `326d4aa` 补上 non-indexed points/lines/line-strip 的真实 VP/FP 路径及
对应 PSO topology key，避免线路走 legacy passthrough 而丢失 shader/RT 状态；
同一 BEGIN 的连续批次合并，避免截断 line strip。draw record 复用前清零。
已在 VM 中看到线路和玩法警告文字，中间 RT `0x028D0000` 有真实线路像素。

同一提交把注册 display surface 的 RGBA8 读取改为消费者 draw 之前拷贝当前
backbuffer。`artifacts/capture-display-current/frame_00..01` 的 `0x04AF0000`
和 `0x05230000` 已由全黑变为彩色场景；但最终 trace 合成仍不完整，且仍可能
黑帧，不能宣布可玩。`RSX_ACCUM_FRAME=1` 只是本轮 A/B 诊断设置，尚未固化。

VM 适配器是 Microsoft Basic Render Driver（WARP），4 vCPU/8 GB RAM。
根提交 `c0d87fa` 的 `build-port.ps1 -ProfileRuntime -Parallel 2` 可仅优化
runtime，保留 guest Debug 和符号；当前构建缓存已开启。PERF 新增 sync/record
分项，避免把 GPU fence 等待误算作 CPU command recording。

工具 `86f6d18` 修正 PAD_FILE drain 行为：虚拟手柄每 4 ms 产生新报告，不可
强制每次 GetData 正长度；hold 仅在新报告递减。八项输入回归均通过。
支持 `<mask> <reports> [lx ly rx ry]`，纯摇杆可写零 mask；四轴取值 0..255。

工具 `d3ed47c` 修正 PSO 的常量策略：之前 code hash 忽略常量，而 literal
decompiler 仍把值写死；现在真正使用每 draw b1，并在 record 时保存 FP code。
布局为五个 vec4 前缀 + 128 个 inline 常量槽。FP 回归 87/0，VM validation
运行未记录 error/corruption 或 PS compile failure，只有 clear-value warning。

工具 `d919284` 提供实验性 `D3D12_PERSIST_DISPLAY=1`，本项目可用 launcher
`-PersistentDisplay` 开启。注册的非零 display offset 分别保留 GPU RT，采样
真实资源，flip 时复制选中 surface；此模式不使用 movie-direct 重定向，影片和
标题已走正常合成。零 offset display 保留旧行为；其他游戏尚未验收该选项。

本项目两个 launcher 现在设置 `VP_NOFIXPROJ=1`。VS slot 5/hash `8A799471`
用 `c0..c4` 计算 UV，位置直接来自 v0；旧自动 fallback 因 c00=0 把这些
纹理参数误改成投影。不要重新打开这个 fallback 来“修”本游戏。

VM 正式场景部分日志为 7-9 个 render batch/s，常见样本 98-99% 在 GPU fence
等待，命令录制约 0.01s/20 batches；也有 guest 端慢样本。该计数含部分/空
batch，不是最终可见玩法更新率。WARP、HUD 与方向操控均仍是验收限制。

## 最近验证过的修复提交

根仓库：

- `1f3787f fix: preserve Ignition constants and expose persistent display mode`
- `c0d87fa feat: add reproducible profiling and finite VM stick controls`
- `9a5255e fix: unblock Ignition gameplay scene and map controls`
- `fafd257 docs: align virtual pad controls with RPCS3`
- `9297794 test: add timed pad sweep launcher`

工具仓库：

- `d919284 feat(d3d12): retain guest display surfaces for flip composition`
- `d3ed47c fix(d3d12): use recorded fragment code and buffered constants`
- `0cb0c6c feat(diagnostics): capture RSX batches from a one-shot marker`
- `326d4aa fix(d3d12): preserve guest line shaders and current display reads`
- `86f6d18 fix(pad): preserve report cadence and support file stick input`
- `85f407e fix(d3d12): allow explicit validation disable for profiling`
- `3600b17 fix(spurs): publish taskset workload identity for SPU signals`
- `ea4e7fa fix(gcm): complete flips abandoned by ring resync`
- `b774d05 fix(d3d12): bind all RSX fragment texture slots`
- `7656bf5 test(pad): allow timed analog stick sweeps`

## VM 运行和停止

VM 任务当前是 `DSIgnitionPort`，动作：

```text
powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:\DSIgnition\port\vm-launch-port.ps1 -Profile -NoAutoPress -PersistentDisplay
```

启动：

```powershell
.\scripts\vm.ps1 -Action SSH -Command "schtasks /Run /TN DSIgnitionPort"
```

停止并清理进程：

```powershell
.\scripts\vm.ps1 -Action SSH -Command "schtasks /End /TN DSIgnitionPort"
.\scripts\vm.ps1 -Action SSH -Command "taskkill /F /IM DSIgnitionRecomp.exe /T"
```

不要使用独占全屏。所有 RPCS3 和移植版测试保持窗口化。

本轮收尾已停止任务及游戏/调试器，任务为 `Ready`，相关残留进程数为 0。
最后启动 smoke 为 `port-20261101-131604`：Profile=true、auto_press=false、
persistent_display=true，日志明确 `Debug layer disabled`，正常进入 EA/Blood。
主机与 VM 可执行文件 SHA256 一致。完整场景 validation 证据在
`port-20261101-130308`；该轮未记录 D3D12 error/corruption 或 PS 编译失败。

## 查看运行状态

通过 SSH 读取 `C:\DSIgnition\port\logs\current.json`，然后查看它指向的
`stdout`、`stderr` 和 `pad.txt`。不要假设 PID 固定。

可用 `RSX_CAP_TRIGGER=C:\DSIgnition\port\capture.trigger` 配合
`RSX_CAP_DIR=<每次运行独立的目录>` 抓手动输入前后帧。向 trigger 写入非空
内容，下一个有 draw 的 batch 会消费文件并抓到 `frame_1000`，然后 1001、
1002。工具提交 `0cb0c6c`。避免复用目录，把上一次进程的旧 manifest 误当本次。

截图：

```powershell
Invoke-WebRequest -Uri "http://192.168.92.143:8765/shot" `
  -Headers @{"X-Winbox-Token"="zVaM7b8LLfv6fvnkHmrBzFfSscuiJdUN"} `
  -OutFile "artifacts\current.png"
```

## 键位

RPCS3 使用 XInput：

- `A=Cross`
- `B=Circle`
- `X=Square`
- `Y=Triangle`
- `Back=Select`
- `Start=Start`
- `LB/RB=L1/R1`
- `LT/RT=L2/R2`

项目完整映射见 `docs/CONTROLS.md`。VM 可用：

```powershell
.\scripts\padctl.ps1 -PadFile C:\DSIgnition\port\pad.txt -Button cross
.\scripts\padctl.ps1 -PadFile C:\DSIgnition\port\pad.txt -Button circle
.\scripts\padctl.ps1 -PadFile C:\DSIgnition\port\pad.txt -Button down,circle
.\scripts\padctl.ps1 -PadFile C:\DSIgnition\port\pad.txt -Stick 128,0,128,128 -Hold 30
```

`PAD_STICK` 和 `PAD_SWEEP` 控制模拟摇杆；`PAD_SWEEP` 支持第三个/第四个数：
`PAD_SWEEP=seconds_per_step,from_seconds,to_seconds`。

## 新会话接手提示词

```text
你在 C:\Users\somjs\Documents\ChatGPT\HLEIG 接手 Dead Space Ignition
(NPUB30269) 的 ps3recomp 静态重编译移植。先读 HANDOFF.md、PROJECT_STATE.md、
TODO.md、PROGRESS.md、LEARNINGS.md、DECISIONS.md，并先执行 git status 和
git -C tools/ps3recomp status 确认当前权威状态。不要重复已经完成的
PPU/SPU lifting、影片、菜单、16 槽 RSX 修复或 flip resync 排查。

目标是推进到真正可玩：窗口化画面、稳定 frame loop、输入能改变玩法状态、
首关/互动场景可加载、隔离 VM 可复现。不要使用独占全屏。此前 Luminance
首次 notify 缺失已由工具 3600b17 修复：SPU IWL 的 taskset workload 身份和
guest WorkloadInfo.data 之前未发布。不要重复 gate/flip/16 槽排查。
先检查最新日志与当前正式场景，使用 -Profile -NoAutoPress -PersistentDisplay，
保留 launcher 的 VP_NOFIXPROJ=1。玩法 RT 0x028D0000 已有完整线路像素，
当前重点是它的主场景消费者/最终 display 合成，以及实际玩家方向操控。
手动 PAD_FILE 驱动；Hack Failed/Restart 已出现，但未验证方向改变玩家轨迹。
用 RSX_CAP_TRIGGER 抓前后帧，每次进程使用独立目录，避免混入旧 manifest。
必要时用 GCM_SUBCH_GATE 的短时文件门记录真实方法流，先证明缺失/误路由，
不要凭猜测改 SPU endian、shader 指令或强制游戏 gate。
教程影片 TRManual1 的帧率不能算正式玩法性能。如果启动再次回归，核对
taskset 的不同 wid、guest WorkloadInfo.data 及 LS 0x1D8/0x1DC 的一致性。
修复后必须在私有 VM 192.168.92.143 上窗口化复测，并更新状态、TODO、
PROGRESS、LEARNINGS、DECISIONS 与 Git 提交。不要提交 localization/、
未知提取脚本、VM 磁盘、game/、artifacts/。
```

## 2026-11-15 Android ARM64 分辨率对照与 SMC 复测

640x360 host 对照包 `artifacts/android-touch-20261114/DeadSpaceIgnition-perf640-aot-probe.apk`（SHA256 `BBAEFD4B38F944ED8F00D01C959C2B1F0C3BC51C5BAFE2207910CB776C063A17`）已在 Redmi Pad Pro 实测：标题/菜单约 15–18 FPS，Hardware Crack 实际棋盘约 1 FPS；相比 960x540 没有实质提升，因此降分辨率不是 30 FPS 解法。棋盘仍粉色覆盖，日志仍显示 1280x720/64x64 guest surfaces，且没有 depth guest fallback。

为定位 image-202 运行时回退，`spu_channels.c` 的 SMC 微解释器加入了 RI10 compare、gbb、lqx/stqx、clz、fsmbi 的正确 guest 语义；对应 ARM64 实验 APK `DeadSpaceIgnition-perf640-smc-ri10-gbb-lqx-clz-fsmbi.apk`（SHA256 `706CB58D9FBBA91A3C09CE706372AEDBDCC89BCB1CE5B09A609E699128805A29`）可以启动并到达棋盘，但仍约 1 FPS，未晋升发布候选。CMake 已改为 `DSIGN_ANDROID_RENDER_TARGET=960x540` 默认，640x360 只通过 cache 变量重跑。

平板已停止游戏、恢复原始 PROFILE.DAT（`16c24a2f02c00f1fd6a45266b77d91b592510b74138f6894adf636cd8671b932`），当前 Launcher 前台。目标仍 active：稳定 30 FPS、材质/颜色与 PC 一致尚未完成。

## 2026-11-15 CUBE surface alias correctness修复

已定位并修复 Vulkan E2 的粉色材质根因：Hardware Crack / Trace Route 的 unit 15 使用 CUBE 纹理，原实现把连续的六个 64x64 guest render targets 当成单个 2D view，导致 CUBE descriptor 落到 1x1 magenta dummy。draw engine 现在收集连续 guest surface 的六个 face，Vulkan 创建 cube-compatible image 并按 face 复制，再建立 remap view；VIEW 也保留 cube 元数据。

Redmi Pad Pro 实测：Hardware Crack 棋盘粉色覆盖消失，Trace Route 外框可见且不再走同一粉色 fallback；最终显示探针 `DeadSpaceIgnition-perf960-cube-final-clean.apk` SHA256 `D45E0B149DF589EA887040B910BB69979849FE493BF829C7551ADC813007CE69`。当前 GPU/同步 draw 路径仍约 1 FPS，30 FPS 和 PC/Android 同帧一致性尚未通过，目标保持 active。

640x360 对照（同一 CUBE 修复源）已安装到平板验证：标题/菜单与实际场景约 15–18 FPS，与 960x540 基本同级，不能靠降分辨率达到稳定 30 FPS。对照包 `DeadSpaceIgnition-perf640-cube-probe.apk` SHA256 `2151D3352D5754F756856FC7AB47B4A18539A48BCEB5EFA751E627E7696B0D23`。随后已将 CMake cache 恢复到 `DSIGN_ANDROID_RENDER_TARGET=960x540` 并完成最终 ARM64 重建 `DeadSpaceIgnition-perf960-cube-final-arm64.apk`，SHA256 `D45E0B149DF589EA887040B910BB69979849FE493BF829C7551ADC813007CE69`；设备 Launcher 前台、PROFILE.DAT 原始哈希仍为 `16c24a2f02c00f1fd6a45266b77d91b592510b74138f6894adf636cd8671b932`。

最终优化包改为 RelWithDebInfo（`-O2 -g -DNDEBUG`），并真实缩放 guest 1280x720 的主色彩/深度 target 到 960x540 host；包 `DeadSpaceIgnition-perf960-arm64-final.apk` SHA256 `E2B4DF43A916539CC8097052B8E68B0AE24C300F764F5B0FA0B36A1A4BA0B3E0`。标题/菜单约 60 FPS，Hardware Crack 仍约 1 FPS；CUBE 材质修复保留，30 FPS 和 PC/Android 同帧一致性仍未通过。
渲染 A/B 结论见 `docs/ANDROID_ARM64_RENDER_OPT_20261115.md`：当前应继续攻 GPU/驱动提交与 shader 执行路径。

## 2026-11-15 ARM64 / AMD64 架构验收

Android 候选 APK 仅含 `lib/arm64-v8a`，平板直接加载 ARM64 native 库；PC 候选 EXE 的 PE Machine=`0x8664`，为原生 AMD64。两端均跳过运行时架构转译。证据：`docs/ANDROID_PC_ARCHITECTURE_20261115.md`、`artifacts/android-touch-20261114/architecture-evidence-20261115.json`。这条链路已通过，但不改变 Android Hardware Crack 的 GPU fence 瓶颈和 30 FPS 未通过结论。

补充 A/B（2026-11-15）：深度静态缓存、640x360、draw barrier off、粗粒度帧缓存均未达到稳定 30 FPS；已回滚。保留 Vulkan fence/深度/缓存计数日志与输入缓存失效钩子，默认仍为动态深度正确性路径、960x540、frame cache off。

## 2026-11-15 最终 ARM64 包刷新

最终私有 ADB 复测包已刷新为 `DeadSpaceIgnition-perf960-arm64-final.apk`，SHA256 `BCF34762C9446C21717E1C123EE485566B0D59A080E64D2DA3C49B4A8681853F`。设备已安装并停在 Launcher；默认动态深度、960x540、frame cache off。诊断 A/B 证据见 `docs/ANDROID_ARM64_FINAL_REFRESH_20261115.md`。

补充 scoped barrier A/B：真实棋盘未改善 fence，默认候选恢复保守同步；下一阶段若继续，应转向 shader/guest draw 降低或设备级 GPU 路径，而非重复 barrier/分辨率微调。

补充 optimal attachment layout A/B：未改善真实棋盘 fence，默认关闭；下一阶段应针对 guest shader/draw 数量或 Adreno 特定执行路径。

2026-11-15 深度读回合并提交 A/B：sync/frame 约 9→7，但 fence 仍约 0.80s，已回滚；shader marker 确认 Hardware Crack 热点集中在 cube fragment/depth GPU 工作，DSIGN_SHADER_TRACE 已关闭，稳定 30 FPS 目标仍 active。

## 2026-11-15 暂停收尾

完成 GPU 深度转换真机 A/B：CPU 深度读回被移除且画面材质正确，但 640x360 复杂棋盘仍约 25–28 FPS，未通过稳定 30 FPS。480x270 仅加入过临时编译开关，编译已停止，未安装、未进入候选。源码和 Debug CMake cache 已恢复 960x540；默认 `DSIGN_FAST_REG_INIT=1`，GPU 深度转换、cube LOD、快速顶点 remap 均关闭。ADB 已停止游戏并恢复 Launcher。目标保持 active，当前工作暂停。
