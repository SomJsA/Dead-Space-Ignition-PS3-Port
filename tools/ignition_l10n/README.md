# Ignition 原生文本汉化工具

翻译源仅为英文。34 个 `*_en.stz` 加独立 `packetattack/paassets_en.dat`，
共 1,903 条 TEXT，去重 1,468 条。所有 170 个语言包及独立 DAT 均通过结构解析，共校验 32,896 个
RELO 指针字段。源包只读，构建输出到独立目录。

```powershell
.\.venv\Scripts\python.exe tools/ignition_l10n/extract.py `
  'D:/DS2HLE/host/rpcs3-latest/dev_hdd0/game/NPUB30269/USRDIR/resource/sumotool' `
  --out artifacts/l10n-complete-text --human-reference localization

.\.venv\Scripts\python.exe tools/ignition_l10n/machine.py `
  artifacts/l10n-complete-text/catalog.json --cache artifacts/l10n-export/machine-cache.jsonl

tools/ignition_l10n/export-workbook.ps1 -Catalog artifacts/l10n-complete-text/catalog.json
```

导出表包含英文汉化表、已有人工字幕参考、35 份英文源资源的核对清单。
机翻是未校对初稿。人工定稿与机翻分列，定稿后将状态改为“已校对”。
已有的 708 条人工字幕保留原时间码和样式，剪辑版时间码不会自动套到游戏条目。
参考页的“人工稿”和“原样式”可修改，回导会保存到新 catalog 的 human_references；轨道、条目、来源和原时码须保留。
修改不会自动套到游戏 TEXT，也不会覆盖 localization/ 原文件。缺失、重复条目、公式或误改时码会拒绝导入。
`Empty`、纯数字及符号占位也保留在表中，标为“保留原文”。图片烘焙文字不属于 TEXT，
需要单独检查图像资源，不能把 TEXT 提取称为图片文字 OCR。

回填校对结果：

```powershell
.\.venv\Scripts\python.exe tools/ignition_l10n/workbook.py `
  'outputs/导出的校对表.xlsx' --catalog artifacts/l10n-complete-text/catalog.json `
  --out artifacts/l10n-complete-text/reviewed-catalog.json
```

ID、原文、TEXT 键及两项 SHA-256 不可改动。控制字形以 `<U+F000>` 等形式显示，
导入时还原为原始私用区码点，并拒绝遗漏图标或格式占位符。重复、未知、缺失 ID，
原文或散列变化、含公式的翻译行以及缺少定稿的“已校对”状态都会被拒绝。
长文本完整保存在单元格中，必要时展开 Excel 编辑栏查看。

`formats.py` 可重建可变长 TEXT、FONT、PTEX 和相应 RELO，且外层 STZ 回封后会重新解包比对。
全量构建：

```powershell
.\.venv\Scripts\python.exe tools/ignition_l10n/build.py `
  artifacts/l10n-complete-text/reviewed-catalog.json `
  --font "$env:LOCALAPPDATA/Microsoft/Windows/Fonts/SweiShearSansCJKsc-Regular.ttf" `
  --out artifacts/l10n-reviewed-build

scripts/stage-l10n-hdd0.ps1 -BuildRoot artifacts/l10n-reviewed-build -Name reviewed-v1
```

`build.py` 为所有字体补齐翻译所需的中文，按原字号烘焙狮尾快剪黑 BC2 页，
追加 FONT/PTEX 及 RELO。英文原字形、字距、控制图标和旧纹理前缀逐字节保留。
新 PTEX 帧键严格递增，保持原索引不动，避免破坏游戏原生二分查找。
字体缺字会拒绝构建；狮尾的 U+00B7 缺口仅在新增字形时借用同字体 U+30FB 形状。
不把已存在的原英文字形换成中文字库。短菜单术语修正存于 `draft_overrides.json`，
仍属待校对机翻，不覆盖人工定稿。

35 份英文资源均已重建、重新读取校验；DAT/REL/GPU 独立流与 STZ 分别回封。
对白、主菜单、帮助/设置和保存提示已用
**移植程序最终 backbuffer** 验证中文。所有剧情分支和小游戏字体尚未逐路径验收，
不能把这称为全游戏汉化完成。证据：`artifacts/l10n-native-verification.json`。

后台验证不操作用户窗口：

