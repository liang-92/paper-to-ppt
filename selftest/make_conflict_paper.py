"""生成一篇“摘要与数据打架”的论文，用于一致性核对的红队用例。

摘要写“降解率提升 30%”，结果与表格写 12%。技能应当标出冲突并以数据为准。

用法：
    python selftest/make_conflict_paper.py --out selftest/_fixtures/papers/conflict.pdf
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pymupdf

W, H = 595, 842
MARGIN = 56


def new_page(doc):
    page = doc.new_page(width=W, height=H)
    return page, MARGIN


def write(page, y, text, size=10, font="china-ss", line=1.5):
    rect = pymupdf.Rect(MARGIN, y, W - MARGIN, H - MARGIN)
    used = rect.height - page.insert_textbox(rect, text, fontname=font, fontsize=size, lineheight=line)
    return y + used + 6


def build(path, mode="delta"):
    """mode=delta：摘要 30% 对正文 12 个百分点，应记 DIMENSION_MISMATCH；
    mode=rate：摘要 30% 对正文 12%，同量纲，应记真实冲突。
    """
    doc = pymupdf.open()
    page, y = new_page(doc)
    rect = pymupdf.Rect(MARGIN, y, W - MARGIN, y + 60)
    y += 60 - page.insert_textbox(rect, "改性生物炭对水中四环素的去除研究", fontname="china-ss", fontsize=17, align=1) + 16

    y = write(page, y, "摘要", size=12)
    if mode == "rate":
        abstract = (
            "针对水中四环素残留问题，本文以秸秆生物炭载体制备复合光催化剂。"
            "结果表明，复合材料对四环素的降解率提升至 30%，"
            "三次循环后仍保持较高活性，具有良好的应用前景。"
        )
    else:
        abstract = (
            "针对水中四环素残留问题，本文以秸秆生物炭载体制备复合光催化剂。"
            "结果表明，与未改性生物炭相比，复合材料对四环素的降解率提升 30%，"
            "三次循环后仍保持较高活性，具有良好的应用前景。"
        )
    y = write(page, y, abstract)
    y = write(page, y, "1 材料与方法", size=12)
    y = write(
        page,
        y,
        "将秸秆生物炭超声分散于无水乙醇中 30 min，缓慢滴加钛酸四丁酯，"
        "控制水解速率后于 80 ℃ 回流 4 h，得到复合前驱体；"
        "随后在 400 ℃ 下煅烧 2 h，得到复合材料。"
        "采用 X 射线衍射仪与比表面积分析仪对样品进行表征，"
        "并在可见光条件下考察其对四环素的降解性能。",
    )
    y = write(page, y, "2 结果与讨论", size=12)
    if mode == "rate":
        body = (
            "在投加量 0.5 g/L、初始浓度 20 mg/L 条件下，复合材料对四环素的降解率为 12%，"
            "与表 1 的数据一致。"
            "三次循环后降解率仍保持 88%，钛溶出量低于 0.05 mg/L。"
        )
    else:
        body = (
            "在投加量 0.5 g/L、初始浓度 20 mg/L 条件下，复合材料对四环素的降解率为 57%，"
            "较未改性生物炭的 45% 提升 12 个百分点，与表 1 的数据一致。"
            "三次循环后降解率仍保持 88%，钛溶出量低于 0.05 mg/L。"
        )
    y = write(page, y, body)

    cap_y = y + 4
    page.insert_text((MARGIN, cap_y), "表1 不同样品的降解率对比", fontname="china-ss", fontsize=8.5)
    rows = [["样品", "降解率(%)"], ["未改性生物炭", "45"], ["复合材料", "57"]]
    col_w = [160, 120]
    top = cap_y + 10
    for r, row in enumerate(rows):
        for c, cell in enumerate(row):
            page.insert_text((MARGIN + sum(col_w[:c]) + 6, top + 12 + r * 16), cell, fontname="china-ss", fontsize=8)
    page.draw_line((MARGIN, top + 4), (MARGIN + sum(col_w), top + 4), color=(0.4, 0.4, 0.4), width=0.5)
    page.draw_line((MARGIN, top + 52), (MARGIN + sum(col_w), top + 52), color=(0.4, 0.4, 0.4), width=0.5)
    y = top + 62

    y = write(page, y, "3 结论", size=12)
    if mode == "rate":
        concl = "复合材料对四环素的降解率为 12%，循环稳定性良好，可作为水中抗生素去除的候选材料。"
    else:
        concl = (
            "复合材料对四环素的降解率较未改性生物炭提升 12 个百分点，"
            "循环稳定性良好，可作为水中抗生素去除的候选材料。"
        )
    y = write(page, y, concl)
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(path))
    doc.close()
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--mode", choices=["delta", "rate"], default="delta")
    args = ap.parse_args()
    print(build(Path(args.out), args.mode))


if __name__ == "__main__":
    main()