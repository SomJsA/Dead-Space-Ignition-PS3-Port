"""Correlate actual post-Present return/statistics logs with native frame gaps.

Statistics are observations with their own HRESULT/clock; neither a successful
Present nor a DXGI counter is treated as proof of foreground scan-out.
"""
import argparse
from collections import Counter
import hashlib
import importlib.util
import json
from pathlib import Path
import re

_spec = importlib.util.spec_from_file_location('gpu_analysis', Path(__file__).with_name('analyze-probe-gpu-timing.py'))
_gpu = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_gpu)


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def records(lines):
    observations, summaries = [], []
    floats = {'qpc_begin', 'qpc_end', 'duration_ms', 'attempt_gap_ms',
              'query_begin_qpc', 'query_end_qpc', 'query_ms',
              'qpc_seconds', 'total_ms', 'max_ms', 'query_total_ms'}
    hexes = {'hr', 'last_count_hr', 'stats_hr'}
    for line in lines:
        if not line.startswith(('[PRESENT_DIAG] ', '[PRESENT_SUMMARY] ')):
            continue
        fields = dict(re.findall(r'([a-z_]+)=([^\s]+)', line))
        row = {k: float(v) if k in floats else int(v, 16) if k in hexes else int(v)
               for k, v in fields.items()}
        # Legacy mode-1 records predate explicit mode and query-presence fields.
        mode = row.get('mode', 1)
        if mode not in (1, 2):
            raise ValueError('Unknown Present observation mode')
        row['mode'] = mode
        if line.startswith('[PRESENT_DIAG] '):
            required = {'qpc_begin', 'qpc_end', 'duration_ms', 'attempt_gap_ms', 'batch', 'hr',
                        'last_count_hr', 'last_count_valid', 'last_count', 'stats_hr', 'stats_valid',
                        'stats_present', 'stats_present_refresh', 'stats_sync_refresh', 'stats_sync_qpc',
                        'query_begin_qpc', 'query_end_qpc', 'query_ms'}
            if required - row.keys():
                raise ValueError('Truncated Present observation')
            if (row['last_count_valid'] != int(row['last_count_hr'] == 0)
                    or row['stats_valid'] != int(row['stats_hr'] == 0)):
                raise ValueError('HRESULT and output-validity flag disagree')
            queried = row.get('stats_queried', 1)
            if queried != int(mode == 1):
                raise ValueError('Statistics query presence differs from observation mode')
            row['stats_queried'] = queried
            if not queried and (row['last_count_hr'] != 0x80004001 or row['stats_hr'] != 0x80004001):
                raise ValueError('Unqueried statistics require explicit not-called sentinels')
            if (not row['last_count_valid'] and row['last_count'] or
                    not row['stats_valid'] and any(row[k] for k in ('stats_present', 'stats_present_refresh', 'stats_sync_refresh', 'stats_sync_qpc'))):
                raise ValueError('Invalid statistics contain nonzero outputs')
            if row['qpc_end'] < row['qpc_begin'] or row['query_end_qpc'] < row['query_begin_qpc']:
                raise ValueError('Present/query native clock moved backwards')
            row['statistics_has_positive_sync_clock'] = bool(row['stats_valid'] and row['stats_sync_qpc'] > 0)
            observations.append(row)
        else:
            required = {'qpc_seconds', 'calls', 'ok', 'occluded', 'other_success', 'failed', 'queries', 'invalid_time'}
            if required - row.keys() or row['calls'] != sum(row[k] for k in ('ok', 'occluded', 'other_success', 'failed')):
                raise ValueError('Present summary partition is incomplete')
            if row['queries'] > row['calls'] or row['invalid_time']:
                raise ValueError('Invalid native Present diagnostic counters')
            if mode == 2 and (row['queries'] or row.get('query_total_ms', 0)):
                raise ValueError('Return-only observation reported DXGI statistic queries')
            if summaries and any(row[k] < summaries[-1][k] for k in ('qpc_seconds', 'calls', 'ok', 'occluded', 'other_success', 'failed', 'queries')):
                raise ValueError('Present summary counters moved backwards')
            summaries.append(row)
    return observations, summaries


