"""Recheck frozen r18, native oracle provenance and all three game regressions."""
import argparse
from collections import Counter
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import subprocess

ROOT=Path(__file__).resolve().parents[1];ART=ROOT/'artifacts';BASE=ART/'performance-research'


def load(path):return json.loads(path.read_text(encoding='utf-8-sig'))


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def imported(name,path):
    spec=importlib.util.spec_from_file_location(name,path);module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module);return module


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    if args.out.exists():raise ValueError('Existing selective vertex proof preserved')
    hashes={};hosts={}

    def verify(path,expected=None):
        actual=sha(path)
        if expected is not None:assert actual==expected,'Hash differs: '+str(path)
        hashes[str(path.resolve().relative_to(ROOT))]=actual

    def tree(folder):
        assert folder.is_dir(),str(folder)
        for path in folder.rglob('*'):
            if path.is_file():verify(path)

    executions=[('selective-vertex-oracle-20261113-01','native',0),
                ('selective-vertex-oracle-20261113-01','native-frozen-headers',1),
                ('selective-vertex-oracle-20261113-01','native-shared-header-attestation',0),
                ('selective-vertex-r18-build-20261113-01','build',0)]
    executions += [('selective-vertex-game-20261113-01',case,0) for case in ('hc','tr','so')]
    executions += [('selective-vertex-integration-20261113-01',case,0) for case in ('guards','off','pdb','stacks')]
    executions += [('selective-vertex-evidence-20261113-01','verify',1)]
    executions += [('selective-vertex-evidence-20261113-01','verify-actual-ssse3-flag',1)]
    for bundle,label,status in executions:
        folder=BASE/bundle/'runs'/label;result=load(folder/'result.json')
        assert result['exit_code']==status and not result['interrupted']
        assert not result['selected_source_changed_during_command'] and not result['tracked_source_changed_during_command']
        for name,entry in result['logs'].items():verify(folder/name,entry['sha256'])
        verify(folder/'command.json');verify(folder/'result.json');tree(folder/'source-before');tree(folder/'source-after')
        hosts[bundle+'/'+label]=result['host']['idle_screen']
    frozen=ART/'vertex-compute-game-avx2-20261113-r18';m=load(frozen/'manifest.json');tree(frozen)
    verify(frozen/'DSIgnitionProbe.exe','278273432a7cd45f82fa04bc96ba632ddbc1795738af3b892f9bd879ffb66443')
    verify(frozen/'DSIgnitionProbe.pdb','002442519045ed4b445670ea8c40e861e9a6bc7259ac9d1e5e4e287889d50b1c')
    for relative,digest in m['selected_source_sha256'].items():verify(frozen/'source'/relative,digest);verify(ROOT/relative,digest)
    assert m['research_vertex_fetch_simd'] and m['build_options']['PORT_RSX_VERTEX_SIMD']=='True'
    assert m['research_fifo_kick_wait'] and m['research_fifo_submit_scope'] and m['research_geometry_rz_hoist']
    previous=load(ART/'vertex-compute-game-avx2-20261113-r17/manifest.json')
    differences={k:(v,m['build_options'].get(k)) for k,v in previous['build_options'].items() if v!=m['build_options'].get(k)}
    assert differences=={'PORT_RSX_VERTEX_SIMD':('False','True')}
    assert m['generated_geometry_rz_sha256']==previous['generated_geometry_rz_sha256']
    for relative,digest in m['generated_geometry_rz_sha256'].items():verify(frozen/'generated_geometry_leaf_rz'/relative,digest)
    isa=load(frozen/'cpu-isa-audit.json');assert isa['executable_sha256']==m['executable_sha256'] and isa['avx512_candidate_count']==0
    assert isa['decoded_instructions']==13398015
    verify(frozen/'vertex-simd-compile-command.json',m['vertex_simd_compile_command_sha256'])
    command=load(frozen/'vertex-simd-compile-command.json')['command']
    assert command.count('-DRSX_VERTEX_FETCH_SIMD=1')==1 and '-mssse3' in command.split()
    verify(frozen/'observer-compile-commands.json',m['title_clock_compile_commands_sha256'])
    assert load(frozen/'observer-compile-commands.json')['instrumented_units']==5
    native=ART/'selective-vertex-native-build-20261113-01';tree(native);objects=load(native/'report.json')
    assert objects['executable_sha256']==m['executable_sha256'] and len(objects['objects'])==5
    for obj in objects['objects']:verify(native/(obj['source']+'.obj'),obj['object_sha256'])
    old_objects={r['source']:r['object_sha256'] for r in load(ART/'fifo-kick-native-build-20261113-01/report.json')['objects']}
    assert {r['source'] for r in objects['objects'] if r['object_sha256']!=old_objects[r['source']]}=={'rsx_d3d12_backend.c'}
    fetch=ART/'selective-vertex-fetch-object-20261113-01';tree(fetch);obj=load(fetch/'report.json')
    assert obj['executable_sha256']==m['executable_sha256'] and obj['packed_shuffle_instructions']==5 and not obj['hardware_half_conversion']
    verify(fetch/'rsx_vertex_fetch.c.obj',obj['fetch_object_sha256'])
    stage=ROOT/'port/ds-ignition'/('probe-freeze-'+m['name']);identity=load(stage/'frozen-build.json')
    verify(stage/'frozen-build.json')
    for relative,digest in identity['stage_files'].items():verify(stage/relative,digest)
    for name in ('selective-vertex-oracle-20261113-01','selective-vertex-oracle-20261113-02','selective-vertex-oracle-20261113-03',
                 'selective-vertex-build-guards-20261113-01','selective-vertex-synthetic-launch-guard-20261113-01',
                 'selective-vertex-off-20261113-01','selective-vertex-pre-render-stacks-20261113-01'):tree(ART/name)
    assert (ART/'selective-vertex-oracle-20261113-01/provenance-note.json').is_file()
    oracle=load(ART/'selective-vertex-oracle-20261113-03/report.json');totals=Counter()
    for mode in oracle['modes']:
        result=mode['result'];assert result['candidate_modes']==2 and result['mxcsr_environments']==16 and result['legacy_alias_counterexample']
        for key in ('full_state_cases','dense_cases','alias_cases','masked_vertex_cases','protected_cases','destination_protected_cases'):totals[key]+=result[key]
        if mode['label']=='typed-debug':assert mode['typed_debug_distinct_messages']==4
    assert totals==dict(full_state_cases=263168,dense_cases=16777792,alias_cases=27984,masked_vertex_cases=11472,
                        protected_cases=576,destination_protected_cases=576)
    verify(ROOT/'tools/ps3recomp/libs/video/rsx_vertex_fetch.c',oracle['candidate_source_sha256'])
    verify(ROOT/'tools/ps3recomp/libs/video/rsx_vertex_simd.h',oracle['candidate_header_sha256'])
    shared=oracle['shared_headers'];assert sum(e['pdb_checksum_present'] for e in shared.values())==1
    off=load(ART/'selective-vertex-off-20261113-01/report.json');assert off['macro_absent']
    assert off['records'][0]['preprocessed_sha256']==off['records'][1]['preprocessed_sha256']
    assert load(ART/'selective-vertex-build-guards-20261113-01/report.json')['no_game_launched']
    games=[]
    dependency_sha='3408eb7b84cbaecc75e724567a1419bde4fe834d43c2e71c49ab22a91cc153d8'
    verify(ROOT/'scripts/analyze-flip-wait-latency.py',dependency_sha)
    verify(BASE/'fifo-submit-analyzer-20261113-01/runs/verify/source-before/files/scripts/analyze-flip-wait-latency.py',dependency_sha)
    for case,expected,observed in (('hc',453,453),('tr',593,593),('so',604,593)):
        cohort=ART/('selective-vertex-'+case+'-20261113-01');tree(cohort)
        request=load(cohort/'request.json');session=load(cohort/'session/session.json')
        accepted=load(cohort/'session/report.json');native=load(cohort/'session/measurement/report.json')
        assert accepted['gameplay_acceptance'] and accepted['dimensions']==[3840,2160] and accepted['speed_control']=='1'
        assert request['vertex_simd']=='1' and request['spu_float_rz']=='1' and request['max_fps']==120
        assert session['executable_sha256']==m['executable_sha256'] and session['pdb_sha256']==m['pdb_sha256']
        assert session['flags']['D3D12_VERTEX_SIMD']=='1' and session['flags']['GCM_FIFO_KICK']=='1'
        assert session['flags']['VP_NOFREQ'] is None and session['flags']['VTX_TYPEDBG'] is None
        runtime=cohort/'session/session-files'/Path(session['stderr']).name
        assert '[VP-FETCH] startup_requested=1 actual=1' in runtime.read_text(encoding='utf-8',errors='replace').splitlines()
        assert not native['guest_memory_writes']
        if case!='tr':assert native['profile_before_sha256']==native['profile_after_sha256']
        files=load(BASE/'selective-vertex-game-20261113-01/runs'/case/'command.json')['source_before']['selected_files']
        basic=imported('basic_'+case,ROOT/files['scripts\\analyze-frame-lineage.py']['file'])
        measurement=cohort/'session/measurement-inputs'/Path(native['measurement']['path']).name
        replay=basic.analyze(cohort/'frame-lineage.jsonl',request['frame_lineage_run_id'],session['pid'],measurement,cohort/'session/measurement/report.json')
        assert replay==load(cohort/'frame-lineage-analysis.json')
        marker=imported('marker_'+case,ROOT/files['scripts\\analyze-flip-marker-lineage.py']['file'])
        markers=marker.analyze(cohort/'frame-lineage.jsonl',True,replay['measurement_window'])
        assert markers==load(cohort/'flip-marker-analysis.json')
        # Per-game snapshot omitted scope's adjacent latency import. Keep those
        # archives intact; bind the current import tree to frozen source hashes,
        # and bind the unchanged latency dependency to the previous archive.
        for name in ('analyze-frame-lineage.py','analyze-fifo-submit-scope.py'):
            verify(ROOT/'scripts'/name,sha(ROOT/files['scripts\\'+name]['file']))
        scope_module=imported('scope_'+case,ROOT/'scripts/analyze-fifo-submit-scope.py')
        scope=scope_module.analyze(cohort/'frame-lineage.jsonl',markers['selected_marker_records'])
        assert scope==load(cohort/'fifo-submit-analysis.json') and scope['matched_selected_requests']==expected
        assert scope['selected_ready_values_observed']==observed and scope['all_selected_qpc_ordered']
        games.append(dict(case=case,requests=expected,ready_values_observed=observed,
                          consuming_put_advanced=scope['consuming_put_advanced_records'],seconds=replay['measurement_window']['seconds']))
    hot=load(ART/'selective-vertex-pre-render-stacks-20261113-01/report.json')
    assert hot['executable_sha256']==m['executable_sha256'] and hot['pdb_sha256']==m['pdb_sha256']
    assert (hot['native_tid'],hot['window_snapshots'],hot['pre_render_snapshots'])==(6648,631,365)
    leaf={r['function']:r['snapshots'] for r in hot['pre_render_leaf']}
    assert leaf['rsx_vertex_half_simd']==8 and leaf['rsx_vertex_float_simd']==6 and leaf['rsx_fetch_attrib']==160
    cohort=ART/'selective-vertex-hc-20261113-01';scope=load(cohort/'fifo-submit-analysis.json')
    with (cohort/'frame-lineage.jsonl').open('rb') as f:next(f);events=[json.loads(line) for line in f]
    intervals=[(events[r['processing_origin']-1]['qpc'],events[r['first_nonempty_batch']-1]['qpc']) for r in scope['records'] if r['first_nonempty_batch']]
    request=load(cohort/'request.json');sampler=cohort/'session/measurement-inputs'/(request['profile']+'-measurement-thread-6648.json')
    sample=load(sampler)['sampling'];verify(sampler,hot['sampler_sha256'])
    timeline=sampler.parent/Path(sample['timeline_file']).name;verify(timeline,hot['timeline_sha256'])
    counts=Counter();window=hot['measurement_window']
    with timeline.open(encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            tick=int(row['timestamp_ticks'])
            if window['start_qpc']<=tick<window['end_qpc']:
                counts['window']+=1
                if any(a<=tick<b for a,b in intervals):counts['pre']+=1
    assert counts==dict(window=631,pre=365)
    pdb=BASE/'selective-vertex-integration-20261113-01/runs/pdb/stdout.log';verify(pdb,hot['pdb_dump_sha256'])
    checksums={}
    for line in pdb.read_text(encoding='utf-8',errors='replace').splitlines():
        match=re.fullmatch(r'- \(MD5: ([0-9A-F]{32})\) (.+)',line)
        if match:checksums[match[2].replace('\\','/').lower()]=match[1].lower()
    for name in ('rsx_vertex_fetch.c','rsx_vertex_simd.h','rsx_d3d12_backend.c'):
        path=ROOT/'tools/ps3recomp/libs/video'/name
        assert checksums[str(path).replace('\\','/').lower()]==hashlib.md5(path.read_bytes()).hexdigest()
    for row in hot['source_lines']:
        if 'source_sha256' in row:verify(Path(row['file']),row['source_sha256'])
    for entry in load(ART/'merged-performance-preserved-identities-20261112.json'):verify(ROOT/entry['path'],entry['sha256'])
    verify(ART/'merged-performance-avx2-20261112/DSIgnitionProbe.exe','e4bf623556276c2be3f16296965d3e221f548c8c74dce76ca0c1628fb84f315f')
    verify(ART/'vertex-compute-game-avx2-20261113-r17/DSIgnitionProbe.exe',previous['executable_sha256'])
    verify(ART/'vertex-compute-game-avx2-20261113-r17/DSIgnitionProbe.pdb',previous['pdb_sha256'])
    policy=load(BASE/'quota-reset-policy-20261113.json');assert policy['authorization_closed'] and policy['automatic_redemptions']==0
    for relative in ('scripts/verify-selective-vertex-simd.py','docs/performance/120hz-research/SELECTIVE_VERTEX_SIMD.md','HANDOFF.md','ACTIVE_WORK.md'):verify(ROOT/relative)
    for directory in (ROOT,ROOT/'tools/ps3recomp'):assert subprocess.run(['git','diff','--cached','--quiet'],cwd=directory).returncode==0
    report=dict(state='r18_selective_vertex_simd_correctness_passed_performance_pending',verified_hashes=len(hashes),sha256=hashes,
                executions=len(executions),host_idle_screens=hosts,oracle_case_totals=dict(totals),candidate_modes_per_case=2,
                games=games,actual_simd_leaf_snapshots=dict(half=8,float=6),default_off_preprocessed_bytes_identical=True,
                preserved_failed_metadata_attempt=True,first_oracle_provenance_note_preserved=True,
                performance_validated=False,unique_game_frames_proven=False,goal_complete=False,
                limitations=['All game host screens failed; no valid speed A/B or unique game-frame result.',
                             'HC stack capture max suspension 1.8996ms; samples are not CPU percentages.',
                             'r17 reference source frozen; only formats shared header has old PDB checksum; missing checksums are not matches.',
                             'Default-OFF isolated research candidate; ordinary preview and releases remain preserved.'])
    with args.out.open('x') as f:json.dump(report,f,indent=2)
    print(json.dumps({k:report[k] for k in ('state','verified_hashes','executions','goal_complete')}))


if __name__=='__main__':main()
