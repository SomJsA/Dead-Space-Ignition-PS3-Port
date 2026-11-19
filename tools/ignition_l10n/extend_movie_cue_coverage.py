"""Extend draft intervals to include observed OCR positives; leave every pixel unchanged."""
from __future__ import annotations
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import struct


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def extend(manifest_path: Path, evidence_path: Path, output: Path) -> dict:
    if output.exists():
        raise FileExistsError('Existing cue builds and user edits are preserved')
    manifest_bytes = manifest_path.read_bytes()
    original = json.loads(manifest_bytes.decode('utf-8-sig'))
    evidence_bytes = evidence_path.read_bytes()
    evidence = json.loads(evidence_bytes.decode('utf-8-sig'))
    if evidence['cue_manifest_sha256'] != sha(manifest_bytes):
        raise ValueError('OCR evidence belongs to another compiled draft')
    if original['timing_approved'] or original['native_visual_acceptance']:
        raise ValueError('Only unapproved drafts can be extended automatically')
    baseline = (manifest_path.parent / 'movie-cues.bin').read_bytes()
    if sha(baseline) != original['binary_sha256'] or len(baseline) != original['bytes']:
        raise ValueError('Baseline binary identity differs')
    magic, size, count, record_at, stride, payload_at, flags = struct.unpack_from('<8s6I', baseline)
    if (magic, size, count, record_at, stride, payload_at, flags) != (
            b'IGCUE001', len(baseline), len(original['cues']), 64, 64, 64 + count * 64, 1):
        raise ValueError('Expected immutable production draft layout')
    if not 1 <= count <= 32 or len(baseline) > 64 * 1024 * 1024:
        raise ValueError('Baseline exceeds native bounded parser limits')
    rows = {row['cue_id']: row for row in evidence['ranges']}
    ids = {cue['id'] for cue in original['cues']}
    if len(rows) != len(evidence['ranges']) or len(ids) != count or set(rows) != ids:
        raise ValueError('OCR cue IDs missing, duplicated or unknown')
    result = deepcopy(original)
    data, allowed, changes, payloads = bytearray(baseline), set(), [], []
    for index, cue in enumerate(result['cues']):
        at = 64 + index * 64
        words = struct.unpack_from('<16I', baseline, at)
        if (tuple(cue['header_signature']), cue['first'], cue['end'], cue['tile_width'], cue['tile_height']) != (
                words[:6], words[6], words[7], words[10], words[11]):
            raise ValueError('Manifest record differs from native bytes')
        if words[14:] != (1, 0) or words[12] < payload_at or words[13] != words[10] * words[11] * 4:
            raise ValueError('Unexpected cue flags or pixel span')
        end_at = words[12] + words[13]
        if end_at > len(baseline) or sha(baseline[words[12]:end_at]) != cue['rgba_sha256']:
            raise ValueError('Baseline glyph pixels differ')
        if any(words[12] < high and end_at > low for low, high in payloads):
            raise ValueError('Overlapping cue pixel payloads')
        payloads.append((words[12], end_at))
        row = rows[cue['id']]
        if row['draft'] != [cue['first'], cue['end']] or row['timing_approved']:
            raise ValueError('OCR evidence uses different draft timing or claims approval')
        extent = row['positive_extent']
        if extent is None:
            continue
        if (not isinstance(extent, list) or len(extent) != 2 or any(type(v) is not int for v in extent)
                or not row['audited_band'][0] <= extent[0] < extent[1] <= row['audited_band'][1] <= words[2]):
            raise ValueError('Positive extent outside its audited source band')
        first, end = min(cue['first'], extent[0]), max(cue['end'], extent[1])
        if not 0 <= first < end <= words[2]:
            raise ValueError('Extended interval exceeds original movie')
        if (first, end) == (cue['first'], cue['end']):
            continue
        changes.append(dict(id=cue['id'], before=[cue['first'], cue['end']], after=[first, end],
                            reason='Include recognized source text outside nominal 2-fps span; visibility boundaries remain unverified'))
        cue.update(first=first, end=end, timing='Draft interval extended to include per-frame OCR positives; not verified visibility boundaries')
        struct.pack_into('<2I', data, at + 24, first, end)
        allowed.update(range(at + 24, at + 32))
    # The parser rejects overlapping intervals for the same movie. Check before writing.
    for i, left in enumerate(result['cues']):
        for right in result['cues'][i+1:]:
            if left['header_signature'] == right['header_signature'] and left['first'] < right['end'] and right['first'] < left['end']:
                raise ValueError('Extending these cues would overlap; manual timing required')
    differences = [i for i, (a, b) in enumerate(zip(baseline, data)) if a != b]
    if not changes or any(i not in allowed for i in differences):
        raise ValueError('Expected interval-only changes')
    result.update(binary_sha256=sha(data), baseline_binary_sha256=sha(baseline),
                  baseline_manifest_sha256=sha(manifest_bytes), coverage_evidence_sha256=sha(evidence_bytes),
                  interval_changes=changes, changed_bytes=len(differences), glyph_pixels_byte_identical=True,
                  timing_approved=False, native_visual_acceptance=False)
    fixture = None
    if 'probe_fixture' in original:
        fixture = (manifest_path.parent / 'probe-fixture.bin').read_bytes()
        if sha(fixture) != original['probe_fixture']['binary_sha256']:
            raise ValueError('Separate synthetic fixture identity differs')
    output.mkdir(parents=True)
    (output / 'movie-cues.bin').write_bytes(data)
    if fixture is not None:
        (output / 'probe-fixture.bin').write_bytes(fixture)
    (output / 'manifest.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--evidence', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    result = extend(args.manifest, args.evidence, args.out)
    print(json.dumps(dict(extended_cues=len(result['interval_changes']), changed_bytes=result['changed_bytes'],
                          binary_sha256=result['binary_sha256'], glyph_pixels_byte_identical=True, timing_approved=False)))
