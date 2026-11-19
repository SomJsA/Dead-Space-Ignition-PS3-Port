"""Require five actual observer compilation commands before freezing a build."""
import argparse
import json
from pathlib import Path
import subprocess

NAMES={'main.cpp','cellGcmSys.c','rsx_d3d12_backend.c','ppu_sysprx.cpp','sys_timer.c'}
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--build',type=Path,required=True);parser.add_argument('--out',type=Path,required=True)
args=parser.parse_args()
cache={}
for line in (args.build/'CMakeCache.txt').read_text(encoding='utf-8-sig').splitlines():
    if ':' in line and '=' in line and not line.startswith(('//','#')):
        name,rest=line.split(':',1);cache[name]=rest.split('=',1)[1]
p=subprocess.run([cache['CMAKE_MAKE_PROGRAM'],'-C',str(args.build),'-t','commands'],capture_output=True,check=True)
with args.out.with_suffix('.stdout.log').open('xb') as f:f.write(p.stdout)
with args.out.with_suffix('.stderr.log').open('xb') as f:f.write(p.stderr)
lines=[line for line in p.stdout.decode('utf-8',errors='replace').splitlines() if '-DRSX_FRAME_LINEAGE=1' in line and ' -c ' in line]
if len(lines)!=5:raise ValueError('Expected five actual observer compile commands, found '+str(len(lines)))
commands={}
for name in sorted(NAMES):
    selected=[line for line in lines if name+'.obj' in line]
    if len(selected)!=1:raise ValueError('Observer definition is absent or ambiguous for '+name)
    commands[name]=selected[0]
with args.out.open('x',encoding='utf-8') as f:json.dump(dict(instrumented_units=5,commands=commands),f,indent=2)
print(json.dumps(dict(instrumented_units=5,compiler_sources=sorted(commands))))
