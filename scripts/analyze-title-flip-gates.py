"""Bind title flip polling source to frozen PDB and real HC wait stacks."""
import argparse
from collections import Counter
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
TARGETS = {'000134D0', '00013D48', '00013F60', '000E2104', '00012F08', '00040B94',
           '00210308', '00210328', '00210368', '002103E8'}


def load(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def digests(path):
    md5, sha = hashlib.md5(), hashlib.sha256()
    with path.open('rb') as stream:
        for data in iter(lambda: stream.read(1024*1024), b''):
            md5.update(data);sha.update(data)
    return md5.hexdigest(), sha.hexdigest()


def check(ok, why):
    if not ok:
        raise ValueError(why)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    output = args.out.resolve()
    output.mkdir(exist_ok=False)
    (output/'functions').mkdir()
    frozen = ROOT/'artifacts/vertex-compute-game-avx2-20261113-r10'
    manifest = load(frozen/'manifest.json')
    exe, pdb = frozen/'DSIgnitionProbe.exe', frozen/'DSIgnitionProbe.pdb'
    check(digests(exe)[1] == manifest['executable_sha256'] == '05b88d4ea66a4a63ae618f1815a1919316ec60fcc80ae90400227df5e5e7a6f7', 'Wrong r10 executable')
    check(digests(pdb)[1] == manifest['pdb_sha256'], 'Wrong r10 PDB')
    dump = ROOT/'artifacts/performance-research/title-flip-gates-20261113-01/runs/pdb-files/stdout.log'
    checksums = {}
    for line in dump.read_text(encoding='utf-8', errors='replace').splitlines():
        match = re.fullmatch(r'- \(MD5: ([0-9A-F]{32})\) (.+)', line)
        if match:
            path = match[2].replace('\\', '/').lower()
            check(path not in checksums or checksums[path] == match[1].lower(), 'Conflicting compiled checksum')
            checksums[path] = match[1].lower()
    # These checks bind *current* generated PPU text to the already compiled r10
    # image. Excerpts alone would not establish which source was compiled.
    sources = {}
    for path in sorted((ROOT/'port/ds-ignition/recompiled').glob('ppu_recomp*')):
        if path.suffix not in ('.cpp', '.h'):
            continue
        md5, sha = digests(path)
        check(checksums.get(str(path).replace('\\', '/').lower()) == md5, 'Compiled source mismatch: '+str(path))
        sources[str(path.relative_to(ROOT))] = dict(md5=md5, sha256=sha, compiled_pdb_checksum_matches=True)
    historical = ROOT/'artifacts/performance-research/frame-lineage-20261113-01/source-initial/files'
    for relative in ('port/ds-ignition/main.cpp', 'tools/ps3recomp/libs/video/cellGcmSys.c'):
        path = historical/relative
        md5, sha = digests(path)
        check(checksums.get(str(ROOT/relative).replace('\\', '/').lower()) == md5, 'Historical compiled source mismatch: '+relative)
        sources[str(path.relative_to(ROOT))] = dict(md5=md5, sha256=sha, compiled_pdb_checksum_matches=True)
    cpp = ROOT/'port/ds-ignition/recompiled/ppu_recomp_000.cpp'
    excerpts, current, begin, offset, body = {}, None, 0, 0, []
    direct_calls = []
    with cpp.open('rb') as stream:
        for line_number, line in enumerate(stream, 1):
            declaration = re.match(rb'void func_([0-9A-F]{8})\(ppu_context\* ctx\) \{', line)
            if declaration:
                if current in TARGETS:
                    raw = b''.join(body)
                    (output/'functions'/('func_'+current+'.cpp')).write_bytes(raw)
                    excerpts[current] = dict(start_line=begin, end_line=line_number-1, byte_offset=offset,
                                             sha256=hashlib.sha256(raw).hexdigest(), bytes=len(raw))
                current = declaration[1].decode()
                begin = line_number;offset = stream.tell()-len(line);body = []
            if current in TARGETS:
                body.append(line)
            for match in re.finditer(rb'ctx->lr = 0x([0-9A-F]{8}); func_(00210308|00210368|002103E8)\(ctx\)', line):
                direct_calls.append(dict(function=current, line=line_number, lr=match[1].decode(), target=match[2].decode()))
    check(set(excerpts) == TARGETS, 'Missing requested source function')
    gate = (output/'functions/func_00013F60.cpp').read_text(encoding='utf-8', errors='replace')
    check('ctx->gpr[30] + 0xE0' in gate and 'loc_00014130:' in gate and
          'ctx->lr = 0x00014134; func_00210308(ctx);' in gate and
          'ctx->gpr[3] = (int64_t)(int32_t)(0x1E);' in gate and 'goto loc_0001412C' in gate,
          'Expected polling gate source differs')
    archive = ROOT/'artifacts/geometry-rz-hoist-hc-20261113-01/session'
    session = load(archive/'session.json')
    check(session['executable_sha256'] == manifest['executable_sha256'] and session['pdb_sha256'] == manifest['pdb_sha256'], 'Actual session identity differs')
    measured = load(archive/'measurement/report.json')
    measurement = archive/'measurement-inputs'/Path(measured['measurement']['path']).name
    m = load(measurement)
    start = m['clock_start_ticks'];frequency = m['clock_frequency']
    duration = m['cpu_window_seconds'];end = start+round(duration*frequency)
    # This is the same previously captured PPU thread, identified in the raw
    # native sampler report, not a new sampling/benchmark run.
    sample_file = archive/'measurement-inputs/hc-stress-120-vha-20261113-measurement-thread-87584.json'
    report = load(sample_file);sample = report['sampling']
    check(sample['pid'] == session['pid'] and report['session']['stamp'] == session['stamp'] and
          sample['timestamp_frequency'] == frequency and sample['mode'] == 'snapshot-stack-unwind', 'Sampler identity differs')
    timeline = archive/'measurement-inputs'/Path(sample['timeline_file']).name
    base = int(sample['image_base'], 16)
    image = next(mod for mod in sample['modules'] if int(mod['base'], 16) == base)
    with timeline.open(encoding='utf-8-sig') as stream:
        all_rows = list(csv.DictReader(stream))
    check(len(all_rows) == sample['samples'], 'Raw sample count differs')
    rows, addresses, prior = [], set(), 0
    for row in all_rows:
        tick = int(row['timestamp_ticks'])
        check(tick > prior, 'Nonmonotonic native sample clock');prior = tick
        if not start <= tick < end:
            continue
        frames = []
        for index, text in enumerate(row['stack'].strip(';').split(';')):
            address = int(text, 16)
            if base <= address < base+image['size']:
                # Non-leaf PCs are saved return addresses. Attribute the call
                # instruction, avoiding the following source statement.
                rva = address-base-(index > 0)
                frames.append(rva);addresses.add(rva)
        rows.append(dict(tick=tick, frames=frames))
    symbolizer = Path(os.environ['LOCALAPPDATA'])/'Programs/LLVM/bin/llvm-symbolizer.exe'
    command = [str(symbolizer), '--obj='+str(exe), '--pdb='+str(pdb), '--relative-address', '--output-style=JSON']
    inputs = '\n'.join(hex(a) for a in sorted(addresses))+'\n'
    (output/'symbolizer-input.txt').write_text(inputs)
    (output/'symbolizer-command.json').write_text(json.dumps(command, indent=2))
    p = subprocess.run(command, input=inputs.encode(), capture_output=True, check=True, timeout=60)
    (output/'symbolizer.stdout.json').write_bytes(p.stdout)
    (output/'symbolizer.stderr.log').write_bytes(p.stderr)
    at, decoder, symbols = 0, json.JSONDecoder(), {}
    text = p.stdout.decode('utf-8')
    while text[at:].strip():
        at += len(text[at:])-len(text[at:].lstrip())
        records, at = decoder.raw_decode(text, at)
        for record in records if isinstance(records, list) else [records]:
            symbols[int(record['Address'],16)] = record.get('Symbol', [])
    gate_lines, wait_chains, observed = Counter(), Counter(), []
    for row in rows:
        frames = [s for a in row['frames'] for s in symbols[a]]
        names = [s['FunctionName'] for s in frames]
        gates = [s for s in frames if s['FunctionName'].startswith('func_00013F60(')]
        if gates:
            for s in gates:
                gate_lines[(s['FileName'], s['Line'])] += 1
            if 'sys_timer_usleep' in names:
                wait_chains[tuple(names[:8])] += 1
                observed.append(dict(tick=row['tick'], gate=[{k:s.get(k) for k in ('FunctionName','FileName','Line','Column')} for s in gates]))
    check(observed, 'No captured wait on the audited gate')
    (output/'observed-wait-sites.json').write_text(json.dumps(observed, indent=2))
    result = dict(state='actual_title_flip_polling_source_bound_to_frozen_native_waits',
        executable_sha256=manifest['executable_sha256'], pdb_sha256=manifest['pdb_sha256'], sources=sources,
        pdb_dump_sha256=digests(dump)[1], excerpts=excerpts, direct_calls=direct_calls,
        measurement_sha256=digests(measurement)[1], sampler_report_sha256=digests(sample_file)[1], timeline_sha256=digests(timeline)[1],
        measurement_window=dict(start_qpc=start,end_qpc=end,seconds=duration,frequency=frequency),
        window_samples=len(rows), gate_source_line_counts=[dict(file=f,line=n,samples=c) for (f,n),c in gate_lines.most_common()],
        samples_with_gate_and_usleep=len(observed), wait_chains=[dict(chain=list(k),samples=v) for k,v in wait_chains.most_common(8)],
        performance_validated=False, unique_game_frames_proven=False, goal_complete=False,
        limitations=['Saved return address source locations are compiler debug associations, not exact guest program counters.',
            'Wall-clock wait samples are not CPU percentages or performance gains.',
            'The conditional gate and 60Hz notification do not prove all title update paths or a universal frame-rate limit.',
            'No guest or host clock, polling, flip or save state was modified.'])
    (output/'report.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(dict(state=result['state'],window_samples=len(rows),samples_with_gate_and_usleep=len(observed),
                          gate_lines=[dict(line=n,samples=c) for (_,n),c in gate_lines.most_common(6)])))


if __name__ == '__main__':
    main()