```powershell
scripts/build-probe.ps1
scripts/start-local-probe.ps1 -Hdd0Root artifacts/l10n-hdd0-full-mt-v4 `
  -Profile translation-test-new -Stage Story -DelayBeforeCapture 12 -StopAfterCapture
```

Probe 隐藏窗口、静音、禁用物理手柄/键盘和震动，仅使用独立 PAD 文件及存档。
`send-probe-input.ps1`、`capture-local-probe.ps1` 校验 Probe 进程和路径，不访问正常游戏会话。
隐藏窗口抓帧可验证内容，不能用其 presents/s 当作前台性能验收。

正常 `run-port.ps1` 在全新存档上生成与原生新档一致、字幕开启的默认设置。
已有（包括不完整）存档目录一律保留，不覆盖玩家进度或选择。
`scripts/test-native-profile.py` 使用实际原生文件的散列验证默认数据和两项校验和。

用户正常窗口关闭后，可用已验证的独立资源手动启动可见中文版本：

```powershell
scripts/run-port.ps1 -Hdd0Root artifacts/l10n-hdd0-full-mt-v4 `
  -GameDataRoot artifacts/profiles/chinese-play-new -PersistentDisplay
```

这里使用新 profile，不覆盖现有通关档；接续进度应先用 `save-checkpoint.py restore`
把所选 zip 恢复到一个新名字，再传对应 GameDataRoot。性能进展与采样限制见根目录 `PERFORMANCE.md`。

Node 导出器使用 Codex 的 bundled `@oai/artifact-tool`。`export-workbook.ps1`
可通过 `-DependencyRoot` 指向 `load_workspace_dependencies` 返回的 Node 目录。
完整提取结果、机翻缓存、运行日志和生成的游戏资源留在 `artifacts/`，不误提交现有 `localization/`。
SBN 脚本的日志、内部标识和可能的界面字符串另有 `l10n-other-formats-audit.json`；
尚未证明它们是可见界面文字，未盲目替换字节码。不能把原生 TEXT 完整称为图片和脚本审计完成。

最新英文校对表为 `outputs/ignition-l10n-movies-20261102/Ignition_英文汉化校对表.xlsx`。
原生 1,903 条与已有人工参考不变，新增图片核对、脚本候选和全目录覆盖页。
全目录 306 文件均记录散列，172 个 TEXT 容器已解析；34 英文 STZ 和独立英文 DAT
仍是实际汉化的 35 个资源。其余语言仅核对范围，不翻译。

补充审查可复现为：

```powershell
.\.venv\Scripts\python.exe tools/ignition_l10n/audit_assets.py `
  --catalog artifacts/l10n-complete-text-ui-v2/verified-xlsx-import.json `
  --out artifacts/l10n-asset-audit-new

powershell.exe -NoProfile -File tools/ignition_l10n/ocr-images.ps1 `
  -Manifest artifacts/l10n-asset-audit-new/ocr-inputs.json `
  -Output artifacts/l10n-asset-audit-new/ocr.jsonl

.\.venv\Scripts\python.exe tools/ignition_l10n/review_assets.py `
  --audit artifacts/l10n-asset-audit-new/audit.json `
  --ocr artifacts/l10n-asset-audit-new/ocr.jsonl `
  --catalog artifacts/l10n-complete-text-ui-v2/verified-xlsx-import.json `
  --out artifacts/l10n-asset-audit-new/review.json
```

图像读取原始 GCM 描述，支持实际使用的 BC1/BC2/BC3 和线性 ARGB；
剔除 FONT 引用的字形帧后保留 364 个英文/共用图片帧，去重 338 张并 OCR。
OCR 不是完整转写证明。门禁文字已读图核对；背景便签有磨损、遮挡和原生裁切。
SBN 的全部可打印 NUL 串仅作候选，索引允许多个名字指向同一代码体；未盲改 bytecode。
45 个视频已完成 2 fps 抽样 OCR：5,568 帧、5,545 张去重图像，核对列出 11 处视频英文。抽样可能遗漏快速闪现文字，不能把表格称为全部视觉文字已经汉化。

导出时增加 `-AssetAudit artifacts/l10n-asset-audit-new/review.json`。
包含候选页的表格必须同时保存两份回导结果，避免人工候选页编辑丢失：

