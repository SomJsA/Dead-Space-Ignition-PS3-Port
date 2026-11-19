"""Add reviewed English movie artwork candidates without changing native text."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import re

# Transcriptions are tied to inspected artwork, not inferred subtitle dialogue.
# No row is approved and none is automatically imported into Bink movie data.
EVENTS = [
    ('comic1_5', 'id-message', None, 'ID Encoded.\nREADY TO RISE\nF. Delille',
     'ID 已编码。\n准备复苏\nF. Delille', '待校对', '红色身份屏；姓名保留拉丁字母。RISE 的剧情语境待人工校对。'),
    ('comic2b_1', 'terminal-status', None, 'status: ready',
     '状态：就绪', '待核对', '多帧 OCR 一致指向此状态字样；低清蓝屏局部难读，仍需人工逐帧确认转写。'),
    ('comic3a_2', 'sector-sign', None, 'SECTOR 49',
     '49 区', '需人工转写', '区号已读图确认；下方诊所牌部分裁切，未擅自补全为完整英文，仍需检查。'),
    ('comic3a_6', 'danger-sign', 'ANGER', 'DANGER',
     '危险', '待校对', '通道中的危险标志；读图核对并与多帧 OCR 对照。'),
    ('comic3a_6', 'id-message', 'elill|elili', 'ID Encoded.\nF. Delille',
     'ID 已编码。\nF. Delille', '待校对', '身份屏标签与姓名；并未推断画面之外的其它信息。'),
    ('comic3b_4', 'id-message', None, 'ID Encoded.',
     'ID 已编码。', '待校对', '已读图纠正 OCR 的 IP/Enceee 等误识别。'),
    ('comic3c_5', 'id-message', None, 'ID Encoded.\nHE AWAITS\nF. Delille',
     'ID 已编码。\n他在等待\nF. Delille', '待校对', '红色身份屏；HE 的指代和宗教语境待校对，姓名保留。'),
    ('comic3c_6', 'psyche-sign', None, 'PSYCHE DEVELOPMENT',
     '心智开发', '待校对', '已读图转写；OCR 原本误识别成混合拉丁字符，语境译法待校对。'),
    ('comic3d_5', 'door-status', 'DOOR LOCKED', 'DOOR LOCKED',
     '门已锁定', '待校对', '六个采样帧 OCR 一致；红色门禁画面文字，译文尚未绘入视频。'),
    ('comic3d_5', 'psyche-sign', '.{15}', 'PSYCHE DEVELOPMENT',
     '心智开发', '待校对', '与另一分支共用的背景招牌；已读图核对，OCR 原本为乱码。'),
    ('eahd', 'studio-logo', None, 'VISCERAL GAMES',
     '', '保留原图', '工作室标志；保留原商标图，不重绘为中文。'),
]


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def review(audit_path: Path, ocr_path: Path, assets_path: Path, out: Path) -> dict:
    if out.exists():
        raise FileExistsError('Existing movie proofreading data is preserved')
    audit = json.loads(audit_path.read_text(encoding='utf-8'))
    assets = json.loads(assets_path.read_text(encoding='utf-8'))
    if '视频英文核对' in assets['review_sheets']:
        raise ValueError('Existing movie edits must be imported before merging')
    recognized_rows = list(map(json.loads, ocr_path.read_text(encoding='utf-8-sig').splitlines()))
    ocr = {r['file']: r for r in recognized_rows}
    if len(ocr) != audit['counts']['unique'] or len(ocr) != len(recognized_rows):
        raise ValueError('Movie OCR coverage is incomplete or duplicated')
    frames = {}
    for frame in audit['frames']:
        recognized = ocr[frame['ocr_picture']]
        if recognized['input_sha256'] != frame['picture_sha256']:
            raise ValueError('Movie sample identity changed')
        frames.setdefault(Path(frame['movie']).stem, []).append((frame, recognized))
    rows = []
    for movie, key, pattern, text, machine, status, notes in EVENTS:
        matches = [(frame, row) for frame, row in frames[movie]
                   if re.search(r'[A-Za-z]{3}', row['text'])
                   and (pattern is None or re.search(pattern, row['text'], re.I))]
        if not matches:
            raise ValueError(f'Reviewed movie event no longer matches OCR: {movie}/{key}')
        frame = matches[len(matches)//2][0]
        if digest(Path(frame['picture']).read_bytes()) != frame['picture_sha256']:
            raise ValueError('Reviewed artwork sample was modified')
        start, end = matches[0][0]['nominal_seconds'], matches[-1][0]['nominal_seconds']
        rows.append({'id': f"VIDEO:{frame['source_sha256'][:16]}:{key}",
                     'source_display': text, 'source_sha256': digest(text.encode('utf-8')),
                     'machine': machine, 'human': '', 'status': status,
                     'notes': notes+' 2 fps 定时采样；非逐帧穷尽证明，未修改游戏视频。',
                     'resource': frame['movie'], 'key': f'{start:.1f}–{end:.1f} s / {key}',
                     'resource_sha256': frame['source_sha256'], 'detail': frame['picture'],
                     'ocr_raw': '\n'.join(dict.fromkeys(row['text'] for _, row in matches)),
                     'sample_seconds': [f['nominal_seconds'] for f, _ in matches],
                     'import_supported': False})
    assets['review_sheets']['视频英文核对'] = rows
    english_frames = sum(bool(re.search('[A-Za-z]{3}', row['text'])) for row in ocr.values())
    movie_info = {m['file']: m for m in audit['movies']}
    for file in assets['files']:
        if file['file'] in movie_info:
            movie = movie_info[file['file']]
            if file['sha256'] != movie['source_sha256']:
                raise ValueError('Movie differs from original directory inventory')
            file['coverage'] = f"2fps：{movie['sample_frames']}帧已OCR；非逐帧核对"
    assets['movie_audit'] = {'counts': dict(audit['counts'], english_ocr_frames=english_frames,
                                         reviewed_events=len(rows)),
                             'audit_sha256': digest(audit_path.read_bytes()),
                             'ocr_sha256': digest(ocr_path.read_bytes()),
                             'all_visual_text_complete': False, 'fps': audit['fps'],
                             'scope': audit['scope']}
    assets['remaining'] = ['视频采样间的快速闪现文字仍需逐帧核对；本轮不宣称穷尽',
                           '诊所标牌裁切文字、蓝屏 status 转写待人工确认',
                           '图片/视频文字须另行重绘回封，脚本候选仍须运行时证实']
    assets['all_visual_text_complete'] = False
    assets['game_resources_modified'] = False
    out.write_text(json.dumps(assets, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    return assets


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--audit', type=Path, required=True)
    p.add_argument('--ocr', type=Path, required=True)
    p.add_argument('--assets', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    result = review(a.audit, a.ocr, a.assets, a.out)
    print(json.dumps(result['movie_audit']['counts']))
