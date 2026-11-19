"""Read a stable complete-line prefix of a live trace and select recent objects."""
import argparse
import hashlib
import json
from pathlib import Path
import time

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--trace',type=Path,required=True)
parser.add_argument('--pid',type=int,required=True)
parser.add_argument('--run-id',required=True)
parser.add_argument('--out',type=Path,required=True)
args=parser.parse_args()
started=time.perf_counter_ns()
with args.trace.open('rb') as f:
    raw=f.read(args.trace.stat().st_size)
raw=raw[:raw.rfind(b'\n')+1]
lines=raw.splitlines()
header=json.loads(lines[0])
if header['schema']!='rsx_frame_lineage_v1' or header['pid']!=args.pid or header['run_id']!=args.run_id:
    raise ValueError('Live trace identity differs')
events=[json.loads(line) for line in lines[1:]]
if any(e.get('trace_limit') for e in events):raise ValueError('Trace reached limit before live observation')
frequency=header['qpc_frequency']
now=round(time.perf_counter_ns()*frequency/1_000_000_000)
recent=[e for e in events if e['kind'] in (12,13) and 0<=now-e['qpc']<=2*frequency]
waits=[e for e in recent if e['kind']==13 and e['a']&0xffffffff==0x14134]
getters=[e for e in recent if e['kind']==12 and e['a']&0xffffffff==0x12ecc]
candidates=[]
for e,source,key in ([ (waits[-1],'selected_wait_r31','b') ] if waits else [])+([ (getters[-1],'clock_getter_original_r3','c') ] if getters else []):
    pointer=e[key]
    if 0x10000<=pointer<=0x20000000-0x100 and not any(c['pointer']==pointer for c in candidates):
        candidates.append(dict(pointer=pointer,source=source,event=e))
retained={e['seq']:e for e in recent[-256:]}
for c in candidates:retained[c['event']['seq']]=c['event']
result=dict(kind='live title object candidates from same-PID recent observations',header=header,
    read_start_perf_ns=started,read_end_perf_ns=time.perf_counter_ns(),source_prefix_bytes=len(raw),
    source_prefix_sha256=hashlib.sha256(raw).hexdigest(),last_complete_sequence=events[-1]['seq'],
    recency_seconds=2,candidates=candidates,recent_events=[retained[k] for k in sorted(retained)],
    config_pointer=waits[-1]['c'] if waits and 0x10000<=waits[-1]['c']<=0x20000000-0x100 else None,
    guest_writes=False,performance_validated=False,unique_game_frames_proven=False)
with args.out.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
print(json.dumps(dict(candidates=len(candidates),recent_events=len(recent))))
