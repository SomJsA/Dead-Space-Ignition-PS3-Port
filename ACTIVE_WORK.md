## 2026-11-14 深度别名路径已接入 Android 探针

Vulkan engine 增加 `depth_as_color` 直转纹理路径，绕过深度写 guest 后再次纹理解码；当前场景日志已不再出现 `depth guest fallback`。新探针 APK SHA256 `0F99F6324BF8820D290A63C2628EBD96E0634B2CDBB0522FC11B7C5A81AE71F9`，仍是 960x540 性能探针，未替换 1280x720 发布候选。目标保持 active。
## 2026-11-14 Android ARM64 AOT / 30 FPS 目标推进

已确认 Android host offscreen 960x540 可用，而 guest `cellVideoOut` 仍为 1280x720；运行日志出现 `[rsx engine] register-file draw engine up (960x540)`。960x540 探针 APK：`artifacts/android-touch-20261114/DeadSpaceIgnition-perf960-aot-probe.apk`，SHA256 `3EAF4BC69768B9E34B3CE75DDA9E768923FC4253310234BD5E4D6B216E29D45C`。Android profile 的热点集中在 `rsx_texture_decode`、深度回写和 SPU MFC 路径，证明降分辨率不是唯一瓶颈；已在 Android 编译期固定 `SPU_INTERP_DECODE_CACHE_FORCE=1` 与 `SPU_MFC_LOOKUP_CACHE_FORCE=1`，运行时同时启用对应 cache。ARM64 AOT 路线和 x64 共用 lifted C/IR 的说明见 `docs/ANDROID_ARM64_AOT_PLAN_20261114.md`。平板已恢复原始存档并停在 Launcher，性能采样开关已关闭；30 FPS 与材质一致性尚未宣称通过，目标保持 active。
## 2026-11-14 阶段性收尾：平板已交还

干净 Android 候选 APK 已重新构建并安装，诊断元数据与 `files/rsx-passdump` 已清理；原始 PROFILE.DAT SHA256 `16C24A2F02C00F1FD6A45266B77D91B592510B74138F6894ADF636CD8671B932` 已恢复，设备停在 `.LauncherActivity`。候选 APK SHA256 仍为 `7B60DF99E00562A0C6D868D16FC4C45E51C3A13248DF4FE13D9CACECA80EE3CA`。显示门结论不变：System Override 当前观察通过；Trace Route、Hardware Crack 仍有材质/颜色差异，目标保持 active。
# 持续目标（2026-11-12，用户授权无预算上限）

## 2026-11-14 最新：FIFO park grace 已进入 Android 候选

Android 候选 APK 已重建，SHA256 `7B60DF99E00562A0C6D868D16FC4C45E51C3A13248DF4FE13D9CACECA80EE3CA`。Android 入口默认把 `GCM_PARK_GRACE_MS` 设为 5000 ms；同一 Hardware Crack 存档在 90 秒前台观察内不再出现 `FIFO resync`/`fifo recycle`，棋盘完整显示并维持约 2–3 FPS。粉色覆盖和材质偏色仍存在，显示门保持 FAIL。关闭 Vulkan batching、draw-engine 纹理绑定追踪和 A8R8G8B8 remap 对照均未恢复颜色，实验代码已撤回；原始平板存档已恢复，PROFILE.DAT SHA256 `16C24A2F02C00F1FD6A45266B77D91B592510B74138F6894ADF636CD8671B932`。

## 2026-11-14 最新：候选包稳定化与 Android 显示门定位

Android/PC 测试候选包已生成并可复测：Android APK SHA256 `7B60DF99E00562A0C6D868D16FC4C45E51C3A13248DF4FE13D9CACECA80EE3CA`，PC EXE SHA256 `0C4607B959E7B93131706E5B7DEEBB4576A676AEE2437EB3245D006E18C264C9`，PC ZIP SHA256 `2E045DC7EB0BB71A4D3BC9250126100D1820F07FFBE49F224AB48EAE07BECB80`。PC 启动器自测通过；Android 启动器安装、日志导出、存档恢复通过，设备当前 Launcher 前台且原始 PROFILE.DAT 已恢复。

三游戏显示门：System Override 观察通过；Trace Route 外框材质/颜色仍与 PC 参照不一致；Hardware Crack 粉色覆盖/约 0–2 FPS。image-202 `0x0BC0C` 已确认运行时注册和 lookup/rejoin 成功，阻塞点为 RSX FIFO jump-park 重同步、坏包和 watchdog。Android-only FIFO 追赶阈值实验无改善并已回滚；零 put 停车保护短暂到完整棋盘约 3 FPS，但后续仍 recycle/watchdog，微步组合未形成有效游戏帧，全部回滚。目标保持 active，不标最终发布。
Vulkan 纹理追踪未发现 `[vktex-compressed]`/`[vktex-off]`，Hardware Crack 目标画面走 draw-engine 路径，粉色覆盖不是 guest callback dummy texture；追踪代码已移除，日志保留。

## 2026-11-13 最新：延续试玩分析、v3 显式 GPU 开关、Android 原生探索

用户从“检查暂存区与版本信息”续接，并确认探索当前工程移植安卓。小球资源加载→下一关区间107条输出样本：均值54.4026/中位59/最小22.71/P10 38.768，25条<50，最长连续8条；含加载开场结算，非纯赛道/唯一帧。实际v2 GPU compute=1（缺省启用），旧settings false及v2“已关闭”说法错误；原日志/包保留。详 [试玩修正](docs/performance/TRACE_ROUTE_PLAYTEST_20261113.md)。

v3包已生成 `artifacts/DSIgnition-AllOptimizations-r19-20261113-v3.zip`，1912067109 bytes，SHA4b1aa8689c366ffd3eb2bde85828676e9f13c6f449d2274bbb4619f80a658443。默认显式RSX_VERTEX_COMPUTE=0，独立Start-GPU-Experiment.cmd设1，元数据如实；同r19 EXE/PDB、继承v2 UserData seed且PROFILE hash同。1843文件CRC/SHA、中文空格&迁移、PS5.1、污染环境隔离、25s隐藏boot及导出通过（verification-04）。verification-03错误要求菜单producer已初始化而失败，保留；新验证如实记录producer未初始化，尚待用户玩法日志实证enabled0，不宣称新三玩法回归/AB。

ADB dc6ffe9：Android14/API34，SM6225/Adreno610，5.56GiB内存，1200x1920最高90Hz，Vulkan实际1.1.128/BC支持。复用NDKr29真实ARM64探针成功4GiB+64KiB稀疏mmap、6地址校验、Vulkan fill/fence/1024word回读；原SDK NEON整数两组及浮点4M随机+2M边界+2M零操作数通过，非全游戏/独立PS3 oracle。原生报告android-port-probe-20261113-03，入口报告android-entry-preflight-20261113-01。源码修复Windows热键未guard和Vulkan开关未选后端；ARM64 null/Vulkan对象、符号与Windows语法通过，无游戏EXE重建。完整Android CMake配置首停SDL2缺失；仍缺Android SDL2/glslang/APK壳/生命周期/输入音频/游戏画面等价。详 [Android探索](docs/ANDROID_PORT_EXPLORATION_20261113.md)。未安装APK/未运行Android游戏，不预测FPS。PC4K120原目标未完成，两暂存未动。


继续性能优化和可证明等价的原生 C 重编码，目标为真实 4K、1x 下稳定 120 FPS。
机器性能可能随时波动；不能随时做有效 A/B 时，继续分析、实现、正确性 oracle、诊断和日志工作，
将性能收益标为待测，待条件允许再对照。不要因主机负载门槛失败而停止可独立推进的研发。
实验须冻结 EXE/PDB/源码差异/配置/命令，保留原始日志、负载、分辨率、失败和撤回原因。
完整规则见 [持续研究协议](docs/performance/120hz-research/CONTINUOUS_RESEARCH.md)。

