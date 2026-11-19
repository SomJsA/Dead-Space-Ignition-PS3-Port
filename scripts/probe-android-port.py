"""Cross-compile a bounded Android platform probe and record read-only device facts."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ndk', type=Path, required=True)
    parser.add_argument('--serial', required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    assert out.is_relative_to(ROOT/'artifacts') and not out.exists()
    out.mkdir()
    ndk = args.ndk.resolve()
    clang = ndk/'toolchains/llvm/prebuilt/windows-x86_64/bin/clang.exe'
    adb = shutil.which('adb')
    assert clang.is_file() and adb
    commands = []

    def run(label, command, timeout=60, required=True):
        result = subprocess.run([str(x) for x in command], capture_output=True, timeout=timeout)
        (out/(label+'.stdout.log')).write_bytes(result.stdout)
        (out/(label+'.stderr.log')).write_bytes(result.stderr)
        commands.append(dict(label=label, command=[str(x) for x in command], returncode=result.returncode))
        (out/'commands.json').write_text(json.dumps(commands, indent=2), encoding='utf-8')
        if required and result.returncode:
            raise RuntimeError(f'{label} failed ({result.returncode}); see preserved logs in {out}')
        return result

    facts = {}
    for prop in ('ro.product.manufacturer','ro.product.model','ro.product.marketname','ro.soc.model',
                 'ro.build.version.release','ro.build.version.sdk','ro.build.version.security_patch',
                 'ro.product.cpu.abilist','ro.build.version.incremental'):
        result = run('getprop-'+prop, [adb,'-s',args.serial,'shell','getprop',prop])
        facts[prop] = result.stdout.decode().strip()
    (out/'device.json').write_text(json.dumps(facts, indent=2), encoding='utf-8')
    run('vkjson', [adb,'-s',args.serial,'shell','cmd','gpu','vkjson'])
    run('meminfo', [adb,'-s',args.serial,'shell','cat','/proc/meminfo'])
    source = ROOT/'scripts/android-port-probe.c'
    shutil.copyfile(source, out/source.name)
    binary = out/'dsign-platform-probe'
    run('compile-probe',[clang,'--target=aarch64-linux-android26','-std=c17','-O2','-Wall','-Wextra',
                         source,'-lvulkan','-o',binary])
    remote = '/data/local/tmp/dsign-platform-probe-'+out.name
    run('push-probe',[adb,'-s',args.serial,'push',binary,remote])
    run('chmod-probe',[adb,'-s',args.serial,'shell','chmod','700',remote])
    result = run('run-probe',[adb,'-s',args.serial,'shell',remote],timeout=30)
    probe = json.loads(result.stdout)
    assert probe['state']=='native_platform_probe_passed' and not probe['game_executed']
    # Compile the actual entry point without enabling Windows-only research flags.
    sdk = ROOT/'tools/ps3recomp'
    includes = [ROOT/'port/ds-ignition/recompiled',ROOT/'port/ds-ignition',sdk/'include',
                sdk/'runtime/ppu',sdk/'runtime/spu',sdk/'runtime/memory',sdk/'runtime/syscalls',
                sdk/'runtime/platform',sdk/'libs/video']
    compile_main = run('compile-main',[clang,'--target=aarch64-linux-android26','-x','c++','-std=c++20',
        '-fsyntax-only','-DPS3RECOMP_RSX_VULKAN=1','-fno-strict-aliasing','-fwrapv',*[v for p in includes for v in ('-I',p)],
        ROOT/'port/ds-ignition/main.cpp'],required=False)
    shutil.copyfile(ROOT/'port/ds-ignition/main.cpp',out/'main.cpp')
    cmake = shutil.which('cmake')
    ninja = ndk.parents[1]/'cmake/3.31.6/bin/ninja.exe'
    configure = None
    if cmake and ninja.is_file():
        configure = run('configure-game',[cmake,'-S',ROOT/'port/ds-ignition','-B',out/'cmake-game','-G','Ninja',
            '-DCMAKE_MAKE_PROGRAM='+str(ninja),'-DCMAKE_TOOLCHAIN_FILE='+str(ndk/'build/cmake/android.toolchain.cmake'),
            '-DANDROID_ABI=arm64-v8a','-DANDROID_PLATFORM=android-26','-DPS3RECOMP_RSX_VULKAN=ON'],
            required=False)
    spu_tests = []
    for name in ('test_spu_int_neon','test_spu_float_neon'):
        source_test = sdk/'runtime/spu/tests'/(name+'.c')
        test_binary = out/name
        compiled = run('compile-'+name,[clang,'--target=aarch64-linux-android26','-std=c17','-O2',
            '-fwrapv','-fno-strict-aliasing',source_test,'-lm','-o',test_binary],required=False)
        executed = None
        if compiled.returncode == 0:
            test_remote = remote+'-'+name
            run('push-'+name,[adb,'-s',args.serial,'push',test_binary,test_remote])
            run('chmod-'+name,[adb,'-s',args.serial,'shell','chmod','700',test_remote])
            executed = run('run-'+name,[adb,'-s',args.serial,'shell',test_remote],timeout=180,required=False)
        spu_tests.append(dict(name=name,compile_exit=compiled.returncode,
            run_exit=executed.returncode if executed else None,
            output=executed.stdout.decode(errors='replace') if executed else None,
            fixture_sha256=hashlib.sha256(source_test.read_bytes()).hexdigest()))
    report = dict(state='platform_probe_complete_port_incomplete',device=facts,native_probe=probe,
        ndk=str(ndk),binary_sha256=hashlib.sha256(binary.read_bytes()).hexdigest(),
        source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        main_source_sha256=hashlib.sha256((out/'main.cpp').read_bytes()).hexdigest(),
        game_configure_exit=configure.returncode if configure else None,
        spu_helper_tests=spu_tests,spu_tests_scope='Existing scalar-reference fixtures, not full PPC/SPU or game equivalence',
        actual_main_syntax_exit=compile_main.returncode,device_binary=remote,
        main_vulkan_backend_requested=True,
        installed_apk=False,game_executed=False,performance_measured=False)
    (out/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report))


if __name__ == '__main__':
    main()
