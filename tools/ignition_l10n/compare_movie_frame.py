"""Numerically match a frozen native final frame to nearby original BIK frames.

References and scores stay on disk; this is not manual visual acceptance.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import struct
import subprocess

import numpy as np
from PIL import Image

try:
    from .formats import sha
except ImportError:
    from formats import sha


def compare(native: Path, movie: Path, observation: Path, output: Path,
            radius: int = 14, ffmpeg: str = 'ffmpeg') -> dict:
    if output.exists():
        raise FileExistsError('Existing alignment evidence is preserved')
    if not 1 <= radius <= 60:
        raise ValueError('Reference radius must be 1..60 original frames')
    observed = json.loads(observation.read_text(encoding='utf-8-sig'))
    samples = observed['records']
    if len(samples) < 2 or any(not row['active'] for row in samples):
        raise ValueError('At least two active native decoder samples are needed')
    frames = {row['header_words'][3] for row in samples}
    signatures = {tuple(row['header_words'][i] for i in (0, 1, 2, 5, 6, 10)) for row in samples}
    if len(frames) != 1 or len(signatures) != 1 or len({row['handle'] for row in samples}) != 1:
        raise ValueError('Native movie/frame changed; comparison needs a frozen source')
    with movie.open('rb') as stream:
        raw = stream.read(40)
    if len(raw) != 40 or raw[:4] != b'BIKi':
        raise ValueError('Expected original BIKi movie')
    h = struct.unpack('<10I', raw)
    if (h[5], h[6], h[2], h[7], h[8], h[1]) != next(iter(signatures)) or h[1] + 8 != movie.stat().st_size:
        raise ValueError('Reference BIK does not match the native decoder identity')
    with Image.open(native) as source:
        pixels = np.asarray(source.convert('RGB'), dtype=np.float32)
    if pixels.shape != (h[6], h[5], 3):
        raise ValueError('Compare the native final frame at original resolution')
    frame = next(iter(frames))
    # Centre around the first observed candidate offset; search on both sides.
    # The reported best frame and actual offset still come from the scores.
    first, last = max(0, frame - 2 - radius), min(h[2] - 1, frame - 2 + radius)
    output.mkdir(parents=True)
    command = [ffmpeg, '-nostdin', '-hide_banner', '-loglevel', 'error', '-threads', '1',
               '-i', str(movie), '-an', '-vf', f'select=between(n\\,{first}\\,{last})',
               '-fps_mode', 'passthrough', '-threads', '1', '-start_number', str(first),
               str(output / 'frame_%05d.png')]
    (output / 'command.json').write_text(json.dumps(command, indent=2), encoding='utf-8')
    subprocess.run(command, check=True)
    # Exclude the bottom native dialogue region and screen edges. Keep the
    # same proportional ROI for other resolutions; do not resize either image.
    width, height = h[5], h[6]
    box = (width // 16, height * 5 // 72, width * 15 // 16, height * 55 // 72)
    def roi(data):
        return data[box[1]:box[3]:2, box[0]:box[2]:2]
    def gray(data):
        return data[..., 0] * .299 + data[..., 1] * .587 + data[..., 2] * .114
    target = roi(pixels)
    target_gray = gray(target)
    nx, ny = np.diff(target_gray, axis=1), np.diff(target_gray, axis=0)
    scores = []
    for path in sorted(output.glob('frame_*.png')):
        with Image.open(path) as image:
            image_pixels = np.asarray(image.convert('RGB'), dtype=np.float32)
        if image_pixels.shape != pixels.shape:
            raise ValueError('Reference frame dimensions changed')
        reference = roi(image_pixels)
        delta = target - reference
        offset = np.median(delta, axis=(0, 1))
        g = gray(reference)
        scores.append({'source_zero_based_frame': int(path.stem.split('_')[-1]),
                       'rgb_mad': float(np.abs(delta).mean()),
                       'channel_centered_rgb_mad': float(np.abs(delta - offset).mean()),
                       'edge_mad': float((np.abs(nx - np.diff(g, axis=1)).mean() + np.abs(ny - np.diff(g, axis=0)).mean()) / 2),
                       'native_minus_reference_channel_medians': offset.tolist()})
    if len(scores) != last - first + 1:
        raise ValueError('Reference extraction did not produce the complete frame window')
    best = {metric: min(scores, key=lambda row: row[metric])
            for metric in ('rgb_mad', 'channel_centered_rgb_mad', 'edge_mad')}
    rgb_order = sorted(scores, key=lambda row: row['rgb_mad'])
    matching_best = len({row['source_zero_based_frame'] for row in best.values()}) == 1
    result = {'scope': 'Numerical native frozen final-frame comparison; no manual visual acceptance or general running-renderer queue proof.',
              'movie': str(movie), 'native_final_frame': str(native),
              'native_final_frame_sha256': sha(native.read_bytes()),
              'observation': str(observation), 'observation_sha256': sha(observation.read_bytes()),
              'native_frame_number': frame,
              'native_previous_frame_numbers_raw': sorted({row['header_words'][4] for row in samples}),
              'all_native_pause_flags_one': (all(row['paused_raw'] == 1 for row in samples)
                                             if all('paused_raw' in row for row in samples) else None),
              'roi': box, 'scores': scores, 'best': best,
              'all_three_metrics_same_best_frame': matching_best,
              'best_frame_unique_for_all_metrics': all(
                  sum(abs(row[metric] - best[metric][metric]) < 1e-7 for row in scores) == 1
                  for metric in best),
              'frame_number_minus_best_source_index': frame - best['rgb_mad']['source_zero_based_frame'],
              'runner_up_rgb_mad': rgb_order[1]['rgb_mad'],
              'manual_visual_acceptance': False}
    (output / 'report.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--native', type=Path, required=True)
    parser.add_argument('--movie', type=Path, required=True)
    parser.add_argument('--observation', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--radius', type=int, default=14)
    parser.add_argument('--ffmpeg', default='ffmpeg')
    args = parser.parse_args()
    result = compare(args.native, args.movie, args.observation, args.out, args.radius, args.ffmpeg)
    print(json.dumps({key: result[key] for key in ('native_frame_number', 'all_native_pause_flags_one',
        'best', 'all_three_metrics_same_best_frame', 'frame_number_minus_best_source_index', 'runner_up_rgb_mad')}))