## 2026-11-13 最新：r19全优化便携包已交付，下一步时间步/唯一内容证据

用户明确要求稍后空闲时游玩测试；包 `artifacts/DSIgnition-AllOptimizations-r19-20261113-v2.zip`（1.78GiB，SHA6f95f9ff013619b96eaaad35be7aad859c5284710f9fbb2fd2978515a4763988）及现成同名目录已准备。Start-Game.cmd普通1280x720窗口/内部4K/1x/120cap；CPU/SPU已验证组合/新SIMD全开，运行诊断清除。精确同r19 e0108468…199a73，不重编/不替换旧正式入口，私有UserData及原存档seed备份。WindowsPS5.1中文空格&路径ZIP CRC/SHA1837文件/25s隐藏启动/污染环境隔离/日志导出/原件保护通过；首包GetFileHash缺失失败留，v2.NET修复。最终验证portable-relocation-verification-20261113-02，详[交付记录](docs/performance/PORTABLE_R19_20261113.md)。预计0–10%只是低置信度测试预期、可能持平/回退，没有有效AB。用户Play运行时避免重负载/新游戏干扰，不杀其进程。

本轮还取得[真实delta消费者证据](docs/performance/120hz-research/TITLE_DELTA_CONSUMERS.md)：旧r19实际PPU wait链已绑PDB；40CD0→renderer+8→36064固定步进/余量计算。静态50不是live配置：初始化408B4传60给36174，三新游戏前后6点均实测60Hz/scale1/max4/globalclock FEFFCE8=renderer。29原PPC断言/8函数来源、原始内存及拥有身份回执保留；原EXE/clock/tick未改。非原子采样不构成每帧N/余量因果，raw last_count18是配置频率副本。下一步同帧步进/内容身份及完成通知/VBlank分离；不改clock/强写120/重复Present伪造。三native4K1x通过但host全failed，HC/SO存档hash保持，TR不外推。目标active；当前build/stage r19，两暂存空、无新图，额度手动重置授权关闭自动0。

## 2026-11-13 最新：r19 严格FP整数归一化SIMD

目标active，4K1x稳定120唯一游戏帧未证。当前mutable/owned stage r19，EXE `e0108468223b6d3f8f84dae3d06951a2f3d32d5d2e085c31f1a2301705199a73`、PDB `7d8464e139aeefc828660786a944c5b9a45d3144e295774af05f3f707156dc0b`。默认OFF新packed flag只UB/S1 2..4、SIMD1、不重叠、precision masked；未屏蔽精度异常保持标量顺序。普通/正式/旧r18/原PROFILE保留，无新图，自动用卡0、手动重置一次授权关闭。

首版出现输出同但invalid sticky增加，COFF证实n2未写槽分母被优化为0，oracle01/02原留。严格FENV的向量除法及fallback后通过03/04：263168全状态、25211840密集（新8421376UB/S1）、12288 mask环境、27648真实precision陷阱组、源960+目标960保护页。32种其他mask及异常前写入均与冻结标量参考相符，来源限制同r18。实际r19六处packed divide无零分母；五observer对象同r18、几何同r10，ISA13398114/0AVX512。新宏移除后7121非空规范行同r18，raw差1byte；首off相对路径失败留，02绝对路径通过。

三游戏native4K1x通过；HC初命令因漏记新session字段exit1，原session/result不改，精确binary+actual compile proof离线补验通过；TR/SO修白名单后原字段存在。scope510/609/604、SO准备值592/604，12missing/advanced不填0。HC/SO私有PROFILE哈希保持，TR不外推；全部host failed，无性能结论。HC实际窗639/pre379样本，S1新helper叶1次，UB无叶确认，max suspend.3636ms，非CPU%。

详见 [r19完整证据](docs/performance/120hz-research/PACKED_NORMALIZED_VERTEX.md)，最终proof `artifacts/packed-normalized-proof-20261113-final.json`。有效AB应r18 SIMD1↔r19 SIMD1同场景且诊断关闭；runtime0会同时关闭float/half，不能单独归因整数新路径。持续目标保持。

## 2026-11-13 最新：r18 选择性SSSE3已过严格oracle和三游戏

目标active，真实唯一游戏帧4K120未完成。当前mutable/owned stage r18，EXE `278273432a7cd45f82fa04bc96ba632ddbc1795738af3b892f9bd879ffb66443`、PDB `002442519045ed4b445670ea8c40e861e9a6bc7259ac9d1e5e4e287889d50b1c`。默认OFF SIMD仅float/half2..4、runtime1且不重叠时调用；单分量/alias保持标量。backend startup actual日志与真实fetch编译命令/prepare/ordinary guard已补。旧反例可复现，candidate通过。正式/普通/存档/旧r17保留，无新图；手动额度重置完成，自动使用0、一次授权关闭。

oracle03 263168完整状态+16777792密集场景，每例runtime0/1；27984alias/11472masked/源576+目标576保护页、16MXCSR、NOFREQ/typed通过。01 header搜索来源缺口记note，02缺declaration PDB条目KeyError保留失败，03正确绑定仅formats.h旧PDB checksum，其余共同header来源限制明载。三游戏HC/TR/SO 4K1x通过，启动actual1；453/593/604 marker/scope匹配，SO11准备值未捕获不伪造时间，HC4advanced。HC/SO私有PROFILE哈希保持，TR不外推。三host failed，无收益结论。

实际walker6648采样631窗口/pre-render365，fetch160/halfSIMD8/floatSIMD6，PDB/source MD5重绑，max suspend1.8996ms，非CPU占比。实际fetch5PSHUFB/无硬件half转换，整EXE13398015ISA/0AVX512；observer5对象仅backend改变，main/GCM/sysprx/timer相同，几何同r10。去除宏后fetch预处理原始230696bytes与r17相同（定义0仍ON）。详见 [r18完整记录](docs/performance/120hz-research/SELECTIVE_VERTEX_SIMD.md)，最终proof `artifacts/selective-vertex-simd-proof-20261113-final.json`。

下一步主机允许时同一冻结r18 runtime0↔1、相同原生场景/1x/kick/RZ、关闭额外诊断与栈做交替AB；稳定前继续独立CPU热点分析与证明，不自动晋升候选或标目标完成。

## 2026-11-13 最新：r17 FIFO唤醒候选与CPU fetch真实热点

目标active，原速唯一游戏帧4K120未完成。默认OFF PORT_RSX_FIFO_KICK_WAIT仅把main Sleep点接到已有SDK kick event wait，原timeout1/2ms/guestclock/60Hz/flip/几何保持。r16 Sleep基线↔r17 candidate全部cache仅此flag不同，共同源/几何4项一致，5对象仅main不同，COFF调用0↔1。当前mutable/stage r17，EXE efc1e3909f42bef47cb57bb09ea95a4b3873b66bbf16f7940747cc43375a2662，PDB bb3e44b9ce89e73fff66f9b831fcadbcb3ddc5dc3f2c1589dd83a4e94716b092，ISA13397916/0AVX512；r16及旧冻结保留。普通预览/正式/原PROFILE/两暂存保持，无新图，自动用卡0授权已关闭。

FrameLineage默认OFF追加17/18/19 wrapper/实际PUT/end与20 E0384 A2O准备；不改生成PPU/全VM写。PDB双构建MD5绑定原E0350 flush、实际注册/GCM/main；ELF22PPC/13断言，E0390写PUT。准备/相等值观察不是精确store身份，旧NID注释不能当实际映射。

