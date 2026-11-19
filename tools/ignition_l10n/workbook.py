"""Read the editable XLSX and validate every immutable row before import.

XLSX authoring is handled by the artifact-tool JavaScript builder. This reader
uses OpenXML directly so applying a returned proofreading table needs no Excel
installation and never evaluates spreadsheet formulas.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile

try:
    from .extract import tokens
except ImportError:
    from extract import tokens

NS = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}


def unescape(value: str) -> str:
    return re.sub(r"_x([0-9A-Fa-f]{4})_", lambda m: chr(int(m[1], 16)), value)


def restore_controls(value: str) -> str:
    def code(m):
        n = int(m[1], 16)
        if not 0xe000 <= n <= 0xf8ff:
            raise ValueError("Only private-use controller codes may use <U+....>")
        return chr(n)
    return re.sub(r"<U\+([0-9A-Fa-f]{4})>", code, value)


def read_xlsx(path: Path) -> dict[str, dict[int, dict[str, object]]]:
    with zipfile.ZipFile(path) as z:
        if sum(i.file_size for i in z.infolist()) > 128 * 1024 * 1024:
            raise ValueError("XLSX exceeds reader size limit")
        def xml(name):
            if z.getinfo(name).file_size > 32 * 1024 * 1024:
                raise ValueError("XLSX XML part exceeds size limit")
            return ET.fromstring(z.read(name))
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            shared = [unescape("".join(t.text or "" for t in si.findall(".//s:t", NS)))
                      for si in xml("xl/sharedStrings.xml").findall("s:si", NS)]
        rels = {r.attrib["Id"]: r.attrib["Target"] for r in xml("xl/_rels/workbook.xml.rels")}
        result = {}
        for sh in xml("xl/workbook.xml").findall("s:sheets/s:sheet", NS):
            target = rels[sh.attrib[f"{{{NS['r']}}}id"]]
            target = target.lstrip("/") if target.startswith("/") else posixpath.normpath("xl/" + target)
            if not target.startswith("xl/worksheets/") or ".." in target:
                raise ValueError("Unsupported worksheet relationship")
            rows = {}
            for row in xml(target).findall("s:sheetData/s:row", NS):
                cells = {}
                for c in row.findall("s:c", NS):
                    column = re.match(r"[A-Z]+", c.attrib["r"])[0]
                    value = c.findtext("s:v", default="", namespaces=NS)
                    kind = c.attrib.get("t", "n")
                    if kind == "s":
                        value = shared[int(value)]
                    elif kind == "inlineStr":
                        value = unescape("".join(t.text or "" for t in c.findall(".//s:t", NS)))
                    else:
                        value = unescape(value)
                    cells[column] = value
                    if c.find("s:f", NS) is not None:
                        cells[column + "_formula"] = True
                rows[int(row.attrib["r"])] = cells
            result[sh.attrib["name"]] = rows
        return result


def apply_rows(catalog: dict, rows: dict[int, dict[str, object]]) -> dict:
    expected_header = ["条目 ID", "英文原文", "机翻初稿", "人工定稿", "校对状态", "备注",
                       "资源文件", "TEXT 键", "源文本 SHA-256", "源包 SHA-256", "须保留控制符"]
    if [rows[7].get(chr(65 + i), "") for i in range(11)] != expected_header:
        raise ValueError("Unexpected translation sheet columns")
    original = {r["id"]: r for r in catalog["records"]}
    seen = set()
    output = []
    for number, cells in sorted(rows.items()):
        if number < 8 or not cells.get("A"):
            continue
        key = cells["A"]
        if key not in original or key in seen:
            raise ValueError(f"Unknown or duplicate translation ID: {key}")
        seen.add(key)
        source = original[key]
        for column, field in [("B", "source_display"), ("G", "resource"), ("H", "key"),
                              ("I", "source_sha256"), ("J", "resource_sha256")]:
            if cells.get(column, "") != source[field]:
                raise ValueError(f"Immutable {field} was edited for {key}")
        if any(cells.get(c + "_formula") for c in "ABCDEFGHIJK"):
            raise ValueError(f"Translation rows must contain literal values: {key}")
        row = dict(source)
        row["status"] = cells.get("E", "")
        if row["status"] not in ("待机翻", "待校对", "已校对", "保留原文"):
            raise ValueError(f"Invalid review status for {key}")
        for column, field in [("C", "machine"), ("D", "human")]:
            value = restore_controls(cells.get(column, ""))
            if "\0" in value:
                raise ValueError(f"NUL in translation for {key}")
            if value and Counter(tokens(value)) != Counter(source["protected_tokens"]):
                raise ValueError(f"Protected glyph/format token changed for {key}")
            row[field] = value
        if row["status"] == "已校对" and not row["human"].strip():
            raise ValueError(f"Approved row has no human final translation: {key}")
        row["notes"] = cells.get("F", "")
        output.append(row)
    if seen != original.keys():
        raise ValueError(f"Missing translation rows: {len(original.keys() - seen)}")
    result = dict(catalog)
    result["records"] = output
    return result


def apply_human_reference_rows(catalog: dict, sheets: dict) -> list[dict]:
    """Preserve reference-sheet edits without changing clip identity/timing."""
    originals = catalog.get('human_references', [])
    rows = sheets.get('已有人工字幕')
    if rows is None:
        if originals:
            raise ValueError('Missing existing human subtitle reference sheet')
        return []
    headers = ['字幕轨','条目','开始','结束','人工稿','原样式','来源文件']
    if [rows.get(7, {}).get(chr(65+i), '') for i in range(7)] != headers:
        raise ValueError('Unexpected human subtitle reference columns')
    def identity(row):
        return row['track'], str(row['line']), row['source_file']
    original = {identity(row): row for row in originals}
    if len(original) != len(originals):
        raise ValueError('Duplicate source human subtitle identity')
    reviewed = {}
    for number, cells in sorted(rows.items()):
        if number < 8 or not any(cells.get(c, '') for c in 'ABCDEFG'):
            continue
        key = cells.get('A', ''), cells.get('B', ''), cells.get('G', '')
        if key not in original or key in reviewed:
            raise ValueError(f'Unknown or duplicate human subtitle identity: {key}')
        if any(cells.get(c+'_formula') for c in 'ABCDEFG'):
            raise ValueError(f'Human subtitle references must contain literal values: {key}')
        source = original[key]
        if cells.get('C', '') != source['start'] or cells.get('D', '') != source['end']:
            raise ValueError(f'Original human subtitle timing was edited: {key}')
        row = dict(source)
        for column, field in [('E','text'), ('F','style')]:
            value = cells.get(column, '')
            if '\0' in value:
                raise ValueError(f'NUL in human subtitle reference: {key}')
            row[field] = value
        if source['text'].strip() and not row['text'].strip():
            raise ValueError(f'Human subtitle reference text was removed: {key}')
        reviewed[key] = row
    if reviewed.keys() != original.keys():
        raise ValueError(f'Missing human subtitle reference rows: {len(original.keys()-reviewed.keys())}')
    return [reviewed[identity(row)] for row in originals]


def apply_asset_rows(audit: dict, sheets: dict) -> dict:
    result = dict(audit)
    reviewed = {}
    for name, entries in audit['review_sheets'].items():
        rows = sheets[name]
        expected = ['条目 ID','英文原文 / OCR','翻译初稿','人工定稿','处理状态','备注','资源文件','位置 / 图像键','源文本 SHA-256','源包 SHA-256','关联 / 图像路径']
        if [rows[7].get(chr(65+i), '') for i in range(11)] != expected:
            raise ValueError(f'Unexpected asset review columns: {name}')
        originals = {r['id']: r for r in entries}
        seen, output = set(), []
        for number, cells in sorted(rows.items()):
            if number < 8 or not cells.get('A'):
                continue
            key = cells['A']
            if key not in originals or key in seen:
                raise ValueError(f'Unknown or duplicate asset ID: {key}')
            seen.add(key)
            original = originals[key]
            if any(cells.get(c+'_formula') for c in 'ABCDEFGHIJK'):
                raise ValueError(f'Asset review must contain literal values: {key}')
            for column, field in [('B','source_display'),('G','resource'),('H','key'),('I','source_sha256'),('J','resource_sha256'),('K','detail')]:
                if cells.get(column, '') != original[field]:
                    raise ValueError(f'Immutable asset {field} changed: {key}')
            row = dict(original)
            for column, field in [('C','machine'),('D','human'),('E','status'),('F','notes')]:
                row[field] = cells.get(column, '')
                if '\0' in row[field]:
                    raise ValueError(f'NUL in asset review: {key}')
            if row['status'] not in ['待核对','待校对','已校对','保留原图','需人工转写','不翻译','未证实可见']:
                raise ValueError(f'Unknown asset review status: {key}')
            if row['status'] == '已校对' and not row['human'].strip():
                raise ValueError(f'Approved asset has no human translation: {key}')
            output.append(row)
        if seen != originals.keys():
            raise ValueError(f'Missing asset review rows: {name}')
        reviewed[name] = output
    result['review_sheets'] = reviewed
    result['game_resources_modified'] = False
    return result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("workbook", type=Path)
    p.add_argument("--catalog", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--asset-audit", type=Path)
    p.add_argument("--audit-out", type=Path)
    a = p.parse_args()
    data = json.loads(a.catalog.read_text(encoding="utf-8"))
    sheets = read_xlsx(a.workbook)
    result = apply_rows(data, sheets["游戏汉化表"])
    result['human_references'] = apply_human_reference_rows(data, sheets)
    has_assets = '图片英文核对' in sheets or '脚本英文候选' in sheets
    if has_assets and (not a.asset_audit or not a.audit_out):
        raise ValueError('This workbook includes asset reviews; provide --asset-audit and --audit-out so their edits are preserved')
    asset_result = apply_asset_rows(json.loads(a.asset_audit.read_text(encoding='utf-8')), sheets) if has_assets else None
    for output in [a.out] + ([a.audit_out] if asset_result is not None else []):
        if output.exists():
            raise FileExistsError(f'Existing reviewed data is preserved: {output}')
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    if asset_result is not None:
        a.audit_out.parent.mkdir(parents=True, exist_ok=True)
        a.audit_out.write_text(json.dumps(asset_result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({"records": len(result["records"]), "machine": sum(bool(r["machine"]) for r in result["records"]),
                      "human": sum(bool(r["human"]) for r in result["records"]), "output": str(a.out),
                      "asset_review_output": str(a.audit_out) if asset_result is not None else None,
                      "human_reference_edits": sum(before != after for before, after in zip(data.get('human_references', []), result['human_references'])),
                      "asset_reviews_applied_to_game": False}, ensure_ascii=False))
