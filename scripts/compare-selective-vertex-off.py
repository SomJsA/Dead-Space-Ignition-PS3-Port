"""Prove the fetch edit disappears when the defined-based SIMD macro is absent."""
import argparse
import ctypes
import hashlib
import json
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def windows_argv(command):
    argc=ctypes.c_int();split=ctypes.windll.shell32.CommandLineToArgvW
    split.argtypes=[ctypes.c_wchar_p,ctypes.POINTER(ctypes.c_int)];split.restype=ctypes.POINTER(ctypes.c_wchar_p)
    pointer=split(command,ctypes.byref(argc))
    if not pointer:raise ctypes.WinError()
    argv=[pointer[i] for i in range(argc.value)]
    ctypes.windll.kernel32.LocalFree.argtypes=[ctypes.c_void_p];ctypes.windll.kernel32.LocalFree.restype=ctypes.c_void_p
    ctypes.windll.kernel32.LocalFree(ctypes.cast(pointer,ctypes.c_void_p));return argv


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--baseline-build',type=Path,default=ROOT/'artifacts/vertex-compute-game-avx2-20261113-r17')
    parser.add_argument('--candidate-build',type=Path,default=ROOT/'artifacts/vertex-compute-game-avx2-20261113-r18')
    parser.add_argument('--remove-macro',choices=('RSX_VERTEX_FETCH_SIMD','RSX_VERTEX_PACKED_SIMD'),default='RSX_VERTEX_FETCH_SIMD')
    args=parser.parse_args()
    args.out.mkdir(exist_ok=False)
    frozen=args.candidate_build.resolve()
    proof=json.loads((frozen/'vertex-simd-compile-command.json').read_text())
    manifest=json.loads((frozen/'manifest.json').read_text(encoding='utf-8-sig'))
    argv=windows_argv(proof['command'])
    definition='-D'+args.remove_macro+'=1'
    assert argv.count(definition)==1
    assert Path(argv[-1]).resolve()==ROOT/'tools/ps3recomp/libs/video/rsx_vertex_fetch.c'
    # Defined(...), rather than #if MACRO, controls this TU. Defining it as zero
    # would keep the research code compiled and would not test the OFF build.
    argv=[a for a in argv[:-1] if a not in ('-c','--',definition)
          and not a.lower().startswith(('/fo','/fd','/showincludes','-clang:-md','-clang:-mt','-clang:-mf'))]
    assert not any(args.remove_macro in a for a in argv)
    argv+=['/EP','-I'+str(ROOT/'tools/ps3recomp/libs/video')]
    streams=[];records=[]
    relative='tools/ps3recomp/libs/video/rsx_vertex_fetch.c'
    for label,directory in (('baseline',args.baseline_build),('candidate',frozen)):
        directory=directory.resolve()
        m=json.loads((directory/'manifest.json').read_text(encoding='utf-8-sig'))
        source=directory/'source'/relative
        expected=next(v for k,v in m['selected_source_sha256'].items() if k.replace('\\','/')==relative)
        assert sha(source)==expected
        command=argv+[str(source)]
        (args.out/(label+'-command.json')).write_text(json.dumps(command,indent=2))
        path=args.out/(label+'.pp.c')
        with path.open('xb') as stdout,(args.out/(label+'.stderr.log')).open('xb') as stderr:
            result=subprocess.run(command,cwd=manifest['build_directory'],stdout=stdout,stderr=stderr)
        assert result.returncode==0,(label,result.returncode)
        raw=path.read_bytes()
        # /EP removes file/line directives. Ignore only blank lines and outer
        # line whitespace; preserve every literal, internal space and line order.
        normalized=b'\n'.join(line.strip() for line in raw.splitlines() if line.strip())
        streams.append(normalized)
        records.append(dict(label=label,source_sha256=expected,preprocessed_sha256=sha(path),
                            normalized_sha256=hashlib.sha256(normalized).hexdigest(),
                            normalized_lines=len(normalized.splitlines()),bytes=len(raw)))
    assert streams[0]==streams[1],'SIMD-OFF fetch preprocessing differs; preserved for inspection'
    result=dict(state='macro_absent_fetch_preprocessing_identical',records=records,
                actual_enabled_compile_command_sha256=hashlib.sha256(proof['command'].encode()).hexdigest(),
                macro_absent=True,shared_current_headers=True,performance_validated=False,goal_complete=False,
                removed_macro=args.remove_macro,
                limitation='Same current headers/toolchain. Fetch TU only; backend intentionally adds one startup selector log.')
    (args.out/'report.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(dict(identical=True,normalized_lines=records[0]['normalized_lines'],sha256=records[0]['normalized_sha256'])))


if __name__=='__main__':main()
