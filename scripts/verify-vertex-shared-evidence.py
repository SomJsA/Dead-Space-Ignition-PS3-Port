"""Verify r7 shared source layout, real game regressions and r6 stack evidence."""
import argparse
import csv
import hashlib
import json
import re
import struct
import subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/'artifacts/performance-research'
def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for data in iter(lambda:f.read(1024*1024),b''):h.update(data)
    return h.hexdigest()

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--out',required=True,type=Path);a=parser.parse_args();hashes={}
    if a.out.exists():raise ValueError('Existing evidence is preserved')
    def verify(p,sha):
        p=p.resolve();key=str(p.relative_to(ROOT))
        if digest(p)!=sha:raise ValueError('Hash mismatch: '+key)
        hashes[key]=sha
    def record(p):verify(p,digest(p))
    def execution(bundle,label):
        folder=BASE/bundle/'runs'/label;r=load(folder/'result.json')
        if r['exit_code'] or r['interrupted'] or r['selected_source_changed_during_command'] or r['tracked_source_changed_during_command']:
            raise ValueError('Not a stable successful execution: '+str(folder))
        for name,entry in r['logs'].items():verify(folder/name,entry['sha256'])
        record(folder/'result.json');record(folder/'command.json');return r['host']['idle_screen']
    def oracle(folder):
        r=load(folder/'report.json')
        for name,sha in r['sha256'].items():verify(folder/name,sha)
        record(folder/'report.json');return r
    def archive(folder):
        r=load(folder/'report.json')
        for name,entry in r['files'].items():verify(folder/name,entry['sha256'])
        for name in ('report.json','session.json'):record(folder/name)
        return r

    native=BASE/'vertex-shared-plan-20261113-02';cpu={}
    for name in ('cpu-shared','cpu-separate'):
        cpu[name]=oracle(native/name)['results'];execution(native.name,name)
        if [r['nofreq'] for r in cpu[name]]!=[False,True] or sum(r['vertices'] for r in cpu[name])!=267802:raise ValueError('CPU corpus modes/counts differ')
        for r in cpu[name]:
            if r['bit_differences'] or r['zero_callback_rejections']<7 or r['late_capture_rejections']<1 or not r['continuation_256_checked'] or not r['guards_passed'] or not r['failure_hash_and_counts_preserved']:
                raise ValueError('CPU transaction/continuation regression')
            if name=='cpu-shared':
                if not r['shared_layout'] or not r['decoded_stream_identical'] or r['shared_edge_rejections']<10 or not r['shared_callbacks_saved'] or not r['shared_raw_bytes_saved'] or r['packet_and_raw_byte_identical'] or r['batch_byte_identical']:
                    raise ValueError('Shared semantic/raw contract evidence absent')
            elif not r['packet_and_raw_byte_identical'] or not r['batch_byte_identical']:raise ValueError('Separate layout no longer byte-identical')
    gpu=oracle(BASE/'gpu-vertex-shared-20261113-01/oracle')['results'];execution('gpu-vertex-shared-20261113-01','oracle')
    if len(gpu)!=3 or [r['nofreq'] for r in gpu]!=[False,True,False]:raise ValueError('GPU mode coverage differs')
    for i,r in enumerate(gpu):
        if not r['shared_layout'] or r['software'] or not r['debug_layer'] or not r['vendor'] or not r['device'] or r['negative_scenarios']!=4 or r['valid_dispatches']!=1 or any(r[k] for k in ('job_bit_differences','stream_bit_differences','guard_differences','debug_errors')):
            raise ValueError('Hardware shared GPU validation failed')
        if i<2 and (not r['shared_raw_bytes_saved'] or not r['shared_callbacks_saved']):raise ValueError('No actual GPU shared input exercised')
    if gpu[-1]['continuation_runs']!=4 or gpu[-1]['index_references']!=3072 or gpu[-1]['unique_jobs']!=1024:raise ValueError('GPU first-cache continuation coverage differs')

    frozen=ROOT/'artifacts/vertex-compute-game-avx2-20261113-r7';m=load(frozen/'manifest.json')
    old=ROOT/'artifacts/vertex-compute-game-avx2-20261113-r6';old_m=load(old/'manifest.json')
    verify(frozen/'DSIgnitionProbe.exe',m['executable_sha256']);verify(frozen/'DSIgnitionProbe.pdb',m['pdb_sha256'])
    for name,sha in m['selected_source_sha256'].items():verify(ROOT/name,sha);verify(frozen/'source'/name,sha)
    for name in ('manifest.json','CMakeCache.txt','cpu-isa-audit.json','rsx_vertex_compute_shader.h'):record(frozen/name)
    isa=load(frozen/'cpu-isa-audit.json')
    if isa['avx512_candidate_count'] or isa['decoded_instructions']<13000000:raise ValueError('ISA audit missing')
    if digest(frozen/'rsx_vertex_compute_shader.h')!=digest(old/'rsx_vertex_compute_shader.h'):raise ValueError('GPU shader unexpectedly changed')
    packet='source/tools/ps3recomp/libs/video/rsx_vertex_packet.c'
    before=(old/packet).read_text().split('const char* rsx_vertex_packet_status_name')[0]
    after=(frozen/packet).read_text().split('static u32 shared_root')[0]
    if before!=after:raise ValueError('Old builder/planner/capture bodies unexpectedly changed')
    execution('vertex-compute-game-build-20261113-07','incremental-build')

    rows=[]
    cases=[('hc','HardwareCrack','Validate','shared',60),('tr','TraceRoute','Validate','shared',60),
        ('so','SystemOverride','Validate','shared',60),('so-fallback','SystemOverride','FrameFallback','shared',60),
        ('hc-runtime','HardwareCrack','Runtime','shared',120),('hc-planned','HardwareCrack','Validate','planned',60)]
    for short,case,mode,prepare,fps in cases:
        bundle='vertex-shared-game-'+short+'-20261113-01';folder=BASE/bundle/'cohort/session';r=archive(folder)
        request=load(folder.parent/'request.json');session=load(folder/'session.json');record(folder.parent/'request.json')
        if r['executable_sha256']!=m['executable_sha256'] or r['case']!=case or r['mode']!=mode or not r['gameplay_acceptance'] or r['dimensions']!=[3840,2160] or float(r['speed_control'])!=1 or r['performance_validated'] or r['unique_game_frames_proven']:
            raise ValueError('Wrong game identity/scope')
        if request['prepare_mode']!=prepare or request['max_fps']!=fps or not r['debug_device'] or r['vertex_diagnostic']!=(mode!='Runtime'):
            raise ValueError('Wrong renderer controls')
        measurement=load(folder/'measurement/report.json')
        if measurement['guest_memory_writes']:raise ValueError('Native assertions wrote guest memory')
        if case=='TraceRoute':
            if not all(measurement[k] for k in ('running_motion_verified_before_measurement','pause_verified_before_sampling','pause_verified_after_measurement')):raise ValueError('TR motion/pause incomplete')
        elif measurement['profile_before_sha256']!=measurement['profile_after_sha256'] or 'verified' not in measurement['outcome'].lower():raise ValueError('Native scene/private save acceptance absent')
        p=load(folder/'measurement-inputs'/Path(measurement['measurement']['path']).name)
        if p['seconds']!=10 or p['count']<5 or any(float(x['speed'])!=1 for x in p['samples']):raise ValueError('Measured window not 1x')
        for entry in measurement['cpu_timeline']['sampling']['threads']:
            if not (folder/'measurement-inputs'/Path(entry['timeline_file']).name).is_file():raise ValueError('CPU raw input absent')
        bitmaps=list((folder/'captures').rglob('backbuffer.bmp'))
        if not bitmaps:raise ValueError('Native 4K capture absent')
        for path in bitmaps:
            with path.open('rb') as f:h=f.read(26)
            if h[:2]!=b'BM' or struct.unpack_from('<i',h,18)[0]!=3840 or abs(struct.unpack_from('<i',h,22)[0])!=2160:raise ValueError('Wrong native bitmap size')
        text=(folder/'session-files'/Path(session['stderr']).name).read_text(encoding='utf-8-sig',errors='replace')
        if '[VTX-COMPUTE-ERROR]' in text or re.search(r'\[D3D12-IQ\]\[sev=[01] ',text):raise ValueError('GPU/debug error')
        for tag,key in (('STATS','stats'),('ADMISSION','admission'),('SHARING','sharing')):
            actual=[{k:int(v) for k,v in re.findall(r'(\w+)=(\d+)',s)} for s in re.findall(r'\[VTX-COMPUTE-'+tag+r'\] (.*)',text)]
            if actual!=r[key] or not actual:raise ValueError('Raw '+key+' does not match archive')
            for x,y in zip(actual,actual[1:]):
                if any(y[k]<v for k,v in x.items()):raise ValueError('Counters decreased')
        stats=r['stats'][-1];admission=r['admission'][-1];share=r['sharing'][-1]
        if admission['capture_failures'] or admission['staged_arena_bytes'] or admission['intermediate_copy_bytes'] or admission['legacy_packets']:raise ValueError('Capture/staging regression')
        if prepare=='shared':
            if admission['planned_packets'] or not share['packets'] or not share['committed_packets'] or not share['committed_calls_saved'] or not share['committed_payload_bytes_saved'] or share['max_group_bytes']>4*1024*1024:
                raise ValueError('Shared capture not exercised/bounded')
            for prefix in ('candidate','committed'):
                pad=share[prefix+'_raw_bytes_saved']-share[prefix+'_payload_bytes_saved'];calls=share[prefix+'_calls_saved']
                if not 32*calls<=pad<=35*calls:raise ValueError('Saved raw/payload/padding arithmetic differs')
            if share['committed_packets']>share['packets'] or any(share['committed_'+k]>share['candidate_'+k] for k in ('raw_bytes_saved','payload_bytes_saved','calls_saved')):raise ValueError('Commit exceeds planned savings')
        elif any(share.values()) or not admission['planned_packets']:raise ValueError('Separate control accidentally shared sources')
        if mode=='Runtime':
            if stats['checks'] or stats['checked_jobs'] or not stats['graphics_gpu']:raise ValueError('Runtime still diagnostic/no GPU')
        elif mode=='FrameFallback':
            if stats['dispatches'] or stats['graphics_gpu'] or not stats['frame_fallbacks'] or not stats['graphics_cpu']:raise ValueError('Whole-frame CPU fallback absent')
        elif not stats['checks'] or not stats['checked_jobs'] or not stats['graphics_gpu']:raise ValueError('Full VB/graphics checks absent')
        rows.append(dict(case=case,mode=mode,prepare=prepare,cap=fps,profile=r['profile'],stats=stats,admission=admission,sharing=share,
            run_profile=r['run_profiles'][-1],host_idle_screen=execution(bundle,'gameplay'),archive=str(folder.relative_to(ROOT))))
    if not rows[0]['admission']['reject_job'] or not rows[0]['stats']['takeovers']:raise ValueError('HC new job pressure/takeover not exercised')

    stack=BASE/'vertex-runtime-stack-hc-20261113-01';sr=archive(stack/'cohort/session');s=load(stack/'cohort/session/session.json')
    if sr['executable_sha256']!=old_m['executable_sha256'] or sr['vertex_diagnostic']:raise ValueError('Stack source is not non-diagnostic r6')
    verify(old/'DSIgnitionProbe.exe',old_m['executable_sha256']);verify(old/'DSIgnitionProbe.pdb',old_m['pdb_sha256'])
    helper=load(stack/'baseline/identity.json')
    for entry in helper['files'].values():
        if isinstance(entry,dict) and 'frozen' in entry:verify(ROOT/entry['frozen'],entry['sha256'])
    record(stack/'baseline/identity.json')
    for label in ('sampler-self-test','gameplay-stack','symbolize','symbolize-frozen','symbolize-canonical'):execution(stack.name,label)
    for name in ('stacks.json','stacks-frozen.json','stacks-canonical.json'):record(stack/name)
    derived=load(stack/'stacks-canonical.json');prior=load(stack/'stacks.json');hot=[]
    measurement=load(stack/'cohort/session/measurement/report.json')
    p=load(stack/'cohort/session/measurement-inputs'/Path(measurement['measurement']['path']).name);cpu_by_tid={r['tid']:r for r in p['cpu_threads']}
    verify(stack/'cohort/session/measurement-inputs'/Path(derived['measurement']).name,derived['measurement_sha256'])
    for t,old_t in zip(derived['threads'],prior['threads']):
        if t['tid']!=old_t['tid'] or t['gaps']!=old_t['gaps'] or t['leaf_function_counts']!=old_t['leaf_function_counts'] or t['samples_in_window']<100:
            raise ValueError('Frozen-PDB replay changed captured frames or leaves')
        report=load(stack/'cohort/session/measurement-inputs'/Path(t['report']).name);sample=report['sampling']
        if report['session']['stamp']!=s['stamp'] or report['sampling']['pid']!=s['pid'] or report['sampling']['mode']!='snapshot-stack-unwind' or report['sampling']['cpu_time_query_failures'] or report['sampling']['sampler_sha256']!=helper['files']['executable']['sha256']:
            raise ValueError('Stack helper/clock/ownership differs')
        timeline=stack/'cohort/session/measurement-inputs'/Path(sample['timeline_file']).name
        with timeline.open(encoding='utf-8-sig') as f:count=sum(1 for _ in csv.DictReader(f))
        if count!=sample['samples']:raise ValueError('Raw stack timeline count differs')
        hot.append(dict(tid=t['tid'],cpu=cpu_by_tid.get(t['tid']),samples=t['samples_in_window'],max_suspend_ms=t['max_suspend_ms'],leaves=t['leaf_function_counts'][:8]))
    if len(hot)!=4 or not any(t['leaves'][0]['function']=='rsx_vertex_snapshot_copy' for t in hot):raise ValueError('Expected measured copy hotspot not recovered')

    qa=BASE/'vertex-shared-game-qa-20261113-02';visual=load(qa/'qa.json')
    if not visual['visual_checked'] or visual['views']!=1 or visual['pixel_equivalence_proven'] or (qa/visual['image']).stat().st_size!=visual['image_bytes']:
        raise ValueError('Visual sanity scope/size differs')
    for entry in load(qa/'sources.json'):verify(ROOT/entry['source'],entry['sha256'])
    for name in ('qa.json','sources.json',visual['image']):record(qa/name)

    off=BASE/'vertex-shared-default-off-20261113-01/build-check';o=load(off/'report.json')
    if o['vertex_compute_option']!='OFF' or not o['executable_unchanged']:raise ValueError('Default-off check relinked/activated game')
    verify(Path(o['frozen_library']),o['runtime_library_sha256'])
    for entry in o['objects'].values():verify(Path(entry['frozen']),entry['sha256'])
    record(off/'report.json');record(off/'CMakeCache-after.txt')
    for label in ('runtime-off','recorder-regression','source-check','preview-guard'):execution('vertex-shared-default-off-20261113-01',label)
    identities=ROOT/'artifacts/merged-performance-preserved-identities-20261112.json';record(identities)
    for entry in load(identities):verify(ROOT/entry['path'],entry['sha256'])
    verify(ROOT/'artifacts/merged-performance-avx2-20261112/DSIgnitionProbe.exe','e4bf623556276c2be3f16296965d3e221f548c8c74dce76ca0c1628fb84f315f')
    for cwd in (ROOT,ROOT/'tools/ps3recomp'):
        if subprocess.check_output(['git','diff','--cached','--name-only'],cwd=cwd).strip():raise ValueError('Unexpected staging')
    result=dict(state='r7_shared_source_capture_and_actual_gameplay_passed',verified_hashes=len(hashes),sha256=hashes,executable_sha256=m['executable_sha256'],isa=isa,
        cpu=cpu,gpu=gpu,cohorts=rows,r6_stack_hotspots=hot,visual_sanity=visual,old_packet_api_source_unchanged=True,shader_unchanged=True,
        default_off_runtime_library_sha256=o['runtime_library_sha256'],performance_validated=False,unique_game_frames_proven=False,goal_complete=False,
        limitations=['No stable-host controlled A/B, visible scanout, unique game frame or 120 FPS proof.',
            'Sharing counters describe GPU preparation for successful batch appends, including runs later materialized/rewound; not net upload, whole-game bandwidth or FPS.',
            'All aggregate game counters include boot/layout/pause; boot may be 4x. Only measured windows are checked 1x.',
            'Shared children have initialized/addressable padding, not individually zero tails. Separate-plan APIs retain byte-identical layout.',
            'Stack snapshots include waits and brief thread suspension; their counts are not CPU percentages. Inclusive count ties are now deterministic.',
            'Actual-source lifetime/guest synchronization assumptions remain the original synchronous draw contract; no general concurrent guest writer proof.'])
    with a.out.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps(dict(state=result['state'],verified_hashes=len(hashes),cohorts=len(rows),hc_sharing=rows[0]['sharing'],performance_validated=False)))

if __name__=='__main__':main()