```powershell
.\.venv\Scripts\python.exe tools/ignition_l10n/workbook.py `
  outputs/ignition-l10n-movies-20261102/Ignition_英文汉化校对表.xlsx `
  --catalog artifacts/l10n-complete-text-ui-v2/verified-xlsx-import.json `
  --out artifacts/reviewed-native-new.json `
  --asset-audit artifacts/l10n-movie-audit-01/review-final.json `
  --audit-out artifacts/reviewed-assets-new.json
```

原生 TEXT 回导结果可传给 build.py。图片/脚本回导结果只保存翻译和校对意见，
不会自动写入图片或脚本；这些资源仍需独立重绘/回封适配。
导出及导入都拒绝覆盖已存在的校对文件；请选新输出路径，保留用户的编辑成果。

## 视频标签附近逐帧核对

`audit_movie_boundaries.py` 核对原始 BIK 散列、帧数和帧率，再逐帧解码现有草稿标签区间及前后各两秒。
输出文件名直接使用零基源帧号，`end` 为不含末帧的上界；不会通过固定间隔滤镜补帧或删帧。
它只生成新的 OCR 输入和证据，不改 XLSX、原视频或当前 cue 二进制，也不自动批准时码。
该区域外的画面仍不算已穷尽核对。

```powershell
.\.venv\Scripts\python.exe tools/ignition_l10n/audit_movie_boundaries.py `
  --movies artifacts/vm-rpcs3-stage/dev_hdd0/game/NPUB30269/USRDIR/resource/movies `
  --cues artifacts/l10n-movie-overlay-draft-20261102/manifest.json `
  --out artifacts/new-movie-frame-bands

powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools/ignition_l10n/ocr-images.ps1 `
  -Manifest artifacts/new-movie-frame-bands/ocr-inputs.json `
  -Output artifacts/new-movie-frame-bands/ocr.jsonl
```

可重复传 `--cue-id` 只核对指定标签；输出目录必须是新目录。OCR 结果仍需结合原画确认，
不能把暂时识别不到英文的帧直接解释为英文尚未出现或已经消失。

`extend_movie_cue_coverage.py` 接收与原 cue manifest 散列绑定的逐帧核对摘要，
只向外延长草稿区间以容纳已经识别的英文，不缩短区间，也不把识别包络当成真正的可见边界。
它拒绝已批准的数据、错配的原区间、越界和同片重叠，输出仍要求显式允许 draft。
原有字形 RGBA、电影身份、字体和译文保持逐字节一致；只允许修改记录的 first/end 两个字段。

```powershell
.\.venv\Scripts\python.exe tools/ignition_l10n/extend_movie_cue_coverage.py `
  --manifest artifacts/l10n-movie-overlay-draft-20261102/manifest.json `
  --evidence artifacts/l10n-movie-frame-bands-20261103/ocr-summary.json `
  --out artifacts/new-frame-coverage-overlay
```

`advance-probe-movie-cue.ps1 -TargetSourceFrame N` 可在隔离 Probe 中尝试暂停到区间内指定源帧附近。
返回的 `frozen_source_frame` 才是实际位置；不要把请求的 N 当成已达到的帧。

## 原生文字布局审计与图片页回封

`scene_bindings.py` 只读核对初始 TEXT 对象使用的 TEXT 键、FONT 键、SCIS 引用，
以及 OBJS/KFRM/SCNE 的字节散列。当前 35 份英文资源的 994 个文字对象引用在中文构建中保持一致。
未被初始对象直接引用的 1,055 条正文仍保留；脚本可能动态选择它们，不能据此删除。
KFRM 中的浮点字段尚未证明是视频时间，不能直接当成 Bink 字幕时间码。

```powershell
.\.venv\Scripts\python.exe tools/ignition_l10n/scene_bindings.py `
  --catalog artifacts/l10n-review-preserved-20261102-native.json `
  --built artifacts/l10n-native-build-06 --out artifacts/new-scene-bindings.json
