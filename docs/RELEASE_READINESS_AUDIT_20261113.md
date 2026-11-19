# Dead Space Ignition 发布准备度与运行数据依赖报告

审计日期：2026-11-13（香港时间）。

审计对象：当前本地工程的发布目录、启动入口、游戏资源挂载、存档和开发环境依赖。

审计方式：读取现有脚本和清单，计算三个候选 EXE 的 SHA-256，检查指定输入是否存在，以及中文资源目录指定三层中的目录链接。未启动游戏、构建程序、移动资源或变更发布选择；本次唯一新增内容为本报告。

## 1. 结论

**当前工程的运行依赖比较分散，尚未形成脱离开发工作区即可独立交付的发布包。直接复制某个候选 EXE 所在目录不足以完成发布。**

主要问题是资源目录中仍有指向 D 盘原始游戏安装的目录链接，启动脚本也使用本机固定路径、工程内的 EBOOT 和 Python 虚拟环境。它们在当前机器上能够被找到，但可迁移性尚未得到验证。

现有候选具有清单、程序哈希和配套资源记录，具备重新归集的依据。此次检查发现的分散结构不能直接解释为游戏数据损坏或丢失；也不能据此认定全部资源已完整核验。

发布准备度判定：**需要完成打包收敛和独立环境验收，之后再判断能否交付。**

## 2. 已确认的程序版本与入口

| 审计项 | 当前事实 | 本次验证 |
|---|---|---|
| 默认启动器所选版本 | 音频修复 4K v2，版本日期 2026-11-04 | EXE 哈希与候选清单一致，也与启动器选择文件一致 |
| 4K 性能预览 v5 | 独立候选，版本日期 2026-11-05 | EXE 哈希与其候选清单一致 |
| 合并性能预览 | 独立候选，版本日期 2026-11-12 | EXE 哈希与其候选清单一致；清单明确标记为非游玩发布版 |

上述三项用于说明版本并存，不是对所有构建目录的穷举，也不表示最新研究候选已成为默认发布版本。

对应证据：

- [启动器版本选择](C:/Users/somjs/Documents/ChatGPT/HLEIG/launcher/release.json)。
- [音频修复 4K v2 清单](C:/Users/somjs/Documents/ChatGPT/HLEIG/artifacts/optimized-play-release-audio-fixed-4k-v2-20261104/manifest.json)。EXE 实测 SHA-256：`b129ccadea218ebaac1a56fc0b6dcf9219c9e30d7fb08e5dd9a9c9562422246c`。
- [4K 性能预览 v5 清单](C:/Users/somjs/Documents/ChatGPT/HLEIG/artifacts/optimized-play-release-perf4k-o3-geometry-v5-20261105/manifest.json)。EXE 实测 SHA-256：`b7f1ddc4c24bc5260990dc50c3c66febd6f8d904a3cc90476e80c8b7e1c06c80`。
- [合并性能预览清单](C:/Users/somjs/Documents/ChatGPT/HLEIG/artifacts/merged-performance-avx2-20261112/manifest.json)。EXE 实测 SHA-256：`e4bf623556276c2be3f16296965d3e221f548c8c74dce76ca0c1628fb84f315f`。

默认入口和预览入口使用不同候选。发布前必须明确一个对外版本，将入口、EXE、资源清单、默认配置和对应验收证据绑定在一起。不能仅按目录修改时间自动选取“最新 EXE”。

## 3. 当前运行数据分布

