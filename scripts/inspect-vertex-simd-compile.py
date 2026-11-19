"""Require one actual source-local SSSE3 fetch compilation before freezing."""
import argparse
import json
from pathlib import Path
import subprocess

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--build',type=Path,required=True);parser.add_argument('--out',type=Path,required=True)
args=parser.parse_args();cache={}
for line in (args.build/'CMakeCache.txt').read_text().splitlines():
    if ':' in line and '=' in line and not line.startswith(('//','#')):
        key,value=line.split(':',1);cache[key]=value.split('=',1)[1]
p=subprocess.run([cache['CMAKE_MAKE_PROGRAM'],'-C',str(args.build),'-t','commands'],capture_output=True,check=True)
with args.out.with_suffix('.stdout.log').open('xb') as f:f.write(p.stdout)
lines=[line for line in p.stdout.decode('utf-8',errors='replace').splitlines() if '-DRSX_VERTEX_FETCH_SIMD=1' in line and ' -c ' in line]
if len(lines)!=1 or 'rsx_vertex_fetch.c.obj' not in lines[0] or 'mssse3' not in lines[0]:raise ValueError('Expected one actual SSSE3 fetch command')
packed=cache.get('PORT_RSX_VERTEX_PACKED_SIMD') in ('ON','True','1')
if lines[0].count('-DRSX_VERTEX_PACKED_SIMD=1')!=int(packed):raise ValueError('Actual packed normalization macro differs from cache')
with args.out.open('x') as f:json.dump(dict(instrumented_units=1,source='rsx_vertex_fetch.c',command=lines[0],packed_normalized=packed),f,indent=2)
print(json.dumps(dict(instrumented_units=1,source='rsx_vertex_fetch.c')))
