"""Verify owned CPU fallback outputs, frozen references, native symbols and research provenance."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'artifacts/performance-research'

def load(path: Path):return json.loads(path.read_text(encoding='utf-8-sig'))
def digest(path: Path) -> str:
    h=hashlib.sha256()
    with path.open('rb') as f:
        for data in iter(lambda:f.read(1024*1024),b''):h.update(data)
    return h.hexdigest()
def text(path: Path) -> str:
    data=path.read_bytes()
    return data.decode('utf-16' if data.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig')
def words(path: Path,width: int):
    data=path.read_bytes()
    if len(data)%(width*4):raise ValueError('Invalid word record size')
    return list(struct.iter_unpack('<'+'I'*width,data))

def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    cpu=BASE/'vertex-materialize-cpu-20261113-01/oracle'
    replay=BASE/'vertex-materialize-replay-20261113-02/oracle'
    c_report,r_report=load(cpu/'report.json'),load(replay/'report.json')
    verified=0
    def verify(path: Path,expected: str):
        nonlocal verified
        if digest(path)!=expected:raise ValueError('Artifact changed: '+str(path))
        verified+=1
    for directory,report in ((cpu,c_report),(replay,r_report)):
        for name,sha in report['sha256'].items():verify(directory/name,sha)
        for name in ('rsx_vertex_decode.c','rsx_vertex_decode.h'):
            verify(ROOT/'tools/ps3recomp/libs/video'/name,digest(directory/name))
    identity=load(cpu/'format-input-identity.json');format_root=Path(identity['source_oracle'])
    for name,sha in identity['sha256'].items():verify(format_root/name,sha)
    verify(cpu/'format-actual.bin',digest(cpu/'cpu-expected.bin'))
    if len(c_report['results'])!=2 or {r['nofreq'] for r in c_report['results']}!={False,True}:raise ValueError('CPU mode coverage incomplete')
    for r in c_report['results']:
        if r['bit_differences'] or r['packet_vertices']!=r['materialized_stream_vertices'] or r['recovery_runs']!=8 or r['preflight_rejections']<9:
            raise ValueError('CPU fallback differential/recovery coverage incomplete')
        for flag in ('live_vm_disabled','caller_fenv_preserved','guards_passed','late_failure_destinations_unchanged'):
            if not r[flag]:raise ValueError('CPU fallback check failed: '+flag)
    if sum(r['format_cases'] for r in c_report['results'])!=657409:raise ValueError('Frozen exhaustive format coverage differs')
    undefined=text(cpu/'decoder-undefined-symbols.log')
    if re.search(r'vm_base|cellGcm|rsx_fetch|feget|feset|fenv',undefined):raise ValueError('Unexpected live state dependency')
    inputs=load(replay/'input-identity.json');gpu=Path(inputs['source'])
    for name,sha in inputs['sha256'].items():verify(gpu/name,sha)
    mode_rows=[];expected_ranges=0
    for mode in ('normal','nofreq','runs','real'):
        old=gpu/mode;new=replay/'replay'/mode
        vertex_bytes=(new/'cpu-vertices.bin').read_bytes();indices=[v[0] for v in words(new/'cpu-indices.bin',1)]
        keys=[v[0] for v in words(new/'cpu-keys.bin',1)];jobs=words(old/'valid/input-2.bin',2)
        packets=(old/'valid/input-0.bin').read_bytes();raw=(old/'valid/input-1.bin').read_bytes()
        plans=words(old/'draw-plan.bin',4)
        if vertex_bytes!=(old/'valid/gpu-actual.bin').read_bytes() or len(vertex_bytes)!=len(jobs)*256 or len(keys)!=len(jobs):
            raise ValueError('Materialized VB differs from frozen hardware GPU')
        if indices!=[v[0] for v in words(old/'remapped-indices.bin',1)]:raise ValueError('Materialized IB differs')
        for slot,(packet,ordinal) in enumerate(jobs):
            magic,version,count,mask,size,rounding,index_offset,base=struct.unpack_from('<8I',packets,packet*800)
            if magic!=0x31505652 or ordinal>=count:raise ValueError('Invalid frozen key source')
            if keys[slot]!=struct.unpack_from('<I',raw,base+index_offset+ordinal*4)[0]:raise ValueError('Original key reconstruction differs')
        if any(index>=len(jobs) for index in indices):raise ValueError('Materialized index out of range')
        expanded=b''.join(vertex_bytes[index*256:(index+1)*256] for index in indices)
        if expanded!=(old/'original-cpu-stream.bin').read_bytes() or expanded!=(new/'cpu-reconstructed-stream.bin').read_bytes():
            raise ValueError('Three-way reconstructed stream differs')
        expected_ranges+=len(plans)+1
        mode_rows.append(dict(mode=mode,references=len(indices),jobs=len(jobs),draw_ranges=len(plans),words=len(indices)*64))
    r=r_report['result']
    if not r_report['input_unchanged'] or r['bit_differences'] or r['mode_count']!=4 or r['materialized_ranges']!=expected_ranges or r['fenv_checks']!=expected_ranges:
        raise ValueError('Replay accounting/fenv proof incomplete')
    if r['index_references']!=sum(row['references'] for row in mode_rows) or not r['guards_passed'] or not r['original_cpu_and_gpu_equal']:
        raise ValueError('Replay totals or guards differ')
    run_evidence=[]
    for folder in (cpu.parent,replay.parent):
        for path in (folder/'runs').glob('*/result.json'):
            item=load(path)
            if item['exit_code'] or item['selected_source_changed_during_command'] or item['tracked_source_changed_during_command']:
                raise ValueError('Successful run has a failure or source drift')
            run_evidence.append(dict(bundle=folder.name,label=item['label'],host_idle_screen=item['host']['idle_screen']))
        for entry in load(folder/'candidate/identity.json')['files'].values():
            if entry:verify(ROOT/entry['frozen'],entry['sha256'])
    failure=BASE/'vertex-materialize-replay-20261113-01'
    if load(failure/'runs/compile-and-replay/result.json')['exit_code']==0 or load(failure/'decision.json')['state']!='build_harness_failed':
        raise ValueError('Initial harness failure was not preserved accurately')
    for entry in load(ROOT/'artifacts/merged-performance-preserved-identities-20261112.json'):
        verify(ROOT/entry['path'],entry['sha256'])
    verify(ROOT/'artifacts/merged-performance-avx2-20261112/DSIgnitionProbe.exe','e4bf623556276c2be3f16296965d3e221f548c8c74dce76ca0c1628fb84f315f')
    report=dict(state='owned_cpu_decode_and_takeover_oracles_passed',verified_hashes=verified,cpu_results=c_report['results'],
        frozen_gpu_replay=mode_rows,materialized_ranges=expected_ranges,
        caller_fenv_checks=sum(row['fenv_checks'] for row in c_report['results'])+expected_ranges,
        synthetic_takeover_runs=sum(row['recovery_runs'] for row in c_report['results']),
        live_vm_symbol_dependencies=False,research_runs=run_evidence,
        renderer_gpu_path_enabled=False,renderer_takeover_connected=False,synchronization_proven=False,performance_validated=False,goal_complete=False,
        limitations=['CPU takeover is a standalone simulation of original cache seeding and continued fetch, not a live renderer test.',
            'Hardware GPU results are frozen prior evidence; this phase replays them without another GPU dispatch.',
            'Runtime command-list integration, resource/fence lifecycle, actual fallback publication and 4K A/B remain required.'])
    with args.out.open('x',encoding='utf-8') as f:json.dump(report,f,indent=2);f.write('\n')
    print(json.dumps(dict(verified_hashes=verified,fenv_checks=report['caller_fenv_checks'],takeover_runs=report['synthetic_takeover_runs'],replay_modes=mode_rows,performance_validated=False)))

if __name__=='__main__':main()