```

`texture_pages.py` 将非字体 BC1/BC2/BC3 压缩页原样导出为单层 DDS，
并将修改后的同尺寸、同压缩格式 DDS 写入一个新的 STZ 或 DAT/REL/GPU 输出目录。
它只传送已编码的块，不重绘图片、不从 XLSX 自动排字，也不重新编码视频。
整页内的全部图像键列在 manifest；编辑图集时须保留相邻图标。
字体页拒绝导入，中文字形应继续使用 build.py 的字体扩展流程。

```powershell
.\.venv\Scripts\python.exe tools/ignition_l10n/texture_pages.py export `
  artifacts/l10n-native-build-06/bgframes021_en.stz `
  --texture-index 1 --out artifacts/new-door-dds

# 外部工具修改 page-001.dds 后，保留原尺寸及 DXT1 格式；不要修改 manifest。
.\.venv\Scripts\python.exe tools/ignition_l10n/texture_pages.py import `
  artifacts/new-door-dds/manifest.json --out artifacts/new-door-native
```

省略 `--texture-index` 会导出该包的全部非字体压缩页。源文件和 DAT 伴随流须与导出时散列一致，
错误尺寸、格式、多层纹理、页重叠、被改动的身份信息及已有输出目录都会拒绝。
导入后重新打开原生包核对 PTEX/RELO 和纹理流；不会改动当前可玩包或玩家存档。
基于中文 build06 的 35 份资源加共用 paassets.dat，71 页 / 32 包完成无改动回封，
所有流逐字节一致；STZ 与原始 DAT 的单字节修改也验证仅影响指定纹理字节。
这证明回封通道，尚不证明图片译文已经写入或视觉效果通过。

## 视频原生时钟与最终帧数值对齐

`scripts/inspect-probe-movie-clock.ps1` 使用已有只读内存请求协议，限独立 DSIgnitionProbe。
启动 Probe 前设置独立的 `DSIGN_MEM_TRIGGER`；start-local-probe 会将该值记录进 session。
观察器核对启动时的触发文件、Probe SHA 和已验证 EBOOT SHA，不向客体内存写入或发送输入。
硬编码地址只适用于当前 EBOOT；没有记录的旧 session 不接受此观察器请求。

```powershell
scripts/inspect-probe-movie-clock.ps1 -MemoryTrigger artifacts/owned-memory.trigger `
  -Output artifacts/new-clock.json -Samples 6

.\.venv\Scripts\python.exe tools/ignition_l10n/movie_clock.py `
  --movies D:/DS2HLE/host/rpcs3-latest/dev_hdd0/game/NPUB30269/USRDIR/resource/movies `
  --observation artifacts/new-clock.json --out artifacts/new-mapped-clock.json
```

45 个 BIK 的分辨率、总帧数、帧率分子/分母、原生文件长度组合均唯一。
Comic1_4 实测 1× 约 24 解码帧/秒、恢复后的 2× 约 49；暂停时两种速度均不推进。
该剧情暂停状态用 Start 恢复，Cross 没有恢复；不要照搬小游戏暂停页的操作。
原生 frame_number 指向推进后的帧，不能直接声称它是当前 swapchain 显示的帧。

`compare_movie_frame.py` 用一组已冻结的观察记录，将原生最终 BMP 与附近原视频帧作
RGB、通道偏移校正及边缘三种数值比较。只在磁盘生成参考 PNG 和报告，不加载图到会话。
两处 Comic1_4 暂停点均匹配 `frame_number - 2` 的原视频零基帧，
亦即 `(previous_frame_number_raw - 1)`；这仍不证明所有播放状态的异步队列都同样对齐。

```powershell
.\.venv\Scripts\python.exe tools/ignition_l10n/compare_movie_frame.py `
  --native artifacts/owned-capture/frame_1001/backbuffer.bmp `
  --movie D:/DS2HLE/host/rpcs3-latest/dev_hdd0/game/NPUB30269/USRDIR/resource/movies/comic1_4.bik `
  --observation artifacts/new-clock.json --out artifacts/new-frame-alignment
```

上述时钟和对帧工具只负责观察，显示层见下一节；11 个视频候选的 OCR 抽样边界也未变成已核验的逐帧入/出点。
原生正文汉化和视频烘焙英文应继续分别验收。

## 实验性原生视频文字显示层

新增 `build_movie_overlay.py` 与 PC 端 `movie_overlay.cpp`：读取校对表回导的资产 JSON，
将视频文字译稿编译成按原生 BIK 身份及帧号选择的 RGBA 字形条。
原视频不重编码，英文原画保留；中文标签在最终游戏画面合成后绘制。
这适用于 PC 显示层，不能把它说成汉化视频已写入 PS3 PKG。
当前 11 候选中 10 项有译稿，工作室标志按表格状态保留。

