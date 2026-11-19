"""Check the parser against records actually emitted by the native C oracle."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path

spec = importlib.util.spec_from_file_location('present_analysis', Path(__file__).with_name('analyze-probe-present.py'))
present = importlib.util.module_from_spec(spec)
spec.loader.exec_module(present)

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('oracle_directory', type=Path)
parser.add_argument('--legacy-log', type=Path)
parser.add_argument('--out', type=Path, required=True)
args = parser.parse_args()
if args.out.exists():
    raise SystemExit('Existing parser evidence is preserved')
normal = (args.oracle_directory/'emitted-records.log').read_text(encoding='utf-8-sig')
returns = (args.oracle_directory/'emitted-records.log.return-only.log').read_text(encoding='utf-8-sig')
cases = []
for mode, text in ((1, normal), (2, returns)):
    observations, summaries = present.records(text.splitlines())
    assert observations and summaries and all(r['mode'] == mode for r in observations+summaries)
    assert all(r['stats_queried'] == int(mode == 1) for r in observations)
    assert (summaries[-1]['queries'] > 0) == (mode == 1)
    if mode == 2:
        assert not summaries[-1]['queries'] and not summaries[-1]['query_total_ms']
        assert not any(r['statistics_has_positive_sync_clock'] for r in observations)
    cases.append(dict(mode=mode,observations=len(observations),queries=summaries[-1]['queries'],accepted=True))

corruptions = [
    ('missing_query_presence', 'mode=2 stats_queried=0', 'mode=2'),
    ('unqueried_success_result', 'last_count_hr=80004001', 'last_count_hr=00000000'),
    ('invalid_nonzero_output', 'stats_present=0 ', 'stats_present=42 '),
    ('unqueried_counter', 'queries=0 invalid_time=', 'queries=1 invalid_time='),
]
for name, old, new in corruptions:
    assert old in returns
    try:
        present.records(returns.replace(old, new, 1).splitlines())
    except ValueError as error:
        cases.append(dict(case=name,rejected=True,reason=str(error)))
    else:
        raise AssertionError('Corrupt native record accepted: '+name)
if args.legacy_log:
    observations, summaries = present.records(args.legacy_log.read_text(encoding='utf-8-sig', errors='replace').splitlines())
    assert observations and summaries and all(r['mode'] == 1 and r['stats_queried'] == 1 for r in observations)
    cases.append(dict(legacy_log=str(args.legacy_log),observations=len(observations),accepted=True))
args.out.parent.mkdir(parents=True, exist_ok=True)
args.out.write_text(json.dumps(dict(kind='Native emitted observation parser checks',
    source_sha256=hashlib.sha256(Path(present.__file__).read_bytes()).hexdigest(),cases=cases), indent=2)+'\n', encoding='utf-8')
print(json.dumps(dict(checks=len(cases),modes=[1,2],corrupted_rejected=len(corruptions))))
