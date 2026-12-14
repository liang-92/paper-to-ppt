"""表格行高溢出检查：行高累计超出页面安全区时，最后一行会被切掉。

文本 bbox 越界抓不到这类问题：单元格文字仍在页面里，但表格底部已经越过页脚，
放映时最后一行被裁。这里直接按 pptx 的行高累计算。

用法：
    python scripts/table_check.py --work work [--pptx work/deck.pptx] [--footer 20]
输出：
    work/table_check.json
返回：
    stdout 一行 JSON {tables, overflow_pages}
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common
from common import write_json

EMU = 12700


def check(pptx_path, footer=20.0):
    from pptx import Presentation

    prs = Presentation(str(pptx_path))
    slide_h = prs.slide_height / EMU
    rows = []
    for idx, slide in enumerate(prs.slides, start=1):
        for shape in slide.shapes:
            if not getattr(shape, "has_table", False) or not shape.has_table:
                continue
            heights = [row.height / EMU for row in shape.table.rows]
            total = sum(heights)
            top = shape.top / EMU
            bottom = top + max(total, shape.height / EMU)
            safe_bottom = slide_h - footer
            rows.append(
                {
                    "page": idx,
                    "shape": shape.name,
                    "rows": len(heights),
                    "row_heights": [round(h, 1) for h in heights],
                    "sum_row_height": round(total, 1),
                    "shape_height": round(shape.height / EMU, 1),
                    "bottom": round(bottom, 1),
                    "safe_bottom": round(safe_bottom, 1),
                    "overflow": bottom > safe_bottom + 1,
                }
            )
    report = {
        "tables": len(rows),
        "overflow_pages": sorted({r["page"] for r in rows if r["overflow"]}),
        "rows": rows,
        "definition": "表格底部 = 顶边 + max(行高累计, 形状高度)；超过页面高度减页脚预留即判溢出",
    }
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="work")
    ap.add_argument("--pptx", default=None)
    ap.add_argument("--footer", type=float, default=20.0)
    args = ap.parse_args()
    work = Path(args.work).resolve()
    pptx = Path(args.pptx) if args.pptx else work / "deck.pptx"
    report = check(pptx, args.footer)
    write_json(work / "table_check.json", report)
    print(json.dumps({"tables": report["tables"], "overflow_pages": report["overflow_pages"]}, ensure_ascii=False))
    return 0 if not report["overflow_pages"] else 4


if __name__ == "__main__":
    sys.exit(main())