"""Inspect exact saved compile commands and selected COFF function bodies."""
import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / 'artifacts/geometry-rz-hoist-20261113-01/native-objects-v2'


def windows_argv(command):
    shell = ctypes.windll.shell32
    shell.CommandLineToArgvW.argtypes = [ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_int)]
    shell.CommandLineToArgvW.restype = ctypes.POINTER(ctypes.c_wchar_p)
    count = ctypes.c_int()
    pointer = shell.CommandLineToArgvW(command, ctypes.byref(count))
    if not pointer:
        raise OSError('Windows command parsing failed')
    result = [pointer[i] for i in range(count.value)]
    ctypes.windll.kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    ctypes.windll.kernel32.LocalFree(pointer)
    return result


def inspect_frontend(compiler, arguments, folder, label, cwd):
    arguments = list(arguments)
    if '/link' in arguments:
        arguments.insert(arguments.index('/link'), '/c')
    elif not any(x.lower() in ('/c', '-c') for x in arguments):
        arguments.append('/c')
    argv = [str(compiler), '-###', *arguments]
    result = subprocess.run(argv, cwd=cwd, capture_output=True, text=True)
    (folder / (label + '-driver.log')).write_text(result.stdout + result.stderr, encoding='utf-8')
    (folder / (label + '-driver-argv.json')).write_text(json.dumps(argv, indent=2) + '\n', encoding='utf-8')
    if result.returncode:
        raise ValueError('Compiler driver inspection failed: ' + label)
    lines = [line for line in (result.stdout + result.stderr).splitlines() if '"-cc1"' in line]
    levels = [re.findall(r'"(-O[0-3sz])"', line) for line in lines]
    if not levels or any(not row for row in levels):
        raise ValueError('Actual frontend optimization absent: ' + label)
    return dict(frontends=len(lines), optimization=[row[-1] for row in levels])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    out = args.out.resolve()
    if not out.is_relative_to(ROOT / 'artifacts') or out.exists():
        raise ValueError('Choose fresh workspace artifacts')
    out.mkdir()
    llvm = Path(os.environ['LOCALAPPDATA']) / 'Programs/LLVM/bin'
    compiler = llvm / 'clang-cl.exe'; objdump = llvm / 'llvm-objdump.exe'
    build = ROOT / 'port/ds-ignition/build-vertex-compute-game-avx2-20261113'
    rows = {}
    for version, directory in (('r9', 'generated_geometry_leaf'), ('r10', 'generated_geometry_leaf_rz')):
        commands = (INPUT / (version + '-compile-command.txt')).read_text(encoding='utf-8-sig').splitlines()
        selected = [line for line in commands if '-c --' in line and re.search(r'/Fo\S*' + directory + r'[\\/]spu_recomp\.c\.obj', line)]
        if len(selected) != 1:
            raise ValueError('Exact leaf compile command ambiguous: ' + version)
        argv = windows_argv(selected[0])
        if Path(argv[0]).resolve() != compiler.resolve():
            raise ValueError('Unexpected compiler command')
        front = inspect_frontend(compiler, argv[1:], out, version, build)
        symbols = ['dsign_geometry_leaf_reference']
        if version == 'r10':
            symbols += ['dsign_geometry_leaf_rz_active', 'dsign_geometry_leaf_rz_dispatch']
        disassembly = subprocess.run([str(objdump), '-d', '-r', '--no-show-raw-insn',
                                      '--disassemble-symbols=' + ','.join(symbols), str(INPUT / (version + '-geometry.obj'))],
                                     check=True, capture_output=True, text=True).stdout
        (out / (version + '-leaf.asm')).write_text(disassembly, encoding='utf-8')
        bodies = {}; current = None
        for line in disassembly.splitlines():
            label = re.match(r'^[0-9a-fA-F]+ <([^>]+)>:$', line)
            if label:
                current = label.group(1)
                bodies[current] = dict(instructions=0, active_relocation_mentions=0)
            elif current:
                if re.match(r'^\s*[0-9a-fA-F]+:\s+\S', line):
                    bodies[current]['instructions'] += 1
                if 'g_spu_x86_float_rz_active' in line:
                    bodies[current]['active_relocation_mentions'] += 1
        if set(bodies) != set(symbols) or any(not item['instructions'] for item in bodies.values()):
            raise ValueError('Selected assembly symbol coverage incomplete')
        rows[version] = dict(frontend=front, functions=bodies)
    recipes = {}
    for label, path in (
            ('legacy_cl_O2_recipe', ROOT / 'artifacts/scoped-rz-math-20261113-01/test_spu_float_neon-args.json'),
            ('explicit_LLVM_O3_recipe', ROOT / 'artifacts/scoped-rz-o3-20261113-01/test_spu_float_neon/compile-command.json')):
        argv = json.loads(path.read_text(encoding='utf-8-sig'))
        if Path(argv[0]).name.lower() == 'clang-cl.exe':
            argv = argv[1:]
        recipes[label] = inspect_frontend(compiler, argv, out, label, ROOT)
    report = dict(state='geometry_compile_frontend_and_selected_code_inspected', variants=rows, arithmetic_recipes=recipes,
                  tools={str(path): hashlib.sha256(path.read_bytes()).hexdigest() for path in (compiler, objdump)},
                  performance_validated=False,
                  limitations=['Driver -### inspects compiler jobs without executing them; /c suppresses linking only.',
                               'Instruction and literal TLS relocation mention counts are static observations, not cycles or all runtime TLS loads.'])
    (out / 'report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(state=report['state'], variants=rows, arithmetic_recipes=recipes)))


if __name__ == '__main__':
    main()
