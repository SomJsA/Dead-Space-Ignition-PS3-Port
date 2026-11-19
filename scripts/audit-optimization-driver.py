"""Record actual clang-cl cc1 optimization options instead of trusting a CMake label."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
ROOT=Path(__file__).resolve().parents[1]

def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();output=args.out.resolve();output.relative_to(ROOT/'artifacts');output.mkdir(exist_ok=False)
    compiler=Path(os.environ['LOCALAPPDATA'])/'Programs/LLVM/bin/clang-cl.exe'
    source=ROOT/'scripts/fixtures/probe-optimization-driver.c'
    plans={'baseline_o2':['/O2'],'bare_o3':['/O2','-O3'],'forwarded_o3':['/O2','/clang:-O3'],
           'bare_o1':['/O2','-O1'],'forwarded_o1':['/O2','/clang:-O1'],
           'bare_o2':['/O2','-O2'],'forwarded_o3_then_o1':['/O2','/clang:-O3','-O1'],
           'debug_baseline':['/Od'],'debug_bare_o3':['/Od','-O3'],'debug_forwarded_o3':['/Od','/clang:-O3'],
           'relwithdebinfo_bare':['/O2','/Ob1','-O2','-O3'],
           'relwithdebinfo_forwarded':['/O2','/Ob1','-O2','/clang:-O3']}
    rows=[]
    for name,flags in plans.items():
        argv=[str(compiler),'-###','/nologo','/TC','/c',*flags,str(source)]
        process=subprocess.run(argv,cwd=ROOT,capture_output=True,check=False)
        (output/(name+'.stdout.log')).write_bytes(process.stdout);(output/(name+'.stderr.log')).write_bytes(process.stderr)
        text=process.stderr.decode('utf-8',errors='replace')
        commands=[shlex.split(line,posix=True) for line in text.splitlines() if '"-cc1"' in line]
        if process.returncode or len(commands)!=1:raise ValueError('Could not inspect compiler cc1 command: '+name)
        effective=[arg for arg in commands[0] if re.fullmatch(r'-O[0123sz]',arg)]
        if not effective:effective=['-O0 (implicit)']
        rows.append(dict(name=name,argv=argv,exit_code=process.returncode,cc1=commands[0],effective_optimization=effective,
            unused_o3_warning='argument unused during compilation' in text and "'-O3'" in text))
    by_name={row['name']:row for row in rows}
    if by_name['bare_o3']['effective_optimization']!=['-O3'] or not by_name['bare_o3']['unused_o3_warning'] or \
       by_name['forwarded_o3']['effective_optimization']!=['-O3'] or by_name['debug_forwarded_o3']['effective_optimization']!=['-O3'] or \
       by_name['debug_bare_o3']['effective_optimization'] not in (['-O0'],['-O0 (implicit)']):
        raise ValueError('Observed optimization mapping differs from the proposed fix')
    equivalent=by_name['relwithdebinfo_bare']['cc1']==by_name['relwithdebinfo_forwarded']['cc1']
    if not equivalent:raise ValueError('Forwarding changes more than the requested Release optimization spelling')
    report=dict(compiler=str(compiler),compiler_sha256=hashlib.sha256(compiler.read_bytes()).hexdigest(),
        source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),cases=rows,
        finding='CL /O2 maps to LLVM O3 already. Bare -O3 is unused; it leaves Debug /Od at O0. /clang:-O3 selects O3 in both. Bare -O1 maps to Os; this separate policy is unchanged.',
        relwithdebinfo_cc1_identical=equivalent,
        performance_validated=False)
    with (output/'report.json').open('x',encoding='utf-8') as f:json.dump(report,f,indent=2);f.write('\n')
    print(json.dumps([dict(name=row['name'],effective=row['effective_optimization'],unused_o3=row['unused_o3_warning']) for row in rows]))

if __name__=='__main__':main()
