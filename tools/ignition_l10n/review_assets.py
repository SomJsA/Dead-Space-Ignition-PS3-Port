"""Bind local OCR to immutable image/script identities for an editable audit tab."""
from __future__ import annotations
import argparse
from collections import Counter
import json
from pathlib import Path
import re
try:
    from .audit_assets import script_classification
    from .formats import sha
except ImportError:
    from audit_assets import script_classification
    from formats import sha

# These describe source artwork, not instructions to the translation importer.
# Only the LOCKED/ACCESS DENIED and rating transcription were visually checked.
IMAGE_REVIEW = {
    "bgframes021_en-3A445834.jpg": ("LOCKED\nACCESS DENIED", "已锁定\n拒绝访问", "待校对", "门禁屏幕；已核对原图。译文尚未绘回图片。"),
    "esrb_en-18F1EAAE.jpg": ("MATURE 17+\nBlood and Gore\nStrong Language\nViolence\nESRB CONTENT RATING\nwww.esrb.org", "17 岁以上成人内容\n血腥与残暴场面\n粗俗语言\n暴力\nESRB 内容分级\nwww.esrb.org", "保留原图", "分级标识原图；中文仅供对照，未改评级标志。"),
    "bgframes015_en-6BC963CE.jpg": (None, "", "需人工转写", "背景纸张的英文在原图中有磨损、遮挡和裁切；OCR 不可视为完整原文。"),
}
LOGOS = {"frontend_en-143A0AE4.jpg", "frontend_en-96CA15D7.jpg", "upsell_en-26D09477.jpg", "upsell_en-4BBB71DA.jpg"}
CODE_ART = {"paassets-5AB249F1.jpg", "frontend_en-5AB249F1.jpg", "frontend_en-D589C5E4.jpg"}
SCRIPT_DRAFTS = {"Software Hack": "软件破解", "Software Hack 1": "软件破解 1", "Software Hack 2": "软件破解 2",
                 "Packet Attack": "数据包攻击", "Control Options": "控制设置", "Return to Game": "继续游戏",
                 "Quit Game": "退出游戏", "Sound Options": "声音设置", "Brightness Options": "亮度设置",
                 "Subtitle Options": "字幕设置"}


def prepare(audit_path: Path, ocr_path: Path, catalog_path: Path, out: Path) -> dict:
    if out.exists():
        raise FileExistsError("Existing proofreading data is preserved")
    audit = json.loads(audit_path.read_text(encoding="utf-8-sig"))
    catalog = json.loads(catalog_path.read_text(encoding="utf-8-sig"))
    native = {r["source"]: r for r in catalog["records"]}
    ocr = {}
    for line in ocr_path.read_text(encoding="utf-8-sig").splitlines():
        row = json.loads(line)
        path = Path(row["file"])
        if sha(path.read_bytes()) != row["input_sha256"] or path.name in ocr:
            raise ValueError("Duplicate or changed OCR input")
        ocr[path.name] = row
    images = []
    for row in audit["image_frames"]:
        name = Path(row["picture"]).name
        result = ocr[name]
        if not re.search(r"[A-Za-z]{3}", result["text"]):
            continue
        source, machine, status, notes = result["text"], "", "待核对", "OCR 初稿；不能代替人工读图。"
        if name in IMAGE_REVIEW:
            corrected, machine, status, notes = IMAGE_REVIEW[name]
            source = corrected if corrected is not None else source
        elif name in LOGOS:
            source, status, notes = "DEAD SPACE IGNITION", "保留原图", "标题/商标图；保留原标志，名称参考译为《死亡空间：导火索》。"
        elif name in CODE_ART:
            status, notes = "保留原图", "装饰性程序代码图；保留代码，OCR 中的拼写错误不作汉化源。"
        else:
            status, notes = "不翻译", "图案/数字被误识别成英文字母；保留原图。"
        images.append({"id": row["id"], "source_display": source, "source_sha256": sha(source.encode("utf-8")),
                       "machine": machine, "human": "", "status": status, "notes": notes,
                       "resource": row["file"], "key": row["frame_key"], "resource_sha256": row["resource_sha256"],
                       "detail": row["picture"], "ocr_raw": result["text"], "import_supported": False})
    scripts = []
    for row in audit["script_literals"]:
        classification = script_classification(row["source"], row["member"], row["native_text_matches"])
        if classification.startswith("标识符"):
            continue
        native_row = native.get(row["source"])
        machine = native_row["machine"] if native_row else SCRIPT_DRAFTS.get(row["source"], "")
        scripts.append({"id": row["id"], "source_display": row["source"], "source_sha256": row["source_sha256"],
                        "machine": machine, "human": "", "status": "未证实可见", "notes": classification,
                        "resource": row["file"], "key": f"{row['member']} @ 0x{row['offset']:08X}",
                        "resource_sha256": row["resource_sha256"], "detail": ", ".join(row["native_text_matches"]),
                        "import_supported": False})
    result = {"format": 1, "scope": "Supplementary English image/script review. Drafts are not applied to game resources; native TEXT uses its own validated importer.",
              "audit": str(audit_path.resolve()), "audit_sha256": sha(audit_path.read_bytes()),
              "ocr_sha256": sha(ocr_path.read_bytes()), "counts": audit["counts"], "files": audit["files"],
              "review_sheets": {"图片英文核对": images, "脚本英文候选": scripts},
              "all_visual_text_complete": False, "game_resources_modified": False,
              "remaining": audit["remaining"]}
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--audit", type=Path, required=True)
    p.add_argument("--ocr", type=Path, required=True)
    p.add_argument("--catalog", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    result = prepare(a.audit, a.ocr, a.catalog, a.out)
    print(json.dumps({k: len(v) for k, v in result["review_sheets"].items()}, ensure_ascii=False))
