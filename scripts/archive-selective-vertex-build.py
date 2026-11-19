"""Keep the actual new fetch object and its native disassembly beside build provenance."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess

ROOT=Path(__file__).resolve().parents[1]


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--frozen-build',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True);args=parser.parse_args()
    args.out.mkdir(exist_ok=False)
    m=json.loads((args.frozen_build/'manifest.json').read_text(encoding='utf-8-sig'))
    build=Path(m['build_directory']);assert sha(build/'DSIgnitionProbe.exe')==m['executable_sha256']
    proof=json.loads((args.frozen_build/'vertex-simd-compile-command.json').read_text());command=proof['command']
    match=re.search(r'/Fo(?:"([^"]+)"|([^\s]+))',command);assert match
    source=build/(match[1] or match[2]);target=args.out/'rsx_vertex_fetch.c.obj';shutil.copyfile(source,target)
    assert sha(source)==sha(target)
    tool='C:/Users/somjs/AppData/Local/Programs/LLVM/bin/llvm-objdump.exe'
    disassemble=[tool,'-d','--disassemble-symbols=rsx_fetch_attrib',str(target)]
    p=subprocess.run(disassemble,capture_output=True,check=True)
    (args.out/'fetch-disassembly.txt').write_bytes(p.stdout);(args.out/'fetch-disassembly.stderr.log').write_bytes(p.stderr)
    text=p.stdout.decode('utf-8',errors='replace')
    shuffles=sum(re.search(r'\bpshufb\b',line) is not None for line in text.splitlines())
    assert shuffles>0 and not re.search(r'\b(v?cvtph2ps|v?cvtps2ph)\b',text)
    result=dict(executable_sha256=m['executable_sha256'],fetch_object_sha256=sha(target),compile_command=command,
                disassemble_command=disassemble,packed_shuffle_instructions=shuffles,hardware_half_conversion=False,
                source_sha256=m['selected_source_sha256'],performance_validated=False,goal_complete=False,
                limitation='Instruction presence confirms compiled paths, not how often game data selects them or a speedup.')
    (args.out/'report.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(dict(packed_shuffle_instructions=shuffles,fetch_object_sha256=sha(target))))


if __name__=='__main__':main()
