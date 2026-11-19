"""Rehash actual-game compute integration evidence without accepting diagnostic FPS."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'artifacts/performance-research'

def load(p: Path):return json.loads(p.read_text(encoding='utf-8-sig'))
def digest(p: Path):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    verified=0;hashes={}
    def verify(path: Path,sha: str):
        nonlocal verified
        if digest(path)!=sha:raise ValueError('Evidence identity changed: '+str(path))
        hashes[str(path.resolve().relative_to(ROOT))]=sha;verified+=1
    def record(path: Path):verify(path,digest(path))
    def execution(bundle: str,label: str):
        directory=BASE/bundle/'runs'/label;r=load(directory/'result.json')
        if r['exit_code'] or r['selected_source_changed_during_command'] or r['tracked_source_changed_during_command']:
            raise ValueError('Failed command or source drift: '+bundle+'/'+label)
        for item in r['logs'].values():verify(ROOT/item['path'],item['sha256'])
        for item in r['source_after']['selected_files'].values():verify(ROOT/item['file'],item['sha256'])
        record(directory/'result.json');record(directory/'command.json');return r
    builds=[]
    for i in range(1,5):
        directory=ROOT/'artifacts'/('vertex-compute-game-avx2-20261113'+('' if i==1 else '-r'+str(i)))
        m=load(directory/'manifest.json');isa=load(directory/'cpu-isa-audit.json')
        if not m['research_vertex_compute'] or m['build_options']['PORT_RSX_VERTEX_COMPUTE'] not in ('ON','True','1'):
            raise ValueError('Research flag absent')
        verify(directory/'DSIgnitionProbe.exe',m['executable_sha256']);verify(directory/'DSIgnitionProbe.pdb',m['pdb_sha256'])
        if isa['avx512_candidate_count'] or isa['executable_sha256']!=m['executable_sha256']:raise ValueError('ISA identity failed')
        label='isolated-build' if i==1 else 'incremental-build';bundle='vertex-compute-game-build-20261113-0'+str(i)
        run=execution(bundle,label)
        for row in load(BASE/bundle/'candidate/identity.json')['files'].values():
            if row:verify(ROOT/row['frozen'],row['sha256'])
        if i==4:
            for file,sha in m['selected_source_sha256'].items():verify(directory/'source'/file,sha);verify(ROOT/file,sha)
            record(directory/'rsx_vertex_compute_shader.h')
        record(directory/'manifest.json');record(directory/'cpu-isa-audit.json');record(directory/'CMakeCache.txt')
        builds.append(dict(revision=i,executable_sha256=m['executable_sha256'],decoded_instructions=isa['decoded_instructions'],
            avx512_candidates=0,host_idle_screen=run['host']['idle_screen']))
    identity=load(ROOT/'artifacts/vertex-compute-game-avx2-20261113/native-source-identity.json')
    for row in identity.values():verify(ROOT/row['frozen'],row['sha256']);verify(ROOT/row['matching_frozen_reference'],row['sha256'])
    safety=BASE/'vertex-snapshot-copy-20261113-01/oracle';safe=load(safety/'report.json')
    for file,sha in safe['sha256'].items():verify(safety/file,sha)
    for file in ('rsx_vertex_snapshot_copy.c','rsx_vertex_snapshot_copy.h'):
        verify(ROOT/'tools/ps3recomp/libs/video'/file,digest(safety/file))
    if safe['result']['valid_copies']!=4096 or safe['result']['negative_checks']!=10 or safe['result']['vectored_faults'] or \
        not safe['result']['guard_preserved'] or not safe['result']['reserved_stays_uncommitted']:raise ValueError('Copy safety coverage differs')
    execution('vertex-snapshot-copy-20261113-01','safety')
    rows=[];aggregate={key:0 for key in ('checks','checked_jobs','graphics_gpu','graphics_cpu','vb_switches','takeovers','frame_fallbacks')}
    for bundle,case,mode in (('vertex-compute-game-hc-20261113-05','HardwareCrack','Validate'),
        ('vertex-compute-game-tr-20261113-01','TraceRoute','Validate'),('vertex-compute-game-so-20261113-01','SystemOverride','Validate'),
        ('vertex-compute-game-so-fallback-20261113-01','SystemOverride','FrameFallback')):
        folder=BASE/bundle/'cohort/session';r=load(folder/'report.json');session=load(folder/'session.json')
        if not r['gameplay_acceptance'] or r['mode']!=mode or r['case']!=case or r['dimensions']!=[3840,2160] or float(r['speed_control'])!=1:
            raise ValueError('Gameplay cohort incomplete or wrong configuration')
        if r['executable_sha256']!=builds[-1]['executable_sha256']:raise ValueError('Cohort did not use latest frozen EXE')
        if session['flags'].get('D3D12_DBG')!='1' or session['flags'].get('D3D12_IQ')!='1' or \
            session['flags'].get('RSX_VERTEX_COMPUTE_COPY_MODE')!='readprocess':raise ValueError('Diagnostic environment differs')
        for file,entry in r['files'].items():verify(folder/file,entry['sha256'])
        stderr=folder/'session-files'/Path(session['stderr']).name;text=stderr.read_text(encoding='utf-8-sig',errors='replace')
        if re.search(r'\[VTX-COMPUTE-ERROR\]|\[D3D12-IQ\]\[sev=[01] ',text):raise ValueError('GPU or D3D12 error')
        bmp_files=list((folder/'captures').rglob('backbuffer.bmp'))
        if not bmp_files:raise ValueError('Missing actual native-size render capture')
        for bmp in bmp_files:
            with bmp.open('rb') as f:header=f.read(26)
            if header[:2]!=b'BM' or struct.unpack_from('<i',header,18)[0]!=3840 or abs(struct.unpack_from('<i',header,22)[0])!=2160:
                raise ValueError('Backbuffer bitmap dimensions differ from native 4K')
        stats=[{k:int(v) for k,v in re.findall(r'(\w+)=(\d+)',line)} for line in re.findall(r'\[VTX-COMPUTE-STATS\] (.*)',text)]
        if stats!=r['stats'] or not stats:raise ValueError('Counters do not match raw log')
        last=stats[-1]
        if mode=='Validate':
            if not last['checks'] or not last['checked_jobs'] or not last['graphics_gpu'] or not last['graphics_cpu'] or not last['vb_switches']:
                raise ValueError('Actual mixed graphics and comparison did not execute')
        elif last['dispatches'] or last['graphics_gpu'] or not last['frame_fallbacks'] or not last['graphics_cpu']:
            raise ValueError('Whole-frame CPU fallback did not execute')
        measurement=load(folder/'measurement/report.json')
        if measurement.get('guest_memory_writes') or not measurement['measurement']['count']>=5:raise ValueError('Invalid native measurement scope')
        if case=='TraceRoute':
            if not measurement['running_motion_verified_before_measurement'] or not measurement['pause_verified_before_sampling'] or not measurement['pause_verified_after_measurement']:
                raise ValueError('TR native motion/pause checks missing')
        elif measurement['profile_before_sha256']!=measurement['profile_after_sha256']:
            raise ValueError('HC/SO private checkpoint changed during measurement')
        # Preserve identities of every unique profile's auxiliary captures,
        # memory observations, layout and raw samplers outside measurement/.
        for source in (ROOT/'artifacts').glob(r['profile']+'*'):
            if source.is_file():record(source)
            elif source.is_dir():
                for file in source.rglob('*'):
                    if file.is_file():record(file)
        record(folder/'report.json');record(folder/'session.json')
        run=execution(bundle,'gameplay')
        for key in aggregate:aggregate[key]+=last[key]
        rows.append(dict(case=case,mode=mode,profile=r['profile'],stats=last,outcome=measurement['outcome'],
            measurement_begin=measurement['measurement']['begin'],measurement_end=measurement['measurement']['end'],
            archive=str(folder.relative_to(ROOT)),host_idle_screen=run['host']['idle_screen']))
    if not rows[0]['stats']['takeovers']:raise ValueError('No real continued-run takeover evidence')
    failures=[]
    for i in range(1,5):
        folder=BASE/('vertex-compute-game-hc-20261113-0'+str(i));r=load(folder/'runs/gameplay/result.json')
        if not r['exit_code']:raise ValueError('Retained incomplete trial was misclassified')
        record(folder/'runs/gameplay/result.json');record(folder/'runs/gameplay/stderr.log')
        if i>1:
            archive=load(folder/'partial-session/report.json')
            if archive['gameplay_acceptance']:raise ValueError('Incomplete trial was accepted')
            for file,entry in archive['files'].items():verify(folder/'partial-session'/file,entry['sha256'])
            record(folder/'partial-session/report.json')
        failures.append(dict(bundle=folder.name,state=r['state']))
    for item in load(ROOT/'artifacts/merged-performance-preserved-identities-20261112.json'):verify(ROOT/item['path'],item['sha256'])
    verify(ROOT/'artifacts/merged-performance-avx2-20261112/DSIgnitionProbe.exe','e4bf623556276c2be3f16296965d3e221f548c8c74dce76ca0c1628fb84f315f')
    off=BASE/'vertex-compute-default-off-20261113-01/build-check';o=load(off/'report.json')
    if o['vertex_compute_option']!='OFF' or not o['executable_unchanged']:raise ValueError('Default-off build check failed')
    verify(Path(o['frozen_library']),o['runtime_library_sha256'])
    for row in o['objects'].values():verify(Path(row['frozen']),row['sha256'])
    record(off/'report.json');record(off/'CMakeCache-after.txt')
    for label in ('runtime-off','recorder-regression','preview-guard'):execution('vertex-compute-default-off-20261113-01',label)
    qa=BASE/'vertex-compute-game-qa-20261113'
    for name in ('actual-gameplay-montage.jpg','sources.json','qa.json'):record(qa/name)
    summary=dict(state='default_off_actual_renderer_diagnostic_integration_passed',builds=builds,cohorts=rows,
        aggregate_last_logged_lower_bounds=aggregate,snapshot_copy_safety=safe['result'],retained_incomplete_trials=failures,
        default_off_runtime_library_sha256=o['runtime_library_sha256'],ordinary_preview_rejection_checked=True,
        visual_sanity_check=load(qa/'qa.json'),
        verified_hashes=verified,sha256=hashes,performance_validated=False,unique_game_frames_proven=False,goal_complete=False,
        limitations=['Diagnostic mode computes CPU shadows, poisons and reads back full GPU capacity; these FPS are not performance results.',
            'Counters are last emitted lower bounds; an owned process is stopped after its cohort and final pending submissions may not be collected.',
            'This is a short gameplay/motion/pause regression, not full-flow, audio or visual-equivalence acceptance.',
            'Concurrent guest-write ownership remains a caller contract; host-side snapshot and fence ownership are checked separately.',
            'Whole-frame fallback is forced; natural slot-busy/Signal failure/device loss are not fault-injected in actual gameplay.'])
    with a.out.open('x',encoding='utf-8') as f:json.dump(summary,f,indent=2);f.write('\n')
    print(json.dumps(dict(verified_hashes=verified,cohorts=len(rows),lower_bounds=aggregate,performance_validated=False)))
if __name__=='__main__':main()