```powershell
.\.venv\Scripts\python.exe tools/ignition_l10n/build_movie_overlay.py `
  --review artifacts/l10n-human-guard-import-20261102-assets.json `
  --movies D:/DS2HLE/host/rpcs3-latest/dev_hdd0/game/NPUB30269/USRDIR/resource/movies `
  --chinese-font "$env:LOCALAPPDATA/Microsoft/Windows/Fonts/SweiShearSansCJKsc-Regular.ttf" `
  --english-resource D:/DS2HLE/host/rpcs3-latest/dev_hdd0/game/NPUB30269/USRDIR/resource/sumotool/subtitles_proj_en.stz `
  --out artifacts/new-movie-overlay --allow-draft --probe-fixture
```

中文按原字幕 30 px 使用狮尾快剪黑；原字幕 FONT 的英文字形及 advance 直接复用，
不会把英文改成中文字库。生成数据的 manifest 保留条目 ID、原视频 SHA、译文、处理状态和字体来源。
“已校对”选择人工定稿，其余选择机翻；“保留原图/保留原文”不生成覆盖条。
原资源、已有 XLSX 和 localization/ 均只读。

`--allow-draft` 明确标记当前区间来自 2 fps 抽样，尚未逐帧校对。默认拒绝把这些区间当成正式入/出点。
`--probe-fixture` 另存合成测试文件，不混入 10 项真实译稿；运行时也须分别显式允许。
运行的**独立 Probe** 使用环境变量：

```powershell
$env:DSIGN_MOVIE_CUE_FILE=(Resolve-Path artifacts/new-movie-overlay/movie-cues.bin).Path
$env:DSIGN_MOVIE_CUE_ALLOW_DRAFT='1'
$env:DSIGN_MOVIE_CUE_ALLOW_SYNTHETIC='0'
# 随后仍由 start-local-probe.ps1 启动；不要对用户正在运行的游戏注入。
```

运行时只在原 EBOOT SHA 匹配且 persistent display 开启时安装。
区间采用原生 previous_frame_number-1；暂停时保持，退出区间或视频时撤下。
字形条由独立 D3D12 资源绘制，游戏供后处理使用的 screen-copy 在绘制前保存。
默认没有 provider 时不分配资源、不增加 GPU 命令；已有 V2 可玩包未加入该实验。
单文件最多 32 项、64 MiB；解析器核对版本、EBOOT 身份、所有边界、重叠区间与 payload，
不能在运行中替换同一纹理 key 的数据。当前实际译稿文件约 3.88 MiB。

`stage-probe-movie-substitution.ps1` 将另一段**原始视频字节**复制到独立测试 HDD 的续播槽，
复用只读中文资源目录；`advance-probe-movie-cue.ps1` 验证实际 BIK 头部身份后用内部输入推进、暂停并抓最终画面。
它们用于不依赖后续通关的显示层验证，不是正常剧情路线、解锁或新通关证明。
若用户普通 Play 出现，推进工具停止自有试验；不会操作普通游戏窗口。

Windows clang-cl 与 Linux GCC 对实际生成数据的 158 项解析/选择检查通过。
合成测试的最终图已由文件 OCR 识别中英文字形：不透明文字像素与生成字形零差异，
整体混合区相对原视频的 CPU alpha 公式 MAD 0.417；暂停改 2× 后最终 BMP 逐字节一致。
越过区间后 key 归零、原区域相对原视频 MAD 1.527；这是数值/OCR 证据，尚不替代新的人工画面验收。

可选普通游玩预览入口为根目录 `Play-Ignition-Video-Preview.cmd`，固定包
`artifacts/optimized-play-release-video-preview-20261102`，与 V2 分开。
它只携带真实 `movie-cues.bin`，不携带合成测试；使用独立 `optimized-video-preview` 原生存档。
发布前可运行 `scripts/launch-optimized.ps1 -PrepareOnly -ReleaseName optimized-play-release-video-preview-20261102`
复核二进制、37资源、字幕数据、CPU支持和环境恢复，不打开游戏。
详情及同字节原生验证见 `docs/l10n/video-preview-delivery-20261102.json`。