def analyze(path, expect_disabled=False):
    wrapper = read_json(path)
    scene = wrapper
    if 'clock_start_ticks' not in scene:
        scene = read_json(wrapper['measurement']['path'])
        if scene['session']['stamp'] != wrapper['session']['stamp']:
            raise ValueError('Wrapper and measurement session identities differ')
    session = scene['session']
    if session['kind'] != 'hidden-native-probe' or sha(session['executable']) != session['executable_sha256']:
        raise ValueError('Not a matching frozen native probe')
    if sha(Path(session['executable']).with_suffix('.pdb')) != session['pdb_sha256']:
        raise ValueError('Frozen PDB identity changed')
    configured_mode = session['flags'].get('D3D12_PRESENT_STATS')
    enabled = configured_mode in ('1', '2')
    if enabled == expect_disabled:
        raise ValueError('Unexpected native Present diagnostic mode')
    raw = Path(session['stderr']).read_bytes()
    observations, summaries = records(raw.decode('utf-8', 'replace').splitlines())
    if expect_disabled:
        if observations or summaries:
            raise ValueError('Default-off process emitted Present diagnostic records')
        return dict(kind='Frozen native Present diagnostics default-off check',
                    profile=session['profile'], executable_sha256=session['executable_sha256'],
                    stderr_sha256=hashlib.sha256(raw).hexdigest(), diagnostic_records=0)
    if not observations or not summaries:
        raise ValueError('Native process did not emit Present diagnostic records')
    if any(r['mode'] != int(configured_mode) for r in observations + summaries):
        raise ValueError('Logged Present mode differs from the frozen native session')
    begin = scene['clock_start_ticks'] / scene['clock_frequency']
    end = begin + scene['cpu_window_seconds']
    within = [r for r in observations if r['qpc_end'] >= begin and r['qpc_begin'] <= end]
    inside_summaries = [s for s in summaries if begin <= s['qpc_seconds'] <= end]
    segment = None
    if len(inside_summaries) >= 2:
        first, last = inside_summaries[0], inside_summaries[-1]
        segment = dict(qpc_begin=first['qpc_seconds'], qpc_end=last['qpc_seconds'],
                       seconds=last['qpc_seconds']-first['qpc_seconds'],
                       counts={k: last[k]-first[k] for k in ('calls', 'ok', 'occluded', 'other_success', 'failed', 'queries')})
    gpu = _gpu.analyze(Path(path))
    gaps = []
    for gap in gpu['gaps']:
        start, finish = gap['native_qpc_seconds']-gap['gap_ms']/1000, gap['native_qpc_seconds']
        calls = [r for r in observations if r['qpc_end'] >= start and r['qpc_begin'] <= finish]
        queries = [dict(qpc_begin=r['query_begin_qpc'], qpc_end=r['query_end_qpc'], query_ms=r['query_ms'], batch=r['batch'])
                   for r in observations if r['stats_queried'] and r['query_end_qpc'] >= start and r['query_begin_qpc'] <= finish]
        gaps.append(dict(gap, overlapping_sampled_presents=calls, overlapping_stat_queries=queries))
    result = dict(kind='Post-Present native return/statistics and GPU/frame-gap correlation; provisional',
        diagnostic_mode=int(configured_mode), statistics_getters_enabled=configured_mode == '1',
        profile=session['profile'], measurement=str(path), measurement_sha256=sha(path),
        executable_sha256=session['executable_sha256'], pdb_sha256=session['pdb_sha256'],
        stderr_sha256=hashlib.sha256(raw).hexdigest(), qpc_begin=begin, qpc_end=end,
        presents_mean=gpu['presents_mean'], presents_min=gpu['presents_min'],
        inner_summary_segment=segment,
        sampled_present_results=dict(Counter(f'{r["hr"]:08X}' for r in within)),
        sampled_stats_results=dict(Counter(f'{r["stats_hr"]:08X}' for r in within if r['stats_queried'])),
        sampled_observations=len(within),
        statistics_with_positive_sync_clock=sum(r['statistics_has_positive_sync_clock'] for r in within),
        max_sampled_present_ms=max((r['duration_ms'] for r in within), default=None),
        max_sampled_query_ms=max((r['query_ms'] for r in within if r['stats_queried']), default=None),
        max_sampled_observation_ms=max((r['query_ms'] for r in within), default=None),
        cumulative_final_summary=summaries[-1], gaps=gaps,
        observations=within,
        limitations=[
            'Summary differences cover only the inner summary segment, not the entire measurement window. Final summary is cumulative including boot/setup.',
            'Per-call logs are sampled once per second, on status changes, >=10ms Present calls and >=50ms attempt gaps. Result histograms describe sampled records only.',
            'Successful Present calls are not scan-out proof. DXGI statistics can be stale/unavailable and have independent counters; no queue depth is inferred by subtracting them.',
            'No DwmFlush, extra fence/wait, Present retry, frame skip or swap-chain option change is performed. Getter time is measured; diagnostic log overhead is not separately measured.',
            'Mode2 does not query DXGI statistics; its query_ms field measures window-observation time only and E_NOTIMPL fields are explicit not-called sentinels, not API responses.',
            'Hidden-window behavior is not foreground acceptance. Diagnostics can perturb timing, and small current GPU batches do not exclude other batches/processes from causing waits.'])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--measurement', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--expect-disabled', action='store_true')
    args = parser.parse_args()
    result = analyze(args.measurement, args.expect_disabled)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({k:result.get(k) for k in ('profile', 'diagnostic_mode', 'statistics_getters_enabled', 'diagnostic_records', 'sampled_observations',
                    'sampled_present_results', 'sampled_stats_results', 'statistics_with_positive_sync_clock',
                    'max_sampled_present_ms', 'max_sampled_query_ms')}))


if __name__ == '__main__':
    main()