r16 HC原生通过但scope首要求PUT不变造成3 advanced/multi-pass样本exit1，失败留，按markerEA/IO+20/context/完整pass离线460通过。r17 HC454/TR604/SO606请求均scope通过，实际4K1x功能通过（HC/SO私有PROFILE哈希；TR不外推此检查）。首TR vsc course159→188、读取gap3.665s/phase0超160..180 prefix窗，失败session/log/prefix/privatePROFILE独立保留；fresh同参vse通过。host全部failed，HC candidate另栈采样，严禁AB收益结论。

原生kick0/1共18事件/状态检查+各SDK22；submit helper64完整ctx；GCM logger22/5drains；17坏证据/negative QPC/multi-pass positive；3guards；r15/r16宏0 GCM477313 tokens相同。全原始命令/失败/冻结在 artifacts/performance-research。

关键：r16ready→首次相同PUT p50 .98875ms、PUT→marker17.98425ms、pre-render12.49045ms。r17 native walker21656真实窗642样本、pre-render370，leaf rsx_fetch_attrib192/upload_tris_vp_ix28/ResolveIO13，源码PDB MD5+PC-1，非CPU占比（native暂停max.6578ms）。下一步CPU fetch/格式/地址解析等价native fastpath，先state/FP/bounds oracle，保留旧GPU复制与低复用缓存反例；kick待同配置可比主机AB。全physics/dt/唯一更新/GPU内容/完成调度仍未证，不改目标。

最终 `artifacts/fifo-submit-kick-proof-20261113-final.json`，见 [FIFO_SUBMIT_KICK_WAIT.md](docs/performance/120hz-research/FIFO_SUBMIT_KICK_WAIT.md)。

覆盖补充：SO606中595原样准备PUT可见、11个已前进而未采到中间值，消费关联仍成立；首总复核误要求全部可见失败留，增加unobserved-PUT正例后按595/606真实覆盖复核，缺失时间不造0。HC460/454、TR604准备值均可见。

## 2026-11-13 历史：r15 FIFO标记身份与提交跨度

目标active，真实4K1x稳定120唯一帧未完成。当前可变build/owned stage r15，EXE SHA7c4bbe7324835af86515f07caaeb229a357b9577d62532e2b95ffccc81c5e13e、PDB8845d8af7f9c2bedfc15c10f1fc0a0ab3a178be924ff13281c129f0943aae5ac；ISA13397772/0AVX512、几何4项同r10。普通试玩/正式/原PROFILE保持，两暂存空，无新图。手动重置已完成，自动consume0次，授权关闭勿再用卡。

FrameLineage默认OFF：真实marker store后ctx->current发布前记录event15，event seq经局部out参数到request.d；decode记录event16原EA/word/get/put，与FIFO_REACHED同线程核对。缺失/覆盖/未提交/外部标记明确留，不猜buffer重复值。真实SDK原22检查OFF/ON各通过，5TU实际命令/对象归档；actual flags宏0时r14/r15的477313预处理C tokens一致。20坏证据拒绝、2启动guards、合法复用/窗外尾部正例通过，初错误文本优先级失败保留。

实际HC 4K1x ControlClean/RZ1/完整LS snapshot/120cap/布局运动暂停私有PROFILE通过，host failed。10.1741425s窗487请求标记消费均精确对应，487tick/DONE前marker已读。全trace7978写/7977读，最后窗外token172604未消费留，无错配/覆盖。数量相等不是唯一模拟或GPU内容证明。

观察墙钟request→decode p50=18.2606ms，decode→tick1.8088ms，tick→DONE0.0068ms；request→decode同线程非空批次重叠并集p50=5.1592ms，不是CPU%。487组前getter→DONE后getter中间都另有一次getter，41.371ms跨度不能当帧周期；原探索版和明确记录中间getter/批次重叠的第二版均留，独立QPC/扫描并集/分位数复核。

最终 `artifacts/flip-marker-proof-20261113-final.json`，详 [FLIP_MARKER_IDENTITY.md](docs/performance/120hz-research/FLIP_MARKER_IDENTITY.md)。下一步优先marker写后flush/PUT发布/可见性、walker进入及同步/调度跨度，定位request→decode等待；还缺+8 delta全physics消费者和pending-take到内容/GPU闭环。不改时钟/跳wait伪造120。r9/RZ1-r10/RZ1 AB待可比主机，r15仅诊断不可作收益AB。

## 2026-11-13 历史：r14 实际时钟调用与毫秒差值

目标active，4K1x稳定120唯一游戏帧未完成。默认OFF研究观察器加入sysprx/timer，r13/r14两次HC实际4K1x/运动/暂停/私有PROFILE通过，host failed，不作收益AB。普通试玩/正式/原PROFILE/几何生成四项保持，两暂存空，无新截图。用户手动重置已确认100%/卡0；自动consume0次，一次性授权关闭，勿再次用卡。

可变build现r14，冻结EXE SHA5a9c824ef11a6be85cc236d5859d3869692e7724ee804c9dca72dcdc43765a33、PDB c0f282943cf1f10dfd09a268157afc6cb4b6a1ce7d0a0110bebc2447af57d491，owned stage probe-freeze-vertex-compute-game-avx2-20261113-r14。ISA13397670条/0AVX512。r12 sysprx property目录错误仅4TU，预运行archive发现，产物保留并拒绝；r13/r14五actual编译命令证明及对象归档。不要启动r12。

r13 savedLR全0是诊断器误解ppu_vm_size=0完整32bit arena；r14窄512MiB界限修复，实际context size0/flags15。r14同Stopwatch10.1147539s内466个getter全部LR40D0C，host/guest clock增量比0.9999999901；r13 10.0869948s/468次。对象0xFEFFCE8/vtable271388全0x60字节同原ELF，OPD/TOC匹配，配置28C228+E0=0；计时窗外串行只读前缀摘要绑定，不是原子状态。

r14 PDB MD5重绑7PPU+header；原ELF29PPC/12断言定位40CDC的vtable+14→12EBC时钟调用。+8 delta_ms=(old!=0&&uint32now>old?now-old:0)，+C=now；65705算术记录，暂停前后delta21/20。不是全physics或唯一更新证明。生产sys_time OFF/ON220完整ctx/guest检查+ON8wait检查；logger5进程/259成功/22坏证据及64MiB上限；3启动guard和r12proof拒绝通过。原失败/原日志保留。

最终复核 `artifacts/title-clock-live-proof-20261113-final.json`，文档 [TITLE_CLOCK_LIVE.md](docs/performance/120hz-research/TITLE_CLOCK_LIVE.md)。下一步+8消费者和request→FIFO→后端token绑定，再独立调度oracle；保持60Hz/flip/1x语义。r9/RZ1-r10/RZ1 AB待可比主机；不要用额外诊断r13/r14计时作收益AB。

## 2026-11-13 历史：实际 flip 等待与时钟接口已定位

此节已由上方r14记录更新；保留历史证据。

目标active、真实4K1x稳定120未完成。本轮无游戏build/run/运行时修改；新证据为真实60Hz完成等待约束、原始PPC/冻结源码/历史native栈、clock单位证明，以及SDK测试夹具修复。普通预览/正式/原存档/r9/r10/r11身份保持，两暂存空，无新图。

实际r10 HC PPU87584在13F60 GetFlipStatus后30us轮询，returnPC-1到PPU000:5028；同Stopwatch实际10.1042967s窗口551中328gate+usleep，不是CPU百分比，旧546为10s请求窗。PDB MD5绑定PPU/main/GCM/hostclock源码；原始ELF149PPC指令13断言（CR7）通过，+E0跳过一次后清零，不能当解锁设置。r11 FIFO/tick/DONE事件另运行不能逐帧合并。不要把局部门槛说成所有title路径硬上限。

