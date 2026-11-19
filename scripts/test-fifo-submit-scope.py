"""Reject invented submit/drain edges; distinguish synthetic fixtures from native evidence."""
import argparse
import copy
import importlib.util
import json
from pathlib import Path

spec=importlib.util.spec_from_file_location('submit_scope',Path(__file__).with_name('analyze-fifo-submit-scope.py'))
scope=importlib.util.module_from_spec(spec);spec.loader.exec_module(scope)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--native-oracle',type=Path,required=True);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();args.out.mkdir(exist_ok=False)
    native=scope.analyze(args.native_oracle/'frame-lineage.jsonl')
    assert native['drain_wrappers']==5 and not native['open_tail_wrappers']
    (args.out/'native-scope-analysis.json').write_text(json.dumps(native,indent=2))
    with (args.native_oracle/'frame-lineage.jsonl').open() as f:header=json.loads(f.readline())
    raw=[(15,10,0x300000,0xfead0101,0x800000,1),
         (6,10,1,1,1,1),
         (20,10,(1<<32)|0xe0384,0x300014,0x200014,(0xd002000<<32)|0x800000),
         (17,20,0x200014,0x200000,0,0),
         (18,20,4,0x200014,0x200000,0xd002000),
         (16,20,0x300000,0xfead0101,0x200000,0x200014),
         (7,20,1,0xfead0101,0x200004,0x200014),
         (19,20,4,0x200014,0x200004,1)]
    base=[dict(seq=i,qpc=i*100,kind=k,tid=t,call=0,batch=0,a=a,b=b,c=c,d=d) for i,(k,t,a,b,c,d) in enumerate(raw,1)]

    def save(name,rows):
        path=args.out/(name+'.jsonl')
        mapping={e['seq']:i for i,e in enumerate(rows,1)}
        for i,e in enumerate(rows,1):
            old=e['seq'];e['seq']=i
            if e['qpc']==old*100:e['qpc']=i*100
            if e['kind'] in (18,19):e['a']=mapping.get(e['a'],e['a'])
        with path.open('x') as f:
            f.write(json.dumps(header)+'\n')
            for e in rows:f.write(json.dumps(e)+'\n')
        w=next(e for e in rows if e['kind']==15);r=next(e for e in rows if e['kind']==6);read=next(e for e in rows if e['kind']==16)
        markers=[dict(token=w['seq'],request_event_seq=r['seq'],read_event_seq=read['seq'])]
        return path,markers

    result=scope.analyze(*save('synthetic-valid',copy.deepcopy(base)))
    assert result['matched_selected_requests']==1 and result['all_selected_qpc_ordered']
    rejected=[]
    for name,row,key,value,reason in (
        ('wrong-submit-lr',2,'a',(1<<32)|0xe0388,'Unexpected title submit LR'),
        ('wide-submit-ea',2,'b',0x100300014,'submit width'),
        ('wrong-submit-context',2,'d',(0xd002000<<32)|0x800004,'unique audited'),
        ('unaligned-control',2,'d',(0xd002001<<32)|0x800000,'control EA'),
        ('invalid-context',2,'d',(0xd002000<<32)|4,'context EA'),
        ('wrong-submit-offset',2,'c',0x200018,'unique audited'),
        ('wrong-current-ea',2,'b',0x300018,'unique audited'),
        ('invalid-begin-flags',3,'c',4,'drain begin payload'),
        ('snapshot-wrong-wrapper',4,'a',999,'active wrapper'),
        ('snapshot-wrong-put',4,'b',0x200018,'Marker read PUT differs'),
        ('snapshot-wide-put',4,'b',0x100200014,'walker PUT payload'),
        ('read-wrong-thread',5,'tid',30,'no active drain wrapper'),
        ('end-wrong-wrapper',7,'a',999,'active wrapper'),
        ('end-invalid-flags',7,'d',8,'drain end payload'),
        ('submit-wrong-control',2,'d',(0xd003000<<32)|0x800000,'control registers differ')):
        rows=copy.deepcopy(base);rows[row][key]=value
        path,markers=save('synthetic-'+name,rows)
        try:scope.analyze(path,markers)
        except ValueError as error:
            assert reason in str(error),(name,str(error));rejected.append(dict(name=name,reason=str(error)))
        else:raise AssertionError('Bad scope accepted: '+name)
    for name,rows,reason in (
        ('missing-ready',[e for e in copy.deepcopy(base) if e['kind']!=20],'unique audited'),
        ('open-selected-tail',copy.deepcopy(base[:-1]),'drain is incomplete')):
        path,markers=save('synthetic-'+name,rows)
        try:scope.analyze(path,markers)
        except ValueError as error:
            assert reason in str(error),(name,str(error));rejected.append(dict(name=name,reason=str(error)))
        else:raise AssertionError('Incomplete scope accepted: '+name)
    rows=copy.deepcopy(base);rows[2]['qpc']=550
    negative=scope.analyze(*save('synthetic-negative-qpc',rows))
    assert not negative['all_selected_qpc_ordered'] and negative['distributions']['ready_to_consuming_snapshot']['negative_count']==1
    rows=copy.deepcopy(base[:5])
    extras=[(19,4,0x200100,0x200000,0),(17,0x200100,0x200000,0,0),(18,7,0x200100,0x200000,0xd002000),
            (16,0x300000,0xfead0101,0x200000,0x200100),(7,1,0xfead0101,0x200004,0x200100),
            (19,7,0x200100,0x200004,1)]
    for i,(kind,a,b,c,d) in enumerate(extras,6):
        rows.append(dict(seq=i,qpc=i*100,kind=kind,tid=20,call=0,batch=0,a=a,b=b,c=c,d=d))
    advanced=scope.analyze(*save('synthetic-advanced-put-two-passes',rows))
    assert advanced['consuming_put_advanced_records']==1 and advanced['selected_ready_values_observed']==1
    assert advanced['records'][0]['first_equal_snapshot']==5 and len(advanced['records'][0]['processing_passes'])==2
    rows=copy.deepcopy(base)
    rows[3]['a']=rows[4]['b']=rows[5]['d']=rows[6]['d']=rows[7]['b']=0x200100
    unseen=scope.analyze(*save('synthetic-advanced-put-value-not-captured',rows))
    assert unseen['matched_selected_requests']==1 and unseen['selected_ready_values_observed']==0
    assert unseen['records'][0]['first_equal_snapshot'] is None and unseen['records'][0]['processing_origin']==5
    assert 'ready_to_observed_put' not in unseen['distributions'] and 'observed_put_to_read' not in unseen['distributions']
    report=dict(native_drain_wrappers=5,synthetic_matched_requests=1,rejected=rejected,
                negative_qpc_preserved=True,advanced_put_two_passes_preserved=True,advanced_put_value_not_captured_preserved=True,
                performance_validated=False,unique_game_frames_proven=False,goal_complete=False)
    (args.out/'report.json').write_text(json.dumps(report,indent=2))
    print(json.dumps(dict(native_drain_wrappers=5,rejected=len(rejected),negative_qpc_preserved=True)))


if __name__=='__main__':main()
