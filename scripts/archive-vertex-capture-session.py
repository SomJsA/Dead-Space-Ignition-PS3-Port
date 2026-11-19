"""Archive a stopped diagnostic session and verify its real draw capture identity."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]

def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding='utf-8-sig'))

def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()

def inside(value: str | Path) -> Path:
    p = Path(value).resolve()
    p.relative_to(ROOT)
    return p

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', required=True)
    parser.add_argument('--capture', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--session', type=Path, default=ROOT/'artifacts/probe-current.json')
    args = parser.parse_args()
    capture, output, session_path = inside(args.capture), inside(args.out), inside(args.session)
    session = load(session_path)
    arm_path = Path(str(capture) + '.trigger')
    arm, done = load(arm_path), load(capture/'capture.done.json')
    executable = inside(session['executable'])
    actual_hash = digest(executable)
    if session['profile'] != args.profile or arm['profile'] != args.profile:
        raise ValueError('Requested profile differs from session/capture')
    if session['pid'] != arm['pid'] or session['stamp'] != arm['session']:
        raise ValueError('Capture process/session identity mismatch')
    if actual_hash != session['executable_sha256'] or actual_hash != arm['executable_sha256']:
        raise ValueError('Captured executable identity differs from current binary')
    speed_path = inside(session['speed'])
    speed = float(speed_path.read_text(encoding='utf-8-sig').strip())
    if speed != 1 or arm['speed'] != 1 or not session['speed_reset_to_one']:
        raise ValueError('Expected 1x gameplay speed control')
    if 'own Probe stopped' not in session['stage']:
        raise ValueError('Archive only after the owning cohort has stopped its process')
    if (arm['render_width'], arm['render_height']) != (3840, 2160):
        raise ValueError('Expected actual 4K capture dimensions')
    if session['build_options'].get('PORT_RSX_PACKET_CAPTURE') not in ('True','ON','1'):
        raise ValueError('Expected diagnostic capture build')
    markers = list(capture.glob('draw-*.complete'))
    if len(markers) != done['written'] or not markers:
        raise ValueError('Capture completion count inconsistent')
    for marker in markers:
        meta = load(capture/(marker.stem+'.json'))
        if meta['pid'] != session['pid'] or (meta['render_width'],meta['render_height']) != (3840,2160):
            raise ValueError('Saved draw differs from the armed PID/render dimensions')
    native_resolution = False
    with inside(session['stderr']).open('r', encoding='utf-8', errors='replace') as stream:
        for line in stream:
            if '[NATIVE-RES] guest=1280x720 output=3840x2160 scale=3 ' in line:
                native_resolution = True
    if not native_resolution:
        raise ValueError('Actual native resolution log not present')
    output.mkdir(exist_ok=False)
    paths = {session_path, inside(ROOT/'artifacts'/('probe-session-'+session['stamp']+'.json')),arm_path,speed_path}
    for key in ('stdout','stderr','launcher_stdout','launcher_stderr','process_manifest'):
        if session.get(key):
            paths.add(inside(session[key]))
    for path in (ROOT/'artifacts').glob(args.profile+'*'):
        if path.is_file() and path.suffix.lower() in ('.json','.jsonl','.txt','.log','.csv'):
            paths.add(path.resolve())
        elif path.is_dir() and path.name.endswith('-measurement'):
            paths.update(p.resolve() for p in path.rglob('*') if p.is_file() and
                p.suffix.lower() in ('.json','.jsonl','.txt','.log','.csv'))
    hashes = {}
    for source in sorted(paths):
        relative = source.relative_to(ROOT/'artifacts')
        destination = output/relative
        destination.parent.mkdir(parents=True,exist_ok=True)
        with source.open('rb') as src, destination.open('xb') as dst:
            shutil.copyfileobj(src,dst)
        hashes[str(relative)] = dict(source=str(source.relative_to(ROOT)),sha256=digest(destination),bytes=source.stat().st_size)
    report = dict(profile=args.profile,session=session['stamp'],pid=session['pid'],
        executable_sha256=actual_hash,asset=session['observed_gameplay_asset'],draws=done['written'],
        actual_native_resolution_verified=True,dimensions=[3840,2160],speed_control=speed,
        files=hashes,performance_validated=False,synchronization_proven=False,
        limitation='Speed control is recorded at arm and after stop; source postchecks are bounded observations, not a general synchronization proof.')
    with (output/'archive.json').open('x',encoding='utf-8') as stream:
        json.dump(report,stream,indent=2)
        stream.write('\n')
    print(json.dumps({k:report[k] for k in ('profile','session','asset','draws','dimensions','speed_control')}))

if __name__ == '__main__':
    main()
