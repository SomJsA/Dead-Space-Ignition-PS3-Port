"""Check the retained actual main COFF objects for the new direct wait call."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True);args=parser.parse_args();args.out.mkdir(exist_ok=False)
    tool=Path('C:/Users/somjs/AppData/Local/Programs/LLVM/bin/llvm-objdump.exe')
    rows=[]
    for revision,folder in (('r16','fifo-submit-native-build-20261113-01'),('r17','fifo-kick-native-build-20261113-01')):
        source=ROOT/'artifacts'/folder/'main.cpp.obj'
        command=[str(tool),'-r',str(source)]
        p=subprocess.run(command,capture_output=True,check=True)
        (args.out/(revision+'-relocations.txt')).write_bytes(p.stdout)
        (args.out/(revision+'-stderr.log')).write_bytes(p.stderr)
        calls=[line for line in p.stdout.decode('utf-8',errors='replace').splitlines() if 'IMAGE_REL_AMD64_REL32' in line and 'cellGcm_fifo_kick_wait' in line]
        assert len(calls)==(1 if revision=='r17' else 0)
        rows.append(dict(revision=revision,main_object_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                         direct_kick_wait_relocations=calls,command=command))
    result=dict(state='actual_main_objects_confirm_kick_call_only_in_candidate',objects=rows,
                performance_validated=False,goal_complete=False,
                limitation='Actual call target retained in COFF; runtime event semantics and native game behavior are verified separately.')
    (args.out/'report.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(dict(baseline_direct_kick_calls=0,candidate_direct_kick_calls=1)))


if __name__=='__main__':main()
