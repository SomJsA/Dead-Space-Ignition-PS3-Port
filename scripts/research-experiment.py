"""Preserve local research provenance and raw command logs without requiring A/B."""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import statistics
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
EXPERIMENTS = ROOT / "artifacts/performance-research"
SAFE_ENV = (
    "GCM_FIFO_KICK",
    "VP_NOFREQ", "VTX_TYPEDBG",
    "D3D12_IGNITION_SCALE", "D3D12_MAX_FPS", "D3D12_WINDOW_MODE", "D3D12_WINDOW_WIDTH",
    "D3D12_WINDOW_HEIGHT", "D3D12_WINDOW_HIDDEN", "D3D12_VSYNC", "D3D12_VERTEX_SIMD",
    "D3D12_VERTEX_PLAN", "D3D12_VERTEX_PLAN_CHECK", "D3D12_MASK_INPUTS", "D3D12_FRAME_GAP_MS",
    "D3D12_GPU_TIMESTAMPS", "D3D12_PRESENT_STATS", "D3D12_PACE_STATS", "D3D12_SHADER_PRELOAD", "D3D12_DBG", "D3D12_IQ",
    "D3D12_DISK_CACHE", "DSIGN_GEOMETRY_EXTRA", "DSIGN_GEOMETRY_LEAF", "DSIGN_DYNAMIC_KERNEL",
    "SPU_FLOAT_RZ", "SPU_MFC_LOOKUP_CACHE", "SPU_INTERP_DECODE_CACHE", "SPU_DISPATCH_CACHE",
    "SPU_DISPATCH_NEGATIVE_CACHE", "SPU_LOOKUP_ADDRESS_FILTER", "SPU_INTERP_ADDRESS_INLINE",
    "PS3_SPEED", "PS3_VERBOSE", "PAD_NO_HOST", "PAD_NO_KEYBOARD", "PAD_FILE_ASYNC",
    "RSX_VERTEX_PACKET_CAPTURE_DIR", "RSX_VERTEX_PACKET_CAPTURE_LIMIT", "VP_NOFREQ",
    "RSX_VERTEX_COMPUTE", "RSX_VERTEX_COMPUTE_VALIDATE", "RSX_VERTEX_COMPUTE_FORCE_FALLBACK", "RSX_VERTEX_COMPUTE_FORCE_TAKEOVER",
    "RSX_VERTEX_COMPUTE_COPY_MODE",
    "RSX_VERTEX_COMPUTE_PREPARE_MODE",
)


def utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def write_new(path: Path, value: object) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.write("\n")


def workspace_file(value: str | Path) -> Path:
    path = Path(value)
    path = (ROOT / path).resolve() if not path.is_absolute() else path.resolve()
    if not path.is_relative_to(ROOT) or not path.is_file():
        raise ValueError(f"Expected an existing workspace file: {path}")
    return path


def label(value: str) -> str:
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,95}", value):
        raise ValueError("Names must contain 1-96 lowercase letters, digits, '-' or '_'")
    return value


def bundle_path(name: str) -> Path:
    return EXPERIMENTS / label(name)


def load_bundle(name: str) -> tuple[Path, dict]:
    path = bundle_path(name)
    return path, json.loads((path / "experiment.json").read_text(encoding="utf-8"))


def source_snapshot(folder: Path, files: list[str]) -> dict:
    folder.mkdir()
    repositories = {}
    for tag, repo in (("project", ROOT), ("sdk", ROOT / "tools/ps3recomp")):
        commands = {
            "head": ["git", "-C", str(repo), "rev-parse", "HEAD"],
            "tracked-status": ["git", "-C", str(repo), "status", "--porcelain=v1", "-uno"],
            "tracked-diff": ["git", "-C", str(repo), "diff", "--binary", "HEAD", "--"],
        }
        records = {}
        for kind, argv in commands.items():
            output = folder / f"{tag}-{kind}.txt"
            with output.open("xb") as out, output.with_suffix(".stderr.log").open("xb") as err:
                result = subprocess.run(argv, cwd=ROOT, stdout=out, stderr=err, check=False)
            records[kind] = {"file": str(output.relative_to(ROOT)), "exit_code": result.returncode,
                             "sha256": digest(output)}
        repositories[tag] = records
    selected = {}
    for value in files:
        path = workspace_file(value)
        relative = path.relative_to(ROOT)
        copy = folder / "files" / relative
        copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, copy)
        selected[str(relative)] = {"sha256": digest(copy), "file": str(copy.relative_to(ROOT))}
    return {"repositories": repositories, "selected_files": selected,
            "untracked_scope": "Only explicitly selected source files are copied; unrelated untracked files are excluded."}


