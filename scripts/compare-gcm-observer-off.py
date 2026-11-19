"""Compare actual-flag preprocessed C tokens with only the research macro OFF."""
import argparse
import ctypes
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--frozen-build', type=Path, required=True)
    parser.add_argument('--baseline-build', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=False)
    manifest = json.loads((args.frozen_build/'manifest.json').read_text(encoding='utf-8-sig'))
    proof = json.loads((args.frozen_build/'observer-compile-commands.json').read_text())
    command = proof['commands']['cellGcmSys.c']
    argc = ctypes.c_int()
    split = ctypes.windll.shell32.CommandLineToArgvW
    split.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_int)]
    split.restype = ctypes.POINTER(ctypes.c_wchar_p)
    argv_ptr = split(command, ctypes.byref(argc))
    if not argv_ptr:
        raise ctypes.WinError()
    argv = [argv_ptr[i] for i in range(argc.value)]
    ctypes.windll.kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    ctypes.windll.kernel32.LocalFree.restype = ctypes.c_void_p
    ctypes.windll.kernel32.LocalFree(ctypes.cast(argv_ptr, ctypes.c_void_p))
    original_source = ROOT/'tools/ps3recomp/libs/video/cellGcmSys.c'
    assert Path(argv[-1]).resolve() == original_source
    assert argv.count('-DRSX_FRAME_LINEAGE=1') == 1
    argv = [a.replace('-DRSX_FRAME_LINEAGE=1', '-DRSX_FRAME_LINEAGE=0') for a in argv[:-1]
            if a not in ('-c', '--') and not a.lower().startswith(('/fo', '/fd', '/showincludes'))]
    argv += ['/EP', '-I'+str(ROOT/'tools/ps3recomp/libs/video')]
    sources = [('baseline', args.baseline_build/'source/tools/ps3recomp/libs/video/cellGcmSys.c'),
               ('candidate', args.frozen_build/'source/tools/ps3recomp/libs/video/cellGcmSys.c')]
    # C quoted literals remain individual tokens including internal spaces.
    # Other pp-tokens use maximal identifiers/numbers, then punctuation.
    token_pattern = re.compile(rb'(?:u8|[uUL])?"(?:\\.|[^"\\])*"|(?:u8|[uUL])?\'(?:\\.|[^\'\\])*\'|'
                               rb'[A-Za-z_$][A-Za-z_0-9$]*|(?:[0-9]|\.[0-9])(?:[A-Za-z_0-9.]|[eEpP][+-])*|'
                               rb'>>=|<<=|\.\.\.|->|\+\+|--|<<|>>|<=|>=|==|!=|&&|\|\||\*=|/=|%=|\+=|-=|&=|\^=|\|=|##|[^\s]')
    streams, records = [], []
    for name, source in sources:
        assert source.is_file()
        command = argv+[str(source.resolve())]
        (args.out/(name+'-command.json')).write_text(json.dumps(command, indent=2))
        pp = args.out/(name+'.pp.c')
        with pp.open('xb') as out, (args.out/(name+'.stderr.log')).open('xb') as err:
            process = subprocess.run(command, cwd=manifest['build_directory'], stdout=out, stderr=err, check=False)
        assert process.returncode == 0, ('Preprocessing failed', name, process.returncode)
        raw = pp.read_bytes()
        tokens = token_pattern.findall(raw)
        token_hash = hashlib.sha256()
        for token in tokens:
            token_hash.update(len(token).to_bytes(4, 'big'))
            token_hash.update(token)
        streams.append(tokens)
        records.append(dict(name=name, source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                            preprocessed_sha256=hashlib.sha256(raw).hexdigest(),
                            token_sha256=token_hash.hexdigest(), tokens=len(tokens), bytes=len(raw)))
    assert streams[0] == streams[1], 'Observer-OFF C tokens differ; inspect preserved preprocessed files'
    result = dict(state='observer_off_actual_flags_c_tokens_identical', records=records,
                  compiler=argv[0], actual_compile_command_sha256=hashlib.sha256(proof['commands']['cellGcmSys.c'].encode()).hexdigest(),
                  changed_flag='RSX_FRAME_LINEAGE=1 -> 0', source_paths_normalized=False,
                  performance_validated=False, unique_game_frames_proven=False, goal_complete=False,
                  limitation='Same current headers/toolchain and actual compile options; confirms this GCM edit disappears with the research macro OFF, not equivalence of the enabled observer timing.')
    (args.out/'report.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(dict(tokens=records[0]['tokens'], identical=True, token_sha256=records[0]['token_sha256'])))


if __name__ == '__main__':
    main()
