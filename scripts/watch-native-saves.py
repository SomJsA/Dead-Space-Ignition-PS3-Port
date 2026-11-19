"""Watch the current manual session and archive stable native save changes."""
import argparse
import contextlib
import atexit
import ctypes
import io
import json
from pathlib import Path
import struct
import time
from datetime import datetime
from importlib.util import module_from_spec, spec_from_file_location

ROOT = Path(__file__).resolve().parent.parent
spec = spec_from_file_location("checkpoint", ROOT / "scripts/save-checkpoint.py")
checkpoint = module_from_spec(spec)
spec.loader.exec_module(checkpoint)


def checksum_ok(data):
    if len(data) != 2048:
        return False
    total, version, payload, size = struct.unpack_from(">4I", data)
    if (version, size) != (19, 500):
        return False
    summed = lambda b: sum(struct.unpack(">" + "I" * (len(b) // 4), b)) & 0xFFFFFFFF
    return payload == summed(data[16:516]) and total == summed(data[4:516])


def read_files(folder):
    if not folder.is_dir():
        return {}
    return {p.name: p.read_bytes() for p in folder.iterdir() if p.is_file()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--session-stamp", required=True)
    parser.add_argument("--seconds", type=int, default=1800)
    parser.add_argument("--session-file", type=Path, default=ROOT / "artifacts/local-debug-current.json")
    parser.add_argument("--pid", type=int, help="On Windows, stop after this owning game exits and its last save settles")
    args = parser.parse_args()
    folder = checkpoint.profile_path(args.profile) / checkpoint.SAVE
    previous = read_files(folder)
    pending = previous
    stable_since = time.monotonic()
    deadline = stable_since + args.seconds

    def emit(kind, **fields):
        print(json.dumps({"time": datetime.now().isoformat(timespec="seconds"),
                          "event": kind, **fields}, ensure_ascii=False), flush=True)

    emit("watching", profile=args.profile, files=len(previous),
         checksum_ok=checksum_ok(previous.get("PROFILE.DAT", b"")))
    owner = None
    if args.pid:
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
        kernel.OpenProcess.restype = ctypes.c_void_p
        kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        kernel.WaitForSingleObject.restype = ctypes.c_ulong
        kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        owner = kernel.OpenProcess(0x100000, False, args.pid)  # SYNCHRONIZE only
        if not owner:
            emit("stopped", reason="owning game already exited")
            return
        atexit.register(kernel.CloseHandle, owner)
    while time.monotonic() < deadline:
        time.sleep(0.5)
        try:
            session = json.loads(args.session_file.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            continue  # The launcher may be atomically updating its status.
        if session["stamp"] != args.session_stamp:
            emit("stopped", reason="session changed")
            return
        try:
            current = read_files(folder)
        except (OSError, RuntimeError):
            continue  # A native atomic replacement may be in progress.
        ended = owner and kernel.WaitForSingleObject(owner, 0) == 0
        if ended and current == previous:
            emit("stopped", reason="owning game exited; final native save preserved")
            return
        if current != pending:
            pending, stable_since = current, time.monotonic()
        if pending == previous or time.monotonic() - stable_since < 2:
            continue
        if not checksum_ok(pending.get("PROFILE.DAT", b"")):
            if ended:
                emit("stopped", reason="owning game exited with incomplete save; previous checkpoint retained")
                return
            continue  # Never preserve a partially written native profile.
        output = io.StringIO()
        try:
            with contextlib.redirect_stdout(output):
                checkpoint.snapshot(args.profile, "autosave")
        except (OSError, RuntimeError):
            continue
        result = json.loads(output.getvalue())
        before, after = previous.get("PROFILE.DAT", b""), pending["PROFILE.DAT"]
        offsets = [i for i, (a, b) in enumerate(zip(before, after)) if a != b]
        emit("saved", checkpoint=result["checkpoint"],
             changed_files=[n for n in sorted(set(previous) | set(pending))
                            if previous.get(n) != pending.get(n)],
             profile_changed_bytes=len(offsets), profile_offsets=offsets[:64], checksum_ok=True)
        previous = pending
    emit("stopped", reason="watch interval ended")


if __name__ == "__main__":
    main()
