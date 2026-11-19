"""Snapshot native Ignition saves and restore into a NEW isolated test profile.

These are game saves, not CPU/RAM savestates. Only progress the game saved is
restored; an arbitrary position halfway through a minigame is not retained.
"""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import zipfile
from datetime import datetime

ROOT = Path(__file__).resolve().parent.parent
PROFILES = ROOT / "artifacts" / "profiles"
CHECKPOINTS = ROOT / "artifacts" / "save-checkpoints"
SAVE = Path("dev_hdd0/home/00000001/savedata/NPUB30269-SAVEDATA")


def profile_path(name):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        raise ValueError("Profile name may contain only letters, digits, _ and -")
    return PROFILES / name


def digest(data):
    return hashlib.sha256(data).hexdigest()


def snapshot(name, label):
    folder = profile_path(name)
    source = folder / SAVE
    if not (source / "PROFILE.DAT").is_file():
        raise ValueError(f"No native PROFILE.DAT in {source}")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", label):
        raise ValueError("Label may contain only letters, digits, _ and -")
    files = {p.relative_to(folder).as_posix(): p.read_bytes()
             for p in sorted(source.iterdir()) if p.is_file()}
    # Reject a save being rewritten during collection; do not archive mixed data.
    for path, data in files.items():
        if (folder / path).read_bytes() != data:
            raise RuntimeError("Save changed during capture; retry after saving finishes")
    manifest = {"format": 1, "kind": "native-save", "profile": name,
                "label": label, "files": {p: digest(b) for p, b in files.items()}}
    CHECKPOINTS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    output = CHECKPOINTS / f"{name}-{label}-{stamp}.zip"
    with zipfile.ZipFile(output, "x", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("checkpoint.json", json.dumps(manifest, indent=2))
        for path, data in files.items():
            archive.writestr(path, data)
    print(json.dumps({"checkpoint": str(output), "files": len(files)}))


def restore(archive_path, name):
    destination = profile_path(name)
    if destination.exists():
        raise ValueError("Restore requires a new profile name; existing saves are preserved")
    files = {}
    with zipfile.ZipFile(archive_path) as archive:
        manifest = (json.loads(archive.read("checkpoint.json"))
                    if "checkpoint.json" in archive.namelist() else None)
        for entry in archive.infolist():
            if entry.is_dir() or entry.filename == "checkpoint.json":
                continue
            path = PurePosixPath(entry.filename.replace("\\", "/"))
            if path.is_absolute() or ".." in path.parts or ":" in str(path):
                raise ValueError("Unsafe archive member")
            parts = path.parts
            # Also read old Compress-Archive checkpoints with a profile prefix.
            if parts and parts[0] != "dev_hdd0":
                parts = parts[1:]
            relative = PurePosixPath(*parts)
            if relative.parent.as_posix() != SAVE.as_posix():
                raise ValueError(f"Unexpected save path: {entry.filename}")
            if entry.file_size > 4 * 1024 * 1024 or relative.as_posix() in files:
                raise ValueError("Oversized or duplicate save member")
            files[relative.as_posix()] = archive.read(entry)
        if manifest and {p: digest(b) for p, b in files.items()} != manifest["files"]:
            raise ValueError("Checkpoint hashes do not match")
    if (SAVE / "PROFILE.DAT").as_posix() not in files:
        raise ValueError("Checkpoint has no native PROFILE.DAT")
    destination.mkdir(parents=True, exist_ok=False)
    for path, data in files.items():
        target = destination / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        if digest(target.read_bytes()) != digest(data):
            raise RuntimeError(f"Restored file verification failed: {target}")
    print(json.dumps({"profile": str(destination), "verified_files": len(files)}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["save", "restore"])
    parser.add_argument("--profile", required=True)
    parser.add_argument("--label", default="manual")
    parser.add_argument("--checkpoint", type=Path)
    args = parser.parse_args()
    if args.action == "save":
        snapshot(args.profile, args.label)
    else:
        if not args.checkpoint:
            parser.error("restore requires --checkpoint")
        restore(args.checkpoint, args.profile)
