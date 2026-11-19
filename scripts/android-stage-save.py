"""Backup/stage one PS3 save on the connected Android package sandbox."""
import argparse, hashlib, pathlib, subprocess, sys

ADB = r"E:\CodexBuilds\DSWII-XR-20261102\android-sdk\platform-tools\adb.exe"
SERIAL = "dc6ffe9"
PKG = "com.hleig.dsignition"
REL = pathlib.PurePosixPath("files/NPUB30269/gamedata/dev_hdd0/home/00000001/savedata/NPUB30269-SAVEDATA")
FILES = ("ICON0.PNG", "PARAM.PFD", "PARAM.SFO", "PROFILE.DAT")

def adb(*args, data=None):
    return subprocess.run([ADB, "-s", SERIAL, *args], input=data, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, check=True).stdout

def device_file(name):
    return str(REL / name)

def backup(out):
    out.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        data = adb("exec-out", "run-as", PKG, "cat", device_file(name))
        (out / name).write_bytes(data)
        print(name, len(data), hashlib.sha256(data).hexdigest())

def stage(source):
    source = pathlib.Path(source)
    if not source.is_dir() or not (source / "PROFILE.DAT").is_file():
        raise SystemExit(f"not a save directory: {source}")
    adb("shell", "run-as", PKG, "mkdir", "-p", str(REL))
    for name in FILES:
        src = source / name
        if not src.is_file():
            continue
        tmp = f"/data/local/tmp/ignition-stage-{name}"
        subprocess.run([ADB, "-s", SERIAL, "push", str(src), tmp], check=True,
                       stdout=subprocess.DEVNULL)
        adb("shell", "run-as", PKG, "cp", tmp, device_file(name))
        adb("shell", "rm", "-f", tmp)
        print("staged", name, src.stat().st_size)

def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="mode", required=True)
    b = sub.add_parser("backup"); b.add_argument("directory", type=pathlib.Path)
    s = sub.add_parser("stage"); s.add_argument("directory", type=pathlib.Path)
    a = p.parse_args()
    if a.mode == "backup": backup(a.directory)
    else: stage(a.directory)

if __name__ == "__main__": main()
