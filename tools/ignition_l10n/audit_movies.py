"""Read-only periodic sampling of every Bink movie for English OCR review.

This is a sampled visual audit, not proof that every transient frame or word
was extracted. Native subtitle TEXT is audited separately. Game files and
existing review workbooks are never modified.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess


def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def audit(root: Path, inventory: Path, output: Path, fps: int) -> dict:
    source = json.loads(inventory.read_text(encoding='utf-8-sig'))
    output.mkdir(parents=True, exist_ok=True)
    movies, frames, unique = [], [], {}
    for item in source:
        video = (root / item['file']).resolve()
        if not video.is_relative_to(root.resolve()) or video.stat().st_size != item['bytes']:
            raise ValueError('Movie path or inventory changed')
        fingerprint = sha(video)
        folder = output / video.stem
        marker = folder / 'complete.json'
        if marker.exists():
            movie = json.loads(marker.read_text(encoding='utf-8'))
            if movie['source_sha256'] != fingerprint or movie['fps'] != fps:
                raise ValueError('Previously sampled source/settings changed')
        else:
            if folder.exists():
                raise FileExistsError(f'Partial movie evidence is preserved: {folder}')
            if shutil.disk_usage(output).free < 1200 * 1024 ** 2:
                raise RuntimeError('Preserving at least 1.2 GB free; partial audit can resume')
            folder.mkdir()
            command = ['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error',
                       '-threads', '1', '-i', str(video), '-an', '-vf', f'fps={fps}',
                       '-threads', '1', '-q:v', '5', str(folder / 'frame_%05d.jpg')]
            result = subprocess.run(command, capture_output=True, timeout=180)
            (folder / 'ffmpeg.log').write_bytes(result.stderr)
            if result.returncode:
                raise RuntimeError(f'Movie decode failed: {video.name}')
            pictures = sorted(folder.glob('frame_*.jpg'))
            if not pictures:
                raise ValueError('Movie decoded no sample frames')
            movie = {'file': item['file'], 'source_sha256': fingerprint,
                     'seconds': float(item['format']['duration']), 'fps': fps,
                     'sample_frames': len(pictures), 'command': command}
            marker.write_text(json.dumps(movie, indent=2)+'\n', encoding='utf-8')
        movies.append(movie)
        for index, picture in enumerate(sorted(folder.glob('frame_*.jpg'))):
            digest = sha(picture)
            first = unique.setdefault(digest, str(picture.resolve()))
            frames.append({'movie': movie['file'], 'source_sha256': fingerprint,
                           'sample_index': index, 'nominal_seconds': index / fps,
                           'picture': str(picture.resolve()), 'picture_sha256': digest,
                           'ocr_picture': first})
        print(json.dumps({'movie': video.name, 'frames': movie['sample_frames'],
                          'complete_movies': len(movies)}, ensure_ascii=False), flush=True)
    manifest = output / 'ocr-inputs.json'
    manifest.write_text(json.dumps(list(unique.values()), indent=2), encoding='utf-8')
    report = {'format': 1, 'scope': 'Periodic samples of every movie; transient text between samples can be missed.',
              'all_visual_text_complete': False, 'game_resources_modified': False,
              'fps': fps, 'movies': movies, 'frames': frames,
              'counts': {'movies': len(movies), 'samples': len(frames), 'unique': len(unique)},
              'ocr_manifest': str(manifest.resolve()),
              'remaining': ['Run OCR and manually review candidates',
                            'Check rapid/transient text between periodic samples',
                            'Transcribe, translate and repack confirmed movie artwork separately']}
    (output / 'audit.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    return report


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--inventory', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--fps', type=int, choices=(1, 2, 4), default=2)
    a = p.parse_args()
    result = audit(a.root, a.inventory, a.output, a.fps)
    print(json.dumps(result['counts']))
