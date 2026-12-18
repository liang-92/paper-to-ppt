"""在 examples/ 下生成可复跑的纯代码夹具，不随包分发 PDF/PPTX。

用法（包根目录）：
    python examples/make_demo.py --out examples/_fixtures

产物：
    _fixtures/template.pptx          由 selftest/make_fixtures.py 生成的 11 页模板
    _fixtures/papers/long10.pdf      自建 10 页论文（含 2 图 1 表）
    _fixtures/papers/short3.pdf      自建 3 页短材料（无图无表）
    _fixtures/cases/case_short_3p.json
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pymupdf
from pptx import Presentation


def add_text(page, x, y, text, size=11, font="china-s"):
    page.insert_text((x, y), text, fontsize=size, fontname=font)


def make_long_paper(path):
    doc = pymupdf.open()
    pages = [
        ("N-TiO2/生物炭复合材料光催化降解四环素的机制与性能", [
            ("摘要", 16),
            ("本研究制备 N 掺杂 TiO2/生物炭复合材料，在 300 W 氙灯下反应 120 min，四环素降解率达到 96.4%，TOC 去除率为 78.2%。", 11),
            ("与 P25 的 61.3% 相比，降解率提高 35.1 个百分点；5 次循环后活性保持 90.2%。", 11),
            ("关键词：光催化；生物炭；四环素；N 掺杂", 11),
        ]),
        ("1 引言", [
            ("1 引言", 16),
            ("抗生素残留在水环境中被频繁检出，四环素与磺胺甲恶唑是两类常见污染物。", 11),
            ("传统 TiO2 的带隙为 3.2 eV，只能响应占太阳光谱不足 5% 的紫外光。", 11),
            ("本研究要回答两个问题：降解率能否提高，矿化度能否同步改善。", 11),
        ]),
        ("2 材料与方法", [
            ("2 材料与方法", 16),
            ("采用溶胶-凝胶法制备 N 掺杂 TiO2/生物炭，标记为 N-TiO2/BC。", 11),
            ("考察掺杂量、煅烧温度与初始 pH 三个因素，每个条件重复 3 次。", 11),
            ("以 300 W 氙灯模拟太阳光，反应体系体积为 250 mL，初始浓度为 20 mg/L。", 11),
        ]),
        ("2.1 表征方法", [
            ("2.1 表征方法", 15),
            ("XRD 使用 Cu Kα 射线，扫描范围为 10° 到 80°，步长为 0.02°。", 11),
            ("BET 比表面积在 77 K 下测定，脱气温度为 150 ℃，时间为 6 h。", 11),
            ("XPS 以 C 1s 284.8 eV 校准结合能，误差范围控制在 ±0.2 eV。", 11),
        ]),
        ("3 结果与讨论", [
            ("3 结果与讨论", 16),
            ("XRD 显示锐钛矿相为主，未出现金红石杂相。", 11),
            ("BET 比表面积由 48.6 提高到 112.4 m²/g。", 11),
            ("XPS 证实 N 以间隙位掺杂进入晶格，N 1s 峰位于 399.6 eV。", 11),
        ]),
        ("3.1 光催化性能", [
            ("3.1 光催化性能", 15),
            ("最优条件下降解率为 96.4%，TOC 去除率为 78.2%，反应时间为 120 min。", 11),
            ("对照 P25 的降解率为 61.3%，两者差异显著（p < 0.05）。", 11),
            ("5 次循环后活性保持 90.2%，钛溶出量低于 0.04 mg/L。", 11),
        ]),
        ("3.2 条件优化", [
            ("3.2 条件优化", 15),
            ("煅烧温度由 400 降至 350 ℃ 可减小晶粒，但结晶度下降。", 11),
            ("掺杂量为 5% 时降解率最高；继续增加到 10% 后降解率降低约 4 个百分点。", 11),
            ("初始 pH 为 7 时效果最好，强酸条件下降解率下降 12.6%。", 11),
        ]),
        ("3.3 机制讨论", [
            ("3.3 机制讨论", 15),
            ("超氧自由基与空穴是主要活性物种，电子-空穴复合被生物炭抑制。", 11),
            ("N 掺杂使带隙窄化至 2.65 eV，可见光吸收边扩展到 468 nm。", 11),
            ("淬灭实验中加入对苯醌后降解率下降 38.4%，加入异丙醇后下降 9.1%。", 11),
        ]),
        ("4 结论", [
            ("4 结论", 16),
            ("N-TiO2/BC 在 120 min 内降解 96.4% 的四环素，矿化度为 78.2%。", 11),
            ("材料在 5 次循环后仍保持 90.2% 的活性，钛溶出低于 0.04 mg/L。", 11),
            ("后续将开展中试与真实水体验证，并评估共存离子的影响。", 11),
        ]),
        ("参考文献", [
            ("参考文献", 16),
            ("[1] 示例文献 A. 光催化材料研究进展. 示例期刊, 2024, 12(3): 45-52.", 10),
            ("[2] 示例文献 B. 生物炭负载 TiO2 的制备与表征. 示例期刊, 2023, 8(2): 101-109.", 10),
            ("注：本文为自建合成材料，用于流程验证，不对应真实论文。", 10),
        ]),
    ]
    for title, lines in pages:
        page = doc.new_page(width=595, height=842)
        add_text(page, 56, 62, title, 18)
        y = 102
        for text, size in lines:
            if text.strip() == title.strip():
                continue
            add_text(page, 56, y, text, size)
            y += 30 if size >= 15 else 22

    # 图 1：流程示意，放在第 3 页图注上方
    p = doc[2]
    p.draw_rect(pymupdf.Rect(110, 300, 230, 360), color=(0.2, 0.35, 0.7), width=2)
    p.draw_rect(pymupdf.Rect(290, 300, 410, 360), color=(0.2, 0.55, 0.4), width=2)
    p.draw_line((230, 330), (290, 330), color=(0.3, 0.3, 0.3), width=2)
    add_text(p, 140, 335, "溶胶-凝胶", 10)
    add_text(p, 315, 335, "煅烧", 10)
    add_text(p, 80, 450, "图 1 制备流程示意", 10)

    # 图 2：降解曲线，放在第 5 页图注上方
    p = doc[4]
    p.draw_line((100, 440), (460, 440), color=(0, 0, 0), width=1)
    p.draw_line((100, 440), (100, 270), color=(0, 0, 0), width=1)
    p.draw_polyline([(100, 430), (180, 390), (260, 340), (340, 300), (420, 275)], color=(0.75, 0.2, 0.2), width=3)
    add_text(p, 80, 455, "0", 8)
    add_text(p, 430, 455, "120 min", 8)
    add_text(p, 60, 275, "100%", 8)
    add_text(p, 80, 500, "图 2 降解率随反应时间变化", 10)

    # 表 1：第 7 页图注上方的三行表格文本
    p = doc[6]
    rows = [
        ("条件", "降解率"),
        ("5% N, 350 ℃", "96.4%"),
        ("10% N, 350 ℃", "92.3%"),
    ]
    for i, (a, b) in enumerate(rows):
        add_text(p, 100, 300 + i * 24, a, 10)
        add_text(p, 320, 300 + i * 24, b, 10)
    add_text(p, 80, 420, "表 1 不同条件下降解率", 10)

    doc.save(str(path))
    doc.close()


def make_short_paper(path):
    doc = pymupdf.open()
    pages = [
        ("短材料测试：仅三页的摘要", [
            ("1 摘要", 16),
            ("本文仅用于验证短输入处理。样本量为 12，去除率为 45.2%。", 11),
            ("结果只作流程检查，不构成完整论证。", 11),
        ]),
        ("2 方法", [
            ("2 方法", 16),
            ("采用批次实验，温度 25 摄氏度，反应时间 30 min。", 11),
            ("所有样品重复 3 次。", 11),
        ]),
        ("3 结论", [
            ("3 结论", 16),
            ("短材料仍可生成最小稿，但应把材料有限原因记录在案。", 11),
        ]),
    ]
    for title, lines in pages:
        page = doc.new_page(width=595, height=842)
        add_text(page, 56, 62, title, 18)
        y = 110
        for text, size in lines:
            add_text(page, 56, y, text, size)
            y += 30
    doc.save(str(path))
    doc.close()


def make_template_deck(path, slides=11):
    """在保留模板版式的前提下放 11 张占位页，用来验证建稿时删模板页。"""
    prs = Presentation(str(path))
    blank = prs.slide_layouts[6]
    for _ in range(slides):
        prs.slides.add_slide(blank)
    prs.save(str(path))


def write_case(path, case_id, paper, template, max_pages, min_evidence, target_pages=None):
    deck = {
        "max_pages": max_pages,
        "lang": "zh",
        "audience": "group_meeting",
        "ratio": "16:9",
        "min_evidence_pages": min_evidence,
    }
    if target_pages:
        deck["target_pages"] = target_pages
    case = {
        "case_id": case_id,
        "task": "paper_to_ppt",
        "paper": paper,
        "template": template,
        "venue": "课题组组会",
        "deck": deck,
        "output_contract": {
            "required_fields": ["case_id", "status", "pptx_path", "pdf_path", "page_count", "planned_page_count", "pdf_page_count", "page_count_source", "pages", "artifacts", "failures", "uncertainties", "limits"],
            "status_enum": ["ok", "partial", "failed"],
            "page_status_enum": ["ok", "degraded", "failed"],
            "page_required_keys": ["index", "role", "claim", "anchors", "fit", "notes_ok", "status"],
            "page_count_source_enum": ["pptx", "pdf", "none"],
        },
    }
    path.write_text(json.dumps(case, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="examples/_fixtures")
    args = ap.parse_args()
    root = Path(__file__).resolve().parents[1]
    out = (root / args.out).resolve()
    if out.exists():
        shutil.rmtree(out)
    (out / "papers").mkdir(parents=True)
    (out / "cases").mkdir(parents=True)

    subprocess.run([sys.executable, str(root / "selftest" / "make_fixtures.py"), "--out", str(out / "base")], check=True)
    shutil.copy2(out / "base" / "template.pptx", out / "template.pptx")
    make_template_deck(out / "template.pptx", 11)

    make_long_paper(out / "papers" / "long10.pdf")
    make_short_paper(out / "papers" / "short3.pdf")
    write_case(
        out / "cases" / "case_short_3p.json",
        "short_3p",
        "../papers/short3.pdf",
        "../template.pptx",
        8,
        3,
    )
    print(json.dumps({
        "out": str(out),
        "template": str(out / "template.pptx"),
        "long_paper_pages": pymupdf.open(str(out / "papers" / "long10.pdf")).page_count,
        "short_paper_pages": pymupdf.open(str(out / "papers" / "short3.pdf")).page_count,
        "short_case": str(out / "cases" / "case_short_3p.json"),
    }, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())