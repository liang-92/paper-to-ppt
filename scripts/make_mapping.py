"""从 page_plan.json 生成三列映射表：页标题 / 一句话主张 / 原文章节。

用法：
    python scripts/make_mapping.py --work work --out work/mapping.md
输出：
    页面清单 Markdown，并在 stdout 打印 {pages, merged_pages, role_counts}
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common
from common import write_json

ROLE_CN = {
    "cover": "题目",
    "problem": "问题",
    "method": "方法",
    "evidence": "结果",
    "conclusion": "结论",
    "limitation": "局限",
    "backup": "备用",
}


def build(work):
    work = Path(work)
    plan = common.read_json(work / "page_plan.json")
    index = common.read_json(work / "paper_index.json")
    lines = [
        "| 页 | 角色 | 页标题 | 一句话主张 | 原文章节（锚点） | 说明 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    merged = []
    role_counts = {}
    for page in plan["pages"]:
        role = page["role"]
        role_counts[ROLE_CN.get(role, role)] = role_counts.get(ROLE_CN.get(role, role), 0) + 1
        anchors = []
        for aid in page.get("anchor_ids", []):
            anchor = index["anchors"].get(aid, {})
            label = anchor.get("title") or aid
            if anchor.get("page"):
                label += "（第 %s 页）" % anchor["page"]
            anchors.append(label)
        note = ""
        if page.get("merged_from"):
            note = "跨节合并：把两处结果并到一页做对照"
            merged.append(page["index"])
        elif page.get("figure"):
            note = "证据页：%s %s" % ("图" if page["figure"].get("kind") == "fig" else "表", page["figure"].get("number"))
        lines.append(
            "| %d | %s | %s | %s | %s | %s |"
            % (page["index"], ROLE_CN.get(role, role), page["title"], page["claim"], "；".join(anchors) or "—", note)
        )
    md = "\n".join(lines) + "\n"
    (work / "mapping.md").write_text(md, encoding="utf-8", newline="\n")
    summary = {"pages": len(plan["pages"]), "merged_pages": merged, "role_counts": role_counts}
    write_json(work / "mapping.json", summary)
    return summary, md


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="work")
    args = ap.parse_args()
    summary, _ = build(Path(args.work).resolve())
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())