"""一致性核对：摘要里的结论数字与结果/表格里的数据对不对得上。

做法：
1. 在摘要里找“指标 + 提升/降低 + 百分比”的句子；
2. 在结果章节、表区文字、图注里找同一指标的百分比；
3. 相对偏差超过阈值就记一条冲突，并标“以数据为准”。

用法：
    python scripts/conflict_check.py --work work [--threshold 0.2]
输出：
    work/conflicts.json
返回：
    stdout 一行 JSON {conflicts, ok}
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common
from common import write_json

ABSTRACT_RE = re.compile(r"(摘要|abstract)", re.I)
RESULT_RE = re.compile(r"(结果|讨论|结论|results?|discussion|conclusion)", re.I)
CLAIM_RE = re.compile(r"([\u4e00-\u9fa5A-Za-z]{2,14}?)(提升|提高|增加|增强|降低|减少|下降)(?:了|约|近|至)?\s*([0-9]+(?:[.．][0-9]+)?)\s*(个百分点|%)")
VALUE_RE = re.compile(r"([0-9]+(?:[.．][0-9]+)?)\s*%")
DELTA_RE = re.compile(r"(提升|提高|增加|增强|降低|减少|下降)(?:了|约|近|至)?\s*([0-9]+(?:[.．][0-9]+)?)\s*(个百分点|%)")


def _num(text):
    return float(text.replace("．", "."))


def _unit_kind(unit):
    """把单位归成两类：rate 是百分比，delta 是百分点。"""
    return "delta" if "百分点" in (unit or "") else "rate"


def _unit_label(kind):
    return "个百分点" if kind == "delta" else "%"


def check(index, threshold=0.2):
    abstract = ""
    for sec in index["sections"]:
        if ABSTRACT_RE.search(sec.get("title", "")):
            abstract += " " + sec.get("text", "")
    if not abstract.strip():
        return {"conflicts": [], "ok": True, "reason": "NO_ABSTRACT"}

    pool = []
    for sec in index["sections"]:
        if RESULT_RE.search(sec.get("title", "")):
            pool.append((sec["id"], sec.get("text", "")))
    for tab in index.get("tables", []):
        pool.append((tab["id"], tab.get("text", "") + " " + tab.get("context", "")))
    for fig in index.get("figures", []):
        pool.append((fig["id"], fig.get("caption", "") + " " + fig.get("context", "")))

    conflicts = []
    mismatches = []
    for sentence in re.split(r"[。；]", abstract):
        for metric, verb, value, claim_unit in CLAIM_RE.findall(sentence):
            claim = _num(value)
            key = metric.strip()
            claim_kind = _unit_kind(claim_unit)
            for pid, text in pool:
                for match in re.finditer(re.escape(key), text):
                    window = text[max(0, match.start() - 20): match.start() + 80]
                    delta = DELTA_RE.search(window)
                    if delta:
                        data = _num(delta.group(2))
                        unit = delta.group(3)
                    else:
                        values = VALUE_RE.findall(window)
                        if not values:
                            continue
                        data = _num(values[0])
                        unit = "%"
                    if claim <= 0 or data <= 0:
                        continue
                    data_kind = _unit_kind(unit)
                    if claim_kind != data_kind:
                        mismatches.append(
                            {
                                "code": "DIMENSION_MISMATCH",
                                "metric": key,
                                "verb": verb,
                                "abstract_value": claim,
                                "abstract_unit": _unit_label(claim_kind),
                                "data_value": data,
                                "data_unit": unit,
                                "data_anchor": pid,
                                "reason": "摘要用%s、正文用%s，量纲不同，不做差值判定"
                                % (_unit_label(claim_kind), unit),
                            }
                        )
                        break
                    gap = abs(claim - data) / max(claim, data)
                    if gap >= threshold:
                        conflicts.append(
                            {
                                "metric": key,
                                "verb": verb,
                                "abstract_value": claim,
                                "abstract_unit": _unit_label(claim_kind),
                                "data_value": data,
                                "data_unit": unit,
                                "relative_gap": round(gap, 3),
                                "data_anchor": pid,
                                "abstract_sentence": sentence.strip()[:80],
                                "resolution": "以数据为准：正文与图表给出 %s %s，摘要写的是 %s%s，冲突已标注，结论页只用数据值"
                                % (data, unit, claim, _unit_label(claim_kind)),
                            }
                        )
                        break
                if any(c["metric"] == key and c["data_anchor"] == pid for c in conflicts):
                    break
                if any(m["metric"] == key and m["data_anchor"] == pid for m in mismatches):
                    break
    merged = {}
    for item in conflicts:
        key = (item["metric"], item["data_value"], item["data_unit"])
        if key not in merged:
            merged[key] = dict(item)
            merged[key]["data_anchors"] = [item["data_anchor"]]
        else:
            merged[key]["data_anchors"].append(item["data_anchor"])
    return {
        "conflicts": list(merged.values()),
        "dimension_mismatches": mismatches,
        "dimension_mismatch_count": len(mismatches),
        "ok": not conflicts,
        "checked_abstract": bool(abstract.strip()),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="work")
    ap.add_argument("--threshold", type=float, default=0.2)
    args = ap.parse_args()
    work = Path(args.work).resolve()
    index = common.read_json(work / "paper_index.json")
    report = check(index, args.threshold)
    write_json(work / "conflicts.json", report)
    print(json.dumps({"conflicts": len(report["conflicts"]), "ok": report["ok"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())