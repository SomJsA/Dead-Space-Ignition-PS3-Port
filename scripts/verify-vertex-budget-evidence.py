"""Independently verify frozen r6 budget scheduling and actual game evidence."""
import argparse
import hashlib
import json
import re
import shutil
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
    a=argparse.ArgumentParser();a.add_argument('--out',type=Path,required=True);a.add_argument('--supplement',type=Path,required=True);args=a.parse_args()
    args.out=args.out.resolve();args.supplement=args.supplement.resolve()
    if args.out.exists() or args.supplement.exists():raise ValueError('Existing evidence is preserved')
    args.supplement.relative_to(ROOT/'artifacts')
    hashes={}
    def verify(p,sha):
        p=p.resolve();key=str(p.relative_to(ROOT))
        if digest(p)!=sha:raise ValueError('Hash mismatch: '+key)
        hashes[key]=sha
    def record(p):verify(p,digest(p))
    def execution(bundle,label):
        folder=BASE/bundle/'runs'/label;r=load(folder/'result.json')
        if r['exit_code'] or r['interrupted'] or r['selected_source_changed_during_command'] or r['tracked_source_changed_during_command']:
            raise ValueError('Execution was not a stable passing command: '+str(folder))
        for name,entry in r['logs'].items():verify(folder/name,entry['sha256'])
        record(folder/'result.json');record(folder/'command.json')
        return r['host']['idle_screen']
    def oracle(folder):
        r=load(folder/'report.json')
        for file,sha in r['sha256'].items():verify(folder/file,sha)
        record(folder/'report.json');return r

    b=BASE/'vertex-budget-preflight-20261113-02'
    budget=oracle(b/'oracle-fixed')['result']
    if budget['trials']!=8192 or budget['skipped_begin_and_rewind']<1000 or budget['late_rejections']<1000 or budget['continuations']<2000:
        raise ValueError('Incomplete independent budget differential')
    for key in ('frozen_r5_differential','prefix_and_guards_identical','early_rejection_entire_storage_unchanged'):
        if budget[key] is not True:raise ValueError(key)
    execution(b.name,'differential-fixed');execution(b.name,'planned-oracle')
    planned=oracle(b/'planned-oracle')['results']
    if [r['nofreq'] for r in planned]!=[False,True] or sum(r['vertices'] for r in planned)!=267802:
        raise ValueError('Planned corpus modes/count changed')
    for r in planned:
        if r['bit_differences'] or r['zero_callback_rejections']<7 or not r['packet_and_raw_byte_identical'] or not r['batch_byte_identical']:
            raise ValueError('Planned packet regression')
    failure=b/'runs/differential'
    failed=load(failure/'result.json')
    if not failed['exit_code'] or 'undefined symbol: vm_base' not in (failure/'stdout.log').read_text(encoding='utf-8-sig'):
        raise ValueError('Expected initial fixture link failure was not preserved')
    for f in failure.iterdir():
        if f.is_file():record(f)

    frozen=ROOT/'artifacts/vertex-compute-game-avx2-20261113-r6';m=load(frozen/'manifest.json')
    verify(frozen/'DSIgnitionProbe.exe',m['executable_sha256']);verify(frozen/'DSIgnitionProbe.pdb',m['pdb_sha256'])
    for name,sha in m['selected_source_sha256'].items():verify(frozen/'source'/name,sha);verify(ROOT/name,sha)
    for name in ('manifest.json','CMakeCache.txt','cpu-isa-audit.json','rsx_vertex_compute_shader.h'):record(frozen/name)
    isa=load(frozen/'cpu-isa-audit.json')
    if isa['avx512_candidate_count'] or isa['decoded_instructions']<13000000:raise ValueError('ISA audit incomplete')
    old=ROOT/'artifacts/vertex-compute-game-avx2-20261113-r5'
    if digest(old/'rsx_vertex_compute_shader.h')!=digest(frozen/'rsx_vertex_compute_shader.h'):raise ValueError('Unexpected shader change')
    verify(b/'oracle-fixed/frozen-r5-batch.c',load(old/'manifest.json')['selected_source_sha256']['tools/ps3recomp/libs/video/rsx_vertex_batch.c'])
    execution('vertex-compute-game-build-20261113-06','incremental-build')
    rows=[]
    cases=[('hc','HardwareCrack','Validate',60),('tr','TraceRoute','Validate',60),('so','SystemOverride','Validate',60),
        ('so-fallback','SystemOverride','FrameFallback',60),('hc-runtime','HardwareCrack','Runtime',120)]
    for short,case,mode,fps in cases:
        bundle='vertex-budget-game-'+short+'-20261113-01';folder=BASE/bundle/'cohort/session';r=load(folder/'report.json')
        request=load(folder.parent/'request.json');session=load(folder/'session.json')
        if r['executable_sha256']!=m['executable_sha256'] or r['case']!=case or r['mode']!=mode or not r['gameplay_acceptance']:
            raise ValueError('Wrong cohort identity')
        if r['dimensions']!=[3840,2160] or float(r['speed_control'])!=1 or not r['debug_device'] or r['performance_validated'] or r['unique_game_frames_proven']:
            raise ValueError('Game evidence constraints changed')
        if request['max_fps']!=fps or request['prepare_mode']!='planned' or request['diagnostic']!=(mode!='Runtime'):
            raise ValueError('Unexpected cohort controls')
        for name,entry in r['files'].items():verify(folder/name,entry['sha256'])
        record(folder/'report.json');record(folder/'session.json');record(folder.parent/'request.json')
        native=load(folder/'measurement/report.json')
        if native['guest_memory_writes']:raise ValueError('Native checks wrote guest memory')
        if case=='TraceRoute':
            if not all(native[k] for k in ('running_motion_verified_before_measurement','pause_verified_before_sampling','pause_verified_after_measurement')):
                raise ValueError('Native TR motion/pause acceptance absent')
        elif native['profile_before_sha256']!=native['profile_after_sha256'] or 'verified' not in native['outcome'].lower():
            raise ValueError('Native motion/pause/private save acceptance absent')
        measured=folder/'measurement-inputs'/Path(native['measurement']['path']).name
        p=load(measured)
        if p['session']['executable_sha256']!=m['executable_sha256'] or p['seconds']!=10 or p['count']<5:
            raise ValueError('Raw bounded native samples are absent')
        for name in native['cpu_timeline']['thread_reports']:
            if not (folder/'measurement-inputs'/Path(name).name).is_file():raise ValueError('CPU report not frozen')
        for entry in native['cpu_timeline']['sampling']['threads']:
            if not (folder/'measurement-inputs'/Path(entry['timeline_file']).name).is_file():raise ValueError('CPU timeline not frozen')
        text=(folder/'session-files'/Path(session['stderr']).name).read_text(encoding='utf-8-sig',errors='replace')
        if '[VTX-COMPUTE-ERROR]' in text or re.search(r'\[D3D12-IQ\]\[sev=[01] ',text):raise ValueError('GPU/debug error')
        for tag,key in (('STATS','stats'),('ADMISSION','admission')):
            actual=[{k:int(v) for k,v in re.findall(r'(\w+)=(\d+)',s)} for s in re.findall(r'\[VTX-COMPUTE-'+tag+r'\] (.*)',text)]
            if actual!=r[key] or not actual:raise ValueError('Archived '+key+' differs from raw logs')
        bitmaps=list((folder/'captures').rglob('backbuffer.bmp'))
        if not bitmaps:raise ValueError('Native backbuffer absent')
        for file in bitmaps:
            with file.open('rb') as f:header=f.read(26)
            if header[:2]!=b'BM' or struct.unpack_from('<i',header,18)[0]!=3840 or abs(struct.unpack_from('<i',header,22)[0])!=2160:
                raise ValueError('Wrong actual native bitmap dimensions')
        parsed=[{k:float(v) if k.endswith('_ms') else int(v) for k,v in re.findall(r'(\w+)=([0-9.]+)',s)}
            for s in re.findall(r'\[VTX-COMPUTE-RUN\] (.*)',text)]
        if parsed!=r['run_profiles'] or not parsed:raise ValueError('Run profile archive differs')
        run=parsed[-1];stats=r['stats'][-1];admission=r['admission'][-1];profile=r['profiles'][-1]
        if run['avoided_table_clear_bytes']!=run['preflight_rejects']*262144:raise ValueError('Avoided clear arithmetic')
        if profile['snapshot_ms']+profile['append_ms']+run['setup_ms']+run['takeover_ms']>run['upload_ms']+1:
            raise ValueError('Whole upload timer omits a recorded child stage')
        if run['preflight_rejects']>stats['batch_rejects'] or admission['legacy_packets'] or admission['staged_arena_bytes'] or admission['intermediate_copy_bytes'] or admission['capture_failures']:
            raise ValueError('Budget/direct capture invariants failed')
        if mode=='Runtime':
            if stats['checks'] or stats['checked_jobs'] or not stats['graphics_gpu'] or r['vertex_diagnostic']:
                raise ValueError('Runtime still has full vertex diagnostics or no actual graphics')
        elif mode=='FrameFallback':
            if stats['dispatches'] or not stats['frame_fallbacks'] or not stats['graphics_cpu']:raise ValueError('Frame fallback absent')
        elif not stats['checks'] or not stats['checked_jobs'] or not stats['graphics_gpu']:raise ValueError('Diagnostic shader/graphics not executed')
        rows.append(dict(case=case,mode=mode,cap=fps,profile=r['profile'],stats=stats,admission=admission,run_profile=run,
            whole_session_profile=profile,host_idle_screen=execution(bundle,'gameplay'),archive=str(folder.relative_to(ROOT))))

    off=BASE/'vertex-budget-default-off-20261113-01/build-check';o=load(off/'report.json')
    if o['vertex_compute_option']!='OFF' or not o['executable_unchanged']:raise ValueError('Default-off check changed the game')
    verify(Path(o['frozen_library']),o['runtime_library_sha256'])
    for entry in o['objects'].values():verify(Path(entry['frozen']),entry['sha256'])
    record(off/'report.json');record(off/'CMakeCache-after.txt')
    for label in ('runtime-off','recorder-regression','syntax-and-diff','syntax-final','preview-guard'):execution('vertex-budget-default-off-20261113-01',label)
    identities=ROOT/'artifacts/merged-performance-preserved-identities-20261112.json';record(identities)
    for entry in load(identities):verify(ROOT/entry['path'],entry['sha256'])
    verify(ROOT/'artifacts/merged-performance-avx2-20261112/DSIgnitionProbe.exe','e4bf623556276c2be3f16296965d3e221f548c8c74dce76ca0c1628fb84f315f')
    for cwd in (ROOT,ROOT/'tools/ps3recomp'):
        if subprocess.check_output(['git','diff','--cached','--name-only'],cwd=cwd).strip():raise ValueError('Unexpected staged edits')

    # Older Runtime archive predated complete measurement input copying. Freeze
    # its surviving inputs now; retain the original archive/report unchanged.
    prior=BASE/'vertex-planned-game-hc-runtime-20261113-01/cohort/session';r5=load(prior/'report.json')
    if r5['executable_sha256']!=load(old/'manifest.json')['executable_sha256'] or r5['vertex_diagnostic'] or not r5['gameplay_acceptance']:
        raise ValueError('Prior runtime identity failed')
    for name,entry in r5['files'].items():verify(prior/name,entry['sha256'])
    execution('vertex-planned-game-hc-runtime-20261113-01','gameplay');record(prior/'report.json');record(prior/'session.json')
    r5_inputs=sorted((ROOT/'artifacts').glob(r5['profile']+'-measurement-*'))
    if len(r5_inputs)<20:raise ValueError('Prior Runtime measurement inputs missing')
    args.supplement.mkdir(parents=True)
    for source in r5_inputs:
        if source.is_file():
            target=args.supplement/source.name;shutil.copyfile(source,target);verify(target,digest(source))
    prior_evidence=ROOT/'docs/performance/120hz-research/vertex-planned-append-20261113.json';record(prior_evidence)
    result=dict(state='r6_exact_budget_preflight_and_actual_gameplay_passed',verified_hashes=len(hashes),sha256=hashes,
        executable_sha256=m['executable_sha256'],isa=isa,budget_differential=budget,planned_cpu=planned,cohorts=rows,
        prior_r5_evidence=str(prior_evidence.relative_to(ROOT)),prior_r5_runtime_supplement=str(args.supplement.relative_to(ROOT)),
        default_off_runtime_library_sha256=o['runtime_library_sha256'],performance_validated=False,unique_game_frames_proven=False,goal_complete=False,
        limitations=['No controlled A/B, stable host, foreground scanout or unique game frame proof.',
            'Counters and summed timers are whole-session lower bounds, including boot/layout/pause; boot may use 4x.',
            'avoided_table_clear_bytes is analytic eliminated work relative to the old independent rejection schedule, not measured bandwidth or FPS.',
            'upload_ms excludes initialization but includes snapshot/setup/append/takeover; takeover_ms includes its rewind_ms portion. Do not add nested timers twice.',
            'Runtime disables full VB readback but retains D3D12 debug device, profiling and hidden presentation.',
            'Raw source coalescing is estimated separately, not implemented by r5 or r6.'])
    with args.out.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps(dict(state=result['state'],verified_hashes=len(hashes),cohorts=len(rows),hc_run=rows[0]['run_profile'],performance_validated=False)))

if __name__=='__main__':main()
