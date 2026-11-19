"""Match read-only native movie-handle samples to original BIK headers.

Positions describe the guest decoder's frame fields, not proof of the exact
frame currently presented by the asynchronous renderer. No guessed host timer.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
import struct

try:
    from .formats import sha
except ImportError:
    from formats import sha


def movie_headers(root: Path) -> list[dict]:
    result = []
    for path in sorted(root.glob('*.bik')):
        with path.open('rb') as stream:
            header = stream.read(40)
        if len(header) != 40 or header[:4] != b'BIKi':
            raise ValueError(f'Unsupported/truncated original BIK header: {path.name}')
        words = struct.unpack('<10I', header)
        if words[1] + 8 != path.stat().st_size or not all(words[i] for i in (2, 5, 6, 7, 8)):
            raise ValueError(f'Original BIK dimensions/rate/length invalid: {path.name}')
        result.append({'file': path.name, 'width': words[5], 'height': words[6],
                       'frames': words[2], 'rate_numerator': words[7],
                       'rate_denominator': words[8], 'file_bytes_minus_8': words[1],
                       'header_sha256': sha(header)})
    if not result:
        raise ValueError('No original BIK files found')
    return result


def signature(row: dict) -> tuple:
    return tuple(row[key] for key in ('width', 'height', 'frames', 'rate_numerator',
                                     'rate_denominator', 'file_bytes_minus_8'))


def map_observation(observation: dict, movies: list[dict]) -> dict:
    candidates = defaultdict(list)
    for row in movies:
        candidates[signature(row)].append(row['file'])
    result = []
    for sample in observation['records']:
        row = {key: sample[key] for key in ('wall_seconds', 'active', 'handle', 'speed')}
        row.update({key: sample[key] for key in ('paused_raw', 'drawn_raw') if key in sample})
        if not sample['active']:
            if sample['handle'] != '0x00000000':
                row['note'] = 'Inactive manager can retain a handle; it was not dereferenced'
            result.append(row)
            continue
        words = sample['header_words']
        if len(words) != 32:
            raise ValueError('Native handle sample must contain exactly 32 words')
        key = (words[0], words[1], words[2], words[5], words[6], words[10])
        matches = candidates.get(key, [])
        if len(matches) != 1:
            raise ValueError(f'Native handle does not uniquely identify an original BIK: {matches}')
        frame, previous = words[3], words[4]
        if not 1 <= frame <= words[2] + 1 or not 0 <= previous <= words[2]:
            raise ValueError('Native frame fields outside original BIK frame range')
        rate = words[5] / words[6]
        row.update(movie=matches[0], frame_number=frame, previous_frame_number_raw=previous,
                   rate_numerator=words[5], rate_denominator=words[6],
                   decoder_position_seconds=(frame - 1) / rate,
                   previous_frame_position_seconds_candidate=((previous - 1) / rate if previous else None))
        result.append(row)
    active = [row for row in result if row['active']]
    rate = None
    if len(active) > 1 and len({(r['movie'], r['handle'], r['speed']) for r in active}) == 1:
        first, last = active[0], active[-1]
        elapsed = last['wall_seconds'] - first['wall_seconds']
        if elapsed > 0 and last['frame_number'] >= first['frame_number']:
            rate = (last['frame_number'] - first['frame_number']) / elapsed
    return {'scope': 'Native decoder frame position only; final presentation alignment and cue boundaries remain unverified.',
            'records': result, 'observed_decoder_frames_per_wall_second': rate,
            'host_timer_used_for_cue_position': False, 'presented_frame_alignment_verified': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--movies', type=Path, required=True)
    parser.add_argument('--observation', type=Path, action='append', default=[])
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise FileExistsError('Existing native clock evidence is preserved')
    movies = movie_headers(args.movies)
    observations = []
    for path in args.observation:
        observed = json.loads(path.read_text(encoding='utf-8-sig'))
        mapped = map_observation(observed, movies)
        mapped.update(source=str(path), source_sha256=sha(path.read_bytes()))
        observations.append(mapped)
    result = {'format': 1, 'movie_headers': movies, 'movie_count': len(movies),
              'unique_header_signatures': len({signature(row) for row in movies}),
              'observations': observations, 'game_or_video_resources_modified': False}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'movies': len(movies), 'unique_signatures': result['unique_header_signatures'],
                      'observations': [{'file': row['source'], 'decoder_fps': row['observed_decoder_frames_per_wall_second']}
                                       for row in observations]}))
