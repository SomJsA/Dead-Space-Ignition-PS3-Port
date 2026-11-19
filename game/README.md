# 游戏数据

原始包位于 `PS3导火索.zip`，解包副本位于 `extracted/`。两者都只用于本机
移植工作，默认被 Git 忽略。

- 游戏：Dead Space Ignition / 导火索
- 游戏 ID：`NPUB30269`
- Content ID：`UP0006-NPUB30269_00-IGNITION00000001`
- ZIP SHA-256：
  `2A6CBF6085ECB783DCCB32FEA25E0F69B228E3C6D53DB7D634F87C8C5D9D2670`

重新提取：

```powershell
python .\scripts\extract_game_archive.py `
  .\game\PS3导火索.zip `
  .\game\extracted\PS3导火索
```

PKG 解包工具位于 `tools/pkg-tools/PyKG/PyKG.exe`。PKG 解包后仍需要合法的
SELF 解密流程才能得到 `EBOOT.ELF`。

