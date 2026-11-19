"""Summarize bounded draw captures without treating diagnostic timings as speedups."""
from __future__ import annotations
import argparse
import collections
import hashlib
import json
from pathlib import Path
import struct

def analyze(capture: Path) -> dict:
    done = json.loads((capture / 'capture.done.json').read_text(encoding='utf-8-sig'))
    attempts = sorted(capture.glob('draw-*.json'))
    statuses: collections.Counter = collections.Counter()
    formats: collections.Counter = collections.Counter()
    descriptor_sets, payloads = set(), set()
    draws = []
    for path in attempts:
        meta = json.loads(path.read_text(encoding='utf-8-sig'))
        statuses[meta['reason']] += 1
        prefix = path.stem
        if not (capture / (prefix + '.complete')).is_file():
            continue
        packet = (capture / (prefix + '.packet.bin')).read_bytes()
        raw = (capture / (prefix + '.raw.bin')).read_bytes()
        expected = (capture / (prefix + '.cpu-expected.bin')).read_bytes()
        if len(packet) != 800:
            raise ValueError('Invalid packet ABI size')
        magic, version, count, mask, size, rounding, index_offset, base = struct.unpack_from('<8I', packet)
        if (magic, version, count, size, base) != (0x31505652, 1, meta['count'], len(raw), 0):
            raise ValueError('Packet metadata does not match saved payload')
        if len(expected) != count * 256 or index_offset + count * 4 > len(raw):
            raise ValueError('Invalid captured index/reference bounds')
        indices = struct.unpack_from('<' + str(count) + 'I', raw, index_offset)
        attributes = []
        for slot in range(16):
            offset, first, stride, frequency, fmt, maximum, source_bytes, reserved = struct.unpack_from('<8I', packet, 288 + slot * 32)
            if not fmt & 0x10000:
                continue
            detail = (slot, fmt & 255, (fmt >> 8) & 7, (fmt >> 12) & 3, stride, frequency)
            attributes.append(detail)
            formats[str(detail)] += 1
        descriptor_sets.add(tuple(attributes))
        payloads.add(hashlib.sha256(packet + raw + expected).hexdigest())
        post_equal = all(meta.get(key, False) for key in ('postcheck_performed', 'postcheck_readable',
            'postcheck_bytes_equal', 'postcheck_mapping_equal', 'postcheck_indices_equal'))
        freq = meta['qpc_frequency']
        qpc = meta['qpc']
        draws.append(dict(draw=prefix, count=count, unique_indices=len(set(indices)), minimum=min(indices),
            maximum=max(indices), mask=mask, rounding=rounding, raw_bytes=len(raw),
            source_span_bytes=sum(s['bytes'] for s in meta['spans'] if s['readable']),
            fetched_attributes=len(attributes), postcheck_equal=post_equal,
            diagnostic_packet_us=(qpc[1]-qpc[0])*1e6/freq,
            diagnostic_reference_us=(qpc[2]-qpc[1])*1e6/freq,
            diagnostic_postcheck_us=(qpc[3]-qpc[2])*1e6/freq))
    if done['attempts'] != len(attempts) or done['written'] != len(draws):
        raise ValueError('Capture accounting differs from completion metadata')
    return dict(capture=str(capture.resolve()), attempts=len(attempts), completed=len(draws),
        status_counts=dict(statuses), vertices=sum(d['count'] for d in draws),
        per_draw_unique_indices=sum(d['unique_indices'] for d in draws),
        distinct_descriptor_sets=len(descriptor_sets), distinct_payloads=len(payloads),
        postchecks_changed=sum(not d['postcheck_equal'] for d in draws),
        raw_bytes=sum(d['raw_bytes'] for d in draws), formats=dict(formats), draws=draws,
        performance_validated=False, synchronization_proven=False,
        timing_scope='Instrumented packet+index copy, per-index CPU reference, and post-read diagnostics. '
            'Excludes allocations and evidence I/O; reference repeats duplicate indices unlike the renderer cache. '
            'These timings are not an A/B result or a GPU offload speedup.')

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('capture', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    result = analyze(args.capture)
    with args.out.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, indent=2)
        stream.write('\n')
    print(json.dumps({key: result[key] for key in ('attempts', 'completed', 'vertices',
        'per_draw_unique_indices', 'distinct_descriptor_sets', 'postchecks_changed', 'raw_bytes')}))

if __name__ == '__main__':
    main()
