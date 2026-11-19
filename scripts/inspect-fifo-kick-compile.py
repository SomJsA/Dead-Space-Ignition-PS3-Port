"""Bind the kick-wait candidate to its one actual source-local compile flag."""
import argparse
import json
from pathlib import Path
import subprocess

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--build',type=Path,required=True)
parser.add_argument('--out',type=Path,required=True)
args=parser.parse_args()
cache={}
for line in (args.build/'CMakeCache.txt').read_text().splitlines():
    if ':' in line and '=' in line and not line.startswith(('//','#')):
        key,value=line.split(':',1);cache[key]=value.split('=',1)[1]
p=subprocess.run([cache['CMAKE_MAKE_PROGRAM'],'-C',str(args.build),'-t','commands'],capture_output=True,check=True)
with args.out.with_suffix('.stdout.log').open('xb') as f:f.write(p.stdout)
lines=[line for line in p.stdout.decode('utf-8',errors='replace').splitlines() if '-DRSX_FIFO_KICK_WAIT=1' in line and ' -c ' in line]
if len(lines)!=1 or 'main.cpp.obj' not in lines[0]:raise ValueError('Expected one source-local main kick-wait command')
with args.out.open('x') as f:json.dump(dict(instrumented_units=1,source='main.cpp',command=lines[0]),f,indent=2)
print(json.dumps(dict(instrumented_units=1,source='main.cpp')))
