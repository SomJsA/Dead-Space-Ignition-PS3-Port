"""Rehash batch evidence and independently rebuild first-occurrence remaps and continuation ownership."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import struct
ROOT=Path(__file__).resolve().parents[1]

def load(path: Path):
    return json.loads(path.read_text(encoding='utf-8-sig'))

def sha(path: Path) -> str:
    h=hashlib.sha256()
    with path.open('rb') as f:
        for part in iter(lambda:f.read(1024*1024),b''):h.update(part)
    return h.hexdigest()

def records(path: Path,width: int):
    data=path.read_bytes()
    if len(data)% (width*4):raise ValueError('Invalid u32 record size: '+str(path))
    return list(struct.iter_unpack('<'+'I'*width,data))

def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cpu',type=Path,default=ROOT/'artifacts/performance-research/vertex-batch-cpu-20261113-03/oracle-verified')
    parser.add_argument('--gpu',type=Path,default=ROOT/'artifacts/performance-research/gpu-vertex-batch-20261113-02/oracle')
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args();verified=0
    def verify(path: Path,expected: str):
        nonlocal verified
        if sha(path)!=expected:raise ValueError('Artifact changed: '+str(path))
        verified+=1
    cpu,gpu=load(args.cpu/'report.json'),load(args.gpu/'report.json')
    for directory,report in ((args.cpu,cpu),(args.gpu,gpu)):
        for name,expected in report['sha256'].items():verify(directory/name,expected)
    for name in ('rsx_vertex_batch.c','rsx_vertex_batch.h'):
        verify(ROOT/'tools/ps3recomp/libs/video'/name,sha(args.cpu/name))
        verify(ROOT/'tools/ps3recomp/libs/video'/name,sha(args.gpu/name))
    if {r['nofreq'] for r in cpu['results']}!={False,True}:raise ValueError('CPU frequency coverage incomplete')
    for result in cpu['results']:
        if result['bit_differences'] or result['rejections']<24 or result['committed_prefix_hash_checks']!=result['rejections']:
            raise ValueError('CPU differential/rollback checks failed')
        for flag in ('guards_passed','owned_mutation_test','global_index_mapping','first_occurrence_order',
                     'continuation_256_chunks','continuation_rollback_checked','first_cached_value_preserved'):
            if not result[flag]:raise ValueError('Missing CPU coverage: '+flag)
    modes=('normal','nofreq','runs','real')
    if len(gpu['results'])!=len(modes) or not gpu['capture_unchanged']:raise ValueError('GPU coverage incomplete')
    summaries=[]
    for mode,result in zip(modes,gpu['results']):
        directory=args.gpu/mode;valid=directory/'valid'
        packet_bytes=(valid/'input-0.bin').read_bytes();raw=(valid/'input-1.bin').read_bytes()
        jobs=records(valid/'input-2.bin',2);indices=[v[0] for v in records(directory/'remapped-indices.bin',1)]
        chunks=records(directory/'draw-ranges.bin',4);plans=records(directory/'draw-plan.bin',4)
        owners=[v[0] for v in records(directory/'expected-source-packets.bin',1)]
        constants=records(valid/'root-constants.bin',4)
        if len(packet_bytes)!=result['packets']*800 or len(chunks)!=result['packets'] or len(jobs)!=result['unique_jobs'] or \
           len(indices)!=result['index_references'] or len(owners)!=len(indices) or \
           constants!=[(len(jobs),len(chunks),len(raw),len(jobs)*8)]:raise ValueError('Batch layout accounting mismatch')
        references=[];raw_end=job_end=index_end=0
        for packet_id,chunk in enumerate(chunks):
            header=struct.unpack_from('<8I',packet_bytes,packet_id*800)
            magic,version,count,mask,size,rounding,index_offset,base=header
            first_index,n,first_job,new_jobs=chunk
            if magic!=0x31505652 or version!=1 or rounding>3 or base!=raw_end or first_index!=index_end or n!=count or first_job!=job_end or \
               base+size>len(raw) or index_offset+count*4>size:raise ValueError('Invalid relocated chunk range')
            for ordinal in range(count):
                key=struct.unpack_from('<I',raw,base+index_offset+ordinal*4)[0]
                references.append((packet_id,ordinal,key))
            raw_end+=size;job_end+=new_jobs;index_end+=count
        if (raw_end,job_end,index_end)!=(len(raw),len(jobs),len(indices)):raise ValueError('Chunk totals differ')
        index_end=job_end=0;triangles=0
        for first,count,first_job,new_jobs in plans:
            if first!=index_end or first_job!=job_end:raise ValueError('Draw plan does not partition the batch')
            seen={};next_job=first_job
            for stream_index in range(first,first+count):
                packet_id,ordinal,key=references[stream_index]
                if key not in seen:
                    seen[key]=(next_job,packet_id)
                    if jobs[next_job]!=(packet_id,ordinal):raise ValueError('Representative is not the first occurrence')
                    next_job+=1
                slot,owner=seen[key]
                if indices[stream_index]!=slot or owners[stream_index]!=owner:raise ValueError('Global remap/first-value ownership differs')
            if next_job!=first_job+new_jobs:raise ValueError('Unique job count differs from independent dictionary')
            index_end+=count;job_end+=new_jobs;triangles+=count//3
        if (index_end,job_end)!=(len(indices),len(jobs)):raise ValueError('Draw plan totals differ')
        if mode=='runs' and (len(plans),triangles,len(chunks))!=(4,1024,12):raise ValueError('Continued topology differs')
        original=(directory/'original-cpu-stream.bin').read_bytes()
        if original!=(valid/'reconstructed-stream.bin').read_bytes():raise ValueError('Valid reconstruction differs from CPU stream')
        for scenario,mask in (('valid',0),('bad-magic',4),('bad-span',128),('bad-job',2),('short-job-buffer',1)):
            case=directory/scenario;actual=(case/'gpu-actual.bin').read_bytes()
            guarded=(case/'gpu-guarded-and-counter.bin').read_bytes()
            if len(guarded)!=256+len(actual)+64*256+4 or guarded[:256]!=b'\xa5'*256 or \
               guarded[256+len(actual):-4]!=b'\xa5'*(64*256) or struct.unpack_from('<I',guarded,len(guarded)-4)[0]!=mask:
                raise ValueError('GPU guard or rejection counter differs')
            if actual!=(case/'expected-jobs.bin').read_bytes():raise ValueError('Unique GPU jobs differ')
            expanded=b''.join(actual[index*256:(index+1)*256] for index in indices)
            if expanded!=(case/'reconstructed-stream.bin').read_bytes() or expanded!=(case/'expected-stream.bin').read_bytes():
                raise ValueError('Independent GPU stream reconstruction differs')
            if any(line.startswith(('0:','1:')) for line in (case/'d3d12-messages.log').read_text(encoding='utf-8').splitlines()):
                raise ValueError('D3D12 error retained in messages')
        for key in ('job_bit_differences','stream_bit_differences','guard_differences','debug_errors'):
            if result[key]:raise ValueError('GPU report contains differences')
        if result['software'] or not result['debug_layer'] or result['negative_scenarios']!=4:raise ValueError('GPU execution coverage differs')
        summaries.append(dict(mode=mode,packets=len(chunks),indexed_draws=len(plans),references=len(indices),jobs=len(jobs),
            valid_stream_words=len(indices)*64,continuation_runs=result['continuation_runs'],triangles_in_draw_plan=triangles))
    for identity in load(ROOT/'artifacts/merged-performance-preserved-identities-20261112.json'):
        verify(ROOT/identity['path'],identity['sha256'])
    verify(ROOT/'artifacts/merged-performance-avx2-20261112/DSIgnitionProbe.exe','e4bf623556276c2be3f16296965d3e221f548c8c74dce76ca0c1628fb84f315f')
    run_states=[]
    for folder in (args.cpu.parent,args.gpu.parent):
        for path in sorted((folder/'runs').glob('*/result.json')):
            item=load(path)
            if item['exit_code'] or item['selected_source_changed_during_command'] or item['tracked_source_changed_during_command']:
                raise ValueError('Research run failed or sources drifted')
            run_states.append(dict(bundle=folder.name,label=item['label'],host_idle_screen=item['host']['idle_screen']))
        identity=load(folder/'candidate/identity.json')
        for item in identity['files'].values():
            if item:verify(ROOT/item['frozen'],item['sha256'])
    report=dict(state='native_batch_and_continuation_differential_passed',cpu_results=cpu['results'],gpu_modes=summaries,
        verified_hashes=verified,independent_remap_checks=True,continued_first_value_and_triangle_plan_checked=True,
        gpu_dispatches_verified=20,gpu_negative_dispatches=16,source_drift=False,research_runs=run_states,
        renderer_gpu_path_enabled=False,synchronization_proven=False,performance_validated=False,goal_complete=False,
        limitations=['Offline captures are from different game scenes/frames and are not one actual frame batch.',
            'Real capture dataset contains fresh runs only; continuation is verified with a separate changing-source oracle.',
            'Renderer command-list integration, existing continuation admission, fallback, and fenced resource lifetimes remain required.',
            'Existing CPU rendering already deduplicates vertices; logical job reduction is not an A/B speedup.'])
    with args.out.open('x',encoding='utf-8') as f:json.dump(report,f,indent=2);f.write('\n')
    print(json.dumps(dict(verified_hashes=verified,modes=summaries,performance_validated=False)))

if __name__=='__main__':main()
