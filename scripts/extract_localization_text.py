#!/usr/bin/env python3
"""Extract Dead Space Ignition subtitle sources into localization tables."""

from __future__ import annotations

import argparse
import csv
from dataclasses import asdict, dataclass
from difflib import SequenceMatcher
import hashlib
import json
from pathlib import Path
import re
import sys


TIMESTAMP_RE = re.compile(
    r"(?P<sh>\d{1,2}):(?P<sm>\d{2}):(?P<ss>\d{2})[,.](?P<sms>\d{1,3})"
    r"\s*-->\s*"
    r"(?P<eh>\d{1,2}):(?P<em>\d{2}):(?P<es>\d{2})[,.](?P<ems>\d{1,3})",
)
ASS_TAG_RE = re.compile(r"\{[^}]*\}")
SPACE_RE = re.compile(r"\s+")


@dataclass
class Cue:
    track: str
    source_file: str
    index: int
    start_ms: int
    end_ms: int
    text: str
    style: str = ""

    @property
    def duration_ms(self) -> int:
        return self.end_ms - self.start_ms


def read_text(path: Path) -> str:
    data = path.read_bytes()
    if data.startswith(b"\xef\xbb\xbf"):
        return data.decode("utf-8-sig")
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16")
    for encoding in ("utf-8", "gb18030", "cp1252"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"cannot decode {path}")


def parse_timestamp(match: re.Match[str], prefix: str) -> int:
    milliseconds = int(match.group(f"{prefix}ms").ljust(3, "0")[:3])
    seconds = int(match.group(f"{prefix}s"))
    minutes = int(match.group(f"{prefix}m"))
    hours = int(match.group(f"{prefix}h"))
    return ((hours * 60 + minutes) * 60 + seconds) * 1000 + milliseconds


def clean_text(text: str) -> str:
    text = ASS_TAG_RE.sub("", text)
    text = text.replace(r"\N", "\n").replace(r"\n", "\n").replace(r"\h", " ")
    text = text.replace("\r", "")
    return "\n".join(line.strip() for line in text.splitlines()).strip()


def parse_srt(path: Path, track: str) -> list[Cue]:
    text = read_text(path).replace("\ufeff", "").replace("\r\n", "\n").replace("\r", "\n")
    cues: list[Cue] = []
    for block in re.split(r"\n{2,}", text.strip()):
        lines = block.splitlines()
        if len(lines) < 2:
            continue
        timestamp_index = next(
            (index for index, line in enumerate(lines) if TIMESTAMP_RE.search(line)),
            None,
        )
        if timestamp_index is None:
            continue
        match = TIMESTAMP_RE.search(lines[timestamp_index])
        assert match is not None
        body = clean_text("\n".join(lines[timestamp_index + 1 :]))
        if not body:
            continue
        cues.append(
            Cue(
                track=track,
                source_file=path.name,
                index=len(cues) + 1,
                start_ms=parse_timestamp(match, "s"),
                end_ms=parse_timestamp(match, "e"),
                text=body,
            )
        )
    return cues


def parse_ass(path: Path, track: str) -> list[Cue]:
    cues: list[Cue] = []
    fields = [
        "Layer",
        "Start",
        "End",
        "Style",
        "Name",
        "MarginL",
        "MarginR",
        "MarginV",
        "Effect",
        "Text",
    ]
    for line in read_text(path).splitlines():
        if line.startswith("Format:") and "Start" in line and "Text" in line:
            fields = [field.strip() for field in line.split(":", 1)[1].split(",")]
            continue
        if not line.startswith("Dialogue:"):
            continue
        values = line.split(":", 1)[1].lstrip().split(",", len(fields) - 1)
        if len(values) != len(fields):
            continue
        row = dict(zip(fields, values))
        start_match = re.fullmatch(
            r"(?P<h>\d+):(?P<m>\d{2}):(?P<s>\d{2})[.](?P<ms>\d{1,3})",
            row["Start"].strip(),
        )
        end_match = re.fullmatch(
            r"(?P<h>\d+):(?P<m>\d{2}):(?P<s>\d{2})[.](?P<ms>\d{1,3})",
            row["End"].strip(),
        )
        if not start_match or not end_match:
            continue

        def ass_ms(match: re.Match[str]) -> int:
            return (
                (
                    int(match.group("h")) * 60 * 60
                    + int(match.group("m")) * 60
                    + int(match.group("s"))
                )
                * 1000
                + int(match.group("ms").ljust(3, "0")[:3])
            )

        body = clean_text(row["Text"])
        if not body:
            continue
        cues.append(
            Cue(
                track=track,
                source_file=path.name,
                index=len(cues) + 1,
                start_ms=ass_ms(start_match),
                end_ms=ass_ms(end_match),
                text=body,
                style=row.get("Style", ""),
            )
        )
    return cues


