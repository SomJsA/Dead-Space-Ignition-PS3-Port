"""Audit the real fetch object and reproduce the rejected zero-padding divisor."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT=Path(__file__).resolve().parents[1]


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def divisors(text):
    rows=[];lines=text.splitlines()
    for index,line in enumerate(lines):
        if not re.search(r'\bdivps\b',line):continue
        match=re.search(r'IMAGE_REL_AMD64_REL32\s+(__xmm@([0-9a-fA-F]{32}))','\n'.join(lines[index+1:index+3]))
        if match:
            words=[int(match[2][i:i+8],16) for i in range(0,32,8)]
            rows.append(dict(instruction=line.strip(),constant=match[1],words_high_to_low=words,zero_lanes=words.count(0)))
        else:raise ValueError('Packed division lacks an audited constant relocation: '+line)
    return rows


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();args.out.mkdir(exist_ok=False)
    positive=ROOT/'artifacts/packed-normalized-fetch-object-20261113-01/rsx_vertex_fetch.c.obj'
    negative=ROOT/'artifacts/packed-normalized-oracle-20261113-02/candidate.obj'
    native=json.loads((positive.parent/'report.json').read_text())
    assert sha(positive)==native['fetch_object_sha256']
    tool='C:/Users/somjs/AppData/Local/Programs/LLVM/bin/llvm-objdump.exe'
    records=[]
    for name,path in (('rejected-unconstrained',negative),('actual-r19',positive)):
        command=[tool,'-dr','--disassemble-symbols=rsx_fetch_attrib',str(path)]
        result=subprocess.run(command,capture_output=True,check=True)
        (args.out/(name+'-command.json')).write_text(json.dumps(command,indent=2))
        (args.out/(name+'.txt')).write_bytes(result.stdout);(args.out/(name+'.stderr.log')).write_bytes(result.stderr)
        rows=divisors(result.stdout.decode('utf-8',errors='replace'))
        assert rows
        records.append(dict(name=name,object_sha256=sha(path),packed_divisions=rows,
                            division_instructions=len(rows),zero_lane_divisors=sum(r['zero_lanes']>0 for r in rows)))
    assert records[0]['zero_lane_divisors']==2
    assert records[1]['zero_lane_divisors']==0 and records[1]['division_instructions']>=3
    report=dict(state='actual_packed_divisors_keep_all_lanes_nonzero',records=records,
                executable_sha256=native['executable_sha256'],performance_validated=False,goal_complete=False,
                limitation='Constant relocation proof complements native FP-state/trap oracle; instruction counts are not performance results.')
    (args.out/'report.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(dict(rejected_zero_divisors=2,actual_zero_divisors=0,actual_packed_divisions=records[1]['division_instructions'])))


if __name__=='__main__':main()