| 数据或组件 | 当前存放及使用方式 | 对发布的影响 |
|---|---|---|
| 程序与配套文件 | 候选目录保存 EXE、PDB、清单；部分候选还保存字体、剧情文字提示数据和着色器缓存种子 | 这些目录包含部分运行组件，但不包含全部外部输入 |
| 中文游戏资源 | [中文 HDD0 暂存目录](C:/Users/somjs/Documents/ChatGPT/HLEIG/artifacts/l10n-hdd0-full-mt-ui-v5)混合使用实体文件和外部目录链接 | 文件夹看起来齐全，不等于资源实体均在其中 |
| 原始游戏资源 | 大量链接目标位于 `D:/DS2HLE/host/rpcs3-latest/dev_hdd0/game/NPUB30269` | 当前运行依赖工程之外的原始安装目录 |
| EBOOT 输入 | [本地 EBOOT.ELF](C:/Users/somjs/Documents/ChatGPT/HLEIG/game/work/NPUB30269/EBOOT.ELF)由启动脚本解析并作为程序参数传入 | 现有启动路径仍需该输入，复制 EXE 无法替代它 |
| 固件目录 | 脚本要求 `D:/DS2HLE/host/rpcs3-latest/dev_flash` 存在，并设置为固件根目录 | 固定盘符及目录限制迁移；哪些固件文件实际被读取尚待细化 |
| 用户进度 | [原始本地存档根目录](C:/Users/somjs/Documents/ChatGPT/HLEIG/gamedata)、[独立配置目录](C:/Users/somjs/Documents/ChatGPT/HLEIG/artifacts/profiles)和部分交互预览专用目录分别保存进度 | 需要为正式版本确定稳定的存档位置和迁移规则 |
| 检查点 | [存档检查点目录](C:/Users/somjs/Documents/ChatGPT/HLEIG/artifacts/save-checkpoints)保存备份和测试起点 | 当前部分入口在首次运行时依赖指定检查点或已有来源存档 |
| 设置和缓存 | 启动器设置、每次会话的设置快照、配置专属着色器缓存位于工作区产物目录 | 发布时需明确持久数据、可重建缓存和日志的写入位置 |
| 启动辅助环境 | 当前流程使用 PowerShell、工程内 Python 虚拟环境；启动器入口还执行条件编译检查 | 需要确定随包运行时或系统前置条件，消除对开发安装的隐式依赖 |

上述分布有一部分是实验隔离和存档保护的结果。发布收敛应生成新的交付目录，保留原始资源和研究记录，避免直接搬动正在使用的开发目录。

## 4. 外部目录链接：最直接的迁移阻碍

本次只列举中文暂存标题目录、其 USRDIR 以及 resource 三层中的目录链接，共发现 **11 个外部 Junction**：

| 已检查层级 | 外部链接名称 | 数量 |
|---|---|---:|
| 标题目录 | TROPDIR | 1 |
| USRDIR | hardwarecrack、packetattack、scripts、shadercache、softwarehack | 5 |
| resource | hardwarecrack、movies、shaders、softwarehack、systemoverride | 5 |

这 11 个链接的目标均位于 `D:/DS2HLE/host/rpcs3-latest/dev_hdd0/game/NPUB30269` 之下；本次检查时均可访问。此统计不是全资源树的递归扫描，也不证明每个目标内部文件完整。

[资源暂存脚本](C:/Users/somjs/Documents/ChatGPT/HLEIG/scripts/stage-l10n-hdd0.ps1:23)说明该结构的来源：未修改的目录通过 Junction 引用原始安装，需要写入汉化内容的目录另行建立实体副本。[暂存记录](C:/Users/somjs/Documents/ChatGPT/HLEIG/artifacts/l10n-hdd0-full-mt-ui-v5/localization-stage.json)记录了原始安装位置和汉化构建来源。

发布时不能假定普通复制、压缩或同步工具一定会把链接目标内容完整展开。需要显式解析并物化所需资源，或通过用户资源导入流程在目标环境生成完整数据目录；然后核验输出树中不存在指向包外的运行必需链接。

## 5. 启动链仍依赖本机开发配置

### 5.1 固定路径与运行输入

[run-port.ps1](C:/Users/somjs/Documents/ChatGPT/HLEIG/scripts/run-port.ps1:23)解析 EBOOT，并在同一启动流程中：

- 使用写死的 `D:/DS2HLE/host/rpcs3-latest` 根目录。
- 强制检查 EXE、EBOOT 和固件目录是否存在。
- 设置游戏 VFS、HDD0、HDD1、用户数据和固件目录等环境变量。
- 调用[工程内 Python](C:/Users/somjs/Documents/ChatGPT/HLEIG/.venv/Scripts/python.exe)执行存档初始化脚本。