def parse_dialogue_text(path: Path, track: str) -> list[Cue]:
    """Parse Arctime-style Dialogue lines pasted into a plain text file."""
    pseudo_path = path
    cues = parse_ass(pseudo_path, track)
    return cues


def overlap_ms(left: Cue, right: Cue) -> int:
    return max(0, min(left.end_ms, right.end_ms) - max(left.start_ms, right.start_ms))


def pair_by_time(left: list[Cue], right: list[Cue]) -> list[tuple[Cue | None, Cue | None]]:
    """Pair cues by exact time first, then unambiguous overlap."""
    pairs: list[tuple[Cue | None, Cue | None]] = []
    remaining = list(right)
    for cue in left:
        exact = [
            other
            for other in remaining
            if cue.start_ms == other.start_ms and cue.end_ms == other.end_ms
        ]
        match = exact[0] if len(exact) == 1 else None
        if match is None:
            candidates = [
                (
                    overlap_ms(cue, other),
                    other,
                )
                for other in remaining
            ]
            candidates = [item for item in candidates if item[0] > 0]
            candidates.sort(key=lambda item: item[0], reverse=True)
            if candidates:
                cue_duration = max(cue.duration_ms, 1)
                if candidates[0][0] / cue_duration >= 0.5:
                    if len(candidates) == 1 or candidates[0][0] > candidates[1][0]:
                        match = candidates[0][1]
        if match is not None:
            remaining.remove(match)
        pairs.append((cue, match))
    pairs.extend((None, cue) for cue in remaining)
    return pairs


def ass_time(milliseconds: int) -> str:
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    seconds, millis = divmod(remainder, 1000)
    return f"{hours}:{minutes:02d}:{seconds:02d}.{millis:03d}"


def srt_time(milliseconds: int) -> str:
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    seconds, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def write_srt(path: Path, cues: list[Cue]) -> None:
    blocks = [
        f"{index}\n{srt_time(cue.start_ms)} --> {srt_time(cue.end_ms)}\n{cue.text}"
        for index, cue in enumerate(cues, start=1)
    ]
    path.write_text("\n\n".join(blocks) + "\n", encoding="utf-8-sig")


