"""Verify planned packet capture, legacy equivalence and frozen r5 game regressions."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
ROOT=Path(__file__).resolve().parents[1];BASE=ROOT/'artifacts/performance-research'

def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True);args=parser.parse_args()
    hashes={};verified=0
    def verify(p,sha):
        nonlocal verified
        if digest(p)!=sha:raise ValueError('Artifact identity changed: '+str(p))
        hashes[str(p.resolve().relative_to(ROOT))]=sha;verified+=1
    def record(p):verify(p,digest(p))
    def execution(bundle,label):
        folder=BASE/bundle/'runs'/label;r=load(folder/'result.json')
        if r['exit_code'] or r['selected_source_changed_during_command'] or r['tracked_source_changed_during_command']:raise ValueError('Failed command/source drift')
        for entry in r['logs'].values():verify(ROOT/entry['path'],entry['sha256'])
        for entry in r['source_after']['selected_files'].values():verify(ROOT/entry['file'],entry['sha256'])
        record(folder/'result.json');record(folder/'command.json');return r['host']['idle_screen']
    unit=BASE/'vertex-planned-append-20261113-01';reports={}
    for name,label in (('oracle','differential'),('legacy-cpu','legacy-cpu'),('legacy-gpu','legacy-gpu')):
        folder=unit/name;r=load(folder/'report.json');reports[name]=r
        for file,sha in r['sha256'].items():verify(folder/file,sha)
        execution(unit.name,label);record(folder/'report.json')
    for r in reports['oracle']['results']:
        if r['bit_differences'] or r['accepted']<2000 or r['vertices']<100000 or r['zero_callback_rejections']<7 or r['late_capture_rejections']<1:
            raise ValueError('Planned oracle coverage differs')
        for flag in ('packet_and_raw_byte_identical','batch_byte_identical','continuation_256_checked','failure_hash_and_counts_preserved','guards_passed'):
            if not r[flag]:raise ValueError('Planned check failed: '+flag)
    if {r['nofreq'] for r in reports['oracle']['results']}!={False,True}:raise ValueError('Frequency coverage missing')
    for r in reports['legacy-cpu']['results']:
        if r['bit_differences'] or r['rejections']<36 or not r['tail_rewind_prefix_and_rejections_checked']:raise ValueError('Legacy batch regression failed')
    if len(reports['legacy-gpu']['results'])!=4:raise ValueError('Hardware regression modes missing')
    for r in reports['legacy-gpu']['results']:
        if r['job_bit_differences'] or r['stream_bit_differences'] or r['guard_differences'] or r['debug_errors'] or r['software'] or r['negative_scenarios']!=4:
            raise ValueError('Hardware regression failed')
    build=ROOT/'artifacts/vertex-compute-game-avx2-20261113-r5';m=load(build/'manifest.json');isa=load(build/'cpu-isa-audit.json')
    verify(build/'DSIgnitionProbe.exe',m['executable_sha256']);verify(build/'DSIgnitionProbe.pdb',m['pdb_sha256'])
    if not m['research_vertex_compute'] or isa['executable_sha256']!=m['executable_sha256'] or isa['avx512_candidate_count']:raise ValueError('Build identity/ISA failed')
    for file,sha in m['selected_source_sha256'].items():verify(ROOT/file,sha);verify(build/'source'/file,sha)
    for file in ('rsx_vertex_packet.c','rsx_vertex_packet.h','rsx_vertex_batch.c','rsx_vertex_batch.h'):
        verify(ROOT/'tools/ps3recomp/libs/video'/file,digest(unit/'oracle'/file))
    verify(build/'rsx_vertex_compute_shader.h',digest(ROOT/'artifacts/vertex-compute-game-avx2-20261113-r4/rsx_vertex_compute_shader.h'))
    for file in ('manifest.json','cpu-isa-audit.json','CMakeCache.txt'):record(build/file)
    execution('vertex-compute-game-build-20261113-05','incremental-build')
    rows=[]
    for name,case,mode,prepare in (('hc','HardwareCrack','Validate','planned'),('tr','TraceRoute','Validate','planned'),
        ('so','SystemOverride','Validate','planned'),('so-fallback','SystemOverride','FrameFallback','planned'),('hc-legacy','HardwareCrack','Validate','legacy')):
        bundle='vertex-planned-game-'+name+'-20261113-01';folder=BASE/bundle/'cohort/session';r=load(folder/'report.json');s=load(folder/'session.json')
        if not r['gameplay_acceptance'] or r['mode']!=mode or r['case']!=case or r['dimensions']!=[3840,2160] or float(r['speed_control'])!=1:
            raise ValueError('Gameplay not accepted or wrong configuration')
        if r['executable_sha256']!=m['executable_sha256'] or s['flags'].get('RSX_VERTEX_COMPUTE_PREPARE_MODE')!=prepare or \
            s['flags'].get('D3D12_DBG')!='1' or s['flags'].get('D3D12_IQ')!='1':raise ValueError('Gameplay binary/environment differs')
        for file,entry in r['files'].items():verify(folder/file,entry['sha256'])
        text=(folder/'session-files'/Path(s['stderr']).name).read_text(encoding='utf-8-sig',errors='replace')
        if re.search(r'\[VTX-COMPUTE-ERROR\]|\[D3D12-IQ\]\[sev=[01] ',text):raise ValueError('Native compute/debug error')
        parsed=[{k:int(v) for k,v in re.findall(r'(\w+)=(\d+)',line)} for line in re.findall(r'\[VTX-COMPUTE-ADMISSION\] (.*)',text)]
        if parsed!=r['admission'] or not parsed:raise ValueError('Admission counters do not match raw logs')
        last=r['stats'][-1];admission=parsed[-1]
        if prepare=='planned':
            if not admission['planned_packets'] or admission['legacy_packets'] or admission['staged_arena_bytes'] or admission['intermediate_copy_bytes']:
                raise ValueError('Planned capture unexpectedly staged data')
        elif admission['planned_packets'] or not admission['legacy_packets'] or not admission['staged_arena_bytes'] or not admission['intermediate_copy_bytes']:
            raise ValueError('Legacy preparation control did not execute')
        if mode=='Validate':
            if not last['checks'] or not last['checked_jobs'] or not last['graphics_gpu'] or not last['graphics_cpu'] or not last['vb_switches']:raise ValueError('Mixed graphics/VB comparison missing')
        elif last['dispatches'] or last['graphics_gpu'] or not last['frame_fallbacks'] or not last['graphics_cpu']:raise ValueError('Forced CPU fallback missing')
        if name=='hc' and (not admission['omitted_payload_bytes'] or not admission['reject_raw'] or not last['takeovers']):raise ValueError('HC capacity preflight was not exercised')
        bmp=list((folder/'captures').rglob('backbuffer.bmp'))
        if not bmp:raise ValueError('Native render capture missing')
        for file in bmp:
            with file.open('rb') as f:header=f.read(26)
            if header[:2]!=b'BM' or struct.unpack_from('<i',header,18)[0]!=3840 or abs(struct.unpack_from('<i',header,22)[0])!=2160:raise ValueError('Wrong native bitmap dimensions')
        measurement=load(folder/'measurement/report.json')
        if measurement.get('guest_memory_writes') or measurement['measurement']['count']<5:raise ValueError('Native measurement scope differs')
        if case=='TraceRoute':
            if not measurement['running_motion_verified_before_measurement'] or not measurement['pause_verified_before_sampling'] or not measurement['pause_verified_after_measurement']:raise ValueError('TR motion/pause incomplete')
        elif measurement['profile_before_sha256']!=measurement['profile_after_sha256']:raise ValueError('Private save changed during measurement')
        for entry in (ROOT/'artifacts').glob(r['profile']+'*'):
            for file in ([entry] if entry.is_file() else entry.rglob('*')):
                if file.is_file():record(file)
        record(folder/'report.json');record(folder/'session.json');host=execution(bundle,'gameplay')
        rows.append(dict(case=case,mode=mode,prepare=prepare,profile=r['profile'],stats=last,admission=admission,
            host_idle_screen=host,outcome=measurement['outcome'],archive=str(folder.relative_to(ROOT))))
    overlap=ROOT/'docs/performance/120hz-research/vertex-source-overlap-20261113.json';estimate=load(overlap)
    for file,sha in estimate['metadata_sha256'].items():verify(ROOT/file,sha)
    record(overlap);execution('vertex-source-overlap-20261113-01','analyze')
    off=BASE/'vertex-planned-default-off-20261113-01/build-check';o=load(off/'report.json')
    if o['vertex_compute_option']!='OFF' or not o['executable_unchanged']:raise ValueError('Default-off build changed the game')
    verify(Path(o['frozen_library']),o['runtime_library_sha256'])
    for entry in o['objects'].values():verify(Path(entry['frozen']),entry['sha256'])
    record(off/'report.json');record(off/'CMakeCache-after.txt')
    for label in ('runtime-off','recorder-regression','preview-guard'):execution('vertex-planned-default-off-20261113-01',label)
    qa=BASE/'vertex-planned-game-qa-20261113'
    for name in ('planned-gameplay-montage.jpg','sources.json','qa.json'):record(qa/name)
    for entry in load(ROOT/'artifacts/merged-performance-preserved-identities-20261112.json'):verify(ROOT/entry['path'],entry['sha256'])
    verify(ROOT/'artifacts/merged-performance-avx2-20261112/DSIgnitionProbe.exe','e4bf623556276c2be3f16296965d3e221f548c8c74dce76ca0c1628fb84f315f')
    result=dict(state='planned_direct_capture_and_actual_r5_gameplay_passed',verified_hashes=verified,sha256=hashes,
        executable_sha256=m['executable_sha256'],isa=isa,planned_cpu_results=reports['oracle']['results'],
        legacy_gpu_results=reports['legacy-gpu']['results'],cohorts=rows,overlap_estimate=estimate['cases'],
        default_off_runtime_library_sha256=o['runtime_library_sha256'],visual_sanity=load(qa/'qa.json'),
        raw_layout_byte_identical=True,shader_unchanged=True,performance_validated=False,goal_complete=False,
        limitations=['Diagnostic overhead and failed/insufficient host screens preclude an FPS conclusion.',
            'Admission/graphics counters cover the full session, including boot, layout and pause; they are last-logged lower bounds, not unique game frames.',
            'Omitted payload bytes describe GPU preparation avoided on budget rejection; ordinary CPU fallback still fetches its vertices.',
            'Snapshot and append timings have different stage boundaries in planned and legacy modes; compare their sum only with the same controlled workload.',
            'Overlap numbers are a 24-capture estimate; no shared raw layout is implemented in r5.'])
    with args.out.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps(dict(verified_hashes=verified,cohorts=len(rows),raw_layout_byte_identical=True,
        hc_admission=rows[0]['admission'],performance_validated=False)))
if __name__=='__main__':main()
