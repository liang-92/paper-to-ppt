"""实测溢出：导出 PDF 后从文本层取每段 bbox，和页面安全区比对。

为什么不用估算：估算器只证明“估算器认为没溢出”。PDF 有真实文本层，
bbox 是渲染器排版的结果，用它判定溢出才是实测。

用法：
    python scripts/pdf_overflow.py --work work [--pdf work/deck.pdf] [--margin 24]
输出：
    work/pdf_overflow.json
返回：
    stdout 一行 JSON {pages, real_overflow_pages, agree_with_estimate}
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common
from common import write_json


def overlaps(page, margin=18.0, footer=8.0, ratio=0.15):
    """文字压图：文本块与图片区域相交面积占文本块面积的比例超过阈值。"""
    try:
        infos = page.get_image_info()
    except Exception:
        infos = []
    if not infos:
        return []
    hits = []
    for block in page.get_text("blocks"):
        x0, y0, x1, y1, text = block[0], block[1], block[2], block[3], block[4]
        if not str(text).strip():
            continue
        area = max(1.0, (x1 - x0) * (y1 - y0))
        for info in infos:
            bx0, by0, bx1, by1 = info["bbox"]
            ix0, iy0 = max(x0, bx0), max(y0, by0)
            ix1, iy1 = min(x1, bx1), min(y1, by1)
            if ix1 <= ix0 or iy1 <= iy0:
                continue
            cover = ((ix1 - ix0) * (iy1 - iy0)) / area
            if cover >= ratio:
                hits.append({"bbox": [round(v, 1) for v in (x0, y0, x1, y1)], "image": [round(v, 1) for v in info["bbox"]], "cover": round(cover, 2)})
                break
    return hits


def measure(pdf_path, margin=18.0, footer=8.0):
    try:
        import pymupdf
    except ImportError:
        import fitz as pymupdf
    doc = pymupdf.open(str(pdf_path))
    pages, bad = [], []
    overlap_pages = []
    for page in doc:
        rect = page.rect
        safe = (margin, margin, rect.width - margin, rect.height - footer)
        hits = overlaps(page, margin, footer)
        if hits:
            overlap_pages.append({"page": page.number + 1, "hits": hits})
        blocks = []
        for block in page.get_text("blocks"):
            x0, y0, x1, y1, text = block[0], block[1], block[2], block[3], block[4]
            if not str(text).strip():
                continue
            violation = []
            if x0 < safe[0] - 1:
                violation.append("left")
            if x1 > safe[2] + 1:
                violation.append("right")
            if y0 < safe[1] - 1:
                violation.append("top")
            if y1 > safe[3] + 1:
                violation.append("bottom")
            blocks.append(
                {
                    "bbox": [round(v, 1) for v in (x0, y0, x1, y1)],
                    "chars": len(str(text).strip()),
                    "violation": violation,
                }
            )
            if violation:
                bad.append({"page": page.number + 1, "bbox": [round(v, 1) for v in (x0, y0, x1, y1)], "why": violation})
        pages.append({"index": page.number + 1, "blocks": blocks, "safe": [round(v, 1) for v in safe]})
    return {
        "pages": doc.page_count,
        "margin": margin,
        "footer_reserve": footer,
        "real_overflow_pages": sorted({b["page"] for b in bad}),
        "text_over_image": overlap_pages,
        "text_over_image_pages": sorted({h["page"] for h in overlap_pages}),
        "violations": bad,
        "per_page": pages,
    }


def run(work, pdf_path=None, margin=18.0, footer=8.0):
    work = Path(work)
    pdf = Path(pdf_path) if pdf_path else work / "deck.pdf"
    if not pdf.exists():
        report = {"ok": False, "reason": "PDF_MISSING", "real_overflow_pages": []}
        write_json(work / "pdf_overflow.json", report)
        return report
    report = measure(pdf, margin, footer)
    fit = work / "fit_report.json"
    estimated = []
    if fit.exists():
        estimated = common.read_json(fit).get("summary", {}).get("overflow_pages", [])
    report["estimated_overflow_pages"] = estimated
    report["agree_with_estimate"] = sorted(estimated) == sorted(report["real_overflow_pages"])
    report["ok"] = report["agree_with_estimate"]
    report["pdf_sha256"] = common.sha256_file(pdf)
    write_json(work / "pdf_overflow.json", report)
    return report


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="work")
    ap.add_argument("--pdf", default=None)
    ap.add_argument("--margin", type=float, default=18.0)
    args = ap.parse_args()
    report = run(Path(args.work).resolve(), args.pdf, args.margin)
    print(
        json.dumps(
            {
                "pages": report.get("pages"),
                "real_overflow_pages": report.get("real_overflow_pages"),
                "estimated_overflow_pages": report.get("estimated_overflow_pages"),
                "agree_with_estimate": report.get("agree_with_estimate"),
            },
            ensure_ascii=False,
        )
    )
    return 0 if report.get("ok") else 4


if __name__ == "__main__":
    sys.exit(main())
