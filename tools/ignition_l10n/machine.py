"""Populate the English catalog's machine-draft column with resumable caching.

Uses the public Google Translation web service, without an account or API key.
Controller glyphs/printf arguments are masked and verified before accepting a
response. These are machine drafts, never promoted to human-approved strings.
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

try:
    from .extract import tokens
except ImportError:
    from extract import tokens


class Translator:
    def __init__(self, per_second: float = 4):
        self.lock = threading.Lock()
        self.next_request = 0.0
        self.interval = 1 / per_second

    def translate(self, source: str) -> str:
        protected = tokens(source)
        query = source.strip()
        markers = []
        for i, token in enumerate(protected):
            marker = f"ZXQZ{i:04d}ZXQZ"
            query = query.replace(token, marker, 1)
            markers.append(marker)
        for attempt in range(5):
            with self.lock:
                delay = max(0, self.next_request - time.monotonic())
                self.next_request = time.monotonic() + delay + self.interval
            if delay:
                time.sleep(delay)
            url = "https://translate.googleapis.com/translate_a/single?" + urllib.parse.urlencode(
                {"client": "gtx", "sl": "en", "tl": "zh-CN", "dt": "t", "q": query})
            try:
                request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(request, timeout=20) as response:
                    data = json.load(response)
                result = "".join(row[0] for row in data[0] if row[0]).strip()
                if not result:
                    raise ValueError("Empty machine translation")
                for marker, token in zip(markers, protected):
                    # The web service sometimes inserts whitespace into an
                    # opaque identifier. Only normalize inside that identifier.
                    pattern = r"\s*".join(map(re.escape, marker))
                    result, count = re.subn(pattern, lambda m: token, result, flags=re.I)
                    if count != 1:
                        raise ValueError(f"Translation lost protected marker {marker}")
                if Counter(tokens(result)) != Counter(protected):
                    raise ValueError("Translation changed protected controller/format tokens")
                return result
            except (OSError, ValueError, IndexError, TypeError) as error:
                if attempt == 4:
                    raise RuntimeError(f"Translation failed after retries: {type(error).__name__}: {error}") from error
                time.sleep(2 ** attempt)
        raise AssertionError("Unreachable")


def populate(path: Path, cache_path: Path, workers: int = 3) -> dict:
    catalog = json.loads(path.read_text(encoding="utf-8"))
    wanted = {r["source_sha256"]: r["source"] for r in catalog["records"]
              if r["status"] != "保留原文"}
    cache = {}
    if cache_path.exists():
        for line in cache_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            if row["source_sha256"] in wanted and Counter(tokens(row["translation"])) != Counter(tokens(wanted[row["source_sha256"]])):
                print(json.dumps({"event": "retry_invalid_cached_tokens", "source_sha256": row["source_sha256"]}), flush=True)
                continue
            if row["source_sha256"] in cache and cache[row["source_sha256"]]["translation"] != row["translation"]:
                raise ValueError("Conflicting cached machine translation")
            cache[row["source_sha256"]] = row
    # Short menu labels need game context; a general translator rendered On/Off
    # as "在/离开". These remain machine drafts and never overwrite human text.
    overrides = json.loads(Path(__file__).with_name("draft_overrides.json").read_text(encoding="utf-8"))
    for key, source in wanted.items():
        if source not in overrides:
            continue
        target = overrides[source]
        if Counter(tokens(target)) != Counter(tokens(source)):
            raise ValueError("Context draft override changes protected tokens")
        cache[key] = {"source_sha256": key, "translation": target,
                      "provider": "Codex contextual machine draft", "target_language": "zh-CN"}
    pending = [(key, source) for key, source in wanted.items() if key not in cache]
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    translator = Translator()
    done = len(wanted) - len(pending)
    started = time.monotonic()
    progress_path = cache_path.with_name("machine-progress.json")
    failures = {}
    print(json.dumps({"event": "start", "unique_total": len(wanted), "cached": done, "pending": len(pending)}), flush=True)
    with cache_path.open("a", encoding="utf-8", newline="\n") as output:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(translator.translate, source): (key, source) for key, source in pending}
            for future in as_completed(futures):
                key, source = futures[future]
                try:
                    target = future.result()
                except Exception as error:
                    failures[key] = str(error)
                    print(json.dumps({"event": "translation_error", "source_sha256": key,
                                      "error": str(error)}, ensure_ascii=False), flush=True)
                    continue
                row = {"source_sha256": key, "translation": target,
                       "provider": "Google Translation web service", "target_language": "zh-CN",
                       "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
                output.write(json.dumps(row, ensure_ascii=False) + "\n")
                output.flush()
                cache[key] = row
                done += 1
                if done % 20 == 0 or done == len(wanted):
                    report = {"event": "progress", "done": done, "total": len(wanted),
                              "elapsed_seconds": round(time.monotonic() - started, 1)}
                    progress_path.write_text(json.dumps(report), encoding="utf-8")
                    if done % 100 == 0 or done == len(wanted):
                        print(json.dumps(report), flush=True)
    if wanted.keys() - cache.keys():
        cache_path.with_name("machine-errors.json").write_text(json.dumps(failures, ensure_ascii=False, indent=2), encoding="utf-8")
        raise RuntimeError(f"{len(wanted.keys() - cache.keys())} translations missing; successful requests cached, rerun to resume")
    for r in catalog["records"]:
        r["protected_tokens"] = tokens(r["source"])
        if r["status"] != "保留原文":
            r["machine"] = cache[r["source_sha256"]]["translation"]
            r["machine_provider"] = cache[r["source_sha256"]]["provider"]
            if r["status"] != "已校对":
                r["status"] = "待校对"
    report = {"unique_translated": len(wanted), "translated_records": sum(bool(r["machine"]) for r in catalog["records"]),
              "retained_records": sum(r["status"] == "保留原文" for r in catalog["records"]),
              "total_records": len(catalog["records"]), "human_approved": sum(r["status"] == "已校对" for r in catalog["records"]),
              "providers": dict(Counter(cache[k]["provider"] for k in wanted)), "target_language": "zh-CN"}
    catalog["machine_report"] = report
    temporary = path.with_suffix(".pending.json")
    temporary.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)
    cache_path.with_name("machine-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report), flush=True)
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("catalog", type=Path)
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--workers", type=int, choices=(1, 2, 3), default=3)
    a = p.parse_args()
    populate(a.catalog, a.cache, a.workers)
