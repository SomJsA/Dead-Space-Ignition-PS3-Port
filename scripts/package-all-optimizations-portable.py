"""Create an explicit r19 user playtest without promoting research to a release."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import zipfile

ROOT=Path(__file__).resolve().parents[1]


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def write_json(path,value):path.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8-sig')


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--profile-source',type=Path,help='Existing private UserData to seed into the new package')
    args=parser.parse_args();out=args.out.resolve()
    assert out.is_relative_to(ROOT/'artifacts') and not out.exists()
    frozen=ROOT/'artifacts/vertex-compute-game-avx2-20261113-r19'
    m=json.loads((frozen/'manifest.json').read_text(encoding='utf-8-sig'))
    assert sha(frozen/'DSIgnitionProbe.exe')==m['executable_sha256']=='e0108468223b6d3f8f84dae3d06951a2f3d32d5d2e085c31f1a2301705199a73'
    assert sha(frozen/'DSIgnitionProbe.pdb')==m['pdb_sha256']
    proof=json.loads((ROOT/'artifacts/packed-normalized-proof-20261113-final.json').read_text())
    assert not proof['goal_complete'] and proof['state'].endswith('correctness_passed_performance_pending')
    assert len(proof['games'])==3
    protected=json.loads((ROOT/'artifacts/merged-performance-preserved-identities-20261112.json').read_text())
    for item in protected:assert sha(ROOT/item['path'])==item['sha256']
    out.mkdir();(out/'bin').mkdir();(out/'DebugSymbols').mkdir();(out/'Evidence').mkdir();(out/'Assets').mkdir()
    for name in ('UserData','Logs','Cache'): (out/name).mkdir()
    shutil.copyfile(frozen/'DSIgnitionProbe.exe',out/'bin/DSIgnitionPlay.exe')
    shutil.copyfile(frozen/'DSIgnitionProbe.pdb',out/'DebugSymbols/DSIgnitionProbe.pdb')
    for name in ('MSVCP140.dll','VCRUNTIME140.dll','VCRUNTIME140_1.dll'):
        source=Path('C:/Windows/System32')/name;raw=source.read_bytes();pe=struct.unpack_from('<I',raw,0x3c)[0]
        assert struct.unpack_from('<H',raw,pe+4)[0]==0x8664
        shutil.copyfile(source,out/'bin'/name)
    guard=ROOT/'scripts/portable-playtest/cpu-guard.c'
    command=['C:/Users/somjs/AppData/Local/Programs/LLVM/bin/clang-cl.exe','/nologo','/O2','/MT','/clang:-mxsave',str(guard),
             '/Fo'+str(out/'Evidence/cpu-guard.obj'),'/Fe'+str(out/'bin/CpuGuard.exe'),'/link','/INCREMENTAL:NO']
    result=subprocess.run(command,cwd=out/'bin',capture_output=True)
    (out/'Evidence/cpu-guard.compile.stdout.log').write_bytes(result.stdout);(out/'Evidence/cpu-guard.compile.stderr.log').write_bytes(result.stderr)
    write_json(out/'Evidence/cpu-guard-command.json',command)
    assert result.returncode==0,'CPU guard compile failed; preserved logs'
    shutil.copyfile(guard,out/'Evidence/cpu-guard.c')
    launch=(ROOT/'scripts/portable-playtest/Start-Game.ps1').read_text(encoding='utf-8')
    (out/'Start-Game.ps1').write_text(launch,encoding='utf-8-sig')
    for name,option in (('Start-Game.cmd',''),('Start-60fps.cmd',' -MaxFps 60'),('Start-GPU-Experiment.cmd',' -VertexComputeExperiment'),('Check-Package.cmd',' -CheckOnly'),('Export-Logs.cmd',' -ExportLogs')):
        text='@echo off\r\nsetlocal\r\ncd /d "%~dp0"\r\npowershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Start-Game.ps1"'+option+'\r\nif errorlevel 1 pause\r\n'
        (out/name).write_bytes(text.encode('ascii'))
    controls='Up=38\nDown=40\nLeft=37\nRight=39\nCross=90\nCircle=88\nSquare=65\nTriangle=83\nL1=81\nR1=87\nL2=49\nR2=50\nStart=13\nSelect=9\nMouseStick=0\n'
    (out/'Controls.ini').write_text(controls,encoding='ascii')
    shutil.copytree(ROOT/'artifacts/l10n-hdd0-full-mt-ui-v5',out/'Assets/hdd0')
    game=out/'Assets/hdd0/game/NPUB30269'
    shutil.copyfile(ROOT/'game/work/NPUB30269/EBOOT.ELF',game/'EBOOT.ELF')
    shutil.copyfile(ROOT/'game/work/NPUB30269/EBOOT.BIN',game/'EBOOT.BIN')
    shutil.copytree(Path('D:/DS2HLE/host/rpcs3-latest/dev_flash'),out/'Assets/dev_flash')
    base=ROOT/'artifacts/optimized-play-release-perf4k-o3-geometry-v5-20261105'
    for name in ('loading-swei.ttf','movie-cues.bin'):shutil.copyfile(base/name,out/'Assets'/name)
    shutil.copytree(ROOT/'artifacts/vertex-compute-game-shader-cache-20261113',out/'Seeds/shaders')
    save_source=args.profile_source.resolve() if args.profile_source else ROOT/'artifacts/merged-performance-avx2-20261112-lighting'
    assert save_source.is_relative_to(ROOT/'artifacts') and save_source.is_dir()
    assert (save_source/'dev_hdd0/home/00000001/savedata/NPUB30269-SAVEDATA/PROFILE.DAT').is_file()
    shutil.copytree(save_source,out/'Seeds/current-profile')
    shutil.copytree(ROOT/'gamedata',out/'Seeds/original-profile-backup')
    for file in ('manifest.json','cpu-isa-audit.json','vertex-simd-compile-command.json','fifo-kick-compile-command.json'):
        shutil.copyfile(frozen/file,out/'Evidence'/('r19-'+file))
    shutil.copyfile(ROOT/'artifacts/packed-normalized-proof-20261113-final.json',out/'Evidence/correctness-proof.json')
    readme='''Dead Space Ignition — 全优化便携测试包 r19（2026-11-13）

解压整个文件夹，双击 Start-Game.cmd。无需 Python、Codex、PowerShell 7 或原工程目录。
Windows 10/11 x64，支持 DirectX 12 的显卡，CPU/系统须支持 SSE4.1、AVX2、FMA；启动前自动检测。

默认：窗口 1280×720，内部原生 3840×2160，游戏 1x，输出上限 120。
上限120不代表已达到120个唯一游戏帧；性能收益待你在空闲机器上体验。
Start-60fps.cmd 只把输出上限改为60，可用于观察稳定性。
Start-Game.cmd 和 Start-60fps.cmd 显式设置 RSX_VERTEX_COMPUTE=0。
Start-GPU-Experiment.cmd 单独启用GPU顶点实验，复现此前试玩路径；其收益尚未验证。
窗口可手动调整，不会默认打开8K大小的桌面窗口。

启用：AVX2/FMA、O3、SPU runtime/LS SIMD、精确RZ、几何RZ hoist/244、
SPURS job direct/env/context复用且保留完整LS快照、workload/MFC/decode/dispatch缓存、
FIFO kick等待、float/half选择性SIMD、严格浮点UB/S1归一化SIMD、动态音频kernel。
采用三小游戏回归时的r19组合；曾退化的prepared vertex plan、GPU compute接管、
小索引/额外诊断等在默认入口保持关闭。逐帧lineage、栈采样、自动输入和内存探针均不启用。
程序与已完成三小游戏4K1x回归的r19 EXE逐字节相同，仅改文件名供便携入口使用。
这是一份你明确要求的游玩测试包，旧正式入口不替换；完整听感及长时间游玩仍待体验。

按键：方向键移动，Z确认，X返回，A/S技能，Q/W肩键，1/2扳机，Enter开始/暂停，Tab选择。
支持手柄自动识别。Controls.ini可改键。F7恢复1x；F6会循环改变速度，测试时避免按F6。

存档：首次启动复制 Seeds/current-profile（清单记录来源的试玩存档副本）到 UserData。
以后只写本包UserData，保留新进度。原工程存档完全不改。
Seeds/original-profile-backup另存原始存档副本，勿直接覆盖正在使用的UserData。
不要把旧UserData覆盖在原工程目录；迁移时复制整个便携文件夹即可。

日志：Logs中每次独立保存版本/设置、stdout/stderr、退出码及每秒CPU/内存/窗口标题。
标题中的FPS仅是输出计数，不是唯一游戏帧证明。正常模式没有逐帧采样开销。
体验后双击 Export-Logs.cmd，Reports生成日志zip，可连同主观体验反馈。
Check-Package.cmd只检查版本与CPU并显示设置，不启动游戏。
Shader缓存首次复制，之后保留；关闭游戏窗口正常退出。

DebugSymbols保留精确匹配PDB，Evidence保留构建身份、ISA与正确性记录。
所有必要游戏资源、中文资源、运行库、固件资源、字体/字幕cue均已放在包内。
'''
    (out/'README-使用说明.txt').write_text(readme,encoding='utf-8-sig')
    files={}
    for path in sorted(out.rglob('*')):
        if path.is_file():files[path.relative_to(out).as_posix()]=dict(bytes=path.stat().st_size,sha256=sha(path))
    manifest=dict(kind='explicit-user-requested-all-optimizations-portable-playtest',version='r19-20261113',
                  executable_sha256=m['executable_sha256'],pdb_sha256=m['pdb_sha256'],files=files,
                  logic_speed=1,internal_resolution=[3840,2160],window=[1280,720],max_fps=120,
                  default_vertex_compute_enabled=False,gpu_experiment_entry='Start-GPU-Experiment.cmd',
                  seeded_profile_source=str(save_source.relative_to(ROOT)),frozen_build_manifest_sha256=sha(frozen/'manifest.json'),
                  performance_validated=False,unique_game_frames_proven=False,official_release_replaced=False)
    write_json(out/'package-manifest.json',manifest)
    archive=out.with_suffix('.zip');assert not archive.exists()
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=1,allowZip64=True) as z:
        for path in sorted(out.rglob('*')):
            if path.is_file():z.write(path,out.name+'/'+path.relative_to(out).as_posix())
            elif not any(path.iterdir()):z.write(path,out.name+'/'+path.relative_to(out).as_posix()+'/')
    for item in protected:assert sha(ROOT/item['path'])==item['sha256']
    report=dict(package=str(out),archive=str(archive),archive_bytes=archive.stat().st_size,archive_sha256=sha(archive),
                immutable_files=len(files),package_manifest_sha256=sha(out/'package-manifest.json'),
                executable_sha256=m['executable_sha256'],originals_preserved=True,performance_validated=False)
    write_json(out.with_name(out.name+'-build-report.json'),report)
    print(json.dumps(report))


if __name__=='__main__':main()
