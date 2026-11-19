"""Measure observed marker/tick/delivery intervals; no FPS or CPU-utilization claim."""
import argparse
import hashlib
import json
from pathlib import Path


def distribution(values):
    values = sorted(values)
    if not values:
        return dict(count=0)

    def percentile(p):
        index = (len(values)-1)*p
        lo = int(index)
        hi = min(lo+1, len(values)-1)
        return values[lo]+(values[hi]-values[lo])*(index-lo)

    return dict(count=len(values), negative_count=sum(x < 0 for x in values),
                min_ms=values[0], p50_ms=percentile(.5), p90_ms=percentile(.9),
                p99_ms=percentile(.99), max_ms=values[-1])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cohort', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=False)
    marker_path = args.cohort/'flip-marker-analysis.json'
    marker = json.loads(marker_path.read_text())
    trace = args.cohort/'frame-lineage.jsonl'
    with trace.open('rb') as f:
        header = json.loads(f.readline())
        events = [json.loads(line) for line in f]
    assert hashlib.sha256(trace.read_bytes()).hexdigest() == marker['trace_sha256']
    assert marker['strict_scope'] == 'request events in actual measurement window'
    assert not marker['unmatched_reads_in_scope']
    index = {e['seq']: e for e in events}
    ticks, dones, getters, batch_begin, batch_spans, presents = {}, {}, {}, {}, [], []
    for e in events:
        if e['kind'] == 9:
            ticks.setdefault(e['a'], []).append(e)
        elif e['kind'] == 10 and e['a'] and e['b'] == e['c']:
            dones.setdefault(e['c'], []).append(e)
        elif e['kind'] == 12 and e['a'] & 0xffffffff == 0x12ecc and e['b'] == 0x40d0c:
            getters.setdefault(e['tid'], []).append(e)
        elif e['kind'] == 3:
            batch_begin[e['batch']] = e
        elif e['kind'] == 4:
            begin = batch_begin.get(e['batch'])
            if begin:
                batch_spans.append((begin, e))
        elif e['kind'] == 5:
            presents.append(e)
    frequency = header['qpc_frequency']
    rows, incomplete = [], []
    for record in marker['selected_marker_records']:
        request = index[record['request_event_seq']]
        read = index[record['read_event_seq']] if record['read_event_seq'] else None
        sequence = record['request_seq']
        tick = next((e for e in ticks.get(sequence, []) if e['seq'] > request['seq']), None)
        done = next((e for e in dones.get(sequence, []) if tick and e['seq'] > tick['seq']), None)
        before = next((e for e in reversed(getters.get(request['tid'], [])) if e['seq'] < request['seq']), None)
        after = next((e for e in getters.get(request['tid'], []) if done and e['seq'] > done['seq']), None)
        if not all((read, tick, done, before, after)):
            incomplete.append(dict(token=record['token'], request_seq=sequence,
                                   missing=[name for name, value in zip(('read', 'tick', 'done', 'getter_before', 'getter_after'),
                                                                      (read, tick, done, before, after)) if value is None]))
            continue
        row = dict(token=record['token'], request_seq=sequence, getter_before=before['seq'], getter_after=after['seq'],
                   request=request['seq'], read=read['seq'], tick=tick['seq'], done=done['seq'], tick_source=tick['b'])
        row['getter_observations_strictly_between'] = sum(before['seq'] < e['seq'] < after['seq'] for e in getters[request['tid']])
        for name, a, b in (('getter_to_request', before, request), ('request_to_read', request, read),
                           ('read_to_tick', read, tick), ('tick_to_done', tick, done),
                           ('done_to_next_getter', done, after), ('getter_interval', before, after)):
            row[name+'_ms'] = (b['qpc']-a['qpc'])*1000/frequency
        previous_ms, now_ms = (before['d']//1000)&0xffffffff, (after['d']//1000)&0xffffffff
        row['observed_clock_delta_ms'] = now_ms-previous_ms if previous_ms and now_ms > previous_ms else 0
        row['all_observed_qpc_ordered'] = before['qpc'] <= request['qpc'] <= read['qpc'] <= tick['qpc'] <= done['qpc'] <= after['qpc']
        def overlap_union(intervals):
            intervals = sorted((max(a, request['qpc']), min(b, read['qpc'])) for a, b in intervals
                               if a <= b and a < read['qpc'] and b > request['qpc'])
            total, prior_end = 0, request['qpc']
            for a, b in intervals:
                total += max(0, b-max(prior_end, a))
                prior_end = max(prior_end, b)
            return total*1000/frequency
        overlaps = [(a, b) for a, b in batch_spans if a['tid'] == read['tid'] and
                    a['qpc'] < read['qpc'] and b['qpc'] > request['qpc']]
        row['request_to_read_batches'] = [dict(batch=a['batch'], reason=a['a'], draw_records=a['b'],
                                              begin=a['seq'], end=b['seq']) for a, b in overlaps]
        row['request_to_read_batch_overlap_ms'] = overlap_union((a['qpc'], b['qpc']) for a, b in overlaps)
        row['request_to_read_nonempty_batch_overlap_ms'] = overlap_union((a['qpc'], b['qpc']) for a, b in overlaps if a['b'])
        row['request_to_read_present_overlap_ms'] = overlap_union((e['d'], e['qpc']) for e in presents if e['tid'] == read['tid'])
        rows.append(row)
    assert rows
    names = ['getter_to_request', 'request_to_read', 'read_to_tick', 'tick_to_done', 'done_to_next_getter', 'getter_interval',
             'request_to_read_batch_overlap', 'request_to_read_nonempty_batch_overlap', 'request_to_read_present_overlap']
    result = dict(state='observed_flip_wait_intervals', trace_sha256=marker['trace_sha256'],
                  marker_analysis_sha256=hashlib.sha256(marker_path.read_bytes()).hexdigest(),
                  selected_requests=marker['strict_scope_tokens'], complete_interval_records=len(rows), incomplete=incomplete,
                  all_observed_qpc_ordered=all(row['all_observed_qpc_ordered'] for row in rows),
                  adjacent_getter_pairs=sum(row['getter_observations_strictly_between'] == 0 for row in rows),
                  max_intermediate_getter_observations=max(row['getter_observations_strictly_between'] for row in rows),
                  distributions={name: distribution([row[name+'_ms'] for row in rows]) for name in names},
                  tick_sources=sorted({row['tick_source'] for row in rows}), records=rows,
                  performance_validated=False, unique_game_frames_proven=False, goal_complete=False,
                  limitations=['Intervals are observed wall time in one unstable-host diagnostic run, not causal CPU-time percentages or speedup.',
                               'Tick/delivery matches use the existing request-sequence snapshots; they do not prove GPU work completion.',
                               'The two getter observations can bracket more than one title operation; they are not unique simulation update IDs.',
                               'Batch overlap includes host work and GPU waits; overlapping spans are unioned and are not CPU utilization.',
                               'Negative or unordered cross-thread QPC intervals are retained, not clipped or discarded.'])
    (args.out/'report.json').write_text(json.dumps(result, indent=2))
    print(json.dumps({k: result[k] for k in ('selected_requests', 'complete_interval_records', 'all_observed_qpc_ordered', 'distributions')}))


if __name__ == '__main__':
    main()
