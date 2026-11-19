"""Validate live object reads and clock observations against the final trace."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import capstone

ROOT=Path(__file__).resolve().parents[1]


def load(path):return json.loads(path.read_text(encoding='utf-8-sig'))


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()


def check(ok,why):
    if not ok:raise ValueError(why)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cohort',type=Path,required=True);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();args.out.mkdir(exist_ok=False)
    cohort=args.cohort.resolve();request=load(cohort/'request.json');session=load(cohort/'session/session.json')
    accepted=load(cohort/'session/report.json')
    check(accepted['gameplay_acceptance'] and accepted['dimensions']==[3840,2160],'Native gameplay acceptance missing')
    analysis=load(cohort/'frame-lineage-analysis.json');trace=cohort/'frame-lineage.jsonl'
    check(sha(trace)==analysis['trace_sha256'],'Trace differs from accepted analysis')
    with trace.open('rb') as f:
        header=json.loads(f.readline());events=[json.loads(line) for line in f]
    check(header['pid']==session['pid'] and header['run_id']==request['frame_lineage_run_id'],'Actual trace identity differs')
    check(all(e.get('seq')==i for i,e in enumerate(events,1)),'Trace sequence/limit differs')
    index={e['seq']:e for e in events}
    start=analysis['measurement_window']['start_qpc'];end=analysis['measurement_window']['end_qpc'];frequency=header['qpc_frequency']
    clocks=[e for e in events if e['kind']==12 and start<=e['qpc']<end]
    getters=[e for e in clocks if e['a']&0xffffffff==0x12ecc]
    waits=[e for e in events if e['kind']==13 and start<=e['qpc']<end]
    check(getters and waits,'Measured actual clock/wait observations absent')
    by_thread={}
    for e in getters:by_thread.setdefault((e['tid'],e['a']>>32),[]).append(e)
    rates=[]
    for (tid,guest),rows in by_thread.items():
        check(all(b['d']>=a['d'] for a,b in zip(rows,rows[1:])),'Guest clock reversed')
        if len(rows)>1:
            qpc_seconds=(rows[-1]['qpc']-rows[0]['qpc'])/frequency
            guest_seconds=(rows[-1]['d']-rows[0]['d'])/1e6
            rates.append(dict(host_tid=tid,guest_tid=guest,observations=len(rows),qpc_seconds=qpc_seconds,
                              guest_seconds=guest_seconds,guest_per_qpc=guest_seconds/qpc_seconds))
    contexts=[];last_clock={}
    for e in events:
        if e['kind']==12:last_clock[e['tid']]=e
        if e['kind']==14:
            previous=last_clock.get(e['tid'])
            check(previous and previous['a']==e['a'],'Context sample is not bound to its same-thread clock observation')
            check(bool(e['d']&8)==bool(previous['b']),'Saved caller context flag differs')
            if start<=e['qpc']<end:contexts.append(e)
    phases=[]
    for phase in ('before','after'):
        folder=cohort/'title-clock-observations'/phase
        record=load(folder/'report.json');selection=load(folder/'selection.json')
        check(record['pid']==session['pid'] and record['session_stamp']==session['stamp'] and not record['guest_writes'],'Phase identity differs')
        with trace.open('rb') as f:prefix=f.read(selection['source_prefix_bytes'])
        check(hashlib.sha256(prefix).hexdigest()==selection['source_prefix_sha256'],'Live source prefix changed')
        for e in selection['recent_events']:check(index[e['seq']]==e,'Phase observation is not from actual trace')
        for meta in folder.glob('*.bin.json'):
            m=load(meta);binary=meta.with_suffix('')
            check(m['pid']==session['pid'] and m['session_stamp']==session['stamp'] and m['executable_sha256']==session['executable_sha256'] and not m['guest_writes'] and not m['input_generated'],'Owned read identity differs')
            check(binary.stat().st_size==m['bytes'] and sha(binary)==m['sha256'],'Owned read bytes differ')
        objects=[]
        for i,o in enumerate(record['objects']):
            selected=next(c for c in selection['candidates'] if c['pointer']==o['pointer'])
            check(index[selected['event']['seq']]==selected['event'],'Candidate event changed')
            raw=(folder/f'object-{i}.bin').read_bytes()
            check(int.from_bytes(raw[:4],'big')==o['vptr'],'Runtime object vptr differs')
            table=(folder/f'object-{i}-vtable.bin').read_bytes()
            for method in o['methods']:
                opd=(folder/f"object-{i}-opd-{method['slot']}.bin").read_bytes()
                check(int.from_bytes(table[method['slot']:method['slot']+4],'big')==method['descriptor'],'Runtime descriptor pointer differs')
                check(struct.unpack('>II',opd)==(method['code'],method['toc']),'Runtime descriptor contents differ')
            objects.append(dict(pointer=hex(o['pointer']),vptr=hex(o['vptr']),methods=o['methods'],
                                flag_64=raw[0x64],flag_65=raw[0x65],vblank_delta=int.from_bytes(raw[0x30:0x38],'big'),
                                vblank_seen=int.from_bytes(raw[0x38:0x40],'big'),buffer_counter=int.from_bytes(raw[0x44:0x48],'big')))
        phases.append(dict(phase=phase,objects=objects,config=record['config']))
    # Resolve actual saved caller LR literals without assuming indirect edges
    # in the static graph were reachable. Preserve all physical matches.
    bound=load(ROOT/'artifacts/title-flip-gates-20261113-01/report.json')
    sources=[ROOT/p for p in bound['sources'] if p.replace('\\','/').startswith('port/ds-ignition/recompiled/ppu_recomp_') and p.endswith('.cpp')]
    for path in sources:check(sha(path)==bound['sources'][str(path.relative_to(ROOT))]['sha256'],'Bound PPU source changed')
    callers=Counter(e['b'] for e in getters if e['b'])
    sites=[]
    for caller,count in callers.items():
        command=['rg','-n','-F',f'ctx->lr = 0x{caller:08X};',*[str(p) for p in sources]]
        p=subprocess.run(command,capture_output=True,check=False)
        (args.out/f'caller-{caller:08x}.stdout.log').write_bytes(p.stdout)
        check(p.returncode in (0,1),'Source caller search failed')
        matches=p.stdout.decode('utf-8',errors='replace').splitlines()
        sites.append(dict(lr=hex(caller),observations=count,source_matches=matches))
    result=dict(state='actual_live_clock_and_renderer_objects_verified',executable_sha256=session['executable_sha256'],
        trace_sha256=sha(trace),measurement_window=analysis['measurement_window'],clock_observations=len(clocks),
        getter_observations=len(getters),sampled_wait_observations=len(waits),clock_rates=rates,
        clock_objects=dict(Counter(hex(e['c']) for e in getters)),wait_objects=dict(Counter(hex(e['b']) for e in waits)),
        caller_sites=sites,zero_caller_observations=sum(e['b']==0 for e in getters),contexts=contexts,phases=phases,
        performance_validated=False,unique_game_frames_proven=False,goal_complete=False,
        limitations=['Observed API clock rate is not proof that every physics/input/animation time step is correct.',
            'Pointer reads are serialized outside measurement, but are not one atomic guest snapshot.',
            'Clock/wait/Present observations are not unique simulation or render update IDs.',
            'Saved guest LR can be unavailable; no caller is inferred for zero values.'])
    (args.out/'report.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(dict(clock_observations=len(clocks),getter_observations=len(getters),
        sampled_waits=len(waits),nonzero_caller_sites=len(sites),clock_rates=rates)))


if __name__=='__main__':main()
