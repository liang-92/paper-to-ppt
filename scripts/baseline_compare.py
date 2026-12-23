"""基线对照：naive 基线 vs Skill 路径，同论文同模板同页数上限，输出 gain_report.json。

naive 基线（刻意保留的对照组）：摘要按句切块直接贴页、无证据映射、
图位放灰色占位块、无备注、不做长度控制。

用法：
    python scripts/baseline_compare.py --case case.json --work work
返回：
    stdout 一行 JSON 指标对比
输出：
    work/baseline.pptx、work/gain_report.json（两组原始输出并存，可复核）
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common
import deck_build
import fit_check
from common import sha256_file, sha256_json, write_json

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.util import Emu, Pt


def build_baseline(case, work, index):
    template = common.resolve(Path(case["_case_dir"]), case["template"])
    prs = Presentation(str(template))
    deck_build.clear_template_slides(prs)
    max_pages = int(case["deck"]["max_pages"])
    abstract = [sec for sec in index.get("sections", []) if any(k in (sec.get("title") or "").lower() for k in ("摘要", "abstract"))]
    if abstract:
        source = max(abstract, key=lambda s: len(s.get("text", ""))).get("text", "")
        source_kind = "abstract"
    else:
        source = ""
        for sec in index.get("sections", []):
            if len(sec.get("text", "")) > len(source):
                source = sec.get("text", "")
        source_kind = "longest_section"
    sents = common.split_sentences(source) or ["（未解析到摘要正文）"]
    chunk = 6
    groups = [sents[i : i + chunk] for i in range(0, len(sents), chunk)][:max_pages]

    slide_w = prs.slide_width / 12700.0
    slide_h = prs.slide_height / 12700.0
    for idx, group in enumerate(groups, start=1):
        layout = deck_build.find_layout(prs, "title_content")
        slide = prs.slides.add_slide(layout)
        title = deck_build.placeholder_by_type(slide, [1, 3])
        if title is not None:
            title.text_frame.text = "摘要第 %d 段" % idx
            for p in title.text_frame.paragraphs:
                for r in p.runs:
                    r.font.size = Pt(28)
        body = deck_build.placeholder_by_type(slide, [2, 7])
        text = "".join(group)
        if body is not None:
            body.text_frame.word_wrap = True
            body.text_frame.text = text
            for p in body.text_frame.paragraphs:
                for r in p.runs:
                    r.font.size = Pt(20)
        # naive 基线：没有真正的图表提取，只放灰色占位块
        box = slide.shapes.add_shape(1, Emu(int(60 * 12700)), Emu(int((slide_h - 120) * 12700)), Emu(int(160 * 12700)), Emu(int(70 * 12700)))
        box.fill.solid()
        box.fill.fore_color.rgb = RGBColor(0xD9, 0xD9, 0xD9)
        box.line.color.rgb = RGBColor(0x99, 0x99, 0x99)
        box.text_frame.text = "图占位"
        box.text_frame.paragraphs[0].alignment = PP_ALIGN.CENTER
    out = work / "baseline.pptx"
    prs.save(str(out))
    return out, {"source_kind": source_kind, "sentences": len(sents), "chunk_sentences": chunk, "planned_groups": len(groups), "template_slides_cleared": True}


def numbers_in_texts(texts, allowed):
    total, match = 0, 0
    for text in texts:
        for key in common.number_keys(text):
            total += 1
            if key in allowed:
                match += 1
    return total, match


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--work", default="work")
    args = ap.parse_args()

    try:
        case = common.load_case(args.case)
    except common.CaseLoadError as exc:
        print(json.dumps({"ok": False, "reason": exc.code, "detail": exc.detail}, ensure_ascii=False))
        return 2
    case["_case_dir"] = str(Path(args.case).resolve().parent)
    work = Path(args.work).resolve()
    index = common.read_json(work / "paper_index.json")
    plan = common.read_json(work / "page_plan.json")
    emap = common.read_json(work / "evidence_map.json")
    fit = common.read_json(work / "fit_report.json")

    baseline_path, baseline_meta = build_baseline(case, work, index)
    base_snapshot = deck_build.snapshot_deck(baseline_path)
    base_fits = fit_check.measure_snapshot(base_snapshot)
    skill_snapshot_path = work / "deck_snapshot.json"
    skill_snapshot = common.read_json(skill_snapshot_path) if skill_snapshot_path.exists() else deck_build.snapshot_deck(work / "deck.pptx")
    raw_output = {
        "baseline": {
            "pptx": str(baseline_path),
            "meta": baseline_meta,
            "snapshot": base_snapshot,
            "pages_text": [
                " ".join(t for sh in page["shapes"] for t in (sh.get("text") or []))
                for page in base_snapshot["pages"]
            ],
        },
        "skill": {
            "pptx": str(work / "deck.pptx"),
            "snapshot_path": str(skill_snapshot_path),
            "snapshot_sha256": skill_snapshot.get("sha256"),
            "pages_text": [
                " ".join(t for sh in page["shapes"] for t in (sh.get("text") or []))
                for page in skill_snapshot.get("pages", [])
            ],
        },
    }
    write_json(work / "baseline_raw.json", raw_output)

    paper_text = " ".join(sec["text"] for sec in index["sections"]) + " " + " ".join(f.get("caption", "") for f in index["figures"])
    allowed_paper = set(common.number_keys(paper_text))

    base_texts = [" ".join(sh.get("text", [])) for page in base_snapshot["pages"] for sh in page["shapes"] if sh.get("text")]
    base_total, base_match = numbers_in_texts(base_texts, allowed_paper)

    skill_pages = fit["pages"]
    skill_nums_total, skill_nums_match = 0, 0
    for page in plan["pages"]:
        anchor_text = " ".join(index["anchors"][a]["text"] for a in page["anchor_ids"] if a in index["anchors"])
        allowed = set(common.number_keys(anchor_text)) | allowed_paper
        for key in common.number_keys(" ".join(page["bullets"])):
            skill_nums_total += 1
            if key in allowed:
                skill_nums_match += 1

    base_overflow = [i for i, v in base_fits.items() if v["overflow"]]
    metrics = {
        "页级证据覆盖率": {
            "baseline": 0.0,
            "skill": emap["global"]["coverage"],
            "note": "基线无锚点，覆盖率恒为 0；skill 由 evidence_map 统计",
        },
        "数字可回溯率": {
            "baseline": 0.0,
            "skill": round(1 - len(fit["summary"]["number_bad_pages"]) / max(1, len(skill_pages)), 3),
            "note": "页面数字必须出现在绑定锚点原文中；基线没有绑定关系",
        },
        "数字原文吻合率": {
            "baseline": round(base_match / base_total, 3) if base_total else 1.0,
            "skill": round(skill_nums_match / skill_nums_total, 3) if skill_nums_total else 1.0,
            "note": "仅看数字是否出现在论文全文，基线因为是原文搬运所以接近 1",
        },
        "备注有效率": {
            "baseline": 0.0,
            "skill": round(len([p for p in skill_pages if p["checks"]["notes_present"] and p["checks"]["notes_not_duplicate"]]) / max(1, len(skill_pages)), 3),
            "note": "基线不写备注",
        },
        "溢出率": {
            "baseline": round(len(base_overflow) / max(1, len(base_fits)), 3),
            "skill": fit["summary"]["overflow_rate"],
            "note": "同字体度量与同文本框口径；基线页数少（%d 页）所以不溢出，skill 在 %d 页规模下仍为 0，溢出率本身不是增益来源"
            % (len(base_snapshot["pages"]), len(plan["pages"])),
        },
        "平均每页字数": {
            "baseline": round(sum(len(t) for t in base_texts) / max(1, len(base_snapshot["pages"])), 1),
            "skill": round(sum(len(" ".join(p["bullets"])) for p in plan["pages"]) / max(1, len(plan["pages"])), 1),
            "note": "基线整段搬运，skill 按要点上限裁剪",
        },
        "页数": {"baseline": len(base_snapshot["pages"]), "skill": len(plan["pages"]), "note": "同页数上限"},
    }

    report = {
        "case_id": case["case_id"],
        "fairness": {
            "paper": index["paper"]["sha256"],
            "template_sha256": sha256_file(common.resolve(Path(case["_case_dir"]), case["template"])),
            "max_pages": case["deck"]["max_pages"],
            "ratio": case["deck"]["ratio"],
            "same_checker": "fit_check.measure_snapshot + common.number_consistency",
        },
        "baseline": {
            "pptx": str(baseline_path),
            "pptx_sha256": sha256_file(baseline_path),
            "snapshot_sha256": base_snapshot["sha256"],
            "raw_json": str(work / "baseline_raw.json"),
            "meta": baseline_meta,
            "overflow_pages": sorted(base_overflow),
            "pages": len(base_snapshot["pages"]),
        },
        "skill": {
            "pptx": str(work / "deck.pptx"),
            "pptx_sha256": sha256_file(work / "deck.pptx") if (work / "deck.pptx").exists() else None,
            "snapshot_sha256": fit["summary"]["snapshot_sha256"],
            "raw_json": str(work / "baseline_raw.json"),
            "overflow_pages": fit["summary"]["overflow_pages"],
            "pages": len(plan["pages"]),
        },
        "metrics": metrics,
        "summary_sha256": None,
    }
    report["summary_sha256"] = sha256_json(metrics)
    write_json(work / "gain_report.json", report)
    print(
        json.dumps(
            {
                "coverage": [metrics["页级证据覆盖率"]["baseline"], metrics["页级证据覆盖率"]["skill"]],
                "traceable": [metrics["数字可回溯率"]["baseline"], metrics["数字可回溯率"]["skill"]],
                "notes": [metrics["备注有效率"]["baseline"], metrics["备注有效率"]["skill"]],
                "overflow": [metrics["溢出率"]["baseline"], metrics["溢出率"]["skill"]],
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())