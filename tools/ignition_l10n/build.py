"""Build a complete isolated English-resource translation set from the catalog."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path

try:
    from .extract import tokens
    from .formats import Bundle, build_text, read_texts, replace_chunks, sha, validate_relo
    from .fonts import append_chinese_pages
except ImportError:
    from extract import tokens
    from formats import Bundle, build_text, read_texts, replace_chunks, sha, validate_relo
    from fonts import append_chinese_pages


def selected_text(row: dict) -> str:
    if row["status"] == "保留原文":
        return row["source"]
    if row["status"] == "已校对":
        if not row["human"].strip():
            raise ValueError(f"Approved translation is empty: {row['id']}")
        result = row["human"]
    else:
        result = row["machine"]
    if not result.strip():
        raise ValueError(f"Translation missing: {row['id']}")
    if "\0" in result or Counter(tokens(result)) != Counter(tokens(row["source"])):
        raise ValueError(f"Unsafe translation/control tokens: {row['id']}")
    # Reordering non-positional printf arguments changes native vararg types.
    fmt = lambda s: [t for t in tokens(s) if t.startswith("%") and t != "%%" and "$" not in t]
    if fmt(row["source"]) != fmt(result):
        raise ValueError(f"Non-positional printf arguments reordered: {row['id']}")
    return result


def build(catalog_path: Path, font: Path, output: Path, atlas_cache: Path | None = None) -> dict:
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    source = Path(catalog["source_root"]).resolve()
    output = output.resolve()
    if output == source or source in output.parents:
        raise ValueError("Build output must not be inside the source resource directory")
    if output.exists() and any(output.iterdir()):
        raise FileExistsError("Use an empty build directory; existing builds are preserved")
    output.mkdir(parents=True, exist_ok=True)
    records = catalog["records"]
    if len({r["id"] for r in records}) != len(records):
        raise ValueError("Duplicate catalog ID")
    selected = {r["id"]: selected_text(r) for r in records}
    needed = {ord(c) for text in selected.values() for c in text}
    # Validate translation completeness before writing any resource files.
    by_file = defaultdict(list)
    for r in records:
        if not r["resource"].endswith(("_en.stz", "_en.dat")):
            raise ValueError("Only English resource imports are supported")
        if sha(r["source"].encode()) != r["source_sha256"]:
            raise ValueError("Source text hash mismatch")
        by_file[r["resource"]].append(r)
    resources = {r["file"]: r for r in catalog["resources"] if r["language"] == "en"}
    if resources.keys() != by_file.keys():
        raise ValueError("Catalog does not cover every English resource")
    report = {"format": 1, "catalog_sha256": sha(catalog_path.read_bytes()),
              "chinese_font": str(font.resolve()), "chinese_font_sha256": sha(font.read_bytes()),
              "english_font": "original texture pages and metrics preserved byte-for-byte",
              "scope": "all English TEXT resources; machine drafts unless human-approved",
              "record_count": len(records), "font_reports": {}, "resources": []}
    cache = atlas_cache.resolve() if atlas_cache else output / "atlas-cache"
    if cache == source or source in cache.parents:
        raise ValueError("Atlas cache must not be inside the source resource directory")
    for name, info in resources.items():
        raw = info.get('container_type') == 'raw'
        source_path = Path(info.get('source_path', source / name))
        original = Bundle.read_raw(source_path) if raw else Bundle.read(source_path)
        if raw and any(sha(source_path.with_suffix(ext).read_bytes()) != digest for ext, digest in info['companion_sha256'].items()):
            raise ValueError(f'Source companion changed: {name}')
        if sha(original.original) != info["sha256"]:
            raise ValueError(f"Source resource changed: {name}")
        native = read_texts(original.ptex)
        rows = by_file[name]
        before = {r["key"]: r["source"] for r in rows}
        if {r["key"]: r["source"] for r in native} != before:
            raise ValueError(f"Catalog/native TEXT mismatch: {name}")
        ptex, relo, texture, font_report = append_chinese_pages(original, font, needed, cache, name)
        targets = {r["key"]: selected[r["id"]] for r in rows}
        ptex = replace_chunks(ptex, {b"TEXT": build_text(ptex, targets)})
        validate_relo(ptex, relo)
        packed = ptex if raw else original.encode(ptex, relo, texture)
        dest = output / name
        dest.write_bytes(packed)
        companions = []
        if raw:
            for ext, data in (('.rel', relo), ('.gpu', texture)):
                path = dest.with_suffix(ext)
                path.write_bytes(data)
                companions.append({'file': path.name, 'sha256': sha(data)})
        reopened = Bundle.read_raw(dest) if raw else Bundle.read(dest)
        if {r["key"]: r["source"] for r in read_texts(reopened.ptex)} != targets:
            raise ValueError(f"Built TEXT comparison failed: {name}")
        record = {"file": name, "source_sha256": info["sha256"], "sha256": sha(packed),
                  "container_type": info.get('container_type','stz'),
                  "target_path": info.get('target_path', 'resource/sumotool/'+name), "companions": companions,
                  "records": len(rows), "changed_records": sum(targets[k] != v for k, v in before.items()),
                  "original_texture_bytes": len(original.texture), "texture_bytes": len(texture),
                  "bytes": len(packed), "reopened_and_verified": True}
        report["resources"].append(record)
        report["font_reports"][name] = font_report
        print(json.dumps({"file": name, "records": len(rows), "new_font_pages": len({f['atlas_frame'] for f in font_report}),
                          "texture_megabytes": round(len(texture) / 1048576, 2)}, ensure_ascii=False), flush=True)
    report["changed_records"] = sum(r["changed_records"] for r in report["resources"])
    report["native_load_verified"] = False
    (output / "build-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("catalog", type=Path)
    p.add_argument("--font", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--atlas-cache", type=Path)
    a = p.parse_args()
    r = build(a.catalog, a.font, a.out, a.atlas_cache)
    print(json.dumps({"built_resources": len(r["resources"]), "records": r["record_count"],
                      "changed_records": r["changed_records"], "native_load_verified": False}), flush=True)
