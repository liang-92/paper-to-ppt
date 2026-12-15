"""图号回指正样本：在 3.3 节正文注入“如图 3 所示”，检查能否指回第 6 页 fig:3。

输入是 point_a 的 paper_index.json / page_plan.json，只在内存里改一份副本，
不修改主用例产物。输出 selftest/_run/point_a/figure_ref_test.json。
"""

from __future__ import annotations

import argparse
import json
import sys
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import common
import source_trace


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    args = ap.parse_args()
    work = Path(args.work).resolve()
    index = deepcopy(common.read_json(work / "paper_index.json"))
    plan = common.read_json(work / "page_plan.json")
    injected = False
    for sec in index.get("sections", []):
        text = sec.get("text") or ""
        if "3.3" in text and "3次循环后" in text and "如图 3 所示" not in text:
            sec["text"] = text.replace("3次循环后", "如图 3 所示，3次循环后", 1)
            injected = True
            break
    report = source_trace.build(index, plan)
    refs = [r for r in report.get("section_figure_refs", []) if r.get("number") == "3"]
    out = {
        "injected": injected,
        "source": "3.3 节正文",
        "phrase": "如图 3 所示",
        "refs": refs,
        "resolved": bool(refs and all(r.get("resolved") for r in refs)),
        "target_page": (refs[0].get("deck_pages") or [None])[0] if refs else None,
        "target_anchor": refs[0].get("target_anchor") if refs else None,
    }
    common.write_json(work / "figure_ref_test.json", out)
    print(json.dumps(out, ensure_ascii=False))
    return 0 if injected and out["resolved"] else 1


if __name__ == "__main__":
    sys.exit(main())