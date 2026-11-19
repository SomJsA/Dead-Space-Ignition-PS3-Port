"""Rehash executor evidence and independently decode integer raster/slot readbacks."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import struct
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'artifacts/performance-research'

def load(path: Path):return json.loads(path.read_text(encoding='utf-8-sig'))
def digest(path: Path) -> str:
    h=hashlib.sha256()
    with path.open('rb') as f:
        for part in iter(lambda:f.read(1024*1024),b''):h.update(part)
    return h.hexdigest()
def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();folder=BASE/'d3d12-vertex-compute-20261113-04';oracle=folder/'oracle';run=oracle/'run'
    report=load(oracle/'report.json');result=report['result'];verified=0
    def verify(path: Path,expected: str):
        nonlocal verified
        if digest(path)!=expected:raise ValueError('Artifact identity changed: '+str(path))
        verified+=1
    for name,sha in report['sha256'].items():verify(oracle/name,sha)
    inputs=load(oracle/'input-identity.json');source=Path(inputs['source'])
    for name,sha in inputs['sha256'].items():verify(source/name,sha)
    for name in ('rsx_d3d12_vertex_compute.c','rsx_d3d12_vertex_compute.h'):
        verify(ROOT/'tools/ps3recomp/libs/video'/name,digest(oracle/name))
    cycles=[json.loads(line) for line in (run/'cycles.jsonl').read_text(encoding='utf-8').splitlines()]
    if len(cycles)!=20:raise ValueError('Expected twenty recorded submissions')
    refs=0;snapshots=0;negative=0;fences={0:0,1:0};generations={0:0,1:0};rows=[]
    for cycle in cycles:
        diagnostic=cycle['diagnostic'];slot=cycle['slot']
        if diagnostic not in (0,1) or slot not in (0,1) or cycle['generation']<=generations[diagnostic] or cycle['fence']<=fences[diagnostic]:
            raise ValueError('Generation/fence timeline is not monotonic per executor')
        generations[diagnostic]=cycle['generation'];fences[diagnostic]=cycle['fence']
        if 'cycle' in cycle:
            i=cycle['cycle'];mode=('normal','nofreq','runs','real')[i%4]
            directory=run/(('diagnostic' if diagnostic else 'production')+'-'+str(i)+'-'+mode)
            failure=0;render=True
        else:
            n,repair=cycle['negative'],cycle['repair'];mode='real'
            directory=run/('negative-'+str(n)+'-repair-'+str(repair));failure=0 if repair else (2 if n else 4);render=bool(repair)
        original=(source/mode/'original-cpu-stream.bin').read_bytes()
        expected_jobs=bytearray((source/mode/'valid/gpu-actual.bin').read_bytes())
        job_count=len(expected_jobs)//256
        if cycle['failure_mask']!=failure or cycle['guard_differences']:raise ValueError('GPU result counter differs')
        if failure==4:
            jobs=list(struct.iter_unpack('<II',(source/mode/'valid/input-2.bin').read_bytes()))
            for i,(packet,ordinal) in enumerate(jobs):
                if packet==0:expected_jobs[i*256:(i+1)*256]=b'\xa5'*256
        elif failure==2:expected_jobs[:256]=b'\xa5'*256
        if diagnostic:
            raw=(directory/'executor-readback.bin').read_bytes();capacity=16384;prefix=256;suffix=64*256
            if len(raw)!=prefix+capacity*256+suffix+4 or raw[:prefix]!=b'\xa5'*prefix or \
               raw[prefix+job_count*256:-4]!=b'\xa5'*((capacity-job_count)*256+suffix) or \
               struct.unpack_from('<I',raw,len(raw)-4)[0]!=failure:raise ValueError('Slot snapshot guard/counter differs')
            if raw[prefix:prefix+job_count*256]!=expected_jobs or (directory/'gpu-expected-jobs.bin').read_bytes()!=expected_jobs:
                raise ValueError('Slot output differs from independent frozen reference')
            snapshots+=1
        if render:
            if (directory/'cpu-expected-stream.bin').read_bytes()!=original or (directory/'raster-stream.bin').read_bytes()!=original:
                raise ValueError('Graphics stream differs from original CPU')
            count=len(original)//256;image=(directory/'raster-readback.bin').read_bytes();height=((count+255)//256)*16;pitch=256*16
            if len(image)!=height*pitch or cycle['raster_references']!=count:raise ValueError('Raster geometry/accounting differs')
            reconstructed=bytearray(len(original))
            for i in range(count):
                for attribute in range(16):
                    address=((i//256)*16+attribute)*pitch+(i%256)*16
                    reconstructed[i*256+attribute*16:i*256+(attribute+1)*16]=image[address:address+16]
            if reconstructed!=original:raise ValueError('Independent raster reconstruction differs')
            # Every unused column in the last 16-row tile must retain its zero clear.
            tail=count%256
            if tail:
                for attribute in range(16):
                    address=((count//256)*16+attribute)*pitch+tail*16
                    if any(image[address:address+(256-tail)*16]):raise ValueError('Unexpected raster writes outside the index stream')
            refs+=count
        else:
            if cycle['raster_references']:raise ValueError('Negative dispatch was described as a draw')
            negative+=1
        rows.append(dict(diagnostic=diagnostic,slot=slot,mode=mode,fence=cycle['fence'],generation=cycle['generation'],
            failure_mask=failure,raster_references=cycle['raster_references']))
    if not report['input_unchanged'] or result['debug_errors'] or result['software'] or not result['debug_layer'] or \
       result['submissions']!=len(cycles) or result['raster_references']!=refs or result['raster_words']!=refs*64 or \
       result['gated_busy_checks']!=4 or result['resource_reuses']!=12 or result['stale_lease_checks']<15 or result['api_rejections']<200:
        raise ValueError('Executor result/coverage mismatch')
    if any(line.startswith(('0:','1:')) for line in (run/'d3d12-messages.log').read_text(encoding='utf-8').splitlines()):
        raise ValueError('Retained D3D12 debug error')
    for entry in load(folder/'candidate/identity.json')['files'].values():
        if entry:verify(ROOT/entry['frozen'],entry['sha256'])
    execution=load(folder/'runs/compile-and-stress/result.json')
    if execution['exit_code'] or execution['selected_source_changed_during_command'] or execution['tracked_source_changed_during_command']:
        raise ValueError('Executor run failed or source drifted')
    failures=[]
    for name in ('d3d12-vertex-compute-20261113-01','d3d12-vertex-compute-20261113-03'):
        path=BASE/name
        if load(path/'runs/compile-and-stress/result.json')['exit_code']==0:raise ValueError('Preserved failed build was misclassified')
        failures.append(dict(bundle=name,decision=load(path/'decision.json')))
    for item in load(ROOT/'artifacts/merged-performance-preserved-identities-20261112.json'):verify(ROOT/item['path'],item['sha256'])
    verify(ROOT/'artifacts/merged-performance-avx2-20261112/DSIgnitionProbe.exe','e4bf623556276c2be3f16296965d3e221f548c8c74dce76ca0c1628fb84f315f')
    summary=dict(state='native_d3d12_executor_and_indexed_graphics_consumer_passed',verified_hashes=verified,result=result,
        independent_raster_references=refs,diagnostic_snapshots=snapshots,negative_dispatches=negative,cycles=rows,
        host_idle_screen=execution['host']['idle_screen'],retained_failures=failures,
        renderer_game_path_connected=False,live_guest_synchronization_proven=False,performance_validated=False,goal_complete=False,
        limitations=['Hardware raster consumer is an offscreen diagnostic pipeline, not the actual game vertex/fragment program.',
            'The caller must notify submission only after executing exactly once and must discard unsubmitted command lists before abandon.',
            'Device removal, Signal failure and readback Map failure quarantine paths are implemented but not fault-injected on hardware.',
            'Actual game producer batching, mixed VB/IB binding, CPU fallback publication and 4K A/B still remain.'])
    with args.out.open('x',encoding='utf-8') as f:json.dump(summary,f,indent=2);f.write('\n')
    print(json.dumps(dict(verified_hashes=verified,raster_references=refs,raster_words=refs*64,diagnostic_snapshots=snapshots,
        negative_dispatches=negative,performance_validated=False)))

if __name__=='__main__':main()