class HostSampler:
    """Query-only counters; the child is the command, not its full process tree."""
    def __init__(self, pid: int):
        self.pid = pid
        self.samples: list[dict] = []
        self.stop = threading.Event()
        self.handle = None
        self.error = None
        self.groups = None
        self.cores = os.cpu_count()
        if os.name == "nt":
            try:
                from ctypes import wintypes
                self.k = ctypes.WinDLL("kernel32", use_last_error=True)
                self.k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
                self.k.OpenProcess.restype = wintypes.HANDLE
                self.k.CloseHandle.argtypes = [wintypes.HANDLE]
                self.k.GetSystemTimes.argtypes = [ctypes.POINTER(ctypes.c_uint64)] * 3
                self.k.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(ctypes.c_uint64)] * 4
                self.k.GetActiveProcessorCount.argtypes = [wintypes.WORD]
                self.k.GetActiveProcessorCount.restype = wintypes.DWORD
                self.k.GetActiveProcessorGroupCount.restype = wintypes.WORD
                self.cores = self.k.GetActiveProcessorCount(0xFFFF)
                self.groups = self.k.GetActiveProcessorGroupCount()
                self.handle = self.k.OpenProcess(0x1000, False, pid)
            except (OSError, AttributeError) as exc:
                self.error = str(exc)
        else:
            self.error = "Windows query counters unavailable on this platform"

    def capture(self) -> None:
        row = {"monotonic_ns": time.perf_counter_ns(), "system_valid": False, "child_valid": False}
        if os.name == "nt" and not self.error:
            idle, kernel, user = ctypes.c_uint64(), ctypes.c_uint64(), ctypes.c_uint64()
            row["system_valid"] = bool(self.k.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)))
            row.update(system_idle_100ns=idle.value, system_kernel_100ns=kernel.value, system_user_100ns=user.value)
            if self.handle:
                created, exited, pk, pu = (ctypes.c_uint64() for _ in range(4))
                row["child_valid"] = bool(self.k.GetProcessTimes(self.handle, ctypes.byref(created), ctypes.byref(exited), ctypes.byref(pk), ctypes.byref(pu)))
                row.update(child_kernel_100ns=pk.value, child_user_100ns=pu.value)
        self.samples.append(row)

    def collect(self) -> None:
        self.capture()
        while not self.stop.wait(0.5):
            self.capture()

    def finish(self) -> dict:
        self.capture()
        if self.handle:
            self.k.CloseHandle(self.handle)
        values = []
        for a, b in zip(self.samples, self.samples[1:]):
            if not (a["system_valid"] and b["system_valid"]):
                continue
            total = b["system_kernel_100ns"] + b["system_user_100ns"] - a["system_kernel_100ns"] - a["system_user_100ns"]
            idle = b["system_idle_100ns"] - a["system_idle_100ns"]
            if total > 0 and 0 <= idle <= total:
                values.append(100 * (1 - idle / total))
        summary = None
        if values:
            summary = {"average_percent": statistics.mean(values), "minimum_percent": min(values),
                       "maximum_percent": max(values), "range_percent": max(values) - min(values),
                       "stddev_percent": statistics.pstdev(values)}
        sufficient = len(values) >= 20 and self.groups == 1
        idle = bool(sufficient and summary and summary["average_percent"] <= 20
                    and summary["range_percent"] <= 15 and summary["stddev_percent"] <= 3)
        return {"pid": self.pid, "samples": self.samples, "busy_percent_samples": values, "busy_summary": summary,
                "logical_processors": self.cores, "processor_groups": self.groups, "query_error": self.error,
                "idle_screen": "passed" if idle else "failed" if sufficient else "insufficient",
                "process_counter_scope": "direct child command only, excluding its subprocesses",
                "limitations": "CPU counters do not establish comparable boost, memory, per-core contention or other-process GPU load. No A/B conclusion is inferred."}


def begin(args: argparse.Namespace) -> int:
    sources = list(dict.fromkeys(str(workspace_file(p).relative_to(ROOT))
                                for p in [str(Path(__file__).resolve()), *args.source]))
    folder = bundle_path(args.name)
    folder.mkdir(parents=True, exist_ok=False)
    snapshot = source_snapshot(folder / "source-initial", sources)
    write_new(folder / "experiment.json", {
        "schema_version": 1, "name": args.name, "hypothesis": args.hypothesis, "parent": args.parent,
        "created_utc": utc(), "source_files": sources, "source": snapshot,
        "workspace": str(ROOT), "python": sys.version, "platform": platform.platform(),
        "policy": "Correctness can progress while performance A/B is deferred; no automatic promotion.",
    })
    print(json.dumps({"bundle": str(folder), "state": "created"}))
    return 0


def freeze(args: argparse.Namespace) -> int:
    folder, _ = load_bundle(args.name)
    destination = folder / args.role
    destination.mkdir(exist_ok=False)
    executable = workspace_file(args.executable)
    pdb = workspace_file(args.pdb) if args.pdb else executable.with_suffix(".pdb")
    if executable.suffix.lower() != ".exe" or pdb.suffix.lower() != ".pdb":
        raise ValueError("Expected an EXE and a separately named PDB")
    files = {}
    for name, path in (("executable", executable), ("pdb", pdb), ("cmake_cache", executable.parent / "CMakeCache.txt")):
        if not path.is_file():
            files[name] = None
            continue
        target = destination / path.name
        shutil.copyfile(path, target)
        frozen_hash = digest(target)
        if digest(path) != frozen_hash:
            raise RuntimeError(f"File changed during freeze: {path}")
        files[name] = {"source": str(path), "frozen": str(target.relative_to(ROOT)), "sha256": frozen_hash, "bytes": target.stat().st_size}
    write_new(destination / "identity.json", {"role": args.role, "created_utc": utc(), "files": files,
        "pdb_present": files["pdb"] is not None, "performance_validated": False})
    print(json.dumps({"role": args.role, "executable_sha256": files["executable"]["sha256"]}))
    return 0