本次确认上述 EBOOT、Python、D 盘固件及原始标题目录均存在。存在性检查不能证明这些输入可以直接原样分发，也不能证明固件目录内所有文件都是必需输入；交付方式及最小依赖范围需要单独确定。

### 5.2 PowerShell 与启动器构建

[正式游玩脚本](C:/Users/somjs/Documents/ChatGPT/HLEIG/scripts/play-optimized.ps1:1)要求 PowerShell 7.4。相关兼容入口会寻找本机已安装的 PowerShell，包括开发工具运行时中的位置。

[启动器入口](C:/Users/somjs/Documents/ChatGPT/HLEIG/Launch-Ignition.cmd)先运行[启动器构建脚本](C:/Users/somjs/Documents/ChatGPT/HLEIG/scripts/build-launcher.ps1)，其 `-Ensure` 模式会校验已有启动器；缺失或身份不匹配时，使用本机 .NET Framework C# 编译器重新生成。它并非每次都编译，但仍保留了面向开发环境的构建分支。

对外版本需要预先冻结启动器，并明确 PowerShell、Python及其他运行库的提供方式。EXE 的动态库和延迟加载依赖尚未在此次审计中完整扫描，不能给出“运行库已经齐全”的结论。

## 6. 存档和首次启动依赖

[正式游玩流程](C:/Users/somjs/Documents/ChatGPT/HLEIG/scripts/play-optimized.ps1:124)在目标配置不存在时，会先对已有来源配置制作检查点，再恢复到新的独立配置。[设置启动流程](C:/Users/somjs/Documents/ChatGPT/HLEIG/scripts/launch-from-settings.ps1:37)还按玩法选择不同来源存档。

[合并预览入口](C:/Users/somjs/Documents/ChatGPT/HLEIG/scripts/start-merged-performance-preview.ps1:50)使用指定 ZIP 检查点，并在启动前检查其存在。[交互启动脚本](C:/Users/somjs/Documents/ChatGPT/HLEIG/scripts/start-interactive-ball.ps1:21)又使用独立的用户数据和 HDD1 路径。

因此，移除“测试存档文件”不能被视为简单的发布瘦身操作；必须先确认相应入口已经支持干净首次启动。现有[原生配置初始化脚本](C:/Users/somjs/Documents/ChatGPT/HLEIG/scripts/initialize-native-profile.py)具备生成未开始剧情、字幕开启默认存档的能力，但它不能自动替代上层入口对既有来源存档或检查点的检查。

正式交付应明确：首次运行使用新建存档，个人进度按需导入，实验检查点作为可选测试资料；升级不覆盖用户存档、设置或备份。

## 7. 现有打包流程的覆盖范围

[候选打包脚本](C:/Users/somjs/Documents/ChatGPT/HLEIG/scripts/package-optimized-play.ps1:155)会复制 EXE、PDB及选定配套文件，记录构建选项和验证数据；游戏 HDD0 仍通过清单字段引用中文暂存目录。[性能预览打包脚本](C:/Users/somjs/Documents/ChatGPT/HLEIG/scripts/package-performance-preview.ps1)也沿用基础候选的 HDD0 引用。

这些流程已提供候选身份冻结和部分资源校验，尚未覆盖完整运行数据归集、外部链接消除、首次启动数据独立化和干净机器验收。

本次计算的三个 EXE 哈希均匹配各自清单，只证明这些程序文件的对应关系；并未重新核验全部 PDB、字体、字幕、着色器种子或全部游戏资源。审计时工程已有多项未提交改动，也不能将当前源码整体直接等同于某个历史冻结 EXE 的源码。

## 8. 发布前工作清单

### 必须完成