静态vtable271388：+10→13D48，+44→13F60，+14→12EBC→8461E528统一guest clock。有符号us/1000→low32ms，reciprocal全int64返回单位界限+131147记录通过；不等于所有physics/dt/虚调用已证明，未做getter重编码。7482物理定义/14源片段导航图需防数据误lift/遗漏间接边，禁止整图大输出。源码非UTF8注释用明确编码并保留raw哈希。

旧GCM test Windows真实LLVM-O3 22项通过；补三个无图形链接stub，唯一SDK改动为test VM给完整既有injection保留窗口（旧64KiB而Init访问+0x31000），生产GCM与r11哈希同。Init后旧失败无异常栈，不夸唯一根因；LLVM缺PPC/首CR0断言/GBK读取等失败全留。最终证据title-flip-gates-proof-20261113-final.json，见 [TITLE_FLIP_GATES.md](docs/performance/120hz-research/TITLE_FLIP_GATES.md)。

下一步时间步/运行对象与flip token因果闭环，再默认OFF研究完成通知与VBlank解耦；不跳过等待或加速游戏。r9/RZ1-r10/RZ1可比主机AB仍待，目标active。

## 2026-11-13 最新：r11 帧来源与测量边界诊断

目标active、真实4K1x稳定120未完成。本轮补观察器和证据正确性，无新数学算法，不把r11诊断计时与r9/r10作收益AB。r11冻结SHA `08c15a0c4cc3bb479c2ca76d52bca76e472418ca723414891a8db8e71c21119f`，相对r10唯一PORT/SDK选项新增FrameLineage，几何4项hash一致；默认OFF、源码局部3TU、普通入口拒绝。保留60Hz/flip语义，日志只标host call/batch，不标唯一游戏帧。

两次实际HC/RZ1/4K1x/120cap/10s/CPUclean/native布局运动暂停+私有PROFILE通过；归档frame-lineage-hc-20261113-01/02。实际窗10.0734119/10.1809024s，975/1023批次入口，461/501成功Present，459/501的present批次空，但相邻成功间均有同线程前序非空批次；不能据此判重复或唯一GPU/title帧。JSONL各约11MB全留，第2trace尾1open batch不影响完整窗口。所有性能/唯一帧/目标完成标记false。

真实logger LLVM-O3 fixture最终5进程/259成功预期/22错证据拒绝，64MiB上限/CREATE_NEW不覆写/TLS/失败与多批次反例；3启动保护通过。完整native编译日志/Ninja3命令+对象另冻。两次cohort分析失败（scene_verified报告层次、最后统计样本不是结束边界）原样保留，分别经新offline validator exit0，后续cohort复用；不为修分析器启动第3个game。初总复核路径误写也保留，修正首896hashes通过，最终完整证据见frame-lineage-proof-20261113-final.json及 [FRAME_LINEAGE.md](docs/performance/120hz-research/FRAME_LINEAGE.md)。正式/普通预览/原存档/r9/r10身份保持，两暂存空，game/sampler结束，无新图。host均failed/insufficient，不晋升。

下一步追title更新/WaitFlip/回调实际调用与前序GPU资源生产→Present消费，先独立oracle再改节奏，不把60Hz源码直接推断title硬上限。性能AB仍r9/RZ1↔r10/RZ1，r11仅诊断。持续目标保持active。

## 2026-11-13 最新：r10 封闭 leaf C 候选通过

目标active，真实4K1x稳定120未完成。已把已有leaf8318 known-active C原型纳入当前r9基线，默认OFF显式ResearchGeometryRzHoist，异常修正/诊断与inactive回退保留，FORCE关闭，完整LSsnapshot保持。r10冻结 `05b88d4ea66a4a63ae618f1815a1919316ec60fcc80ae90400227df5e5e7a6f7`；唯一PORT/SDK选项差异Hoist，两端RZ1。
当前1593216数值/80完整ctx矩阵/native8770全LS/GPR/control+3状态通过；生成C与测试版本一致。三小游戏实际4K1x/120cap/10s/CPUclean通过，profile后缀vha，HC栈实际专用体42样本。ISA0AVX512，806hashes独立复核，原始EXE/PDB/源/对象/命令/stack/native日志全冻，见 [GEOMETRY_RZ_HOIST.md](docs/performance/120hz-research/GEOMETRY_RZ_HOIST.md)。主机全failed，不晋升、不把静态指令或样本差换算FPS。
更正旧标签：实测当前clang-cl /O2与显式/clang:-O3均LLVM-O3，先前说成两个LLVM级别不准确，旧JSON按参数配方理解。r9/r10真实几何单元都O3。正式/普通预览/原存档/r9身份保持，两暂存空，game/sampler结束，无新图。
下一步host允许再交替AB，同时优先补唯一游戏帧来源链：evaluate脚本只量Present、unique硬false，先追title更新/guest flip/RSX批次/renderer消费/Present关系及重复/空队列/多batch反例，不可只凭flip数判120唯一帧。代码热路LS/shufb/fetch可继续审查，保留全部内存/字节序/wrap/诊断/FP契约。

### 前置历史：RZ 复核与研究基线对齐

目标active，4K1x稳定120未完成。无新游戏EXE/native C算法；同冻结r9 `54503b78…`，研究CLI新增显式SpuFloatRz1，默认兼容0、FORCE关闭、实际mode/mxcsr日志校验。
关键：普通merged试玩本来经start-interactive-ball启用RZ1，因此本轮只是将实验配置对齐已有试玩，不能算新代码优化收益。后续两端性能比较都固定RZ1。
两种编译配方（后证实均实际LLVM-O3）各446,840,832 exact lanes、1014 actual scope checks、52M double operations零差异，native8770全GPR/LS/control+3附加状态通过。显式O3检查真实cc1参数，7EXE/PDB已冻；174源码与r9 SDK tracked state绑定。三游戏内部4K1x/120cap/10s/RZ1/CPUclean/native通过，profile后缀vra，host全failed，不作FPS结论。
HC SPU654壁钟样本中trunc0/narrow均0，LSacquire52/RZactive48/geometryreference46；renderer646样本fetch193等。1031hashes最终独立复核，所有raw栈/日志/源码/actual进程/PDB/采样器证据归档，见 [SCOPED_RZ_RECHECK.md](docs/performance/120hz-research/SCOPED_RZ_RECHECK.md)。正式/普通预览/原存档身份保持，两暂存空，game/sampler结束，无新图。
下一步实际C候选：重验已有leaf8318 known-active入口hoist（旧39浮点替换/80ctx/8770oracle/局部周期-6.86%，非FPS），先复核当前helper与scope/callback/再生成保护，O3数值和全状态，再显式研究开关隔离r10；builder现强制Hoist OFF，不改默认、不FORCE。保持r9/RZ1基线，机器允许再AB。

### 前置历史：冻结 r8/r9 独立启动可用

目标active，4K1x稳定120未完成。已补 `prepare-frozen-research-build.py` + cohort显式 `-UseFrozenExecutable`，分别使用 `port/ds-ignition/probe-freeze-vertex-compute-game-avx2-20261113-r8/r9` 独立目录，原EXE/PDB/cache/ISA/冻结源码逐项校验，旧工作区差异明确归档，绝不冒充r8构建来源。无新native C或游戏EXE。
16项身份覆盖（1正例/15拒绝）通过；合成小字节从未运行，材料移到artifacts。两副本实际HC内部4K1x/120cap/10s/CPU clean、固定layout/运行/暂停和私有PROFILE通过，两起始PROFILE与plan相同，profile后缀vfa/vfb。PORT/SDK选项仅reuse/memset不同。
起测host平均54.5404%failed，两game host也failed，仍不做FPS或有效ABBA结论。最终474hashes独立复核通过，见 [FROZEN_SPURS_PAIR.md](docs/performance/120hz-research/FROZEN_SPURS_PAIR.md)。正式/原存档/普通预览身份保持、两暂存空，所有game/sampler结束，无新图片。
主机允许可直接用两个frozen副本交替AB；主机忙时继续SPU路径：实际日志均requested=0/active=0，SPU_FLOAT_RZ=0，先复查显式scoped RZ=1的全状态/嵌套/longjmp/双精度/宿主FP恢复，再隔离验证，保持FORCE及普通入口不动。