def write_ass(path: Path, cues: list[Cue], title: str) -> None:
    lines = [
        "[Script Info]",
        f"Title: {title}",
        "ScriptType: v4.00+",
        "PlayResX: 1920",
        "PlayResY: 1080",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, "
        "ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
        "MarginL, MarginR, MarginV, Encoding",
        "Style: Default,Microsoft YaHei,60,&H00FFFFFF,&H00FFFFFF,&H00101010,"
        "&H80000000,0,0,0,0,100,100,0,0,1,3,1,2,160,160,80,1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    for cue in cues:
        text = cue.text.replace("\n", r"\N")
        lines.append(
            f"Dialogue: 0,{ass_time(cue.start_ms)},{ass_time(cue.end_ms)},"
            f"Default,,0,0,0,,{text}"
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8-sig")


def write_plain_text(path: Path, cues: list[Cue]) -> None:
    lines = [SPACE_RE.sub(" ", cue.text).strip() for cue in cues]
    path.write_text("\n".join(line for line in lines if line) + "\n", encoding="utf-8-sig")


def write_track_collection(path: Path, tracks: dict[str, list[Cue]]) -> None:
    lines: list[str] = []
    for title, cues in tracks.items():
        lines.extend((f"=== {title} ===", ""))
        lines.extend(SPACE_RE.sub(" ", cue.text).strip() for cue in cues)
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8-sig")


def write_tsv(
    path: Path,
    pairs: list[tuple[Cue | None, Cue | None]],
    right_heading: str,
) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as output:
        writer = csv.writer(output, delimiter="\t", lineterminator="\n")
        writer.writerow(
            [
                "line",
                "start",
                "end",
                "source_index",
                "source_text",
                "target_index",
                right_heading,
                "target_style",
            ]
        )
        for index, (left, right) in enumerate(pairs, start=1):
            anchor = left or right
            assert anchor is not None
            writer.writerow(
                [
                    index,
                    srt_time(anchor.start_ms),
                    srt_time(anchor.end_ms),
                    left.index if left else "",
                    left.text if left else "",
                    right.index if right else "",
                    right.text if right else "",
                    right.style if right else "",
                ]
            )


def normalize_text(text: str) -> str:
    return SPACE_RE.sub("", text).lower()


def align_by_text_similarity(
    english: list[Cue], translated: list[Cue], threshold: float = 0.45
) -> list[tuple[Cue | None, Cue | None]]:
    """Map line-by-line translations onto timed English cues when times changed."""
    pairs: list[tuple[Cue | None, Cue | None]] = []
    translated_index = 0
    for cue in english:
        if translated_index >= len(translated):
            pairs.append((cue, None))
            continue

        candidate_count = min(5, len(translated) - translated_index)
        candidates = translated[translated_index : translated_index + candidate_count]
        best_index = 0
        best_ratio = 0.0
        for index, candidate in enumerate(candidates):
            ratio = SequenceMatcher(
                None,
                normalize_text(cue.text),
                normalize_text(candidate.text),
            ).ratio()
            if ratio > best_ratio:
                best_index = index
                best_ratio = ratio
        match = candidates[best_index] if best_ratio >= threshold else None
        if match is None:
            pairs.append((cue, None))
        else:
            pairs.append((cue, match))
            translated_index += best_index + 1
    pairs.extend((None, cue) for cue in translated[translated_index:])
    return pairs


def detect_language(cues: list[Cue]) -> str:
    text = "".join(cue.text for cue in cues)
    cjk = sum("\u4e00" <= char <= "\u9fff" for char in text)
    latin = sum(char.isascii() and char.isalpha() for char in text)
    return "zh" if cjk > latin else "en"


def write_jsonl(path: Path, cues: list[Cue]) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as output:
        for cue in cues:
            output.write(json.dumps(asdict(cue), ensure_ascii=False) + "\n")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "source",
        type=Path,
        nargs="?",
        default=Path(r"Z:\SATA\4T\新建文件夹\死亡空间：导火索"),
    )
    parser.add_argument(
        "output",
        type=Path,
        nargs="?",
        default=Path("localization"),
    )
    args = parser.parse_args()

    source = args.source
    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    corpus_dir = output / "corpus"
    corpus_dir.mkdir(exist_ok=True)

    paths = {
        "main_en": source / "Untitled-project-20221215232755.ass",
        "main_zh_final": source
        / "新建文件夹"
        / "Untitled-project-20221215232755-20230105-2127-20230105-2128.ass",
        "main_zh_draft": source / "新建文件夹" / "新建 文本文档.txt",
        "supplement_en": source / "导火索补充" / "补充无字幕" / "补充无字幕_原始.srt",
        "supplement_zh_auto": source
        / "导火索补充"
        / "补充无字幕(2)"
        / "补充无字幕_翻译.srt",
        "supplement_zh_final": source / "导火索补充" / "补充.ass",
        "youtube_en": source
        / "[English (auto-generated)] Dead Space_ Ignition Full Walkthrough - "
        "No Commentary (All Cutscenes) [DownSub.com].srt",
        "youtube_alt_en": source
        / "[English (auto-generated)-Chinese Simplified] Dead Space_ Ignition "
        "Full Walkthrough - No Commentary (All Cutscenes) [DownSub.com].srt",
    }
    missing = [str(path) for path in paths.values() if not path.is_file()]
    if missing:
        raise FileNotFoundError("missing sources:\n" + "\n".join(missing))

    tracks = {
        "main_en": parse_ass(paths["main_en"], "main_en"),
        "main_zh_final": parse_ass(paths["main_zh_final"], "main_zh_final"),
        "main_zh_draft": parse_dialogue_text(
            paths["main_zh_draft"], "main_zh_draft"
        ),
        "supplement_en": parse_srt(paths["supplement_en"], "supplement_en"),
        "supplement_zh_auto": parse_srt(
            paths["supplement_zh_auto"], "supplement_zh_auto"
        ),
        "supplement_zh_final": parse_ass(
            paths["supplement_zh_final"], "supplement_zh_final"
        ),
        "youtube_en": parse_srt(paths["youtube_en"], "youtube_en"),
        "youtube_alt_en": parse_srt(paths["youtube_alt_en"], "youtube_alt_en"),
    }

    for track, cues in tracks.items():
        write_jsonl(corpus_dir / f"{track}.jsonl", cues)
        write_srt(corpus_dir / f"{track}.srt", cues)
        write_ass(corpus_dir / f"{track}.ass", cues, track)
        write_plain_text(corpus_dir / f"{track}.txt", cues)

    supplement_auto_pairs = pair_by_time(
        tracks["supplement_en"], tracks["supplement_zh_auto"]
    )

    write_tsv(
        output / "supplement_bilingual_auto.tsv",
        supplement_auto_pairs,
        "chinese_auto",
    )

    # The polished supplement translation was re-timed against an edited master.
    # Keep it as an independent track rather than forcing a potentially wrong pair.
    write_tsv(
        output / "supplement_final_track.tsv",
        [(None, cue) for cue in tracks["supplement_zh_final"]],
        "chinese_final",
    )
    write_tsv(
        output / "main_final_track.tsv",
        [(None, cue) for cue in tracks["main_zh_final"]],
        "chinese_final",
    )
    all_cues = [cue for track in tracks.values() for cue in track]
    write_jsonl(output / "all_cues.jsonl", all_cues)

    unique_lines: dict[str, Cue] = {}
    for cue in all_cues:
        key = SPACE_RE.sub(" ", cue.text).strip()
        if key and key not in unique_lines:
            unique_lines[key] = cue
    (output / "unique_lines.txt").write_text(
        "\n".join(unique_lines) + "\n", encoding="utf-8-sig"
    )
    write_track_collection(
        output / "english_source_all.txt",
        {
            "MAIN - English ASR": tracks["main_en"],
            "SUPPLEMENT - English source": tracks["supplement_en"],
        },
    )
    write_track_collection(
        output / "chinese_final_all.txt",
        {
            "MAIN - manual Chinese final": tracks["main_zh_final"],
            "SUPPLEMENT - manual Chinese final": tracks["supplement_zh_final"],
        },
    )

    manifest = {
        "source_root": str(source),
        "sources": {
            name: {
                "path": str(paths[name]),
                "sha256": sha256(paths[name]),
                "cues": len(tracks[name]),
                "language": detect_language(tracks[name]),
                "first_ms": min(cue.start_ms for cue in tracks[name]),
                "last_ms": max(cue.end_ms for cue in tracks[name]),
            }
            for name in tracks
        },
        "paired": {
            "supplement_auto": {
                "source": len(tracks["supplement_en"]),
                "target": len(tracks["supplement_zh_auto"]),
                "matched": sum(
                    left is not None and right is not None
                    for left, right in supplement_auto_pairs
                ),
            },
        },
    }
    (output / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(manifest["paired"], ensure_ascii=False, indent=2))
    print(f"wrote localization corpus to {output}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)
