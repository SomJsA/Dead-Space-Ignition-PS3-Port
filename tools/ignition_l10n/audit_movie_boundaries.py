"""Decode every source frame around draft movie-label spans for file-only OCR.

This refines review evidence; it never approves timing, rewrites workbooks or
changes movie/cue files. Frames outside the selected bands remain unaudited.
"""
from __future__ import annotations

import argparse
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import subprocess

try:
    from .movie_clock import movie_headers, signature
except ImportError:
    from movie_clock import movie_headers, signature


def sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def audit(movies: Path, cues: Path, output: Path, padding_seconds: int, selected: list[str]) -> dict:
    if not 1 <= padding_seconds <= 5:
        raise ValueError('Padding must be between one and five seconds')
    source = json.loads(cues.read_text(encoding='utf-8-sig'))
    headers = {h['file']: h for h in movie_headers(movies)}
    rows = source['cues']
    if selected:
        if len(set(selected)) != len(selected) or set(selected) - {r['id'] for r in rows}:
            raise ValueError('Unknown or duplicate selected cue IDs')
        rows = [r for r in rows if r['id'] in selected]
    if not rows:
        raise ValueError('No movie cues selected')
    if output.exists():
        raise FileExistsError('Existing boundary evidence is preserved; use a new output directory')
    if shutil.disk_usage(output.parent).free < 2 * 1024 ** 3:
        raise RuntimeError('Preserving at least 2 GiB free before decoding')
    prepared, seen, fingerprints = [], set(), {}
    for cue in rows:
        movie = cue['movie']
        if Path(movie).name != movie or movie not in headers or cue['id'] in seen:
            raise ValueError('Unsafe movie name or duplicate cue')
        seen.add(cue['id'])
        h = headers[movie]
        if tuple(cue['header_signature']) != signature(h):
            raise ValueError('Original movie header differs from the compiled draft')
        if movie not in fingerprints:
            fingerprints[movie] = sha(movies / movie)
        if fingerprints[movie] != cue['source_resource_sha256']:
            raise ValueError('Original movie bytes differ from the reviewed source')
        if not 0 <= cue['first'] < cue['end'] <= h['frames']:
            raise ValueError('Draft frame span outside the movie')
        pad = math.ceil(Fraction(h['rate_numerator'], h['rate_denominator']) * padding_seconds)
        first, end = max(0, cue['first'] - pad), min(h['frames'], cue['end'] + pad)
        key = cue['id'].split(':')[-1]
        if not re.fullmatch(r'[a-z0-9-]+', key):
            raise ValueError('Unsafe cue key')
        prepared.append((cue, h, first, end, f'{Path(movie).stem}-{key}'))
    output.mkdir()
    frames, ranges, unique = [], [], {}
    for cue, h, first, end, folder_name in prepared:
        folder = output / folder_name
        folder.mkdir()
        command = ['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error',
                   '-threads', '1', '-i', str((movies / cue['movie']).resolve()), '-an',
                   '-vf', f'trim=start_frame={first}:end_frame={end},setpts=PTS-STARTPTS',
                   '-fps_mode', 'passthrough', '-frames:v', str(end - first),
                   '-threads', '1', '-q:v', '3', '-start_number', str(first),
                   str((folder / 'frame_%06d.jpg').resolve())]
        result = subprocess.run(command, capture_output=True, timeout=180)
        (folder / 'ffmpeg.log').write_bytes(result.stderr)
        if result.returncode:
            raise RuntimeError(f'Original movie decode failed: {folder_name}')
        pictures = sorted(folder.glob('frame_*.jpg'))
        if len(pictures) != end - first:
            raise ValueError(f'Exact frame-band count differs: {folder_name}')
        for index, picture in enumerate(pictures, first):
            if picture.name != f'frame_{index:06d}.jpg':
                raise ValueError('Source-frame sequence is not consecutive')
            fingerprint = sha(picture)
            first_picture = unique.setdefault(fingerprint, str(picture.resolve()))
            frames.append(dict(cue_id=cue['id'], movie=cue['movie'], source_frame=index,
                seconds_numerator=index * h['rate_denominator'], seconds_denominator=h['rate_numerator'],
                picture=str(picture.resolve()), picture_sha256=fingerprint, ocr_picture=first_picture))
        item = dict(cue_id=cue['id'], movie=cue['movie'], source_sha256=fingerprints[cue['movie']],
                    draft_first=cue['first'], draft_end=cue['end'], first=first, end=end,
                    frames=end-first, command=command)
        (folder / 'complete.json').write_text(json.dumps(item, indent=2) + '\n', encoding='utf-8')
        ranges.append(item)
        print(json.dumps({'cue': cue['id'], 'frames': end-first, 'complete': len(ranges)}), flush=True)
    manifest = output / 'ocr-inputs.json'
    manifest.write_text(json.dumps(list(unique.values()), indent=2) + '\n', encoding='utf-8')
    report = dict(format=1, scope='Every decoded source frame in selected draft-label bands, including padding; not an exhaustive audit of the movies.',
                  cues_sha256=sha(cues), padding_seconds=padding_seconds, ranges=ranges, frames=frames,
                  counts=dict(cues=len(ranges), frame_associations=len(frames),
                              unique_source_frames=len({(f['movie'], f['source_frame']) for f in frames}),
                              unique_ocr_images=len(unique)),
                  ocr_manifest=str(manifest.resolve()), timing_approved=False, game_resources_modified=False)
    (output / 'audit.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--movies', type=Path, required=True)
    parser.add_argument('--cues', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--padding-seconds', type=int, choices=range(1, 6), default=2)
    parser.add_argument('--cue-id', action='append', default=[])
    args = parser.parse_args()
    report = audit(args.movies, args.cues, args.out, args.padding_seconds, args.cue_id)
    print(json.dumps(report['counts']))