### 前置历史：r9 SPURS memset 复用候选

上面的持续目标保持active。后续已完成 **r9 显式memset SPURS复用候选**：默认OFF，完成LS快照保留，普通预览不晋升；EXE `54503b78a094664d40b28a7b9a105629ff6b5d44524ebd1cd0f55ed6c2f46160`，冻结 `artifacts/vertex-compute-game-avx2-20261113-r9`。
真实Windows runner default/discard/memset三模式64代全LS/架构状态一致，原37项pass，并覆盖上一快照、重入、MFC/coherency清理、OOM/busy回退、两worker ctx/LS/mailbox隔离；全局快照完成发布串行，不保证并发读者。
HC/TR/SO三原生玩法，内部4K1x、ControlClean compute0/debug0/IQ缺席，geometry244，各10秒，通过；profile后缀vhe。主机全failed，无收益AB结论。HC SPU的完成LS复制/context整块清零不再居叶热点；新memset49/655壁钟样本，不能换算FPS。
902 hashes独立复核通过，完整原始日志/失败编译/EXE-PDB-源码-对象-栈与native状态已冻，见 [SPURS_MEMSET_REUSE.md](docs/performance/120hz-research/SPURS_MEMSET_REUSE.md)。正式/普通预览/原存档身份与暂存区保持，游戏/采样器结束，无新图片。
当前优先给冻结r8/r9准备独立CPUclean对照启动（现有cohort绑定当前源码与mutableEXE，不能假装运行旧r8）；主机允许再交替AB，期间继续SPU叶热点等价C优化。以下r8段是前置历史基线。

### 前置历史：无 debug 双路径基线与 SPU LS 模型

长期目标 active，4K1x稳定120未完成。本轮没有更换游戏EXE，仍为冻结r8 `176940ef…`，native源码、完成LS快照ON/context reuse OFF保持。
新增明确 RuntimeClean / ControlClean，实际禁用debug/IQ/fullVB；IQ必须移除，字符串0仍会启用。归档器核对真实启动日志，8项范围测试通过。
同r8实际4K1x HC两组native布局/运动/暂停及私有PROFILE通过，原始栈/CPU/QPC/暂停全归档，host均failed，不做FPS AB结论。
实验GPU路径渲染约0.8851核，643样本中safe-copy220（payload162/index58）。**原CPU路径SPU约0.9785核，renderer约0.5092核**；SPU样本多在完成LS memcpy/context init，渲染含Sleep/等待。
因此当前优先优化原路径SPU，不把实验引入的复制开销当成胜出配置；GPU路径继续实验。

独立C机制模型：原清零+256KiB快照copy，对比三缓冲discard或memset复用。256代全LS/架构状态/上一快照寿命一致；内嵌未用LS未触碰。
两种staging footprint、正反顺序、各3000迭代的模型中discard出现48000或144000页错误，memset复用0；只支持新memset候选假设，不是游戏提速或旧回退因果证明。
模型EXE/PDB和原始cycle/wall/page-fault日志已冻结，生产SPURS和构建选项未改。未启用committed-bitmap可读权限捷径；VM保护修改尚分散，必须先有完整同步设计。
证据 [native-path-baseline-20261113.json](docs/performance/120hz-research/native-path-baseline-20261113.json)，528哈希通过；
说明 [NATIVE_PATH_BASELINE.md](docs/performance/120hz-research/NATIVE_PATH_BASELINE.md)。记录器6项/语法/范围检查通过，原发布/预览/存档身份保持、暂存空、进程全停、无新图片。
下一步：显式隔离新的memset LS/context复用候选，保持完成快照，真实job全LS/GPR/control、重入/MFC/coherence/前快照寿命通过后再实机回归；不盲开旧discard复用，也不关闭完成LS快照。

## 前序 r8：独立 run 最少 job 预检

目标仍 active，真实4K1x稳定120未完成。最新冻结 `artifacts/vertex-compute-game-avx2-20261113-r8`，
EXE SHA `176940ef084fd35b0499bee982ad3e0e64e64b8de3ab81fb131d9af36b020782`，13392668指令/0AVX512；旧r7编译日志已另存build-07/compiler-logs。
新C `rsx_vertex_batch_fresh_budget` 只对独立非空run检查零global/硬上界/CPU预留job余量，提前省去begin/空rewind；不影响空draw或continuation缓存命中。
冻结r7 C差分8192组通过：994 global零余量、496调用方零余量预拒绝，247组零余量连续流成功/36742首次值位检查，742空packet成功；prefix/guards/count发布/回调一致。
通用append/run文件体移除新增helper后与r7完全一致，packet/decoder/executor/safe-copy/backend/shader未改，不重复无关格式测试。

r8新跑HC Validate与Runtime+真实栈两组内部4K、窗口逐样本1x，通过native布局/运动/暂停与私有存档断言。
诊断967次VB检查/115458424jobs逐位一致；新零job预拒绝42314次，剩余空run141192次。Runtime新零job预拒绝75752次，算术省19857932288B清表写入，仍有340822空run。
非零余量不够独特key的晚失败仍大，不能把本轮写成已消除全部job失败。诊断raw578/job188127，Runtime raw0/job418623；不同会话计数不作AB。
Runtime渲染线程约0.8863核，624壁钟样本中175落在安全复制首应用帧，SRV写入54；SPU约0.6911核。采样含等待/短暂停且仍D3D12 debug，须先补无debug采样再定普通运行热点。

独立证据 [vertex-fresh-job-budget-20261113.json](docs/performance/120hz-research/vertex-fresh-job-budget-20261113.json)，503哈希通过；
说明 [FRESH_VERTEX_BUDGET.md](docs/performance/120hz-research/FRESH_VERTEX_BUDGET.md)。默认OFF库+五object冻结、旧capture EXE未重链，记录器6项/语法/入口隔离均通过。
原发布/预览/存档身份保持、暂存区空、进程全停，无新图片读取。下一步优先关闭debug的明确采样模式，以及失败时有效job room直方图/紧余量有界判定；继续补unique game frame来源和择机交替AB。

## 前序 r7：实际调用栈定位与共享源捕获

目标仍 active，4K1x稳定120未完成，无有效A/B收益结论。最新冻结 `artifacts/vertex-compute-game-avx2-20261113-r7`，
EXE SHA `846ce8fa88640cb38f3693f4c71c8ffe527903ea2453aa3ab4d14e7a37c8f118`，13392603指令、0AVX512；shader和800B packet ABI未变。
先对同r6 EXE的非诊断4K1x HC做真实调用栈：渲染线程约0.8984核，631个窗口样本中189落在安全复制调用链，另一SPU几何线程约0.663核。
原始栈/CPU/QPC/暂停时间/采样器身份已冻结，可用冻结r6 PDB重放；计数含等待，不是CPU百分比。

新独立C接口 make_shared_plan/capture_shared_plan/run_append_shared 合并同location、同起点模4的严格重叠范围，减少重复源读取。
每group末尾32B零尾部；属性内部未用尾部只保证初始化/可寻址，可能含邻近数据。旧separate API函数体未改，仍保持packet/raw逐字节布局。
共享与旧separate CPU两模式各267802顶点/17139328分量零差异；共享另验10类坏group/模式、预算零回调、晚失败回滚、256索引首次缓存与padding。
实际NVIDIA共享三组37385索引引用/20875jobs/2392640重建流分量零差异，guards/debug正常、每组4类GPU负例通过。

