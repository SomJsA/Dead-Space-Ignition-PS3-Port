"""Preserve r12 native build commands, logs and its five observer objects."""
import argparse
import re
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'artifacts/title-clock-native-build-20261113-01'


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--frozen-build',type=Path,required=True);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();frozen=args.frozen_build.resolve();OUT=args.out.resolve()
    manifest=json.loads((frozen/'manifest.json').read_text(encoding='utf-8-sig'))
    build=Path(manifest['build_directory'])
    if sha(build/'DSIgnitionProbe.exe')!=manifest['executable_sha256']:raise ValueError('Mutable build no longer matches r12')
    OUT.mkdir(exist_ok=False)
    copies={}
    for source in (build/'build.ninja',build/'CMakeFiles/rules.ninja',build/'CMakeCache.txt',
        ROOT/('artifacts/ds-ignition-build-'+build.name+'.log'),ROOT/('artifacts/ds-ignition-configure-'+build.name+'.log')):
        target=OUT/source.name;shutil.copyfile(source,target);copies[target.name]=dict(source=str(source),sha256=sha(target))
    command=[manifest['build_options']['CMAKE_MAKE_PROGRAM'],'-C',str(build),'-t','commands']
    p=subprocess.run(command,capture_output=True,check=True)
    (OUT/'ninja-commands.stdout.log').write_bytes(p.stdout);(OUT/'ninja-commands.stderr.log').write_bytes(p.stderr)
    lines=[line for line in p.stdout.decode('utf-8',errors='replace').splitlines() if '-DRSX_FRAME_LINEAGE=1' in line]
    if len(lines)!=5:raise ValueError('Expected five source-local observer compile units')
    objects=[]
    for source,relative in (
        ('main.cpp','CMakeFiles/DSIgnitionRecomp.dir/main.cpp.obj'),
        ('cellGcmSys.c','ps3recomp_sdk/CMakeFiles/ps3recomp_runtime.dir/libs/video/cellGcmSys.c.obj'),
        ('rsx_d3d12_backend.c','ps3recomp_sdk/CMakeFiles/ps3recomp_runtime.dir/libs/video/rsx_d3d12_backend.c.obj'),
        ('ppu_sysprx.cpp','ps3recomp_sdk/CMakeFiles/ps3recomp_runtime.dir/runtime/ppu/ppu_sysprx.cpp.obj'),
        ('sys_timer.c','ps3recomp_sdk/CMakeFiles/ps3recomp_runtime.dir/runtime/syscalls/sys_timer.c.obj'),
    ):
        selected=[line for line in lines if source+'.obj' in line and ' -c ' in line]
        if len(selected)!=1:raise ValueError('Observer compile command missing: '+source)
        match=re.search(r'/Fo(?:"([^"]+)"|([^\s]+))',selected[0])
        if not match:raise ValueError('No actual object output in compile command')
        actual=match[1] or match[2]
        target=OUT/(source+'.obj');shutil.copyfile(build/actual,target)
        objects.append(dict(source=source,object_sha256=sha(target),compile_command=selected[0]))
    report=dict(executable_sha256=manifest['executable_sha256'],instrumented_units=5,objects=objects,files=copies,performance_validated=False)
    (OUT/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(dict(instrumented_units=5,executable_sha256=report['executable_sha256'])))


if __name__=='__main__':main()
