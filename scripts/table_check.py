"""表格检查：行高溢出 + 原生 tab 锚点页须有真实表格；image_crop 表须有匹配图像。

文本 bbox 越界抓不到这类问题：单元格文字仍在页面里，但表格底部已经越过页脚，
放映时最后一行被裁。这里直接按 pptx 的行高累计算；同时对照 page_plan，
凡是标了 tab: 锚点/表图的页，必须真的存在 python-pptx 表格（tables>=1、行列非空），
不能拿文本锚点冒充实表通过。

用法：
    python scripts/table_check.py --work work [--pptx work/deck.pptx] [--footer 20]
输出：
    work/table_check.json
返回：
    stdout 一行 JSON {tables, overflow_pages, missing_table_pages}
退出码：
    0 通过；4 表格行高溢出；5 带 tab: 锚点的页缺真实表格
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


def check(pptx_path, footer=20.0, plan=None, index=None):
    from pptx import Presentation

    prs = Presentation(str(pptx_path))
    slide_h = prs.slide_height / EMU
    rows = []
    table_pages = {}
    picture_hashes = {}
    for idx, slide in enumerate(prs.slides, start=1):
        for shape in slide.shapes:
            try:
                blob = shape.image.blob
                import hashlib
                picture_hashes.setdefault(idx, set()).add(hashlib.sha256(blob).hexdigest())
            except Exception:
                pass
            if not getattr(shape, "has_table", False) or not shape.has_table:
                continue
            tbl = shape.table
            heights = [row.height / EMU for row in tbl.rows]
            total = sum(heights)
            top = shape.top / EMU
            bottom = top + max(total, shape.height / EMU)
            safe_bottom = slide_h - footer
            cells = [[tbl.cell(r, c).text.strip() for c in range(len(tbl.columns))] for r in range(len(tbl.rows))]
            nonempty_rows = [r for r in cells if any(r)]
            table_pages.setdefault(idx, []).append(
                {"rows": len(heights), "cols": len(tbl.columns), "nonempty_rows": len(nonempty_rows)}
            )
            rows.append(
                {
                    "page": idx,
                    "shape": shape.name,
                    "rows": len(heights),
                    "cols": len(tbl.columns),
                    "nonempty_rows": len(nonempty_rows),
                    "row_heights": [round(h, 1) for h in heights],
                    "sum_row_height": round(total, 1),
                    "shape_height": round(shape.height / EMU, 1),
                    "bottom": round(bottom, 1),
                    "safe_bottom": round(safe_bottom, 1),
                    "overflow": bottom > safe_bottom + 1,
                }
            )

    tab_pages = []
    tab_page_checks = []
    missing_table_pages = []
    tables_by_id = {t.get("id"): t for t in (index or {}).get("tables", [])}
    unsupported_ids = {tid for tid, t in tables_by_id.items() if t.get("kind") == "table_unsupported"}
    unavailable_ids = {tid for tid, t in tables_by_id.items() if t.get("table_mode") == "text_unavailable"}
    if plan:
        for page in plan.get("pages", []):
            figure = page.get("figure") or {}
            anchors = [str(a) for a in (page.get("anchor_ids") or [])]
            tab_ids = [a for a in anchors if a.startswith("tab:") and a not in unsupported_ids and a not in unavailable_ids]
            if figure.get("anchor_id") in unsupported_ids or figure.get("anchor_id") in unavailable_ids:
                figure = {}
            if figure.get("kind") != "tab" and not tab_ids:
                continue
            pid = page.get("index")
            tab_pages.append(pid)
            infos = table_pages.get(pid, [])
            good = [t for t in infos if t["rows"] >= 2 and t["cols"] >= 2 and t["nonempty_rows"] >= 2]
            aid = figure.get("anchor_id") or (tab_ids[0] if tab_ids else None)
            meta = tables_by_id.get(aid) or {}
            mode = meta.get("table_mode") or figure.get("table_mode")
            crop_ok = False
            if mode == "image_crop":
                want = meta.get("asset_sha256")
                crop_ok = bool(want and want in picture_hashes.get(pid, set()))
            tab_page_checks.append(
                {
                    "page": pid,
                    "anchor_id": aid,
                    "mode": mode or "native_text",
                    "tables": len(infos),
                    "rows": max([t["rows"] for t in infos], default=0),
                    "cols": max([t["cols"] for t in infos], default=0),
                    "nonempty_rows": max([t["nonempty_rows"] for t in infos], default=0),
                    "image_present": crop_ok if mode == "image_crop" else None,
                    "ok": bool(good) or (mode == "image_crop" and crop_ok),
                }
            )
            if not (good or (mode == "image_crop" and crop_ok)):
                missing_table_pages.append(pid)

    overflow_pages = sorted({r["page"] for r in rows if r["overflow"]})
    report = {
        "tables": len(rows),
        "overflow_pages": overflow_pages,
        "tab_pages": tab_pages,
        "tab_page_checks": tab_page_checks,
        "missing_table_pages": missing_table_pages,
        "ok": (not overflow_pages) and (not missing_table_pages),
        "rows": rows,
        "definition": "表格底部 = 顶边 + max(行高累计, 形状高度)；超过页面高度减页脚预留即判溢出；原生 tab 页须有 tables>=1、行数>=2、列数>=2 且非空行>=2；image_crop 表须存在与 asset_sha256 匹配的表格裁剪图片；text_unavailable 仅保留题注不要求原生表",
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
    plan = common.read_json(work / "page_plan.json") if (work / "page_plan.json").exists() else None
    index = common.read_json(work / "paper_index.json") if (work / "paper_index.json").exists() else None
    report = check(pptx, args.footer, plan, index=index)
    write_json(work / "table_check.json", report)
    print(
        json.dumps(
            {
                "tables": report["tables"],
                "overflow_pages": report["overflow_pages"],
                "missing_table_pages": report["missing_table_pages"],
            },
            ensure_ascii=False,
        )
    )
    if report["overflow_pages"]:
        return 4
    if report["missing_table_pages"]:
        return 5
    return 0


if __name__ == "__main__":
    sys.exit(main())