r7实际4K1x六组通过：HC/TR/SO共享诊断、SO整帧CPU回退、HC共享Runtime120cap、同EXE HC planned控制。
三组共享诊断3996次检查/176159106jobs零差异；planned控制另1028次/104812339jobs。HC raw拒绝零，转为job配额拒绝，整run接管和回退已实测。
HC共享Runtime成功追加少读20522044280B源payload、少5090635次安全复制；这些含后续回收的GPU准备和整会话启动/布置/暂停，不是净上传或FPS。
Runtime出现406698次job拒绝/403839次空run撤回，下一步可研究独立非空draw在零job余量时的精确早拒绝，不能影响continuation重复索引命中。

独立证据 [vertex-shared-capture-20261113.json](docs/performance/120hz-research/vertex-shared-capture-20261113.json)，1736哈希通过；
完整说明 [SHARED_VERTEX_CAPTURE.md](docs/performance/120hz-research/SHARED_VERTEX_CAPTURE.md)。6图缩图285568B已看一次，无明显破图，不作像素等价声明。
默认OFF实际runtime库+五个object冻结、旧capture EXE未重链；记录器6项、语法/差异、普通入口拒绝r7均通过。原发布/预览/玩家存档身份不变，暂存区空，进程全停。
所有host门槛仍failed/insufficient；继续定位共享后的renderer/SPU/SRV热点，补唯一游戏帧来源，择机同EXE交替AB。

## 前序 r6：直接顶点捕获与独立 run 容量预检

目标仍 active，4K1x稳定120未完成，无FPS收益结论。最新冻结 `artifacts/vertex-compute-game-avx2-20261113-r6`，
EXE SHA `067ffa41d9555d43d933d5a0a9f071b01f39fe652c408fcaacba186a33f85c28`；13391510指令、0AVX512。
前序r5 `65bd816f…` 首先实现 metadata-only plan、预算/去重后直接捕获未发布raw尾部，保持旧packet/raw逐字节相同，取消staging→batch中间复制。
r6新增共享原生C `rsx_vertex_batch_packet_budget`：确定packet/raw/index配额失败的独立draw，在run_begin前返回CPU，省去begin和空rewind两次完整清表；连续流仍完整接管。
冻结r5 C独立差分8192组通过（2185组提前返回、2486晚拒绝、2428成功、2731组continuation），已提交前缀/整个提前拒绝存储/哨兵不变。
原planned两模式267802顶点、17139328分量再次零差异。新增setup/rewind/takeover/完整upload计时，避免漏计清表；嵌套计时不可重复相加。

r6实际内部3840×2160、1x：HC/TR/SO诊断、SO强制整帧CPU回退、HC关闭逐位诊断且120上限，共五组功能回归通过。
三组诊断日志下界3667次VB检查/142920394jobs零差异，0 D3D12严重错误。HC诊断提前拒绝246833次，按旧路径省去64705789952字节清表；
HC Runtime提前拒绝466211次、省去122214416384字节清表。以上是整会话含启动/布置/暂停的累计工作量，不是测量窗口FPS或内存带宽。
HC确认raw32MiB是容量拒绝来源，job/table拒绝零；成功小run仍清表，重叠raw合并尚未实施。

机器证据 [vertex-budget-preflight-20261113.json](docs/performance/120hz-research/vertex-budget-preflight-20261113.json)，独立1289项哈希通过；
r5五组与2769哈希另见 [vertex-planned-append-20261113.json](docs/performance/120hz-research/vertex-planned-append-20261113.json)。
完整阶段说明 [PLANNED_VERTEX_CAPTURE.md](docs/performance/120hz-research/PLANNED_VERTEX_CAPTURE.md)。每次命令和失败均保留；归档补齐原生样本、截图、逐线程CSV/JSON。
默认OFF runtime重编、记录器6项、语法/差异和普通入口拒绝r6通过；原发布/普通预览/玩家存档哈希不变，两暂存区空，游戏进程均已停止。
所有host门槛仍failed/insufficient，Runtime仍有debug/profiling且隐藏窗口，不作为受控A/B或唯一游戏帧证据。
下一步：根据完整upload与guest/SPU时间线进一步定位真实热点；研究有独立契约的同packet重叠源合并或成功run稀疏清表；补唯一游戏帧来源，择机做同冻结EXE交替AB。

## 前序阶段记录（截至 r4）

记录器/评估器 14 项回归通过；120 评估已核对实际分辨率、二进制/PDB、1x、有效时长和原生时间戳。
独立 GPU 格式解码 oracle 在实际 NVIDIA 显卡上 657,409 case / 2,629,636 分量零位差异，四种舍入模式、
部分线程组输出哨兵完整、debug layer 0 错误；最新实验包 `artifacts/performance-research/gpu-decode-format-oracle-20261112-04`。
新增 draw packet C 构建器：原始频率 / VP_NOFREQ 的 CPU 对照合计 267802 顶点、17139328 分量零位差异。
GPU packet 实际硬件两模式合计 34313 顶点 / 2196032 分量零位差异，三类负例每模式均通过，哨兵与 debug layer 正常。
当前合成包 `artifacts/performance-research/gpu-vertex-packet-20261113-04`，EXE/PDB 已冻结。
CPU 01 的假双模式已勘误，02 明确核对实际模式通过；旧失败与源码快照都保留。
真实 draw 捕获现已通过：默认关闭的编译开关隔离诊断调用，HC/TR/SO 实际 4K、1x 各 8 个包，
合计 4752 个索引引用 / 304128 分量在硬件 GPU 上零位差异，哨兵与 debug layer 正常。
全部源/索引/映射事后复读一致，但尚未证明一般 live guest 同步；可玩 GPU 路径未启用，性能待测。
故意改写的负例检出 1 个分量差异；669 项保留文件哈希复核通过，失败记录和完整会话日志保留。
新增原生 C batch/run 库，CPU 两模式 267802 引用重建零差异；硬件 GPU 合成/真实/连续流四组全部通过。
真实捕获的 4752 引用映射为 2472 job，一次离线 dispatch 重建零差异；不是相对既有 CPU 去重的收益。
已补连续 256 索引块的首次值缓存、聚合三角形流和部分失败 hash 回滚，337 项原始文件哈希/映射独立复核通过。
当前包 `vertex-batch-cpu-20261113-03` / `gpu-vertex-batch-20261113-02`，仍未从 backend 调用。
新增自有快照 CPU 解码/物化：657409 格式 case、267802 动态索引引用零位差异；16 个中途容量失败接管仿真通过。
四组冻结 batch 的 CPU/旧硬件 GPU/原 CPU 流三方回放 42137 引用一致，1032 个物化范围通过，934522 次调用线程 fenv 检查保持原值。
119 项文件哈希独立复核；最新库 `rsx_vertex_decode.h/.c` 不借用 live VM、不改线程舍入。仍未接入 backend，无实测 FPS 收益。
新增原生 C D3D12 compute executor：有界 slot/lease/fence、上传自有副本、同 list 的真实 VB/IB graphics 消费和失败隔离。
实际 NVIDIA 上20次提交/18次光栅消费，178052引用/11395328分量零位差异，debug0错误；219个API拒绝、12次资源复用、15次过期lease通过。
145项哈希和独立整数像素重建通过；包 `d3d12-vertex-compute-20261113-04`，尚未接入游戏。
补齐 run_tail rewind：16组容量失败的完整CPU接管后只回收当前run，后续GPU复用尾部、此前draw和CPU首次缓存保持一致。
两模式各36项拒绝/前缀hash检查通过；657409格式case与267802动态引用仍零差异，最新包 `vertex-tail-takeover-20261113-01`。
实际项目runtime库重编通过并冻结lib/3个object，游戏EXE未重链接；`vertex-runtime-build-20261113-02`。
clang-cl审计纠正了优化疑点：当前优化构建的/O2已经是LLVM O3，裸-O3警告不代表现有预览少优化一级。
修正PORT_PERF_O3转发拼写，12个driver case、实际Debug ON/OFF和RelWithDebInfo ON三配置通过；优化发布cc1完全一致，不记作提速。
接管/构建/配置合计209项哈希复核，证据见 `vertex-tail-takeover-20261113.json`。本轮没有游戏进程，发布/预览/原存档不变。
真实renderer已在默认OFF实验中接通：producer自有快照、CPU预留洞/缓存播种/整run回退、同list compute、逐draw混合VB/IB和label前Signal。
最新冻结 `artifacts/vertex-compute-game-avx2-20261113-r4`，EXE `40f217f4…`，13390152指令/0AVX512；默认可玩入口仍拒绝实验包。
HC/TR/SO实际3840×2160、1x短流程均通过，SO强制整帧CPU回退也通过。整会话日志下界4049次VB检查、166382827 jobs逐位一致，
1700604实际GPU draw、1422734实际CPU draw、55953次VB切换、3005次run接管、2880次整帧回退；这些不是唯一帧/FPS，也不只覆盖10秒窗口。
早期HC三次光标断言失败完整保留；查出权限查询占新snapshot约99%，改为有界checked ReadProcessMemory后HC05才完成。
原生复制4096正例/10负例及实际renderer索引循环512组16/32位/3wide-key负例通过。guard/未提交页不变，VEH0fault。
2033项文件独立复核通过；默认OFF runtime重编、研究包拒绝和记录器6项回归通过。6张开始/结束图缩图368729B已看一次，未见明显破图。
所有host门槛仍failed/insufficient，且诊断版额外CPU shadow/全量读回，不报FPS收益，4K120未完成。
下一步区分HC batch/table容量失败原因，减少可提前判定失败的构包/复制，研究packet内重叠source span合并，再做非诊断功能回归与择机AB。
详见 [实际renderer阶段报告](docs/performance/120hz-research/GPU_VERTEX_RENDERER.md) 和其中的机器证据；正式发布、原预览、原存档和暂存区保持原值。
详见 [GPU executor阶段报告](docs/performance/120hz-research/GPU_VERTEX_COMPUTE.md) 和 [编译审计](docs/performance/120hz-research/COMPILER_OPTIMIZATION_AUDIT.md)。
详见 [CPU 回退阶段报告](docs/performance/120hz-research/CPU_VERTEX_MATERIALIZE.md)。
详见 [批处理阶段报告](docs/performance/120hz-research/GPU_VERTEX_BATCH.md)。
详见 [捕获阶段报告](docs/performance/120hz-research/GPU_VERTEX_CAPTURE.md) 和其中的最新 r2 JSON。

