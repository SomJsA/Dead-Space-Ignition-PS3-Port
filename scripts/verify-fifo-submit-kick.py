"""Verify the isolated wake candidate, all actual regressions and refined PUT evidence."""
import argparse
from collections import Counter
import csv
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import statistics
import subprocess

ROOT=Path(__file__).resolve().parents[1];ART=ROOT/'artifacts';BASE=ART/'performance-research'


def load(path):return json.loads(path.read_text(encoding='utf-8-sig'))


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def imported(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    result=importlib.util.module_from_spec(spec);spec.loader.exec_module(result);return result


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    if args.out.exists():raise ValueError('Existing submit/kick proof preserved')
    hashes,hosts={},{}

    def verify(path,expected=None):
        actual=sha(path)
        if expected is not None and actual!=expected:raise ValueError('Hash differs: '+str(path))
        hashes[str(path.resolve().relative_to(ROOT))]=actual

    def tree(folder):
        for path in folder.rglob('*'):
            if path.is_file():verify(path)

    executions=[('fifo-submit-r16-build-20261113-01','build',0),('fifo-kick-r17-build-20261113-01','build',0),
        ('fifo-kick-oracle-20261113-01','native',0),('fifo-submit-gcm-oracle-20261113-01','native',0),
        ('fifo-submit-observer-oracle-20261113-01','native',0),('fifo-submit-analyzer-20261113-01','verify',0),
        ('fifo-submit-analyzer-20261113-01','multi-pass',0),('fifo-submit-path-audit-20261113-01','r16-pdb',0),
        ('fifo-submit-analyzer-20261113-01','unobserved-put',0),('fifo-submit-kick-evidence-20261113-01','verify',1),
        ('fifo-submit-path-audit-20261113-01','r17-pdb',0),('fifo-submit-path-audit-20261113-01','audit',0),
        ('fifo-submit-off-equivalence-20261113-01','compare',0),('fifo-submit-game-20261113-01','hc',1),
        ('fifo-submit-game-20261113-01','hc-analysis-multipass',0),('fifo-kick-game-20261113-01','hc',0),
        ('fifo-kick-other-games-20261113-01','tr',1),('fifo-kick-other-games-20261113-01','so',0),
        ('fifo-kick-other-games-20261113-01','tr-retry',0),('fifo-pre-render-stacks-20261113-01','symbolize',0),
        ('fifo-kick-integration-20261113-01','codegen',0),('fifo-kick-integration-20261113-01','guards',0),
        ('fifo-kick-integration-20261113-01','preserve-failed-tr',0)]
    for bundle,label,status in executions:
        folder=BASE/bundle/'runs'/label;result=load(folder/'result.json')
        assert result['exit_code']==status and not result['interrupted']
        assert not result['selected_source_changed_during_command'] and not result['tracked_source_changed_during_command']
        for name,entry in result['logs'].items():verify(folder/name,entry['sha256'])
        verify(folder/'command.json');verify(folder/'result.json');tree(folder/'source-before');tree(folder/'source-after')
        hosts[bundle+'/'+label]=result['host']['idle_screen']
    manifests={};objects={}
    for revision,expected,native_name in (
        ('r16','d496335e9ad5b2c3b8c5f41a72ecaa29fe63bf99e2f3f7a669728a2967181f0b','fifo-submit-native-build-20261113-01'),
        ('r17','efc1e3909f42bef47cb57bb09ea95a4b3873b66bbf16f7940747cc43375a2662','fifo-kick-native-build-20261113-01')):
        frozen=ART/('vertex-compute-game-avx2-20261113-'+revision);m=load(frozen/'manifest.json');manifests[revision]=m
        verify(frozen/'manifest.json');verify(frozen/'DSIgnitionProbe.exe',expected);verify(frozen/'DSIgnitionProbe.pdb',m['pdb_sha256'])
        for relative,digest in m['selected_source_sha256'].items():verify(frozen/'source'/relative,digest);verify(ROOT/relative,digest)
        assert m['research_fifo_submit_scope'] and m['research_fifo_kick_wait']==(revision=='r17')
        assert m['generated_geometry_rz_sha256']==load(ART/'vertex-compute-game-avx2-20261113-r10/manifest.json')['generated_geometry_rz_sha256']
        for relative,digest in m['generated_geometry_rz_sha256'].items():verify(frozen/'generated_geometry_leaf_rz'/relative,digest)
        isa=load(frozen/'cpu-isa-audit.json');assert isa['executable_sha256']==expected and isa['avx512_candidate_count']==0
        verify(frozen/'cpu-isa-audit.json');verify(frozen/'observer-compile-commands.json',m['title_clock_compile_commands_sha256'])
        commands=load(frozen/'observer-compile-commands.json');assert commands['instrumented_units']==5
        main_command=commands['commands']['main.cpp'];assert ('-DRSX_FIFO_KICK_WAIT=1' in main_command)==(revision=='r17')
        if revision=='r17':
            verify(frozen/'fifo-kick-compile-command.json',m['fifo_kick_compile_command_sha256'])
            assert load(frozen/'fifo-kick-compile-command.json')['command']==main_command
        native=ART/native_name;tree(native);r=load(native/'report.json');assert r['executable_sha256']==expected
        objects[revision]={entry['source']:entry['object_sha256'] for entry in r['objects']}
        assert len(objects[revision])==5
        for entry in r['objects']:verify(native/(entry['source']+'.obj'),entry['object_sha256'])
        stage=ROOT/'port/ds-ignition'/('probe-freeze-'+m['name']);identity=load(stage/'frozen-build.json')
        verify(stage/'frozen-build.json')
        for relative,digest in identity['stage_files'].items():verify(stage/relative,digest)
    a,b=manifests['r16'],manifests['r17']
    assert {k:(v,b['build_options'].get(k)) for k,v in a['build_options'].items() if v!=b['build_options'].get(k)}=={'PORT_RSX_FIFO_KICK_WAIT':('False','True')}
    assert all(b['selected_source_sha256'][k]==v for k,v in a['selected_source_sha256'].items())
    assert {k for k in objects['r16'] if objects['r16'][k]!=objects['r17'][k]}=={'main.cpp'}
    for name in ('fifo-kick-oracle-20261113-01','fifo-submit-gcm-oracle-20261113-01','fifo-submit-observer-oracle-20261113-01',
        'fifo-submit-analyzer-20261113-01','fifo-submit-analyzer-20261113-02','fifo-submit-analyzer-20261113-03','fifo-submit-path-audit-20261113-01',
        'fifo-submit-off-equivalence-20261113-01','fifo-kick-codegen-20261113-01','fifo-submit-build-guards-20261113-01',
        'fifo-kick-synthetic-launch-guard-20261113-01','fifo-pre-render-stacks-20261113-01'):
        tree(ART/name)
    kick=load(ART/'fifo-kick-oracle-20261113-01/report.json')
    assert len(kick['modes'])==2 and all(r['checks']==9 and r['failed']==0 for r in kick['modes'])
    assert {r['enabled'] for r in kick['modes']}=={False,True}
    for mode in ('0','1'):
        text=(ART/'fifo-kick-oracle-20261113-01'/('mode-'+mode+'.log')).read_text(encoding='utf-8-sig')
        assert sum(line.startswith('[PASS]') for line in text.splitlines())==22
    assert load(ART/'fifo-submit-gcm-oracle-20261113-01/report.json')['checks']==22
    assert load(ART/'fifo-submit-observer-oracle-20261113-01/report.json')['full_context_cases']==64
    synthetic=load(ART/'fifo-submit-analyzer-20261113-03/report.json')
    assert len(synthetic['rejected'])==17 and synthetic['negative_qpc_preserved'] and synthetic['advanced_put_two_passes_preserved']
    assert synthetic['advanced_put_value_not_captured_preserved']
    off=load(ART/'fifo-submit-off-equivalence-20261113-01/report.json')
    assert off['records'][0]['token_sha256']==off['records'][1]['token_sha256']
    assert all(r['tokens']==477313 for r in off['records'])
    codegen=load(ART/'fifo-kick-codegen-20261113-01/report.json')
    assert [len(r['direct_kick_wait_relocations']) for r in codegen['objects']]==[0,1]
    assert load(ART/'fifo-submit-build-guards-20261113-01/report.json')['no_game_launched']
    audit=load(ART/'fifo-submit-path-audit-20261113-01/report.json');assert (audit['original_instructions'],audit['original_assertions'])==(22,13)
    verify(ROOT/'game/work/NPUB30269/EBOOT.ELF',audit['original_eboot_sha256'])
    verify(ART/'fifo-submit-path-audit-20261113-01/func_000E0350.ppc64be.bin',audit['original_bytes_sha256'])
    registration=load(ART/'fifo-submit-path-audit-20261113-01/compiled-registration-freeze.json')
    verify(ART/'fifo-submit-path-audit-20261113-01/compiled-ppu_hle_nids.cpp',registration['sha256'])
    for relative,entry in audit['sources'].items():verify(ROOT/relative,entry['sha256'])
    games=[]
    scope_module=imported('proof_submit_scope',ROOT/'scripts/analyze-fifo-submit-scope.py')
    for name,revision,bundle,label,scope_name,expected_count in (
        ('fifo-submit-hc-20261113-01','r16','fifo-submit-game-20261113-01','hc','fifo-submit-analysis-multipass.json',460),
        ('fifo-kick-hc-20261113-01','r17','fifo-kick-game-20261113-01','hc','fifo-submit-analysis.json',454),
        ('fifo-kick-tr-20261113-02','r17','fifo-kick-other-games-20261113-01','tr-retry','fifo-submit-analysis.json',604),
        ('fifo-kick-so-20261113-01','r17','fifo-kick-other-games-20261113-01','so','fifo-submit-analysis.json',606)):
        cohort=ART/name;tree(cohort);request=load(cohort/'request.json');session=load(cohort/'session/session.json')
        accepted=load(cohort/'session/report.json');native=load(cohort/'session/measurement/report.json')
        assert accepted['gameplay_acceptance'] and accepted['dimensions']==[3840,2160] and accepted['speed_control']=='1'
        assert request['max_fps']==120 and request['spu_float_rz']=='1' and request['fifo_submit_scope']
        assert request['fifo_kick_env']=='1' and session['flags']['GCM_FIFO_KICK']=='1'
        assert session['executable_sha256']==manifests[revision]['executable_sha256']
        assert (session['build_options']['PORT_RSX_FIFO_KICK_WAIT'] in ('ON','True','1'))==(revision=='r17')
        assert not native['guest_memory_writes']
        if request['case']!='TraceRoute':assert native['profile_before_sha256']==native['profile_after_sha256']
        command=load(BASE/bundle/'runs'/label/'command.json');files=command['source_before']['selected_files']
        basic=imported('proof_basic_'+name,ROOT/files['scripts\\analyze-frame-lineage.py']['file'])
        measurement=cohort/'session/measurement-inputs'/Path(native['measurement']['path']).name
        replay=basic.analyze(cohort/'frame-lineage.jsonl',request['frame_lineage_run_id'],session['pid'],measurement,cohort/'session/measurement/report.json')
        assert replay==load(cohort/'frame-lineage-analysis.json')
        marker_module=imported('proof_marker_'+name,ROOT/files['scripts\\analyze-flip-marker-lineage.py']['file'])
        markers=marker_module.analyze(cohort/'frame-lineage.jsonl',True,replay['measurement_window'])
        assert markers==load(cohort/'flip-marker-analysis.json')
        scope=scope_module.analyze(cohort/'frame-lineage.jsonl',markers['selected_marker_records'])
        assert scope==load(cohort/scope_name) and scope['matched_selected_requests']==expected_count
        observed_count=595 if request['case']=='SystemOverride' else expected_count
        assert scope['selected_ready_values_observed']==observed_count and scope['all_selected_qpc_ordered']
        with (cohort/'frame-lineage.jsonl').open('rb') as f:header=json.loads(f.readline());events=[json.loads(line) for line in f]
        for row in scope['records']:
            ready,snapshot,read=(events[row[key]-1] for key in ('ready','snapshot','read'))
            write=events[row['token']-1];observed=events[row['first_equal_snapshot']-1] if row['first_equal_snapshot'] else None
            assert ready['b']==write['a']+20 and ready['c']==((read['c']+20)&0xffffffff)
            assert ready['d']&0xffffffff==write['c'] and ready['d']>>32==snapshot['d']
            assert snapshot['b']==read['d']
            assert math.isclose(row['request_to_ready_ms']+row['ready_to_consuming_snapshot_ms']+row['snapshot_to_read_ms'],row['request_to_read_ms'],abs_tol=1e-9)
            if observed:
                assert observed['d']==snapshot['d'] and observed['b']==ready['c']
                assert math.isclose(row['request_to_ready_ms']+row['ready_to_observed_put_ms']+row['observed_put_to_read_ms'],row['request_to_read_ms'],abs_tol=1e-9)
            else:
                assert snapshot['b']!=ready['c'] and row['processing_origin']==row['snapshot']
                assert 'ready_to_observed_put_ms' not in row and 'observed_put_to_read_ms' not in row
        for key,summary in scope['distributions'].items():
            values=[r[key+'_ms'] for r in scope['records'] if key+'_ms' in r]
            assert math.isclose(statistics.median(values),summary['p50_ms'],abs_tol=1e-9)
            assert math.isclose(statistics.quantiles(values,n=100,method='inclusive')[89],summary['p90_ms'],abs_tol=1e-9)
        games.append(dict(case=request['case'],revision=revision,requests=expected_count,
                          seconds=replay['measurement_window']['seconds'],advanced_consuming_put=scope['consuming_put_advanced_records'],
                          ready_values_observed=observed_count,ready_values_not_captured=expected_count-observed_count))
    failed=ART/'fifo-kick-tr-20261113-01';tree(failed);failure=load(failed/'failed-native-session/report.json')
    assert not failure['game_acceptance'] and failure['last_phase']==0 and failure['last_course']>180
    assert math.isclose(failure['last_sample_gap_seconds'],3.665,abs_tol=.001)
    for relative,entry in failure['files'].items():verify(failed/'failed-native-session'/relative,entry['sha256'])
    hot=load(ART/'fifo-pre-render-stacks-20261113-01/report.json')
    assert hot['native_tid']==21656 and hot['window_snapshots']==642 and hot['pre_render_snapshots']==370
    assert hot['pre_render_leaf'][0]==dict(function='rsx_fetch_attrib',snapshots=192)
    cohort=ART/'fifo-kick-hc-20261113-01';scope=load(cohort/'fifo-submit-analysis.json')
    with (cohort/'frame-lineage.jsonl').open('rb') as f:next(f);events=[json.loads(line) for line in f]
    intervals=[(events[r['processing_origin']-1]['qpc'],events[r['first_nonempty_batch']-1]['qpc']) for r in scope['records'] if r['first_nonempty_batch']]
    request=load(cohort/'request.json');sampler=cohort/'session/measurement-inputs'/(request['profile']+'-measurement-thread-21656.json')
    sample=load(sampler)['sampling'];verify(sampler,hot['sampler_sha256'])
    timeline=sampler.parent/Path(sample['timeline_file']).name;verify(timeline,hot['timeline_sha256'])
    window=hot['measurement_window'];counts=Counter()
    with timeline.open(encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            tick=int(row['timestamp_ticks'])
            if window['start_qpc']<=tick<window['end_qpc']:
                counts['window']+=1
                if any(a<=tick<b for a,b in intervals):counts['pre']+=1
    assert counts==dict(window=642,pre=370)
    for row in hot['source_lines']:
        if 'source_sha256' in row:verify(Path(row['file']),row['source_sha256'])
    for entry in load(ART/'merged-performance-preserved-identities-20261112.json'):verify(ROOT/entry['path'],entry['sha256'])
    for name,digest in (
        ('merged-performance-avx2-20261112','e4bf623556276c2be3f16296965d3e221f548c8c74dce76ca0c1628fb84f315f'),
        ('vertex-compute-game-avx2-20261113-r9','54503b78a094664d40b28a7b9a105629ff6b5d44524ebd1cd0f55ed6c2f46160'),
        ('vertex-compute-game-avx2-20261113-r10','05b88d4ea66a4a63ae618f1815a1919316ec60fcc80ae90400227df5e5e7a6f7'),
        ('vertex-compute-game-avx2-20261113-r15','7c4bbe7324835af86515f07caaeb229a357b9577d62532e2b95ffccc81c5e13e')):
        verify(ART/name/'DSIgnitionProbe.exe',digest)
    policy=load(BASE/'quota-reset-policy-20261113.json');assert policy['authorization_closed'] and policy['automatic_redemptions']==0
    for relative in ('scripts/verify-fifo-submit-kick.py','scripts/analyze-fifo-submit-scope.py','scripts/analyze-fifo-pre-render-stacks.py',
                     'docs/performance/120hz-research/FIFO_SUBMIT_KICK_WAIT.md','HANDOFF.md','ACTIVE_WORK.md'):
        verify(ROOT/relative)
    assert subprocess.run(['git','diff','--cached','--quiet'],cwd=ROOT).returncode==0
    assert subprocess.run(['git','diff','--cached','--quiet'],cwd=ROOT/'tools/ps3recomp').returncode==0
    report=dict(state='r17_fifo_kick_candidate_correctness_passed_performance_pending',verified_hashes=len(hashes),sha256=hashes,
                executions=len(executions),host_idle_screens=hosts,option_differences=['PORT_RSX_FIFO_KICK_WAIT'],
                common_frozen_sources_identical=True,only_main_object_changed=True,games=games,
                failed_tr_prefix_preserved=True,initial_r16_scope_rejection_preserved=True,
                kick_event_checks=18,submit_full_context_cases=64,scope_negative_cases=17,
                pre_render_leaf_target='rsx_fetch_attrib',pre_render_leaf_snapshots=192,
                performance_validated=False,unique_game_frames_proven=False,goal_complete=False,
                limitations=['Host screens failed; HC sampler flags also differ, so these runs are not a speed A/B.',
                             'Wake-event integration is isolated and unpromoted; 60Hz clock and original 1x semantics remain unchanged.',
                             'PUT observation and stack sample identities do not prove unique game updates or GPU completion.'])
    with args.out.open('x') as f:json.dump(report,f,indent=2)
    print(json.dumps({k:report[k] for k in ('state','verified_hashes','executions','goal_complete')}))


if __name__=='__main__':main()
