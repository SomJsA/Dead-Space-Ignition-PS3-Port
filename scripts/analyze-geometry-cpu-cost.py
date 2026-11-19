"""Screen identical captured geometry work; never report these as game FPS."""
import argparse
from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
import statistics


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def stats(values):
    values=sorted(values)
    assert values
    def pct(p):
        at=(len(values)-1)*p
        low=math.floor(at)
        return values[low]+(values[min(low+1,len(values)-1)]-values[low])*(at-low)
    return dict(count=len(values),mean=statistics.mean(values),minimum=values[0],
                p50=pct(.5),p90=pct(.9),p99=pct(.99),maximum=values[-1])


def analyze(manifest_path):
    manifest=read(manifest_path)
    assert manifest['complete'] and len(manifest['trials'])==manifest['pairs']*2
    experiment=manifest.get('experiment','shufb-host-order')
    assert experiment in ('shufb-host-order','leaf-rz-hoist')
    define={'shufb-host-order':'/DSPU_SHUFB_HOST_ORDER=1','leaf-rz-hoist':'/DDSIGN_GEOMETRY_RZ_HOIST=1'}[experiment]
    compile_commands={}
    for label,build in manifest['builds'].items():
        assert sha(build['executable'])==build['sha256'], 'Replay executable changed'
        report=build['report']
        assert report['cpu_target']=='avx2' and report['scoped_float_rz']
        assert report['geometry_mode']==4
        if experiment=='shufb-host-order':
            assert report['shufb_host_order']==(label=='candidate') and not report.get('leaf_rz_hoist',False)
        else:
            assert report['leaf_rz_hoist']==(label=='candidate') and report['generation']['rz_leaf_prototype']
        args=read(Path(build['directory'])/'compile-command.json')
        assert args.count(define)==(label=='candidate'), 'Experiment switch differs from build report'
        compile_commands[label]=[a for a in args if not a.lower().startswith(('/fo','/fe')) and a!=define]
    assert compile_commands['reference']==compile_commands['candidate'], 'Unexpected compiler differences'
    reports=[manifest['builds'][name]['report'] for name in ('reference','candidate')]
    assert reports[0]['hashes']==reports[1]['hashes'] and reports[0]['helper_sha256']==reports[1]['helper_sha256']
    if experiment=='leaf-rz-hoist':
        assert reports[0]['shufb_host_order']==reports[1]['shufb_host_order']
        assert reports[0]['generation']['generated_sha256']==reports[1]['generation']['generated_sha256']
    trials=[]
    for item in manifest['trials']:
        cost=read(item['cost'])
        native=read(item['native'])
        assert cost['rounds']==manifest['rounds']==len(cost['samples'])
        assert cost['host_trampoline_matches_reference'] and not cost['cycles_converted_to_time']
        assert not cost['restore_and_verify_inside_job_interval'] and cost['counter_call_overhead_in_cycles']
        assert not any(native[k] for k in ['register_byte_differences','local_store_byte_differences',
            'control_field_differences','additional_case_byte_differences','external_channels_allowed'])
        assert native['scoped_float_rz']==1 and native['host_float_state_restored']==1
        cycles=[s['cycles'] for s in cost['samples']]
        wall=[s['wall_ticks']*1e6/cost['qpc_frequency'] for s in cost['samples']]
        assert min(cycles)>0 and min(wall)>0 and len(cost['empty_interval_cycles'])==64
        before,after=item['host_before'],item['host_after']
        total=(after['system_kernel_100ns']+after['system_user_100ns']-
               before['system_kernel_100ns']-before['system_user_100ns'])
        idle=after['system_idle_100ns']-before['system_idle_100ns']
        background=100*(total-idle-item['child_total_cpu_ms']*1e4)/total if total>0 else None
        empty=stats(cost['empty_interval_cycles'])
        cycle_stats=stats(cycles)
        trials.append(dict(pair=item['pair'],label=item['label'],
            executable_sha256=item['executable_sha256'],cost=item['cost'],cost_sha256=sha(item['cost']),
            native=item['native'],native_sha256=sha(item['native']),
            job_cycles=cycle_stats,job_wall_microseconds=stats(wall),
            empty_counter_interval_cycles=empty,
            empty_to_job_cycle_median_ratio=empty['p50']/cycle_stats['p50'],
            whole_loop_cpu_ms_including_restore_verify=cost['whole_loop_thread_cpu_100ns']/1e4,
            whole_process_run_background_cpu_estimate_percent=background))
    grouped=defaultdict(list)
    for trial in trials:
        grouped[trial['pair']].append(trial)
    assert sorted(grouped)==list(range(manifest['pairs']))
    pairs=[]
    for pair,group in sorted(grouped.items()):
        by_label={t['label']:t for t in group}
        assert len(group)==2 and set(by_label)=={'reference','candidate'}
        baseline,candidate=by_label['reference'],by_label['candidate']
        pairs.append(dict(pair=pair,order=[t['label'] for t in group],
            reference_cycles_p50=baseline['job_cycles']['p50'],candidate_cycles_p50=candidate['job_cycles']['p50'],
            cycle_median_change_percent=(candidate['job_cycles']['p50']/baseline['job_cycles']['p50']-1)*100,
            wall_median_change_percent=(candidate['job_wall_microseconds']['p50']/baseline['job_wall_microseconds']['p50']-1)*100,
            reference_background_estimate=baseline['whole_process_run_background_cpu_estimate_percent'],
            candidate_background_estimate=candidate['whole_process_run_background_cpu_estimate_percent']))
    return dict(kind='Fixed native HC8770 work CPU screening; not gameplay FPS',experiment=experiment,
        manifest=str(Path(manifest_path).resolve()),manifest_sha256=sha(manifest_path),
        verified_job_repetitions=len(trials)*manifest['rounds'],pairs=pairs,trials=trials,
        paired_cycle_median_changes=stats([p['cycle_median_change_percent'] for p in pairs]),
        pairs_with_lower_candidate_cycle_median=sum(p['cycle_median_change_percent']<0 for p in pairs),
        limits=['One existing HC geometry capture and one selected path; not the full SPURS job, a whole game, or TR/SO.',
            'Restore and full-state comparison occur outside each sampled job interval; whole-loop CPU includes them.',
            'Counter calls are included in raw cycle samples; empty-interval overhead is reported without subtraction.',
            'CPU cycles are never converted to elapsed time. Clock implementation/frequency, core placement, cache contention and counter granularity still affect results.',
            'Whole-process before/after host snapshots are coarse context, not proof of equal background load.',
            'Every verified sample and pair is retained, including outliers. No frame cap, renderer, GPU, Present or actual gameplay FPS is measured.'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest',type=Path)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    result=analyze(args.manifest)
    args.out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:result[k] for k in ['verified_job_repetitions','pairs_with_lower_candidate_cycle_median','paired_cycle_median_changes']}))