# 当前合并（2026-11-12）

已审阅“研究性能优化与原生C重编码”会话。同目录源码无需重复 cherry-pick；通过独立 AVX2
构建预设和入口合并 workload 精确缓存、顶点解码内联、既有 direct-stage/env-cache。
普通合并版保留完成 LS 快照；context reuse、native ISA、PGO、prepared plan、RZ hoist 不启用，
未完成小索引原型由默认关闭的编译选项隔离。详情与验证状态见
[research-merge-20261112.md](docs/performance/research-merge-20261112.md)。
入口 `Play-Ignition-Merged-Performance-Preview.cmd`；正式发布选择不变。原研究 51.78 FPS
来自不同的 native/snapshot-off 配置，且原始日志实际为 720p，不能作为 4K 或本次合并版实测。
测量脚本现显式请求并核对原生分辨率，避免依赖外部环境变量而静默回到 720p。

# 历史工作（2026-11-05）

用户要求暂停验收，先解决性能与4K游玩帧率。本轮继续找到并启用既有geometry补充入口，并加runtime O3；三款真实4K游玩两轮结果为HC 41.663 FPS、TR 58.675、SO 59.85。标准扩展音频内核保留，LTO和image2合并内核因回退被拒绝。正式入口仍未切换。

性能证据 `docs/performance/native4k-performance-o3-geometry-20261105.json`。独立入口 `Play-Ignition-4K-Performance-Preview.cmd` 已更新到v5预览包并PrepareOnly通过，正式入口仍为v2未切换；TR唯一一次50.29ms间隔需保留，音频也未针对新EXE重验。不能把当前结果写成三款稳60。

权威入口 Launch-Ignition.cmd；launcher/release.json→optimized-play-release-audio-fixed-4k-v2-20261104，EXE b129ccadea218ebaac1a56fc0b6dcf9219c9e30d7fb08e5dd9a9c9562422246c。
源码修复根e7a84da，SDK e9bac2369bb5669327b8f647970e356b713ee4ef（4K/键鼠41ebdb3已包含）。无子代理，无Computer Use，无物理按键注入。

原生3840×2160几何重光栅化；UI720/1440/4K、30/60上限、窗口/无边框、Alt+Enter、输入来源和改键。可选右键按住相对左摇杆、松开/失焦回中、左键确认，默认关；不承诺绝对鼠标棋盘控制或已验收手感。

音频扩展内核33348..36E58，入口36498，15120B逐次全字节保护，外部37DB0实时解释。默认旧manifest与旧发布未改。两份不同原生快照（启动+真实密集战斗）AVX2 inline reference/compiled全LS/GPR/control均0差异。off约59%精确源静音最长48ms；on标记、无标记4K、无混音/峰值诊断4K各两密集窗均0，无设备丢帧或削波。AUDIO_SOURCE_MARKS默认关，仅负零诊断，不能当修复。用户试听/长时体验仍待验收。

4K同EXE三类20秒运动输入暂停及六原生帧已核对，TR均53.7最低33、HC27.278最低26、SO59.9最低59。当前9950X+4090D隐藏native presents，不称稳定60、前台扫描输出或低配结论。详见docs/performance/audio-fixed-native4k-gameplay-20261104.json。

发布门绑定两oracle、四音频、三场游戏、真4K帧、ISA13,200,257条0AVX512候选、37中文资源/730seed/字体/cues、冻结源码。错EXE/缺密集oracle/非零空块负例通过。v1是中间JSON元数据包，v2规范Git绑定JSON LF后重包，程序同字节；两个都保留，不再修改冻结包。

六种启动设置通过。实际Windows PS5→7入口（C#按钮使用的相同路径）载入可见4K窗口、41.27秒观察到hack_1_4.hack及mode2；C#按钮没点击，可见后段场景没目视确认，其日志不作游戏FPS证据。会话20261104-230307-269自测游戏21824/备份21228已join，保存校验通过。Twelve完整发布EXE/PDB身份复核通过，原始用户checkpoint CRC通过。最终确认无自测游戏/备份/压力助手进程，文档与元数据已提交e5c458d；仅保留原有无关未跟踪文件。

权威docs/performance/guarded-audio-fix-20261104.md/.json；audio-fixed-4k-v2-release-20261104.json；native-launcher-final-checks-20261104.json；HANDOFF.md/PLAYING.md已更新。launcher预览artifacts/launcher-qa-v4-20261104/launcher-0.jpg已看（88406B），其他六帧audio-fixed-native4k-scenes-20261104.jpg已看（349398B），勿重复。会话图总量远小20MB，无413。

