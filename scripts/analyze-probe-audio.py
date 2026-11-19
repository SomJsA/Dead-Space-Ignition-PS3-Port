"""Analyze game-only postclip PCM alongside native audio queue diagnostics."""
import argparse
import hashlib
import json
from pathlib import Path
import re

import numpy as np


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise SystemExit('Existing audio analysis is preserved')
    d = json.loads(args.report.read_text(encoding='utf-8-sig'))
    if d['kind'] != 'Game-only PCM and native dense-spawn audio diagnostic' or not d['owned_processes_joined']:
        raise ValueError('Expected a completed owned audio diagnostic')
    if d['format'] != 'Post-hardclip f32le stereo48000Hz, captured before device mute':
        raise ValueError('Unsupported PCM format')
    raw = Path(d['audio_wav'])
    log = Path(d['session']['stderr']).read_bytes()
    rate = re.compile(r'\[audio-rate\] ([0-9.]+) blocks/s .*? silent ([0-9.]+)%, dropped ([0-9.]+) frames/s, underruns (\d+), device buf (\d+)')
    def mix_rows(text):
        result = []
        for line in text.splitlines():
            if not line.startswith('[audio-mix] '):
                continue
            values = dict(pair.split('=', 1) for pair in line.split()[1:])
            row = {k: float(v) if k.endswith('peak') else int(v, 16) if k == 'port_mask' else int(v)
                   for k, v in values.items()}
            if row['blocks'] != 1024 or row['mixed_samples'] != 1024*512 or not 0 <= row['mixed_over'] <= row['mixed_samples']:
                raise ValueError('Invalid preclip diagnostic counters')
            if not 0 <= row['raw_over'] <= row['raw_samples'] or not 0 <= row['raw_full'] <= row['raw_samples']:
                raise ValueError('Invalid raw-channel counters')
            result.append(row)
        return result
    rows = []
    for phase in d['phases']:
        a, b = phase['wave_start'], phase['wave_end']
        if not phase['complete'] or a % 8 or b % 8 or not 0 <= a < b <= raw.stat().st_size:
            raise ValueError('Incomplete or unaligned native PCM phase')
        with raw.open('rb') as stream:
            stream.seek(a)
            x = np.frombuffer(stream.read(b-a), dtype='<f4').reshape(-1, 2).astype(np.float64)
        finite = np.isfinite(x)
        safe = np.where(finite, x, 0)
        rates = [dict(blocks_per_sec=float(m[0]), silent_percent=float(m[1]), dropped_frames_per_sec=float(m[2]),
                      underruns=int(m[3]), device_buffer_frames=int(m[4]))
                 for m in rate.findall(log[phase['stderr_start']:phase['stderr_end']].decode('utf-8', 'replace'))]
        mixes = mix_rows(log[phase['stderr_start']:phase['stderr_end']].decode('utf-8', 'replace'))
        if d.get('audio_mix_stats') == 1 and len(mixes) < 3:
            raise ValueError('Insufficient original-channel/preclip evidence')
        interior_mixes = mixes[1:]
        source_rows = [dict(port=int(p), consumed=int(c), empty=int(e),
                            empty_with_other_ring_data=int(r))
                       for p, c, e, r in re.findall(
                           r'\[audio-source\] port=(\d+) consumed=(\d+) empty=(\d+) empty_with_other_ring_data=(\d+)',
                           log[phase['stderr_start']:phase['stderr_end']].decode('utf-8', 'replace'))]
        source_unwritten = [dict(port=int(p), consumed=int(c), empty=int(e), empty_markers_untouched=int(u))
                            for p,c,e,u in re.findall(
                                r'\[audio-source-unwritten\] port=(\d+) consumed=(\d+) empty=(\d+) empty_markers_untouched=(\d+)',
                                log[phase['stderr_start']:phase['stderr_end']].decode('utf-8', 'replace'))]
        if any(not (0 <= r['empty_markers_untouched'] <= r['empty'] <= r['consumed'] <= 1024)
               for r in source_unwritten):
            raise ValueError('Invalid unwritten-source marker counters')
        if any(not (0 <= r['port'] < 8 and
                        0 <= r['empty_with_other_ring_data'] <= r['empty'] <= r['consumed'] <= 1024)
               for r in source_rows):
            raise ValueError('Invalid source-buffer diagnostic counters')
        if len(rates) < 3:
            raise ValueError('Insufficient native audio rate evidence')
        samples = phase.get('stress', {}).get('native_samples', [])
        if samples and phase['stress']['outcome'] != 'completed':
            raise ValueError('Native dense input did not complete')
        # Exact stereo silence is independent of saturation and device underruns.
        # Keep runs in frames: percent alone hides repeated short interruptions.
        zero = np.all(x == 0, axis=1)
        starts = np.flatnonzero(zero & ~np.r_[False, zero[:-1]])
        ends = np.flatnonzero(zero & ~np.r_[zero[1:], False]) + 1
        runs = ends - starts
        rows.append(dict(phase=phase['name'], frames=len(x), pcm_seconds=len(x)/48000,
                         exact_stereo_silence_percent=float(100 * zero.mean()),
                         silence_runs_at_least_one_block=int(np.count_nonzero(runs >= 256)),
                         longest_exact_silence_ms=float(runs.max(initial=0)/48),
                         source_buffer_windows=source_rows,
                         source_marker_windows=source_unwritten,
                         peak=float(np.max(np.abs(safe))), rms=float(np.sqrt(np.mean(safe*safe))),
                         at_full_scale_samples=int(np.count_nonzero(np.abs(safe) >= 1.0)),
                         at_full_scale_percent=float(100*np.count_nonzero(np.abs(safe) >= 1.0)/safe.size),
                         nonfinite_samples=int(np.count_nonzero(~finite)),
                         exact_zero_percent=float(100*np.count_nonzero(safe == 0)/safe.size),
                         large_sample_step_count=int(np.count_nonzero(np.abs(np.diff(safe, axis=0)) > 1.0)),
                         rate_windows=rates, underruns_logged=sum(r['underruns'] for r in rates),
                         preclip_windows=mixes, interior_preclip_windows=interior_mixes,
                         interior_raw_peak=max((r['raw_peak'] for r in interior_mixes), default=None),
                         interior_downmix_peak=max((r['downmix_peak'] for r in interior_mixes), default=None),
                         interior_mixed_peak=max((r['mixed_peak'] for r in interior_mixes), default=None),
                         interior_raw_over=sum(r['raw_over'] for r in interior_mixes) if interior_mixes else None,
                         max_dropped_frames_per_sec=max(r['dropped_frames_per_sec'] for r in rates),
                         native_peak_total_units=max((s.get('total', 0) for s in samples), default=None),
                         native_peak_category_counts=[max((s['counts'][i] for s in samples), default=0) for i in range(8)] if samples else None))
    limiter = d.get('audio_peak_limiter', 0)
    if limiter not in (0, 1):
        raise ValueError('Invalid limiter metadata')
    limiter_lines = [line for line in log.decode('utf-8', 'replace').splitlines()
                     if line.startswith('[audio-limiter] ')]
    if bool(limiter_lines) != bool(limiter):
        raise ValueError('Limiter metadata disagrees with the running audio backend')
    if limiter and any('lookahead_frames=256 sample_rate=48000 ceiling=0.9990 release_ms=150 stereo_linked=1' not in line for line in limiter_lines):
        raise ValueError('Unexpected native limiter configuration')
    result = dict(kind='Postclip game PCM with native audio queue counters; diagnostic only', source=str(args.report),
                  source_sha256=sha(args.report), wave_bytes=raw.stat().st_size, wave_sha256=sha(raw),
                  outcome=d['outcome'], owned_processes_joined=True, phases=rows, fixed=False,
                  audio_peak_limiter=limiter, limiter_configuration_lines=limiter_lines,
                  clock_paced=d.get('clock_paced', 0), max_fps=d.get('max_fps', 30),
                  source_marks=d.get('source_marks', 0), guest_memory_writes=d.get('guest_memory_writes', False),
                  marker_write_scope=d.get('marker_write_scope'),
                  port_parameter_lines=[line for line in log.decode('utf-8', 'replace').splitlines() if line.startswith('[audio-port-param] ')],
                  limitations=['Samples at full scale are a saturation indicator, not a count of proven preclip overloads. Postclip PCM cannot locate clipping in the guest mixer versus HLE downmix.',
                               'Capture writes and hidden scheduling can perturb timing. This is not a listening test or proof of foreground equivalence.',
                               'Exact source silence can be intentional; other nonzero ring slots alone do not prove an indexing error or late producer.',
                               'Preclip windows are assigned by log emission. The first window per phase is excluded from interior metrics because it can contain earlier audio.'])
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    fields = ('phase', 'pcm_seconds', 'peak', 'rms', 'at_full_scale_percent', 'nonfinite_samples', 'underruns_logged', 'max_dropped_frames_per_sec', 'native_peak_total_units', 'interior_raw_peak', 'interior_downmix_peak', 'interior_mixed_peak', 'interior_raw_over')
    print(json.dumps(dict(out=str(args.out), phases=[{k: r[k] for k in fields} for r in rows])))


if __name__ == '__main__':
    main()
