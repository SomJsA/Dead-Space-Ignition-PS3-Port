"""Validate bounded host call/batch provenance. Never establishes unique game FPS."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re

KINDS = {1: 'call_begin', 2: 'call_end', 3: 'batch_begin', 4: 'batch_end',
         5: 'present', 6: 'request', 7: 'fifo_reached', 8: 'pending_take',
         9: 'tick_complete', 10: 'done', 11: 'clock',
         12: 'title_clock_read', 13: 'title_flip_wait', 14: 'title_clock_context',
         15: 'marker_written', 16: 'marker_read', 17: 'drain_begin', 18: 'walk_put',
         19: 'drain_end', 20: 'title_submit_ready'}
REASONS = {1: 'sync', 2: 'flip', 3: 'clear', 4: 'submit'}
NATIVE_OUTCOMES = {
    'native HC fixed-layout paired pause and motion measurement':
        'Planned native layout, running rotation and paused states verified around measured window',
    'native TR course-bounded timed profiling':
        'Native course interval measured; stress input and requested samplers completed',
    'native System Override paired pause and clock measurement':
        'Native clock, active phase, unit counts and paused states verified around measured window',
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def analyze(path, run_id, pid, measurement=None, native_report=None):
    path = Path(path)
    require(path.stat().st_size <= 67108864 + 128, 'Trace exceeds bounded protocol')
    digest = hashlib.sha256()
    events, calls, batches, takes, threads, ids = [], {}, {}, {}, {}, set()
    with path.open('rb') as stream:
        raw = stream.readline(4096)
        digest.update(raw)
        header = json.loads(raw)
        require(header.get('schema') == 'rsx_frame_lineage_v1', 'Wrong schema')
        require(re.fullmatch('[0-9a-f]{32}', run_id) is not None, 'Invalid requested run ID')
        require(header.get('run_id') == run_id and header.get('pid') == pid, 'Wrong run/PID')
        frequency = header.get('qpc_frequency')
        require(type(frequency) is int and frequency > 0, 'Invalid QPC frequency')
        require(header.get('max_bytes') == 67108864, 'Unexpected cap')
        for raw in stream:
            digest.update(raw)
            require(len(raw) <= 1024 and raw.endswith(b'\n'), 'Partial or oversized event')
            e = json.loads(raw)
            require(not e.get('trace_limit'), 'Trace reached limit; coverage incomplete')
            require(set(e) == {'seq', 'qpc', 'tid', 'kind', 'call', 'batch', 'a', 'b', 'c', 'd'}, 'Unexpected event fields')
            require(all(type(v) is int and 0 <= v <= 2**64-1 for v in e.values()), 'Invalid unsigned payload')
            require(e['seq'] == len(events)+1 and e['kind'] in KINDS, 'Broken sequence/kind')
            t = threads.setdefault(e['tid'], {'call': 0, 'batch': 0, 'qpc': 0})
            require(e['qpc'] >= t['qpc'], 'QPC regressed within thread')
            t['qpc'] = e['qpc']
            k, a, b, c, d = (e[key] for key in ('kind', 'a', 'b', 'c', 'd'))
            if k == 1:
                require(a in (1, 2) and c == t['call'] and e['batch'] == t['batch'], 'Invalid call nesting')
                require(e['call'] > 0 and e['call'] not in ids, 'Reused call ID')
                ids.add(e['call'])
                if b:
                    require(a == 1 and b in takes and takes[b]['tid'] == e['tid'] and not takes[b]['consumed'], 'Invalid consumed take')
                    takes[b]['consumed'] = True
                t['call'] = e['call']
                calls[e['call']] = dict(begin=e, end=None, batches=[])
            elif k == 3:
                require(a in REASONS and c in (0, 1) and d == t['batch'] and e['call'] == t['call'], 'Invalid batch nesting')
                require(e['batch'] > 0 and e['batch'] not in ids, 'Reused batch ID')
                ids.add(e['batch'])
                t['batch'] = e['batch']
                batches[e['batch']] = dict(begin=e, end=None, presents=[])
                if e['call']:
                    calls[e['call']]['batches'].append(e['batch'])
            require(e['call'] == t['call'] and e['batch'] == t['batch'], 'Scope ID differs from thread state')
            if k == 2:
                require(e['call'] in calls and calls[e['call']]['end'] is None and a == calls[e['call']]['begin']['c'], 'Invalid call end')
                require(t['batch'] == calls[e['call']]['begin']['batch'], 'Call ended with an open batch')
                calls[e['call']]['end'] = e
                t['call'] = a
            elif k == 4:
                require(e['batch'] in batches and batches[e['batch']]['end'] is None and a == batches[e['batch']]['begin']['d'], 'Invalid batch end')
                require(e['call'] == batches[e['batch']]['begin']['call'], 'Batch call changed')
                batches[e['batch']]['end'] = e
                t['batch'] = a
            elif k == 5:
                require(a <= 0xffffffff and b in (0, 1) and c <= 0xffffffff and 0 < d <= e['qpc'], 'Invalid Present result/timing')
                if e['batch']:
                    batches[e['batch']]['presents'].append(e)
            elif k == 8:
                require(b in (0, 1), 'Invalid take API')
                takes[e['seq']] = dict(tid=e['tid'], consumed=False)
            events.append(e)
    require(bool(events), 'No recorded events')
    start, end = min(e['qpc'] for e in events), max(e['qpc'] for e in events)+1
    window = None
    if measurement:
        m = json.loads(Path(measurement).read_text(encoding='utf-8-sig'))
        require(m['session']['pid'] == pid and m['clock_frequency'] == frequency, 'Measurement PID/clock differs')
        require(bool(m['samples']), 'Missing measurement samples')
        verification = 'measurement scene_verified flag'
        native_hash = None
        if not m['scene_verified']:
            require(native_report is not None, 'Missing separately verified native report')
            n = json.loads(Path(native_report).read_text(encoding='utf-8-sig'))
            require(n.get('kind') in NATIVE_OUTCOMES and n.get('outcome') == NATIVE_OUTCOMES[n['kind']], 'Native verification outcome differs')
            require(n.get('guest_memory_writes') is False, 'Native report permits guest memory writes')
            require(all(n['session'][key] == m['session'][key] for key in ('pid', 'stamp', 'executable_sha256', 'pdb_sha256')), 'Native verification identity differs')
            require(Path(n['measurement']['path']).name == Path(measurement).name and
                    n['measurement']['count'] == m['count'] and n['measurement']['median'] == m['median'] and
                    n['measurement']['begin'] == m['begin']['path'] and n['measurement']['end'] == m['end']['path'], 'Native verification measurement differs')
            native_hash = hashlib.sha256(Path(native_report).read_bytes()).hexdigest()
            verification = 'separate native verification report bound to session, measurement name, captures and metrics'
        start = m['clock_start_ticks']
        # CPU interval is captured from the very same Stopwatch after the
        # sampling loop. Last periodic log arrival is not the end boundary.
        duration = m['cpu_window_seconds']
        require(math.isfinite(duration) and duration >= m['seconds'] and duration > 0, 'Short measurement')
        require(max(s['elapsed'] for s in m['samples']) <= duration, 'Sample beyond measured interval')
        end = start + round(duration * frequency)
        require(min(e['qpc'] for e in events) <= start and max(e['qpc'] for e in events) >= end, 'Trace does not cover measurement window')
        window = dict(start_qpc=start, end_qpc=end, seconds=duration,
                      measurement_sha256=hashlib.sha256(Path(measurement).read_bytes()).hexdigest(),
                      native_verification_sha256=native_hash, scene_verification_binding=verification,
                      boundary_precision='same Stopwatch start plus cpu_window_seconds at sampling-loop end; classify by Present completion QPC')
    chosen = [e for e in events if start <= e['qpc'] < end]
    counts = Counter(KINDS[e['kind']] for e in chosen)
    presents = [e for e in chosen if e['kind'] == 5]
    success = [e for e in presents if e['a'] == 0]
    by_batch = Counter(e['batch'] for e in success if e['batch'])
    clock_reads = [e for e in chosen if e['kind'] == 12]
    getter_reads = [e for e in clock_reads if e['a'] & 0xffffffff == 0x12ecc]
    waits = [e for e in chosen if e['kind'] == 13]
    # Earlier batches can populate persistent display resources before an empty
    # presenting batch. This is a host entry observation, not a GPU content ID.
    pending_work, previous_success, intervals = {}, {}, []
    for e in events:
        tid = e['tid']
        if e['kind'] == 3 and e['b'] > 0:
            pending_work.setdefault(tid, []).append(e)
        if e['kind'] == 5 and e['a'] == 0:
            if start <= e['qpc'] < end:
                intervals.append(dict(prior=tid in previous_success, work=len(pending_work.get(tid, []))))
            pending_work[tid] = []
            previous_success[tid] = e['qpc']
    completed_calls = [c for c in calls.values() if c['end']]
    completed_batches = [b for b in batches.values() if b['end']]
    return dict(schema='rsx_frame_lineage_analysis_v1', trace_sha256=digest.hexdigest(),
                run_id=run_id, pid=pid, qpc_frequency=frequency, events=len(events), threads=len(threads),
                measurement_window=window, selected_events=dict(counts),
                selected_title_clock_lrs=dict(Counter(hex(e['a'] & 0xffffffff) for e in clock_reads)),
                selected_title_getter_callers=dict(Counter(hex(e['b']) for e in getter_reads)),
                selected_title_getter_objects=dict(Counter(hex(e['c']) for e in getter_reads)),
                selected_title_wait_objects=dict(Counter(hex(e['b']) for e in waits)),
                selected_title_wait_durations=dict(Counter(str(e['d']) for e in waits)),
                selected_title_clock_contexts=[dict(guest_tid=e['a']>>32,lr=hex(e['a']&0xffffffff),sp=hex(e['b']),vm_size=e['c'],flags=e['d']) for e in chosen if e['kind']==14],
                selected_batch_entry_reasons=dict(Counter(REASONS[e['a']] for e in chosen if e['kind'] == 3)),
                selected_nonempty_batch_entry_reasons=dict(Counter(REASONS[e['a']] for e in chosen if e['kind'] == 3 and e['b'] > 0)),
                selected_present_results=dict(Counter(f"0x{e['a']:08x}" for e in presents)),
                selected_successful_presents=len(success), selected_successful_batch_ids=len(by_batch),
                selected_successful_present_reasons=dict(Counter(REASONS[batches[e['batch']]['begin']['a']] if e['batch'] else 'unscoped' for e in success)),
                selected_empty_batch_successful_presents=sum(bool(e['batch']) and batches[e['batch']]['begin']['b'] == 0 for e in success),
                selected_successful_presents_without_guest_call=sum(not e['call'] or calls[e['call']]['begin']['a'] != 1 for e in success),
                selected_extra_successful_presents_per_batch=sum(n-1 for n in by_batch.values()),
                selected_present_intervals=dict(same_thread_prior_success_observed=sum(i['prior'] for i in intervals),
                    no_prior_success_observed=sum(not i['prior'] for i in intervals),
                    with_nonempty_batch_entry=sum(i['prior'] and i['work'] > 0 for i in intervals),
                    without_nonempty_batch_entry=sum(i['prior'] and i['work'] == 0 for i in intervals)),
                whole_trace=dict(completed_calls=len(completed_calls), completed_batches=len(completed_batches),
                    calls_without_batch=sum(not c['batches'] for c in completed_calls),
                    calls_with_multiple_batches=sum(len(c['batches']) > 1 for c in completed_calls),
                    batches_without_present=sum(not b['presents'] for b in completed_batches),
                    unconsumed_take_events=sum(not t['consumed'] for t in takes.values()),
                    guest_calls_without_take=sum(c['begin']['a'] == 1 and c['begin']['b'] == 0 for c in calls.values()),
                    open_calls=sum(c['end'] is None for c in calls.values()),
                    open_batches=sum(b['end'] is None for b in batches.values())),
                limitations=['IDs identify host call/batch scopes, never unique game or simulation frames.',
                    'Request-to-FIFO correspondence and title update identity are unresolved.',
                    'Successful Present may repeat pixels or title state; draw count includes clears.',
                    'Earlier batches may update persistent images before an empty Present batch; empty is not proof of repetition.',
                    'Per-thread entry intervals do not prove submitted/completed GPU work or cross-thread resource provenance.',
                    'Title wait records sample one in 256 selected waits; clock values and object pointers are not update IDs.',
                    'Observers serialize events and add unvalidated overhead; no performance comparison.',
                    'Global sequence is lock order, not cross-thread causal or QPC order; killed tail can have open scopes.'],
                performance_validated=False, unique_game_frames_proven=False, goal_complete=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace', type=Path)
    parser.add_argument('--run-id', required=True)
    parser.add_argument('--pid', type=int, required=True)
    parser.add_argument('--measurement', type=Path)
    parser.add_argument('--native-report', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    result = analyze(args.trace, args.run_id, args.pid, args.measurement, args.native_report)
    with args.out.open('x', encoding='utf-8') as out:
        json.dump(result, out, indent=2)
    print(json.dumps({k: result[k] for k in ('events', 'selected_successful_presents', 'unique_game_frames_proven')}))
