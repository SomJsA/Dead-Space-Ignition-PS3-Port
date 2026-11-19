"""Real GCM/logger evidence plus wrong-token, reused-slot and scope counterexamples."""
import argparse
import copy
import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location('markers', Path(__file__).with_name('analyze-flip-marker-lineage.py'))
markers = importlib.util.module_from_spec(spec)
spec.loader.exec_module(markers)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--native-oracle', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=False)
    native = json.loads((args.native_oracle/'report.json').read_text(encoding='utf-8-sig'))
    assert native['checks'] == 22 and native['marker_lineage']
    trace = args.native_oracle/'frame-lineage.jsonl'
    actual = markers.analyze(trace)
    assert actual['written'] >= 4 and actual['fifo_requests'] == actual['written'] and actual['matched_reads'] >= 2
    (args.out/'actual-gcm-analysis.json').write_text(json.dumps(actual, indent=2))
    with trace.open() as f:
        header = json.loads(f.readline())
    base = []

    def emit(kind, a, b, c, d, tid=10):
        seq = len(base)+1
        base.append(dict(seq=seq, qpc=seq*100, tid=tid, kind=kind, call=0, batch=0, a=a, b=b, c=c, d=d))
        return seq

    for i in range(2):
        # Same EA, raw marker and display buffer reused, only after consumption.
        token = emit(15, 0x300000, 0xfead0101, 0x800000, i+1)
        emit(6, 1, 1, i+1, token)
        emit(16, 0x300000, 0xfead0101, 0x200000, 0x200004, tid=20)
        emit(7, 1, 0xfead0101, 0x200004, 0x200004, tid=20)

    def save(name, rows):
        path = args.out/(name+'.jsonl')
        with path.open('x') as f:
            f.write(json.dumps(header)+'\n')
            for seq, e in enumerate(rows, 1):
                e['seq'] = seq
                e['qpc'] = seq*100
                f.write(json.dumps(e)+'\n')
        return path

    normal = markers.analyze(save('reused-slot-valid', copy.deepcopy(base)), True)
    assert [r['token'] for r in normal['selected_marker_records']] == [1, 5]
    assert normal['matched_reads'] == 2 and not normal['overwritten_unconsumed_tokens']
    rejected = []

    def reject(name, rows, expected):
        path = save(name, rows)
        try:
            markers.analyze(path, True)
        except ValueError as error:
            assert expected in str(error), (name, str(error))
            rejected.append(dict(name=name, reason=str(error)))
        else:
            raise AssertionError('Wrong evidence accepted: '+name)

    for name, row, field, value, reason in (
        ('missing-token', 1, 'd', 0, 'missing exact published token'),
        ('unknown-token', 1, 'd', 999, 'missing exact published token'),
        ('reused-token', 5, 'd', 1, 'Reused marker request token'),
        ('wrong-buffer', 1, 'a', 2, 'buffer differs'),
        ('wrong-writer-thread', 1, 'tid', 11, 'publishing thread'),
        ('invalid-marker-ea', 0, 'a', 0x300001, 'marker EA'),
        ('invalid-context', 0, 'c', 0x800001, 'command context'),
        ('wrong-write-word', 0, 'b', 0xfead0001, 'written marker word'),
        ('wide-write-word', 0, 'b', 0x1fead0101, 'written marker word'),
        ('wide-queued-count', 0, 'd', 0x100000000, 'queued count width'),
        ('wide-request-sequence', 1, 'c', 0x100000000, 'request sequence width'),
        ('wide-read-cursor', 2, 'c', 0x100200000, 'read marker width'),
        ('wrong-read-address', 2, 'a', 0x300004, 'overwritten before observed consumption'),
        ('wrong-read-cursor', 2, 'c', 0x200004, 'decode and FIFO reached differ'),
        ('wrong-read-put', 2, 'd', 0x200008, 'decode and FIFO reached differ'),
        ('reused-request-sequence', 5, 'c', 1, 'Reused request sequence'),
    ):
        rows = copy.deepcopy(base)
        rows[row][field] = value
        reject(name, rows, reason)
    # Unflushed and resync-abandoned writes remain explicit incomplete evidence.
    reject('unconsumed-write', copy.deepcopy(base[:2]), 'not observed consumed')
    reject('unrequested-write', copy.deepcopy([base[0], base[2], base[3]]), 'no committed request')
    rows = copy.deepcopy(base)
    rows[2]['a'] = rows[4]['a'] = 0x300004  # first read external, first write still live
    rows[6]['a'] = 0x300000               # no newer write to this old address
    reject('same-buffer-different-address', rows, 'Unmatched or external')
    # Overwrite one unconsumed slot with a second same-buffer write. The most
    # recent word must not erase the original missing observation.
    rows = copy.deepcopy(base[:2]+base[4:])
    rows[3]['d'] = 3
    reject('overwritten-before-consume', rows, 'overwritten before observed consumption')
    # A shutdown tail after a covered window is retained, without invalidating
    # fully observed requests inside that explicit window.
    rows = copy.deepcopy(base[:6])
    path = save('window-tail', rows)
    window = dict(start_qpc=100, end_qpc=450)
    scoped = markers.analyze(path, True, window)
    assert scoped['strict_scope_tokens'] == 1 and scoped['unconsumed_tokens'] == [5]
    result = dict(real_gcm_checks=22, real_written=actual['written'], real_matched=actual['matched_reads'],
                  real_unmatched=actual['unmatched_reads'], synthetic_valid_reused_slots=2,
                  negative_cases=rejected, scoped_tail_preserved=True,
                  performance_validated=False, unique_game_frames_proven=False, goal_complete=False)
    (args.out/'report.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(dict(real_gcm_checks=22, real_written=actual['written'], real_matched=actual['matched_reads'],
                          rejected=len(rejected), scoped_tail_preserved=True)))


if __name__ == '__main__':
    main()