def run(args: argparse.Namespace) -> int:
    folder, experiment = load_bundle(args.name)
    argv = args.command[1:] if args.command[:1] == ["--"] else args.command
    if not argv:
        raise ValueError("Supply an argv command after '--'")
    destination = folder / "runs" / label(args.label)
    destination.mkdir(parents=True, exist_ok=False)
    before = source_snapshot(destination / "source-before", experiment["source_files"])
    command = {"argv": argv, "cwd": str(ROOT), "kind": args.kind, "started_utc": utc(),
               "environment": {k: os.environ[k] for k in SAFE_ENV if k in os.environ}, "source_before": before}
    write_new(destination / "command.json", command)
    started = time.perf_counter()
    interrupted = False
    command_pid = None
    with (destination / "stdout.log").open("xb", buffering=0) as out, (destination / "stderr.log").open("xb", buffering=0) as err:
        try:
            process = subprocess.Popen(argv, cwd=ROOT, stdout=out, stderr=err, shell=False)
        except OSError as exc:
            code = 127
            err.write(("Command launch failed: " + str(exc) + "\n").encode("utf-8"))
            host = {"idle_screen": "insufficient", "launch_error": str(exc), "samples": []}
        else:
            command_pid = process.pid
            sampler = HostSampler(process.pid)
            worker = threading.Thread(target=sampler.collect, daemon=True)
            worker.start()
            try:
                code = process.wait()
            except KeyboardInterrupt:
                interrupted = True
                try:
                    code = process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.terminate()
                    code = process.wait(timeout=5)
            finally:
                sampler.stop.set()
                worker.join(timeout=2)
            host = sampler.finish()
    command_seconds = time.perf_counter() - started
    after = source_snapshot(destination / "source-after", experiment["source_files"])
    initial_hashes = {k: v["sha256"] for k, v in before["selected_files"].items()}
    final_hashes = {k: v["sha256"] for k, v in after["selected_files"].items()}
    selected_drift = initial_hashes != final_hashes
    tracked_drift = any(before["repositories"][repo][key]["sha256"] != after["repositories"][repo][key]["sha256"]
                        for repo in ("project", "sdk") for key in ("head", "tracked-diff"))
    drift = selected_drift or tracked_drift
    state = "command_failed" if code or interrupted else {
        "correctness": "correctness_passed_performance_pending",
        "performance": "performance_measured_unvalidated",
        "analysis": "analysis_completed",
    }[args.kind]
    if drift:
        state = "source_changed_during_command"
    result = {"label": args.label, "state": state, "exit_code": code, "interrupted": interrupted,
              "finished_utc": utc(), "command_pid": command_pid, "wall_seconds": command_seconds,
              "wall_seconds_scope": "Command launch, wait and counter shutdown; excludes post-command source snapshot and log hashing",
              "source_after": after, "selected_source_changed_during_command": selected_drift,
              "tracked_source_changed_during_command": tracked_drift,
              "host": host, "performance_validated": False,
              "logs": {name: {"path": str((destination / name).relative_to(ROOT)),
                               "bytes": (destination / name).stat().st_size,
                               "sha256": digest(destination / name)} for name in ("stdout.log", "stderr.log")}}
    write_new(destination / "result.json", result)
    print(json.dumps({"bundle": args.name, "run": args.label, "state": state, "exit_code": code,
                      "host_idle_screen": host["idle_screen"], "result": str(destination / "result.json")}))
    return 130 if interrupted else code


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    p = sub.add_parser("begin")
    p.add_argument("name", type=label)
    p.add_argument("--hypothesis", required=True)
    p.add_argument("--parent")
    p.add_argument("--source", action="append", default=[])
    p.set_defaults(handler=begin)
    p = sub.add_parser("freeze")
    p.add_argument("name", type=label)
    p.add_argument("--role", choices=("baseline", "candidate"), required=True)
    p.add_argument("--executable", required=True)
    p.add_argument("--pdb")
    p.set_defaults(handler=freeze)
    p = sub.add_parser("run")
    p.add_argument("name", type=label)
    p.add_argument("--label", required=True, type=label)
    p.add_argument("--kind", choices=("analysis", "correctness", "performance"), required=True)
    p.set_defaults(handler=run)
    argv = sys.argv[1:]
    command = []
    if argv[:1] == ["run"]:
        if "--" not in argv:
            parser.error("The command argv must follow '--'")
        split = argv.index("--")
        command, argv = argv[split + 1:], argv[:split]
    args = parser.parse_args(argv)
    if args.action == "run":
        args.command = command
    return args.handler(args)


if __name__ == "__main__":
    raise SystemExit(main())