失败的首次dense oracle脚本漏触发文件，证据保留；修正后v2捕捉与replay全通过。没有任何仍需轮询的exec任务。

原始存档、旧发布、素材、未知用户未跟踪脚本不动。只显式git add本任务文件。未跟踪gamedata/、localization/、ptex/stz工具和HLSL dump属于已有工作，不提交。

## 2026-11-15 Android ARM64 分辨率对照与 SMC 复测

640x360 host 对照包 `artifacts/android-touch-20261114/DeadSpaceIgnition-perf640-aot-probe.apk`（SHA256 `BBAEFD4B38F944ED8F00D01C959C2B1F0C3BC51C5BAFE2207910CB776C063A17`）已在 Redmi Pad Pro 实测：标题/菜单约 15–18 FPS，Hardware Crack 实际棋盘约 1 FPS；相比 960x540 没有实质提升，因此降分辨率不是 30 FPS 解法。棋盘仍粉色覆盖，日志仍显示 1280x720/64x64 guest surfaces，且没有 depth guest fallback。

为定位 image-202 运行时回退，`spu_channels.c` 的 SMC 微解释器加入了 RI10 compare、gbb、lqx/stqx、clz、fsmbi 的正确 guest 语义；对应 ARM64 实验 APK `DeadSpaceIgnition-perf640-smc-ri10-gbb-lqx-clz-fsmbi.apk`（SHA256 `706CB58D9FBBA91A3C09CE706372AEDBDCC89BCB1CE5B09A609E699128805A29`）可以启动并到达棋盘，但仍约 1 FPS，未晋升发布候选。CMake 已改为 `DSIGN_ANDROID_RENDER_TARGET=960x540` 默认，640x360 只通过 cache 变量重跑。

平板已停止游戏、恢复原始 PROFILE.DAT（`16c24a2f02c00f1fd6a45266b77d91b592510b74138f6894adf636cd8671b932`），当前 Launcher 前台。目标仍 active：稳定 30 FPS、材质/颜色与 PC 一致尚未完成。

## 2026-11-15 CUBE surface alias correctness修复

已定位并修复 Vulkan E2 的粉色材质根因：Hardware Crack / Trace Route 的 unit 15 使用 CUBE 纹理，原实现把连续的六个 64x64 guest render targets 当成单个 2D view，导致 CUBE descriptor 落到 1x1 magenta dummy。draw engine 现在收集连续 guest surface 的六个 face，Vulkan 创建 cube-compatible image 并按 face 复制，再建立 remap view；VIEW 也保留 cube 元数据。

Redmi Pad Pro 实测：Hardware Crack 棋盘粉色覆盖消失，Trace Route 外框可见且不再走同一粉色 fallback；最终显示探针 `DeadSpaceIgnition-perf960-cube-final-clean.apk` SHA256 `D45E0B149DF589EA887040B910BB69979849FE493BF829C7551ADC813007CE69`。当前 GPU/同步 draw 路径仍约 1 FPS，30 FPS 和 PC/Android 同帧一致性尚未通过，目标保持 active。

640x360 对照已用同一 CUBE 修复源重跑：标题/菜单和实际场景约 15–18 FPS，与 960x540 基本同级；因此降低内部渲染尺寸不是稳定 30 FPS 解法。对照包 `DeadSpaceIgnition-perf640-cube-probe.apk` SHA256 `2151D3352D5754F756856FC7AB47B4A18539A48BCEB5EFA751E627E7696B0D23`。CMake cache 已恢复 `DSIGN_ANDROID_RENDER_TARGET=960x540`，并完成最终 ARM64 重建 `DeadSpaceIgnition-perf960-cube-final-arm64.apk`，SHA256 `D45E0B149DF589EA887040B910BB69979849FE493BF829C7551ADC813007CE69`；平板 Launcher 前台、原始存档校验不变。

随后完成了真正的优化构建：`assembleRelease` 使用 `CMAKE_BUILD_TYPE=RelWithDebInfo`（`-O2 -g -DNDEBUG`），并将 guest 1280x720 的主色彩/深度 target 缩放到 host 960x540；最终签名包 `artifacts/android-touch-20261114/DeadSpaceIgnition-perf960-arm64-final.apk` SHA256 `E2B4DF43A916539CC8097052B8E68B0AE24C300F764F5B0FA0B36A1A4BA0B3E0`。优化构建在平板上仍表现为标题/菜单约 60 FPS、Hardware Crack 约 1 FPS；材质正确性保持，稳定 30 FPS 仍未通过。当前设备已停在 Launcher。
渲染 A/B 的完整结论见 `docs/ANDROID_ARM64_RENDER_OPT_20261115.md`；当前下一阶段应针对大量 guest draw 的 GPU/驱动提交与 shader 执行路径，不能再把分辨率或 Debug 优化开关当作主要解法。

## 2026-11-15 ARM64 / AMD64 架构边界

最终 Android APK 仅包含 `lib/arm64-v8a`，平板 ABI 为 `arm64-v8a`；PC `IgnitionLauncher.exe` 的 PE Machine=`0x8664`（AMD64）。两端均为原生目标架构，不依赖运行时转译。证据与哈希见 `docs/ANDROID_PC_ARCHITECTURE_20261115.md` 和 `artifacts/android-touch-20261114/architecture-evidence-20261115.json`。这证明 AMD64 复用同一 guest/runtime 代码的架构链路成立；当前未完成项仍是 Android GPU fence 性能与 PC/Android 显示一致性。

补充 A/B：真实 Hardware Crack 的深度转换计数为约 6/frame；静态深度缓存可暂时降到 0，但 fence 仍约 0.28–0.87 秒，且不适合动态深度正确性，已关闭。640x360 更慢，关闭 draw barrier 更慢，完整/粗粒度帧缓存均无稳定命中。默认候选恢复动态深度、960x540、frame cache off。

## 2026-11-15 最终 ARM64 包刷新

重新构建并签名的最终 ARM64 APK 为 `artifacts/android-touch-20261114/DeadSpaceIgnition-perf960-arm64-final.apk`，SHA256 `BCF34762C9446C21717E1C123EE485566B0D59A080E64D2DA3C49B4A8681853F`。默认动态深度、960x540、frame cache off；设备已恢复 Launcher。计数 A/B 见 `docs/ANDROID_ARM64_FINAL_REFRESH_20261115.md`，30 FPS/PC 同帧目标仍 active。

补充 scoped barrier A/B：将 Vulkan 全局依赖收窄到颜色/深度/片元/transfer 阶段后，Hardware Crack fence 仍约 0.76–0.78 秒，无收益，已关闭并恢复最终包。

补充 optimal attachment layout A/B：subpass 内使用 COLOR/DEPTH_STENCIL_OPTIMAL 仍未降低 Hardware Crack fence（约 0.74–0.75 秒），已关闭。当前主瓶颈继续定位为 guest shader/draw 执行量。

2026-11-15 深度读回合并提交 A/B：sync/frame 约 9→7，但 fence 仍约 0.80s，已回滚；shader marker 确认 Hardware Crack 热点集中在 cube fragment/depth GPU 工作，DSIGN_SHADER_TRACE 已关闭，稳定 30 FPS 目标仍 active。

## 2026-11-15 暂停收尾

完成 GPU 深度转换真机 A/B：CPU 深度读回被移除且画面材质正确，但 640x360 复杂棋盘仍约 25–28 FPS，未通过稳定 30 FPS。480x270 仅加入过临时编译开关，编译已停止，未安装、未进入候选。源码和 Debug CMake cache 已恢复 960x540；默认 `DSIGN_FAST_REG_INIT=1`，GPU 深度转换、cube LOD、快速顶点 remap 均关闭。ADB 已停止游戏并恢复 Launcher。目标保持 active，当前工作暂停。
