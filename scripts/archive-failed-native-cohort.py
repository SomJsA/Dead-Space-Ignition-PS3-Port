"""Retain stopped failed native evidence without converting its outcome to pass."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import struct

ROOT=Path(__file__).resolve().parents[1]
ART=ROOT/'artifacts'


def load(path):return json.loads(path.read_text(encoding='utf-8-sig'))


def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cohort',type=Path,required=True);parser.add_argument('--native-report',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True);args=parser.parse_args()
    out=args.out.resolve();assert out.is_relative_to(ART.resolve());out.mkdir(exist_ok=False)
    request=load(args.cohort/'request.json');report=load(args.native_report);session=report['session']
    assert session['kind']=='hidden-native-probe' and session['executable_sha256']==request['executable_sha256']
    assert report['outcome']=='Native target was not reached in the expected running interval'
    assert re.fullmatch('tr-stress-120-[a-z]{3}-20261113',session['profile'])
    files={}

    def copy(source,target):
        source=source.resolve();assert source.is_relative_to(ART.resolve())
        expected=sha(source);target.parent.mkdir(parents=True,exist_ok=True)
        if target.exists():raise ValueError('Existing failed evidence preserved')
        shutil.copyfile(source,target)
        assert sha(source)==sha(target)==expected,'Source changed during failure archive'
        files[str(target.relative_to(out))]=dict(source=str(source.relative_to(ROOT)),sha256=expected)

    for field in ('stdout','stderr'):
        copy(Path(session[field]),out/Path(session[field]).name)
    copy(ART/('probe-session-'+session['stamp']+'.json'),out/'session.json')
    for path in args.native_report.parent.rglob('*'):
        if path.is_file():copy(path,out/'native-prefix'/path.relative_to(args.native_report.parent))
    profile=ART/'profiles'/session['profile']/'dev_hdd0/home/00000001/savedata/NPUB30269-SAVEDATA/PROFILE.DAT'
    copy(profile,out/'private-PROFILE.DAT')
    binaries=[path for path in sorted((out/'native-prefix').glob('prefix-read-*.bin')) if path.stat().st_size==0x500]
    last=binaries[-1].read_bytes();course=struct.unpack_from('>f',last,0x424)[0];phase=struct.unpack_from('>I',last,0x4e0)[0]
    assert phase==0 and course>180 and report['prefix'][-2]['course']<160
    result=dict(state='failed_native_prefix_preserved_not_passed',pid=session['pid'],session_stamp=session['stamp'],
                executable_sha256=request['executable_sha256'],files=files,native_outcome=report['outcome'],
                last_course=course,last_phase=phase,target_course=160,allowed_upper=180,
                last_sample_gap_seconds=report['prefix'][-1]['elapsed_seconds']-report['prefix'][-2]['elapsed_seconds'],
                profile_before_sha256=report.get('profile_before_sha256'),private_profile_after_sha256=sha(profile),
                game_acceptance=False,performance_validated=False,goal_complete=False,
                limitation='Observed prefix-window overshoot is preserved as a failed validation, not evidence of game speed equivalence or a performance improvement.')
    (out/'report.json').write_text(json.dumps(result,indent=2))
    print(json.dumps({k:result[k] for k in ('state','last_course','last_phase','last_sample_gap_seconds')}))


if __name__=='__main__':main()
