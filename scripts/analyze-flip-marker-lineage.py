"""Match exact observed FIFO marker writes; never guess a missing/reused token."""
import argparse
from collections import Counter
import hashlib
import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location('lineage', Path(__file__).with_name('analyze-frame-lineage.py'))
lineage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lineage)


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def analyze(trace, require_complete=False, window=None):
    trace = Path(trace)
    with trace.open('rb') as f:
        header = json.loads(f.readline())
    basic = lineage.analyze(trace, header['run_id'], header['pid'])
    with trace.open('rb') as f:
        next(f)
        events = [json.loads(line) for line in f]
    writes, requests, pending, awaiting_reached = {}, {}, {}, {}
    unmatched, overwritten, reached_pairs, completions = [], [], [], []
    request_tokens = set()
    for e in events:
        kind = e['kind']
        if kind == 15:
            require(0x10000 <= e['a'] <= 0x20000000-4 and e['a'] % 4 == 0, 'Invalid written marker EA')
            require(0x10000 <= e['c'] <= 0x20000000-0x18 and e['c'] % 4 == 0, 'Invalid command context')
            require(e['b'] <= 0xffffffff and e['b'] & 0xffffff00 == 0xfead0100 and e['b'] & 0xff < 8, 'Invalid written marker word')
            require(e['d'] <= 0xffffffff, 'Invalid queued count width')
            if e['a'] in pending:
                overwritten.append(pending[e['a']])
            writes[e['seq']] = dict(write=e, request=None, read=None, reached=None)
            pending[e['a']] = e['seq']
        elif kind == 6:
            require(e['c'] <= 0xffffffff, 'Invalid request sequence width')
            require(e['c'] not in requests, 'Reused request sequence within bounded trace')
            requests[e['c']] = e
            if e['b']:
                require(e['b'] == 1 and e['d'] in writes, 'FIFO request missing exact published token')
                token = e['d']
                w = writes[token]
                require(token not in request_tokens, 'Reused marker request token')
                require(w['write']['tid'] == e['tid'], 'Request changed publishing thread')
                require(w['write']['b'] & 0xff == e['a'], 'Request buffer differs from marker')
                request_tokens.add(token)
                w['request'] = e
            else:
                require(e['d'] == 0, 'Direct request has a FIFO token')
        elif kind == 16:
            require(0x10000 <= e['a'] <= 0x20000000-4 and e['a'] % 4 == 0, 'Invalid read marker EA')
            require(e['b'] <= 0xffffffff and e['c'] <= 0xffffffff and e['d'] <= 0xffffffff, 'Invalid read marker width')
            require(e['tid'] not in awaiting_reached, 'Overlapping marker decode observations')
            require(e['b'] & 0xffff0000 == 0xfead0000, 'Invalid read marker word')
            token = pending.get(e['a'])
            if token is not None and writes[token]['write']['b'] == e['b']:
                pending.pop(e['a'])
                writes[token]['read'] = e
            else:
                unmatched.append(e['seq'])
                token = None
            awaiting_reached[e['tid']] = (e, token)
        elif kind == 7:
            require(e['tid'] in awaiting_reached, 'FIFO reached lacks raw marker observation')
            read, token = awaiting_reached.pop(e['tid'])
            require((read['b'] & 0xff, read['b'], (read['c']+4)&0xffffffff, read['d']) ==
                    (e['a'], e['b'], e['c'], e['d']), 'Raw decode and FIFO reached differ')
            reached_pairs.append(dict(read_seq=read['seq'], reached_seq=e['seq'], token=token))
            if token is not None:
                writes[token]['reached'] = e
        elif kind in (9, 10):
            sequence = e['a'] if kind == 9 else e['c']
            completions.append((e, sequence))
    require(not awaiting_reached, 'Incomplete marker decode/reached pair')
    unrequested = [token for token, w in writes.items() if w['request'] is None]
    unconsumed = [token for token, w in writes.items() if w['read'] is None]
    selected = list(writes)
    if window:
        selected = [token for token, w in writes.items() if w['request'] is not None and
                    window['start_qpc'] <= w['request']['qpc'] < window['end_qpc']]
    unmatched_in_scope = [seq for seq in unmatched if window is None or
                          window['start_qpc'] <= events[seq-1]['qpc'] < window['end_qpc']]
    unrequested_in_scope = [token for token in unrequested if window is None or
                            window['start_qpc'] <= writes[token]['write']['qpc'] < window['end_qpc']]
    if require_complete:
        require(not set(overwritten).intersection(selected), 'Marker slot overwritten before observed consumption')
        require(not unmatched_in_scope, 'Unmatched or external marker read')
        require(not unrequested_in_scope, 'Written marker has no committed request')
        require(not set(unconsumed).intersection(selected), 'Written marker was not observed consumed')
    records = []
    for token in selected:
        w = writes[token]
        request, read, reached = w['request'], w['read'], w['reached']
        records.append(dict(token=token, address=w['write']['a'], word=w['write']['b'],
                            request_seq=request['c'] if request else None,
                            request_event_seq=request['seq'] if request else None,
                            read_event_seq=read['seq'] if read else None,
                            reached_event_seq=reached['seq'] if reached else None,
                            request_to_read_us=(read['qpc']-request['qpc'])*1e6/header['qpc_frequency'] if request and read else None))
    done = Counter()
    for e, seq in completions:
        if window and not window['start_qpc'] <= e['qpc'] < window['end_qpc']:
            continue
        if e['kind'] == 10 and not e['a']:
            done['stale_done_rejected'] += 1
            continue
        request = requests.get(seq)
        prefix = 'tick_' if e['kind'] == 9 else 'done_'
        if not request or not request['b']:
            done[prefix+'direct_or_missing_request'] += 1
        else:
            read = writes[request['d']]['read']
            done[prefix+('request_marker_observed_before' if read and read['seq'] < e['seq'] else 'request_marker_not_observed_before')] += 1
    return dict(state='exact_marker_observations_matched', trace_sha256=basic['trace_sha256'],
                pid=header['pid'], run_id=header['run_id'], qpc_frequency=header['qpc_frequency'],
                written=len(writes), fifo_requests=len(request_tokens), matched_reads=sum(w['read'] is not None for w in writes.values()),
                unmatched_reads=unmatched, overwritten_unconsumed_tokens=overwritten,
                unrequested_tokens=unrequested, unconsumed_tokens=unconsumed,
                strict_scope='request events in actual measurement window' if window else 'whole trace',
                strict_scope_tokens=len(selected), unmatched_reads_in_scope=unmatched_in_scope,
                selected_marker_records=records, completion_observations=dict(done),
                reached_pairs=reached_pairs, whole_trace_events=len(events),
                performance_validated=False, unique_game_frames_proven=False, goal_complete=False,
                limitations=['Marker write/consume identities do not identify unique simulated updates.',
                             'Completion sequence is the existing latest-request snapshot, not an invented per-marker completion ID.',
                             'Pending-take to Present lineage is separate; no content or GPU completion identity is claimed.',
                             'Cross-thread QPC samples precede acquisition of the logger lock; negative intervals must not be hidden.'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trace', type=Path, required=True)
    parser.add_argument('--require-complete', action='store_true')
    parser.add_argument('--window-analysis', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise ValueError('Existing marker evidence is preserved')
    window = json.loads(args.window_analysis.read_text())['measurement_window'] if args.window_analysis else None
    result = analyze(args.trace, args.require_complete, window)
    with args.out.open('x', encoding='utf-8') as f:
        json.dump(result, f, indent=2)
    print(json.dumps({k: result[k] for k in ('written', 'fifo_requests', 'matched_reads', 'unmatched_reads', 'completion_observations')}))


if __name__ == '__main__':
    main()
