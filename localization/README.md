# Dead Space Ignition 文本提取

提取自本机只读素材目录：

`Z:\SATA\4T\新建文件夹\死亡空间：导火索`

本目录是项目内正式落盘位置，不受 `.gitignore` 中的 `analysis/`、
`artifacts/` 排除规则影响。便携打包文件为
`localization/dead-space-ignition-text.zip`。

## 主要结果

| 内容 | 文件 | 条目 |
|---|---|---:|
| 主片英文原文（ASR） | `corpus/main_en.srt` | 800 |
| 主片人工中文最终稿 | `corpus/main_zh_final.srt` | 445 |
| 主片人工中文最终稿（带样式） | `main_final_track.tsv` | 445 |
| 补充片英文原文 | `corpus/supplement_en.srt` | 375 |
| 补充片机翻中文（逐行对齐） | `corpus/supplement_zh_auto.srt` | 375 |
| 补充片中英对照 | `supplement_bilingual_auto.tsv` | 375 |
| 补充片人工中文最终稿 | `corpus/supplement_zh_final.srt` | 263 |
| 补充片人工中文最终稿（带样式） | `supplement_final_track.tsv` | 263 |
| 中英原文合集 | `english_source_all.txt` | - |
| 人工中文合集 | `chinese_final_all.txt` | - |
| 英文 `.stz` 资源结构清单 | `stz_inventory.tsv` | 34 个文件 |
| 全部已解析事件 | `all_cues.jsonl` | 4090 |
| 全语料去重文本 | `unique_lines.txt` | 2744 |

含文件名、SHA-256、语言检测和时间范围的完整索引见 `manifest.json`。

## 文本性质

游戏内的 `resource/sumotool/*.stz` 不是普通字符串表。解压后是三段：

1. `PTEX` 场景和文字对象；
2. `RELO` 重定位表；
3. zlib 压缩的 BC3 字体/界面图集。

对白由 `TEXT` 节点和 `KFRM` 关键帧绘制。英文字幕字体图集为 512x256，
文字本身没有以可直接编辑的 UTF-8/UTF-16 字符串保存。因此，这个目录中的
`.srt/.ass` 成稿是从游戏剧情录像的字幕轨提取并规范化的结果，适合直接用于
翻译、校对和视频字幕回填；若要替换游戏资源，还需要实现 PTEX/KFRM 的重新
烘焙或运行时文本渲染。

## `.stz` 容器往返

`repack_stz.py` 可以重建 72 字节索引、三段压缩流和原有填充，并保持原始
zlib level 9/maximum-compression 参数。对当前安装目录全部 170 个 `.stz`
做解包再封包，结果为 **170/170 逐字节一致**：

```powershell
.\.venv\Scripts\python.exe .\scripts\repack_stz.py verify `
  "D:\DS2HLE\host\rpcs3-latest\dev_hdd0\game\NPUB30269\USRDIR\resource\sumotool"
```

替换解压后的某一段再回封：

```powershell
.\.venv\Scripts\python.exe .\scripts\repack_stz.py pack `
  input.stz output.stz `
  --payload-dir analysis\stz `
  --allow-reflow
```

这里的往返覆盖 `.stz` 外层容器。若直接修改 `PTEX/RELO` 内部的对象表、
偏移或关键帧，还需要同步维护其内部索引和哈希；只替换等尺寸 BC3 图集时
则可以直接回封并在游戏中重新加载。

## 注意

- 源文件名标注为 `[English (auto-generated)-Chinese Simplified]` 的 SRT
  实际内容仍是英文，`manifest.json` 中已将它标为 `youtube_alt_en`。
- `main_zh_final` 是对剪辑后主片重新计时的版本，不能按原视频时间码直接和
  800 条英文 ASR 一一硬配对。
- `main_zh_final` 包含少量注释、分支提示、屏幕文字和作者水印；`StyleName`
  对应水印，可按 `main_final_track.tsv` 的 `target_style` 列过滤。

## 复现

```powershell
.\.venv\Scripts\python.exe .\scripts\extract_localization_text.py
```

`.stz` 容器和字体图集导出：

```powershell
.\.venv\Scripts\python.exe .\scripts\extract_stz.py --extract analysis\stz `
  "D:\DS2HLE\host\rpcs3-latest\dev_hdd0\game\NPUB30269\USRDIR\resource\sumotool\subtitles_proj_en.stz"
```
