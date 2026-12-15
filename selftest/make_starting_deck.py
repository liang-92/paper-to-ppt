"""生成 8 页“错版式”起始 deck，用于验证 starting_deck 导入路径。"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from pptx import Presentation
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
AP = argparse.ArgumentParser()
AP.add_argument("--out-dir", default=str(ROOT / "selftest" / "_fixtures" / "starting_deck"))
AP.add_argument("--case-path", default=str(ROOT / "selftest" / "_fixtures" / "cases" / "case_starting_deck_8p.json"))
ARGS = AP.parse_args()
OUT = Path(ARGS.out_dir)
CASE_PATH = Path(ARGS.case_path)
OUT.mkdir(parents=True, exist_ok=True)

TITLES = [
    "研究背景与问题",
    "材料与方法",
    "表征结果",
    "性能对比",
    "机制讨论",
    "稳定性验证",
    "局限与展望",
    "结论",
]
BODIES = [
    ["四环素与磺胺甲恶唑是两类常见抗生素污染物。", "现有光催化材料太阳光利用率不足 5%。", "本研究要回答降解率与矿化度能否同时提高。"],
    ["采用溶胶-凝胶法制备 N 掺杂 TiO2/生物炭。", "考察掺杂量、煅烧温度与初始 pH 三个因素。", "以 300 W 氙灯模拟太阳光，反应 120 min。"],
    ["XRD 显示锐钛矿相为主，未出现金红石杂相。", "BET 比表面积由 48.6 提高到 112.4 m2/g。", "XPS 证实 N 以间隙位掺杂进入晶格。"],
    ["最优条件下降解率 96.4%，TOC 去除率 78.2%。", "对照 P25 的降解率为 61.3%，差异显著。", "5 次循环后活性保持 90.2%。"],
    ["超氧自由基与空穴是主要活性物种。", "N 掺杂窄化带隙至 2.65 eV。", "生物炭抑制电子-空穴复合。"],
    ["钛溶出量低于 0.04 mg/L。", "反应 120 min 后发光细菌抑制率由 38.6% 降至 12.4%。", "出水毒性随反应时间下降。"],
    ["煅烧温度由 400 降至 350 ℃ 可减小晶粒。", "但结晶度下降，降解率降低约 4 个百分点。", "真实水体中的共存离子影响仍需验证。"],
    ["N 掺杂 TiO2/生物炭在 120 min 内降解 96.4%。", "矿化度 78.2%，循环稳定性 90.2%。", "后续将开展中试与真实水体验证。"],
]

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
blank = prs.slide_layouts[6]
for i, (title, body) in enumerate(zip(TITLES, BODIES), start=1):
    slide = prs.slides.add_slide(blank)
    t = slide.shapes.add_textbox(Inches(0.1), Inches(0.05), Inches(3.2), Inches(0.5))
    t.name = "T_title"
    t.text_frame.text = title
    for p in t.text_frame.paragraphs:
        for r in p.runs:
            r.font.size = Pt(9)
    b = slide.shapes.add_textbox(Inches(0.08), Inches(0.7), Inches(3.4), Inches(3.2))
    b.name = "T_body"
    b.text_frame.word_wrap = True
    b.text_frame.text = "\n".join(body)
    for p in b.text_frame.paragraphs:
        for r in p.runs:
            r.font.size = Pt(10)
    f = slide.shapes.add_textbox(Inches(0.1), Inches(7.0), Inches(6.0), Inches(0.2))
    f.name = "T_footer"
    f.text_frame.text = "导入 deck · %d / 8" % i
    for p in f.text_frame.paragraphs:
        for r in p.runs:
            r.font.size = Pt(7)
    slide.notes_slide.notes_text_frame.text = "第 %d 页讲稿：只讲一条主张。" % i

out = OUT / "bad_deck_8p.pptx"
prs.save(str(out))

case = {
    "case_id": "case_starting_deck_8p",
    "task": "paper_to_ppt",
    "paper": str((OUT.parent / "papers" / "experimental.pdf").resolve()),
    "template": str((OUT.parent / "template.pptx").resolve()),
    "starting_deck": str(out.resolve()),
    "deck": {
        "max_pages": 8,
        "target_pages": 8,
        "time_minutes": 8,
        "lang": "zh",
        "audience": "group_meeting",
        "ratio": "16:9",
        "min_evidence_pages": 2,
    },
    "venue": "课题组组会",
}
CASE_PATH.parent.mkdir(parents=True, exist_ok=True)
CASE_PATH.write_text(
    json.dumps(case, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
)
print(str(out))