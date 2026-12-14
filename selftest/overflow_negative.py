"""溢出检测的三类负向对照。

1) 文本框越界：文字跑到安全区外（bbox 越界）；
2) 文字压图：文字仍在页面内，但与图片区域相交（bbox 相交）；
3) 表格行高溢出：单元格文字都在页面里，但行高累计越过页脚（行高累加）。

用法：
    python selftest/overflow_negative.py --work selftest/_run/short --out selftest/_run/overflow_neg
输出：
    stdout 一行 JSON {real_overflow_pages, text_over_image_pages, table_overflow_pages, caught}
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from pptx import Presentation
from pptx.util import Emu, Inches, Pt

import pdf_export
import pdf_overflow
import table_check

EMU = 12700


def pt(v):
    return Emu(int(round(v * EMU)))


def build(src_pptx, out_pptx, asset):
    prs = Presentation(str(src_pptx))
    width = prs.slide_width / EMU
    height = prs.slide_height / EMU

    over = prs.slides.add_slide(prs.slide_layouts[6])
    box = over.shapes.add_textbox(pt(width - 200), pt(height - 120), pt(320), pt(200))
    box.text_frame.word_wrap = True
    box.text_frame.text = "这一页故意把文本框放到安全区外，并塞入长句用于触发真实溢出判定。" * 3
    for p in box.text_frame.paragraphs:
        for r in p.runs:
            r.font.size = Pt(28)

    on_image = prs.slides.add_slide(prs.slide_layouts[6])
    if asset and Path(asset).exists():
        on_image.shapes.add_picture(str(asset), pt(80), pt(100), width=pt(width - 160))
    else:
        on_image.shapes.add_shape(1, pt(80), pt(100), pt(width - 160), pt(240))
    tb = on_image.shapes.add_textbox(pt(120), pt(160), pt(width - 240), pt(90))
    tb.text_frame.word_wrap = True
    tb.text_frame.text = "这段文字压在图片上，文字没出页面，但会看不清图。"
    for p in tb.text_frame.paragraphs:
        for r in p.runs:
            r.font.size = Pt(24)

    tall = prs.slides.add_slide(prs.slide_layouts[6])
    rows, cols = 20, 3
    table_shape = tall.shapes.add_table(rows, cols, pt(60), pt(60), pt(width - 120), Inches(0.4 * rows))
    for r in range(rows):
        table_shape.table.rows[r].height = Inches(0.4)
        for c in range(cols):
            table_shape.table.cell(r, c).text = "R%dC%d" % (r + 1, c + 1)

    # 部分压图：文字在页面内，只有右侧约 15% 的 bbox 与一条窄图相交。
    # 用来验证阈值不是只在 cover=1.0 的极端情形才触发。
    partial = prs.slides.add_slide(prs.slide_layouts[6])
    tb2 = partial.shapes.add_textbox(pt(40), pt(180), pt(width - 80), pt(120))
    tb2.text_frame.word_wrap = True
    tb2.text_frame.text = "这段文字大部分在图片左侧，只有右侧一小条压在窄图上，用来验证部分重叠也能被实测抓到。" * 3
    for p in tb2.text_frame.paragraphs:
        for r in p.runs:
            r.font.size = Pt(24)
    if asset and Path(asset).exists():
        partial.shapes.add_picture(str(asset), pt(40 + 0.84 * (width - 80)), pt(140), width=pt(0.25 * (width - 80)), height=pt(220))

    prs.save(str(out_pptx))
    return {"over": len(prs.slides) - 3, "on_image": len(prs.slides) - 2, "tall": len(prs.slides) - 1, "partial": len(prs.slides)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    work, out = Path(args.work).resolve(), Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    shutil.copy2(work / "deck.pptx", out / "deck_src.pptx")
    assets = sorted((work / "assets").glob("*.png")) if (work / "assets").exists() else []
    pages = build(out / "deck_src.pptx", out / "deck.pptx", assets[0] if assets else None)

    result = pdf_export.export_with_powerpoint(out / "deck.pptx", out / "deck.pdf")
    ok = result.get("ok", True) if isinstance(result, dict) else (result[0] if isinstance(result, tuple) else True)
    if not ok:
        print(json.dumps({"ok": False, "why": "PDF_EXPORT_FAILED"}, ensure_ascii=False))
        return 2

    pdf = pdf_overflow.measure(out / "deck.pdf")
    tbl = table_check.check(out / "deck.pptx")
    payload = {
        "pages": pages,
        "real_overflow_pages": pdf["real_overflow_pages"],
        "text_over_image_pages": pdf["text_over_image_pages"],
        "table_overflow_pages": tbl["overflow_pages"],
        "partial_cover": [h2["cover"] for h in pdf["text_over_image"] if h["page"] == pages["partial"] for h2 in h["hits"]],
        "caught": {
            "bbox_overflow": pages["over"] in pdf["real_overflow_pages"],
            "text_over_image_full": pages["on_image"] in pdf["text_over_image_pages"],
            "text_over_image_partial": pages["partial"] in pdf["text_over_image_pages"],
            "table_row_overflow": pages["tall"] in tbl["overflow_pages"],
        },
        "violations": [v for v in pdf["violations"] if v["page"] == pages["over"]],
        "overlap_hits": [h for h in pdf["text_over_image"] if h["page"] == pages["on_image"]],
        "table_rows": [r for r in tbl["rows"] if r["page"] == pages["tall"]],
    }
    payload["ok"] = all(payload["caught"].values())
    (out / "negative.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: payload[k] for k in ("caught", "real_overflow_pages", "text_over_image_pages", "table_overflow_pages", "ok")}, ensure_ascii=False))
    return 0 if payload["ok"] else 4


if __name__ == "__main__":
    sys.exit(main())