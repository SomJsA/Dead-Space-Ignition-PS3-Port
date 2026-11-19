"""Extract every native TEXT entry, with immutable import identities and hashes."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import re

try:
    from .formats import Bundle, chunks, read_fonts, read_texts, sha, validate_relo
except ImportError:
    from formats import Bundle, chunks, read_fonts, read_texts, sha, validate_relo


def tokens(text: str) -> list[str]:
    """Controller glyphs and printf substitutions must survive translation."""
    return re.findall(r"[\ue000-\uf8ff]|\{\d+(?:[^{}]*)?\}|\\[nrt]|%(?:\d+\$)?[-+ #0]*(?:\d+|\*)?(?:\.(?:\d+|\*))?[hlLzjt]*[diuoxXfFeEgGaAcspn%]", text)


def display(text: str) -> str:
    return "".join(f"<U+{ord(c):04X}>" if 0xe000 <= ord(c) <= 0xf8ff else c for c in text)


def extract(source: Path, out: Path, reference: Path | None = None) -> dict:
    if (out / "catalog.json").exists():
        raise FileExistsError("Existing catalog is preserved; extract to a new output directory")
    source = source.resolve()
    bundles = sorted(source.glob("*.stz"))
    if not bundles:
        raise ValueError("No STZ resources found")
    resources, records, all_languages = [], [], []
    relocations = 0
    counts = Counter()
    raw_path = source.parent / 'packetattack/paassets_en.dat'
    inputs = [(path, 'stz') for path in bundles]
    if raw_path.is_file():
        inputs.append((raw_path, 'raw'))
    for path, kind in inputs:
        bundle = Bundle.read_raw(path) if kind == 'raw' else Bundle.read(path)
        relocations += validate_relo(bundle.ptex, bundle.relo)
        texts = read_texts(bundle.ptex)
        language = path.stem.rsplit("_", 1)[-1]
        counts[language] += len(texts)
        info = {"file": path.name, "language": language, "sha256": sha(bundle.original),
                "container_type": kind, "source_path": str(path),
                "target_path": 'resource/' + ('packetattack/' if kind == 'raw' else 'sumotool/') + path.name,
                "text_count": len(texts), "font_count": len(read_fonts(bundle.ptex)),
                "texture_bytes": len(bundle.texture), "chunk_tags": [c.tag.decode() for c in chunks(bundle.ptex)]}
        if kind == 'raw':
            info['companion_sha256'] = {ext: sha(path.with_suffix(ext).read_bytes()) for ext in ('.rel', '.gpu')}
        resources.append(info)
        for text in texts:
            raw = text["source"]
            row = {"id": f"{path.stem}:{text['key']}", "resource": path.name,
                   "key": text["key"], "source": raw, "source_display": display(raw),
                   "source_sha256": sha(raw.encode("utf-8")), "resource_sha256": info["sha256"],
                   "language": language, "protected_tokens": tokens(raw)}
            all_languages.append(row)
            if language == "en":
                keep = raw == "Empty" or not re.search(r"[A-Za-z]", raw)
                row = dict(row, machine="", human="", notes="",
                           status="保留原文" if keep else "待机翻",
                           handling="占位符或数字/符号" if keep else "翻译")
                records.append(row)
    if not records or len({r["id"] for r in records}) != len(records):
        raise ValueError("Missing English records or duplicate stable IDs")
    human_refs = []
    if reference:
        for name, label in (("main_final_track.tsv", "主片人工稿"),
                            ("supplement_final_track.tsv", "补充片人工稿")):
            path = reference / name
            if not path.exists():
                continue
            with path.open(encoding="utf-8-sig", newline="") as f:
                for r in csv.DictReader(f, delimiter="\t"):
                    human_refs.append({"track": label, "source_file": name,
                                       "line": int(r["line"]), "start": r["start"], "end": r["end"],
                                       "text": r["chinese_final"], "style": r["target_style"]})
    catalog = {"format": 1, "game": "NPUB30269", "source_root": str(source),
               "scope": "All native English TEXT entries: *_en.stz and packetattack/paassets_en.dat. Image-baked words and script literals are separate audits.",
               "resources": resources, "records": records, "human_references": human_refs,
               "counts": {"containers_verified": len(resources), "relocation_fields_verified": relocations,
                          "stz_containers_verified": len(bundles), "raw_text_resources": len(inputs)-len(bundles),
                          "records_by_language": dict(counts), "english_containers": sum(r["language"] == "en" for r in resources),
                          "english_records": len(records), "unique_english_strings": len({r["source"] for r in records}),
                          "human_reference_rows": len(human_refs)}}
    out.mkdir(parents=True, exist_ok=True)
    (out / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    with (out / "all-language-texts.jsonl").open("w", encoding="utf-8", newline="\n") as f:
        for row in all_languages:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    (out / "extraction-report.json").write_text(json.dumps(catalog["counts"], ensure_ascii=False, indent=2), encoding="utf-8")
    return catalog


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--human-reference", type=Path)
    args = p.parse_args()
    catalog = extract(args.source, args.out, args.human_reference)
    print(json.dumps(catalog["counts"], ensure_ascii=False))