| 工作 | 产出与通过条件 |
|---|---|
| 选定唯一交付版本 | 固定版本号、EXE、启动器、资源版本、默认配置和证据；普通入口准确指向该版本 |
| 归集必需数据 | 从明确来源复制或导入游戏资源，处理全部包外链接；生成文件大小和 SHA-256 清单 |
| 消除本机路径依赖 | 使用安装根目录或明确配置解析数据路径，不依赖原工作区或 D 盘 RPCS3 安装 |
| 明确运行时依赖 | 选择随包运行时或清晰的前置安装要求，核验动态库与延迟加载依赖 |
| 支持干净首次启动 | 无既有来源存档、无实验检查点、无旧缓存时，能够初始化并正常启动 |
| 完成独立环境验收 | 在没有原开发目录及 D 盘数据来源的独立环境中完成运行验证 |

### 随发布整理

| 工作 | 产出与通过条件 |
|---|---|
| 用户数据隔离 | 明确存档、设置、缓存、日志位置；确认安装只读时的可写目录方案 |
| 升级和回滚 | 更新程序与只读资源时保留进度；资源不兼容时提供明确迁移或回退行为 |
| 发布内容裁剪 | 研究日志、截图、旧候选、构建中间文件不混入普通交付包；PDB可单独归档 |
| 缓存与提示资料 | 区分缓存种子和可再生成缓存，决定剧情文字提示草稿的交付状态 |
| 发布说明 | 写明已验证范围、已知问题、硬件与运行时要求；避免把研究候选结果当作交付保证 |

## 9. 建议的交付结构

以下是待实现的布局建议，不代表这些目录已经生成，也不替代对游戏及固件资源交付方式的单独确认。

```text
Ignition-<version>/
  Launcher.exe          固定版本启动器
  bin/                  游戏程序及所需运行库
  data/                 安装或用户导入后得到的运行数据
  resources/            汉化配套文件、字体、提示数据、缓存种子
  runtime/              选择随包提供的辅助运行时
  manifest.json         版本、文件清单、哈希及依赖信息
  README.txt            安装、导入、操作、存档位置和已知问题

<用户可写目录>/Ignition/
  saves/
  settings/
  cache/
  logs/
```

游戏原始数据与固件可以通过单独导入流程提供；无论采取何种方式，导入后运行所需内容都必须有明确位置和完整性检查。发布目录可以由当前工程生成，用户数据保持独立，研究工作区继续保留。

## 10. 发布验收条件

以下项目均为后续验收要求，本次审计未执行：

- [ ] 发布程序、启动器、资源和默认配置均由同一版本清单标识，逐文件校验通过。
- [ ] 输出数据树已检查包外链接，没有指向原工作区或原 D 盘安装的运行必需依赖。
- [ ] 在无原工作区、无原 D 盘资源来源的独立机器或虚拟机上完成安装或资源导入。
- [ ] 路径包含空格和中文、安装位置改变后能够启动，路径解析不依赖当前工作目录。
- [ ] 无旧存档、旧检查点和旧缓存时可进入正常首次运行流程。
- [ ] 三个小游戏、剧情影片、中文文本、音频与键鼠或手柄输入分别验证。
- [ ] 存档后退出并重启可恢复进度，更新和回滚不覆盖个人进度。
- [ ] 缓存冷启动和热启动均可运行；缺文件或校验失败时提示可定位的问题。
- [ ] 选定版本的CPU/GPU与运行时要求有实际验证依据，动态依赖检查完成。
- [ ] 发布性能表述有该交付版本对应的有效测量证据。

本报告不新增性能收益或 4K120 达成结论；发布结构整理与游戏性能达标需要分别验收。

## 11. 审计限制与本次变更

本次没有执行全资源树的逐文件哈希、全部外部路径访问追踪、完整动态库审计、打包后启动测试或全流程游戏验收；没有统计最终交付体积，也没有为整理工作给出未经验证的工期。

本次仅新增此 Markdown 报告，未改变源码、构建、资源、存档、启动选择、现有研究记录或 Git 暂存区。该文档记录的是 2026-11-13 的有限范围检查结果，后续发布整改完成后应重新验收并更新状态。
