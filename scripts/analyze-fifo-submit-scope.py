"""Bound submit-ready to actual walker PUT and pre-render work; no publication timestamp claim."""
import argparse
from collections import Counter
import importlib.util
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent


def imported(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    result=importlib.util.module_from_spec(spec);spec.loader.exec_module(result);return result


lineage=imported('submit_lineage',HERE/'analyze-frame-lineage.py')
latency=imported('submit_latency',HERE/'analyze-flip-wait-latency.py')


def require(condition,reason):
    if not condition:raise ValueError(reason)


def analyze(trace,marker_records=None):
    trace=Path(trace)
    with trace.open('rb') as f:
        header=json.loads(f.readline());events=[json.loads(line) for line in f]
    basic=lineage.analyze(trace,header['run_id'],header['pid'])
    scopes,active,read_scopes,ready={},{},{},{}
    for e in events:
        kind=e['kind'];tid=e['tid']
        if kind==17:
            require(tid not in active,'Overlapping drain wrappers on one thread')
            require(e['a']<=0xffffffff and e['b']<=0xffffffff and e['c']<=3 and e['d']==0,'Invalid drain begin payload')
            scopes[e['seq']]=dict(begin=e,snapshot=None,end=None,batches=[])
            active[tid]=e['seq']
        elif kind==18:
            require(active.get(tid)==e['a'],'Walker PUT does not belong to active wrapper')
            scope=scopes[e['a']]
            require(scope['snapshot'] is None,'Repeated actual PUT snapshot in wrapper')
            require(e['b']<=0xffffffff and e['c']<=0xffffffff and 0x10000<=e['d']<=0xffffffff and e['d']%4==0,'Invalid walker PUT payload')
            scope['snapshot']=e
        elif kind==19:
            require(active.get(tid)==e['a'],'Drain end does not belong to active wrapper')
            require(e['b']<=0xffffffff and e['c']<=0xffffffff and e['d']<=7,'Invalid drain end payload')
            scopes[e['a']]['end']=e;active.pop(tid)
        elif kind==16:
            require(tid in active,'Marker read has no active drain wrapper')
            scope=scopes[active[tid]];snapshot=scope['snapshot']
            require(snapshot is not None and snapshot['b']==e['d'],'Marker read PUT differs from actual walker snapshot')
            read_scopes[e['seq']]=active[tid]
        elif kind==3 and tid in active:
            scopes[active[tid]]['batches'].append(e)
        elif kind==20:
            require(e['a']&0xffffffff==0xe0384,'Unexpected title submit LR')
            require(e['b']<=0xffffffff and e['c']<=0xffffffff,'Invalid title submit width')
            require(0x10000<=e['d']>>32<=0xffffffff and e['d']>>32&3==0,'Invalid submit control EA')
            require(0x10000<=e['d']&0xffffffff<=0x20000000-0x18 and e['d']&3==0,'Invalid submit context EA')
            ready.setdefault(tid,[]).append(e)
    records=[]
    snapshots=[s['snapshot'] for s in scopes.values() if s['snapshot'] is not None]
    for marker in marker_records or []:
        token=marker['token'];write=events[token-1]
        request=events[marker['request_event_seq']-1]
        read=events[marker['read_event_seq']-1] if marker['read_event_seq'] else None
        require(read is not None and read['seq'] in read_scopes,'Selected marker lacks actual drain identity')
        scope=scopes[read_scopes[read['seq']]];snap=scope['snapshot'];end=scope['end']
        require(end is not None,'Selected marker drain is incomplete')
        candidates=[e for e in ready.get(request['tid'],[]) if request['seq']<e['seq']<snap['seq'] and
                    e['d']&0xffffffff==write['c'] and e['b']==write['a']+20 and e['c']==((read['c']+20)&0xffffffff)]
        require(len(candidates)==1,'Selected marker lacks unique audited post-flip submit-ready observation')
        r=candidates[0]
        require(r['d']>>32==snap['d'],'Submit and walker control registers differ')
        observed=next((e for e in snapshots if r['seq']<e['seq']<read['seq'] and e['tid']==read['tid'] and
                       e['d']==r['d']>>32 and e['b']==r['c']),None)
        origin=observed or snap
        participating=[s for s in scopes.values() if s['begin']['tid']==read['tid'] and s['begin']['seq']<=read['seq'] and
                       (s['end'] is None or s['end']['seq']>origin['seq'])]
        first=next((e for s in participating for e in s['batches'] if origin['seq']<e['seq']<read['seq'] and e['b']),None)
        row=dict(token=token,request=request['seq'],ready=r['seq'],drain=scope['begin']['seq'],snapshot=snap['seq'],
                 first_nonempty_batch=first['seq'] if first else None,read=read['seq'],end=end['seq'],
                 control=snap['d'],context=write['c'],put=snap['b'],ready_put=r['c'],
                 first_equal_snapshot=observed['seq'] if observed else None,
                 consuming_put_equals_ready=snap['b']==r['c'],processing_origin=origin['seq'],
                 processing_passes=[s['begin']['seq'] for s in participating])
        for name,a,b in (('request_to_ready',request,r),('ready_to_consuming_snapshot',r,snap),
                         ('wrapper_to_snapshot',scope['begin'],snap),('snapshot_to_read',snap,read),
                         ('request_to_read',request,read),('drain_duration',scope['begin'],end)):
            row[name+'_ms']=(b['qpc']-a['qpc'])*1000/header['qpc_frequency']
        if observed:
            row['ready_to_observed_put_ms']=(observed['qpc']-r['qpc'])*1000/header['qpc_frequency']
            row['observed_put_to_read_ms']=(read['qpc']-observed['qpc'])*1000/header['qpc_frequency']
        if first:
            row['processing_origin_to_first_batch_ms']=(first['qpc']-origin['qpc'])*1000/header['qpc_frequency']
            row['first_batch_to_read_ms']=(read['qpc']-first['qpc'])*1000/header['qpc_frequency']
        row['observed_qpc_ordered']=request['qpc']<=r['qpc']<=snap['qpc']<=read['qpc']<=end['qpc']
        records.append(row)
    fields=sorted({key[:-3] for row in records for key in row if key.endswith('_ms')})
    result=dict(state='submit_ready_and_actual_walker_put_scopes_verified',trace_sha256=basic['trace_sha256'],
                pid=header['pid'],run_id=header['run_id'],drain_wrappers=len(scopes),
                wrappers_without_snapshot=sum(s['snapshot'] is None for s in scopes.values()),
                open_tail_wrappers=list(active.values()),submit_ready_observations=sum(map(len,ready.values())),
                matched_selected_requests=len(records),records=records,
                selected_ready_values_observed=sum(row['first_equal_snapshot'] is not None for row in records),
                consuming_put_advanced_records=sum(not row['consuming_put_equals_ready'] for row in records),
                distributions={name:latency.distribution([row[name+'_ms'] for row in records if name+'_ms' in row]) for name in fields},
                all_selected_qpc_ordered=all(row['observed_qpc_ordered'] for row in records),
                performance_validated=False,unique_game_frames_proven=False,goal_complete=False,
                limitations=['Ready precedes the guest PUT store; ready-to-snapshot bounds publication plus scheduling and visibility, not an exact store time.',
                            'An advanced consuming PUT is retained; only an actual earlier equal-value snapshot can bound observation of the ready value.',
                            'Post-flip pairing is limited to audited E0384/current=markerEA+20 path; other shapes are rejected.',
                            'Walker pre-render spans include command decode, host work and waits; they are not CPU utilization.',
                            'Clock/VBlank and FIFO behavior are unchanged by these observations; unique game updates remain unproven.'])
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trace',type=Path,required=True)
    parser.add_argument('--marker-analysis',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    if args.out.exists():raise ValueError('Existing scope evidence is preserved')
    markers=json.loads(args.marker_analysis.read_text()) if args.marker_analysis else None
    records=markers['selected_marker_records'] if markers else None
    result=analyze(args.trace,records)
    if markers:require(result['trace_sha256']==markers['trace_sha256'] and len(result['records'])==markers['strict_scope_tokens'],'Marker scope identity differs')
    with args.out.open('x') as f:json.dump(result,f,indent=2)
    print(json.dumps({key:result[key] for key in ('drain_wrappers','matched_selected_requests','distributions')}))


if __name__=='__main__':main()
