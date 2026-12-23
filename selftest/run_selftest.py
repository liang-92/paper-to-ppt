"""自测：三个主案例各跑三次，加四个破坏性案例，输出 test_report.json。

用法：
    python selftest/run_selftest.py --fixtures selftest/_fixtures --out selftest/_run/selftest
返回：
    stdout 一行 JSON {passed, failed, determinism}
验收口径：
    主案例三次运行结构快照哈希一致、result.json 过契约守卫、页数不超上限；
    破坏性案例按预设期望判定（不崩、有降级记录、有失败码）。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import common
from common import write_json

MAIN_CASES = ["case_exp_12p", "case_review_10p", "case_theory_14p"]
EDGE_CASES = ["edge_no_body_placeholder", "edge_missing_font", "edge_page_limit_4", "edge_encrypted_pdf"]


def run(case_path, work, scripts, skip_pdf=False):
    cmd = [sys.executable, str(ROOT / "scripts" / "run_pipeline.py"), "--case", str(case_path), "--work", str(work)]
    if skip_pdf:
        cmd.append("--skip-pdf")
    started = time.time()
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    elapsed = round(time.time() - started, 1)
    lines = (proc.stdout or "").strip().splitlines()
    summary = {}
    if lines:
        try:
            summary = json.loads(lines[-1])
        except json.JSONDecodeError:
            summary = {"raw": lines[-1]}
    return proc.returncode, summary, elapsed


def snapshot_sha(work):
    path = Path(work) / "deck_snapshot.json"
    if not path.exists():
        return None
    return common.read_json(path).get("sha256")


def capability_checks(fixtures, out):
    """本轮新增能力的可执行校验：冲突识别、字体回退、实测溢出、负向对照、页数自适应。"""
    items = []
    base = out / "capability"

    # 独立子流水线并行跑，彼此只读 fixtures、各写独立工作目录；串行版本在 4 核环境超过 200s。
    cap_jobs = [
        ("conflict", "case_conflict.json", True, None),
        ("conflict_rate", "case_conflict_rate.json", True, None),
        ("fontfb", "case_exp_12p.json", False, {"DECK_FONT_BLOCK": "Microsoft YaHei"}),
        ("merge", "case_exp_merge.json", True, None),
        ("target8", "case_exp_8p.json", True, None),
        ("long", "case_long_12p.json", True, None),
        ("lock_default", "case_exp_8p.json", False, None),
        ("lock_simhei", "case_exp_8p.json", False, {"DECK_FONT_BLOCK": "Microsoft YaHei"}),
        (
            "lock_nocjk",
            "case_exp_8p.json",
            False,
            {"DECK_FONT_BLOCK": "Microsoft YaHei,Noto Sans CJK SC,Source Han Sans SC,WenQuanYi Zen Hei,SimHei,SimSun,Arial Unicode MS,PingFang SC"},
        ),
        ("long_forced_8", "case_long_8p.json", True, None),
    ]

    def _cap_job(job):
        tag, case_name, skip_pdf, extra_env = job
        cmd = [sys.executable, str(ROOT / "scripts" / "run_pipeline.py"), "--case", str(fixtures / "cases" / case_name), "--work", str(base / tag)]
        if skip_pdf:
            cmd.append("--skip-pdf")
        env = None
        if extra_env:
            env = dict(os.environ)
            env.update(extra_env)
        started = time.time()
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", env=env)
        return tag, proc.returncode, round(time.time() - started, 1)

    with ThreadPoolExecutor(max_workers=4) as ex:
        cap_done = {row[0]: row for row in ex.map(_cap_job, cap_jobs)}

    work = base / "conflict"
    rc = cap_done["conflict"][1]
    conflict = common.read_json(work / "conflicts.json") if (work / "conflicts.json").exists() else {"conflicts": [], "dimension_mismatches": []}
    found = conflict.get("conflicts", [])
    mismatches = conflict.get("dimension_mismatches", [])
    delta_ok = (
        rc == 0
        and len(mismatches) >= 1
        and abs(mismatches[0].get("data_value", 0) - 12) < 0.5
        and not found
    )

    work_rate = base / "conflict_rate"
    rc_rate = cap_done["conflict_rate"][1]
    rate = common.read_json(work_rate / "conflicts.json") if (work_rate / "conflicts.json").exists() else {"conflicts": []}
    rate_found = rate.get("conflicts", [])
    rate_ok = (
        rc_rate == 0
        and len(rate_found) >= 1
        and abs(rate_found[0].get("data_value", 0) - 12) < 0.5
        and abs(rate_found[0].get("relative_gap", 0) - 0.6) < 0.05
    )
    items.append(
        {
            "check": "capability:conflict_detection",
            "ok": bool(delta_ok and rate_ok),
            "detail": {
                "delta_mismatch": mismatches[0] if mismatches else None,
                "delta_conflicts": len(found),
                "rate_conflict": rate_found[0] if rate_found else None,
                "rate_gap": rate_found[0].get("relative_gap") if rate_found else None,
            },
        }
    )

    work = base / "fontfb"
    fontfb_rc = cap_done["fontfb"][1]
    result = common.read_json(work / "result.json") if (work / "result.json").exists() else {}
    typo = result.get("typography", {})
    overflow = result.get("overflow", {})
    ok = (
        fontfb_rc == 0
        and typo.get("available") is False
        and typo.get("chosen") not in (None, "Microsoft YaHei")
        and bool(typo.get("fallback_reason"))
        and overflow.get("real_pages") == []
        and overflow.get("agree") is True
    )
    items.append({"check": "capability:font_fallback", "ok": bool(ok), "detail": {"chosen": typo.get("chosen"), "pages": result.get("page_count")}})

    neg = base / "overflow_neg"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "selftest" / "overflow_negative.py"), "--work", str(base / "fontfb"), "--out", str(neg)],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    payload = {}
    if (neg / "negative.json").exists():
        payload = common.read_json(neg / "negative.json")
    items.append({"check": "capability:overflow_negative", "ok": all(payload.get("caught", {}).values()), "detail": {"caught": payload.get("caught"), "real_pages": payload.get("real_overflow_pages"), "overlap_pages": payload.get("text_over_image_pages"), "table_pages": payload.get("table_overflow_pages")}})

    work = base / "merge"
    plan = common.read_json(work / "page_plan.json") if (work / "page_plan.json").exists() else {"pages": []}
    merged = [p["index"] for p in plan.get("pages", []) if p.get("merged_from")]
    items.append({"check": "capability:merged_page", "ok": bool(merged), "detail": {"merged_pages": merged}})

    target8 = base / "target8"
    short = common.read_json(target8 / "result.json") if (target8 / "result.json").exists() else {}
    long_work = base / "long"
    long_r = common.read_json(long_work / "result.json") if (long_work / "result.json").exists() else {}
    ratio = None
    try:
        import pymupdf

        def text_len(p):
            doc = pymupdf.open(str(p))
            return sum(len(page.get_text()) for page in doc)

        a, b = text_len(fixtures / "papers" / "experimental.pdf"), text_len(fixtures / "papers" / "long.pdf")
        ratio = round(b / a, 2)
    except Exception:
        ratio = None
    ok = (
        bool(short and long_r)
        and short.get("page_count") == 8
        and 4 <= (long_r.get("page_count") or 0) <= 12
        and long_r.get("page_count") != short.get("page_count")
        and (ratio or 0) >= 3
    )
    items.append(
        {
            "check": "capability:page_target_lock",
            "ok": bool(ok),
            "detail": {"short_pages": short.get("page_count"), "short_target": 8, "long_pages": long_r.get("page_count"), "long_max": 12, "length_ratio": ratio},
        }
    )

    # 页数锁定：同一案例三种字体都必须等于 target_pages
    lock_pages, runs = [], {}
    for tag in ("default", "simhei", "nocjk"):
        w = base / ("lock_" + tag)
        r = common.read_json(w / "result.json") if (w / "result.json").exists() else {}
        runs[tag] = {"pages": r.get("page_count"), "status": r.get("status"), "chosen": r.get("typography", {}).get("chosen"), "english_only": r.get("typography", {}).get("english_only")}
        lock_pages.append(r.get("page_count"))
    items.append({"check": "capability:page_lock_three_fonts", "ok": lock_pages == [8, 8, 8], "detail": runs})

    # 无任何中文字体：英文降级，PDF 里不允许出现汉字
    cjk = None
    pdf_path = base / "lock_nocjk" / "deck.pdf"
    try:
        import pymupdf

        text = "".join(p.get_text() for p in pymupdf.open(str(pdf_path)))
        cjk = len([c for c in text if "\u4e00" <= c <= "\u9fff"])
    except Exception:
        cjk = -1
    en = runs.get("nocjk", {})
    items.append(
        {
            "check": "capability:english_only_no_tofu",
            "ok": bool(en.get("english_only")) and cjk == 0 and en.get("pages") == 8,
            "detail": {"english_only": en.get("english_only"), "cjk_chars_in_pdf": cjk, "chosen": en.get("chosen")},
        }
    )

    # 长论文 + 案例强制 8 页
    w = base / "long_forced_8"
    lr = common.read_json(w / "result.json") if (w / "result.json").exists() else {}
    plan8 = common.read_json(w / "page_plan.json") if (w / "page_plan.json").exists() else {}
    merges = plan8.get("deck", {}).get("merge_reasons", [])
    items.append(
        {
            "check": "capability:long_paper_forced_8p",
            "ok": lr.get("page_count") == 8 and bool(merges),
            "detail": {"pages": lr.get("page_count"), "merge_reasons": merges},
        }
    )

    # 覆盖分母口径：论证链章节，参考文献不计
    cov = (common.read_json(base / "lock_nocjk" / "result.json") if (base / "lock_nocjk" / "result.json").exists() else {}).get("evidence", {}).get("section_coverage_detail", {})
    excluded = [e.get("title", "") for e in cov.get("excluded", [])]
    items.append(
        {
            "check": "capability:section_coverage_chain",
            "ok": cov.get("section_coverage") == 1.0 and any("参考文献" in t for t in excluded),
            "detail": {"counts": cov.get("counts"), "section_coverage": cov.get("section_coverage"), "excluded": excluded},
        }
    )
    # 压缩式引用：被删片段必须落盘，锚点仍指向原句
    emap = common.read_json(base / "long_forced_8" / "evidence_map.json") if (base / "long_forced_8" / "evidence_map.json").exists() else {}
    quotes = [q for p in emap.get("pages", []) for q in p.get("quotes", [])]
    compressed = [q for q in quotes if q.get("compressed") and q.get("deleted_spans")]
    items.append(
        {
            "check": "capability:compressed_quote_diff",
            "ok": bool(compressed),
            "detail": {"quotes": len(quotes), "compressed_with_deleted_spans": len(compressed), "sample": compressed[0] if compressed else None},
        }
    )

    # 要点级覆盖：短论文 12/12，长论文 >= 0.9，且两条口径都落盘
    pc_short = (short.get("evidence") or {}).get("point_coverage")
    pc_long = (lr.get("evidence") or {}).get("point_coverage")
    items.append(
        {
            "check": "capability:point_coverage",
            "ok": (pc_short or 0) >= 0.9 and (pc_long or 0) >= 0.9,
            "detail": {"short": pc_short, "long_forced_8": pc_long},
        }
    )

    # 压页映射：原页→新页，证明无整页消失、无页序重复
    mm = common.read_json(base / "long_forced_8" / "merge_map.json") if (base / "long_forced_8" / "merge_map.json").exists() else {}
    items.append(
        {
            "check": "capability:merge_map",
            "ok": bool(mm.get("no_page_loss")) and bool(mm.get("order_monotonic")) and mm.get("final_page_count") == 8,
            "detail": {"original": mm.get("original_page_count"), "final": mm.get("final_page_count"), "merged_groups": mm.get("merged_groups"), "no_page_loss": mm.get("no_page_loss"), "order_monotonic": mm.get("order_monotonic")},
        }
    )

    # 英文降级：中文原文进 notes，汉字数一致，PDF 无汉字
    en_result = common.read_json(base / "lock_nocjk" / "result.json") if (base / "lock_nocjk" / "result.json").exists() else {}
    integrity = (en_result.get("typography") or {}).get("content_integrity") or {}
    items.append(
        {
            "check": "capability:english_degrade_keeps_source",
            "ok": bool(integrity.get("assert_ok")) and (integrity.get("notes_cjk") or 0) > 0 and (integrity.get("notes_cjk") == integrity.get("source_cjk")),
            "detail": integrity,
        }
    )

    # 提升轮 A：叙事角色/备注去重/模板偏差/页码锚点/图表引用一致性与 coverage 语义统一
    narrative = short.get("narrative") or {}
    notes_audit = short.get("notes_audit") or {}
    template_audit = short.get("template_audit") or {}
    anchor_summary = short.get("page_anchor_summary") or {}
    fig_audit = short.get("figure_ref_audit") or {}
    evidence = short.get("evidence") or {}
    coverage_sem = short.get("coverage_semantics") or {}
    items.append(
        {
            "check": "capability:narrative_roles",
            "ok": bool(narrative.get("clarity_pass"))
            and narrative.get("role_tag_pages") == short.get("page_count")
            and bool(narrative.get("main_thread")),
            "detail": {
                "role_sequence": narrative.get("role_sequence"),
                "role_tag_pages": narrative.get("role_tag_pages"),
                "clarity_score": narrative.get("clarity_score"),
                "clarity_pass": narrative.get("clarity_pass"),
            },
        }
    )
    items.append(
        {
            "check": "capability:notes_not_duplicate_body",
            "ok": bool(notes_audit.get("pass")) and notes_audit.get("duplicate_count") == 0,
            "detail": {"pages_checked": notes_audit.get("pages_checked"), "duplicate_count": notes_audit.get("duplicate_count")},
        }
    )
    items.append(
        {
            "check": "capability:template_placeholder_audit",
            "ok": bool(template_audit.get("all_pages_template_layout"))
            and template_audit.get("deviations_total", 0) >= short.get("page_count", 0)
            and "BODY_BOX_RESIZED" in (template_audit.get("deviation_counts") or {}),
            "detail": {
                "all_pages_template_layout": template_audit.get("all_pages_template_layout"),
                "deviations_total": template_audit.get("deviations_total"),
                "deviation_counts": template_audit.get("deviation_counts"),
            },
        }
    )
    items.append(
        {
            "check": "capability:page_anchor_mapping",
            "ok": bool(anchor_summary.get("page_anchor_pass"))
            and anchor_summary.get("content_pages_with_paper_anchor") == anchor_summary.get("content_pages_total")
            and all(p.get("anchor_pages") for p in short.get("pages", []) if p.get("role") != "cover"),
            "detail": anchor_summary,
        }
    )
    items.append(
        {
            "check": "capability:figure_table_ref_consistency",
            "ok": bool(fig_audit.get("numbering_ok"))
            and fig_audit.get("asset_refs_resolved") == fig_audit.get("asset_refs_total")
            and fig_audit.get("asset_refs_total", 0) > 0
            and fig_audit.get("table_refs_total", 0) > 0,
            "detail": fig_audit,
        }
    )
    short_result = common.read_json(out / "insufficient" / "work" / "result.json") if (out / "insufficient" / "work" / "result.json").exists() else {}
    items.append(
        {
            "check": "capability:coverage_semantics_unified",
            "ok": bool(coverage_sem.get("consistent"))
            and "coverage" not in evidence
            and evidence.get("slot_fill_rate") == 1.0
            and evidence.get("content_coverage") is not None
            and short.get("coverage_status") == "sufficient"
            and short_result.get("coverage_status") == "limited"
            and bool((short_result.get("coverage_semantics") or {}).get("consistent"))
            and (short_result.get("evidence") or {}).get("slot_fill_rate") == 1.0
            and "coverage" not in (short_result.get("evidence") or {}),
            "detail": {
                "main_coverage_status": short.get("coverage_status"),
                "main_slot_fill_rate": evidence.get("slot_fill_rate"),
                "main_content_coverage": evidence.get("content_coverage"),
                "short_coverage_status": short_result.get("coverage_status"),
                "short_slot_fill_rate": (short_result.get("evidence") or {}).get("slot_fill_rate"),
                "has_ambiguous_coverage_key": "coverage" in evidence,
            },
        }
    )

    # naive 摘要贴页基线 vs Skill 同输入对照，保留原始输出与指标
    baseline_work = target8
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "baseline_compare.py"), "--case", str(fixtures / "cases" / "case_exp_8p.json"), "--work", str(baseline_work)],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    gain = common.read_json(baseline_work / "gain_report.json") if (baseline_work / "gain_report.json").exists() else {}
    raw = common.read_json(baseline_work / "baseline_raw.json") if (baseline_work / "baseline_raw.json").exists() else {}
    base_meta = (gain.get("baseline") or {}).get("meta") or {}
    items.append(
        {
            "check": "capability:naive_baseline_vs_skill",
            "ok": proc.returncode == 0
            and (baseline_work / "baseline.pptx").exists()
            and bool(gain.get("metrics"))
            and base_meta.get("template_slides_cleared") is True
            and 0 < (gain.get("baseline") or {}).get("pages", 0) <= 8
            and (gain.get("skill") or {}).get("pages") == 8
            and bool(raw.get("baseline", {}).get("pages_text"))
            and bool(raw.get("skill", {}).get("pages_text")),
            "detail": {
                "rc": proc.returncode,
                "baseline_pages": (gain.get("baseline") or {}).get("pages"),
                "skill_pages": (gain.get("skill") or {}).get("pages"),
                "baseline_meta": base_meta,
                "metrics": gain.get("metrics"),
            },
        }
    )
    return items


def page_count_checks(fixtures, out):
    """模板 11 页、计划 8 页：产物只能有 8 页；PDF 实际 11 页时只记录偏差，主状态保持 ok。"""
    from pptx import Presentation

    base = out / "page_count"
    base.mkdir(parents=True, exist_ok=True)
    template = base / "template_11p.pptx"
    prs = Presentation(str(fixtures / "template.pptx"))
    layout = prs.slide_layouts[1]
    for idx in range(11):
        slide = prs.slides.add_slide(layout)
        if slide.shapes.title is not None:
            slide.shapes.title.text = "模板示例页 %d" % (idx + 1)
        body = next((ph for ph in slide.placeholders if ph.placeholder_format.idx == 1), None)
        if body is not None:
            body.text_frame.text = "模板自带内容，不应带入产物"
    prs.save(str(template))

    case = common.read_json(fixtures / "cases" / "case_exp_8p.json")
    case["case_id"] = "page_count_template_11p"
    case["template"] = str(template)
    case["deck"]["target_pages"] = 8
    case["deck"]["max_pages"] = 12
    case_path = base / "case_template_11p.json"
    write_json(case_path, case)

    work = base / "work"
    rc, summary, elapsed = run(case_path, work, None, False)
    result = common.read_json(work / "result.json") if (work / "result.json").exists() else {}
    table_check = common.read_json(work / "table_check.json") if (work / "table_check.json").exists() else {}
    deck_prs = Presentation(str(work / "deck.pptx")) if (work / "deck.pptx").exists() else None
    table_shapes = []
    if deck_prs is not None:
        for idx, slide in enumerate(deck_prs.slides, start=1):
            for sh in slide.shapes:
                if getattr(sh, "has_table", False) and sh.has_table:
                    table_shapes.append({"page": idx, "rows": len(sh.table.rows), "cols": len(sh.table.columns)})
    table_pages = [c.get("page") for c in table_check.get("tab_page_checks", [])]
    table_ok = bool(
        table_check.get("tables", 0) >= 1
        and not table_check.get("missing_table_pages")
        and table_check.get("tab_page_checks")
        and all(c.get("ok") for c in table_check.get("tab_page_checks", []))
        and any(t["page"] in table_pages and t["rows"] >= 2 and t["cols"] >= 2 for t in table_shapes)
    )

    # 负向：把 deck.pptx 里的真实表格全删掉，table_check 必须报 missing_table_pages 并非零退出
    neg_dir = base / "table_missing"
    if neg_dir.exists():
        shutil.rmtree(neg_dir)
    shutil.copytree(work, neg_dir)
    neg_prs = Presentation(str(neg_dir / "deck.pptx"))
    removed_tables = 0
    for slide in neg_prs.slides:
        for sh in list(slide.shapes):
            if getattr(sh, "has_table", False) and sh.has_table:
                sh._element.getparent().remove(sh._element)
                removed_tables += 1
    neg_prs.save(str(neg_dir / "deck.pptx"))
    neg_proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "table_check.py"), "--work", str(neg_dir), "--pptx", str(neg_dir / "deck.pptx")],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    neg_tc = common.read_json(neg_dir / "table_check.json") if (neg_dir / "table_check.json").exists() else {}
    table_negative_ok = bool(
        removed_tables >= 1
        and neg_proc.returncode != 0
        and neg_tc.get("tables") == 0
        and neg_tc.get("missing_table_pages")
        and set(neg_tc.get("missing_table_pages")) == set(table_pages)
    )
    normal = (
        rc == 0
        and summary.get("guard") is True
        and result.get("status") in ("ok", "partial")
        and result.get("page_count") == 8
        and result.get("planned_page_count") == 8
        and result.get("pdf_page_count") == 8
        and result.get("page_count_source") == "pptx"
        and result.get("template_slides_removed") == 11
        and result.get("all_pages_degraded") is False
        and "ALL_PAGES_DEGRADED" not in result.get("limits", [])
        and result.get("template_layout_pages") == 8
        and result.get("template_placeholder_pages") == 8
        and result.get("template_textbox_only_pages") == 0
        and table_ok
        and table_negative_ok
    )

    mismatch_dir = base / "mismatch"
    if mismatch_dir.exists():
        shutil.rmtree(mismatch_dir)
    shutil.copytree(work, mismatch_dir)
    import pymupdf

    src = pymupdf.open(str(mismatch_dir / "deck.pdf"))
    padded = pymupdf.open()
    padded.insert_pdf(src)
    for _ in range(3):
        padded.new_page(width=src[0].rect.width, height=src[0].rect.height)
    padded.save(str(mismatch_dir / "deck_11p.pdf"))
    src.close()
    padded.close()
    (mismatch_dir / "deck_11p.pdf").replace(mismatch_dir / "deck.pdf")
    subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "make_result.py"), "--case", str(case_path), "--work", str(mismatch_dir), "--out", str(mismatch_dir / "result.json")],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    mismatch = common.read_json(mismatch_dir / "result.json") if (mismatch_dir / "result.json").exists() else {}
    mismatch_codes = {f.get("code") for f in mismatch.get("failures", [])}
    mismatch_guard = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "contract_guard.py"),
            "--case",
            str(case_path),
            "--result",
            str(mismatch_dir / "result.json"),
            "--index",
            str(mismatch_dir / "paper_index.json"),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    mismatch_ok = bool(
        mismatch.get("status") == "ok"
        and mismatch.get("page_count") == 8
        and mismatch.get("planned_page_count") == 8
        and mismatch.get("pdf_page_count") == 11
        and mismatch.get("page_count_source") == "pptx"
        and "PAGE_COUNT_MISMATCH" in mismatch_codes
        and mismatch_guard.returncode == 0
    )

    # 计划与最终成稿页数分离：计划 8 页，实际 deck 7 页时 page_count=7（来源 pptx），
    # planned_page_count 仍为 8，契约守卫应允许这种“计划≠最终”而不是强制相等。
    variance_dir = base / "plan_final_variance"
    if variance_dir.exists():
        shutil.rmtree(variance_dir)
    shutil.copytree(work, variance_dir)
    vprs = Presentation(str(variance_dir / "deck.pptx"))
    sld = vprs.slides._sldIdLst[-1]
    r_id = sld.rId
    vprs.slides._sldIdLst.remove(sld)
    vprs.part.drop_rel(r_id)
    vprs.save(str(variance_dir / "deck.pptx"))
    vres = common.read_json(variance_dir / "result.json")
    vres["pages"] = vres.get("pages", [])[:7]
    vres["page_count"] = 7
    vres["page_count_source"] = "pptx"
    vres["planned_page_count"] = 8
    vres["pptx_path"] = str(variance_dir / "deck.pptx")
    # 失败出口契约：未生成 PDF 时 pdf_path 用 not_generated 哨兵、pdf_page_count=0，
    # 不允许 null（契约按缺失处理）。
    vres["pdf_path"] = common.NOT_GENERATED
    vres["pdf_page_count"] = 0
    if "NO_RENDERER" not in (vres.get("limits") or []):
        vres.setdefault("limits", []).append("NO_RENDERER")
    write_json(variance_dir / "result.json", vres)
    variance_guard = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "contract_guard.py"),
            "--case",
            str(case_path),
            "--result",
            str(variance_dir / "result.json"),
            "--index",
            str(variance_dir / "paper_index.json"),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    variance_ok = variance_guard.returncode == 0
    return {
        "check": "page_count:template_11p",
        "ok": bool(normal and mismatch_ok and variance_ok),
        "detail": {
            "planned_pages": result.get("page_count"),
            "plan_final_variance_guard_rc": variance_guard.returncode,
            "plan_final_variance": {"page_count": 7, "planned_page_count": 8, "page_count_source": "pptx"},
            "pdf_pages": result.get("pdf_page_count"),
            "page_count_source": result.get("page_count_source"),
            "template_slides_removed": result.get("template_slides_removed"),
            "normal_status": result.get("status"),
            "degraded_pages": result.get("degraded_pages"),
            "all_pages_degraded": result.get("all_pages_degraded"),
            "template_layout_pages": result.get("template_layout_pages"),
            "template_placeholder_pages": result.get("template_placeholder_pages"),
            "template_textbox_only_pages": result.get("template_textbox_only_pages"),
            "normal_limits": result.get("limits"),
            "mismatch_status": mismatch.get("status"),
            "mismatch_page_count": mismatch.get("page_count"),
            "mismatch_planned_page_count": mismatch.get("planned_page_count"),
            "mismatch_page_count_source": mismatch.get("page_count_source"),
            "mismatch_pdf_page_count": mismatch.get("pdf_page_count"),
            "mismatch_guard_rc": mismatch_guard.returncode,
            "mismatch_codes": sorted(mismatch_codes),
            "table_shapes": table_shapes,
            "table_pages": table_pages,
            "table_negative_missing": neg_tc.get("missing_table_pages"),
            "table_negative_rc": neg_proc.returncode,
            "seconds": elapsed,
        },
    }


def page_status_semantics_check(fixtures, out):
    """真实版面用例：1 页缺正文占位符 vs 8/8 页缺正文占位符，验证状态聚合。"""
    from pptx import Presentation
    from pptx.enum.shapes import PP_PLACEHOLDER

    base = out / "page_status_semantics"
    if base.exists():
        shutil.rmtree(base)
    base.mkdir(parents=True, exist_ok=True)

    def strip_placeholder(layout, types):
        for shape in list(layout.shapes):
            try:
                ph_type = shape.placeholder_format.type
            except (AttributeError, ValueError):
                continue
            if ph_type in types:
                shape.element.getparent().remove(shape.element)

    one_template = base / "template_cover_no_subtitle.pptx"
    prs = Presentation(str(fixtures / "template.pptx"))
    strip_placeholder(prs.slide_layouts[0], (PP_PLACEHOLDER.SUBTITLE,))
    prs.save(str(one_template))

    all_template = base / "template_no_body_no_subtitle.pptx"
    prs = Presentation(str(fixtures / "template_no_body.pptx"))
    strip_placeholder(prs.slide_layouts[0], (PP_PLACEHOLDER.SUBTITLE,))
    prs.save(str(all_template))

    source = common.read_json(fixtures / "cases" / "case_exp_8p.json")
    variants = [
        ("one_degraded", one_template),
        ("all_degraded", all_template),
    ]
    checks = []
    for tag, template in variants:
        case = dict(source)
        case["case_id"] = "page_status_%s" % tag
        case["template"] = str(template)
        case_path = base / ("case_%s.json" % tag)
        write_json(case_path, case)
        work = base / tag / "work"
        rc, summary, elapsed = run(case_path, work, None, False)
        result = common.read_json(work / "result.json") if (work / "result.json").exists() else {}
        codes = {f.get("code") for f in result.get("failures", [])}
        pages = result.get("pages", [])
        degraded = [p["index"] for p in pages if p.get("status") == "degraded"]
        detail = {
            "status": result.get("status"),
            "page_count": result.get("page_count"),
            "degraded_pages": result.get("degraded_pages"),
            "degraded_page_indexes": degraded,
            "deviation_pages": result.get("deviation_pages"),
            "all_pages_degraded": result.get("all_pages_degraded"),
            "limits": result.get("limits"),
            "failure_codes": sorted(codes),
            "seconds": elapsed,
        }
        if tag == "one_degraded":
            ok = (
                rc == 0
                and summary.get("guard") is True
                and result.get("degraded_pages") == 1
                and degraded == [1]
                and result.get("all_pages_degraded") is False
                and "ALL_PAGES_DEGRADED" not in (result.get("limits") or [])
                and "ALL_PAGES_DEGRADED" not in codes
                and "PAGE_DEGRADED" in codes
                and result.get("status") == "ok"
            )
        else:
            ok = (
                rc == 0
                and summary.get("guard") is True
                and result.get("degraded_pages") == 8
                and degraded == list(range(1, 9))
                and result.get("all_pages_degraded") is True
                and "ALL_PAGES_DEGRADED" in (result.get("limits") or [])
                and "ALL_PAGES_DEGRADED" in codes
                and result.get("status") == "ok"
            )
        checks.append(
            {
                "check": "page_status:%s" % tag,
                "ok": bool(ok),
                "detail": detail,
            }
        )
    return checks


def import_typography_check(fixtures, out):
    """起始 deck 导入后，四项字号必须进 result.json，而不是只留在 import_report。"""
    work = out / "import_typography"
    rc, summary, elapsed = run(fixtures / "cases" / "case_starting_deck_8p.json", work, None, False)
    result = common.read_json(work / "result.json") if (work / "result.json").exists() else {}
    typo = result.get("typography") or {}
    expected = {
        "deck_min_font_pt": 9.0,
        "text_min_font_pt": 28.0,
        "font_floor_pt": 13,
        "pages_at_font_floor_count": 0,
    }
    actual = {k: typo.get(k) for k in expected}
    return {
        "check": "typography:starting_deck_result",
        "ok": bool(rc == 0 and summary.get("guard") is True and result.get("status") == "ok" and actual == expected),
        "detail": {"expected": expected, "actual": actual, "status": result.get("status"), "seconds": elapsed},
    }


def insufficient_case_check(fixtures, out):
    """独立 3 页短材料夹具：对齐 short_3p 行为，生成 2 页稿与 2 页 PDF，status=ok。"""
    import pymupdf

    base = out / "insufficient"
    if base.exists():
        shutil.rmtree(base)
    fixture_dir = base / "short_3p_fixture"
    fixture_dir.mkdir(parents=True, exist_ok=True)
    pdf = fixture_dir / "short3.pdf"
    doc = pymupdf.open()
    pages = [
        (
            "短材料测试：仅三页的摘要",
            [
                ("1 摘要", 16),
                ("本文仅用于验证短输入处理。样本量为 12，去除率为 45.2%。", 11),
                ("结果只作流程检查，不构成完整论证。", 11),
            ],
        ),
        (
            "2 方法",
            [
                ("2 方法", 16),
                ("采用批次实验，温度 25 摄氏度，反应时间 30 min。", 11),
                ("所有样品重复 3 次。", 11),
            ],
        ),
        (
            "3 结论",
            [
                ("3 结论", 16),
                ("短材料仍可生成最小稿，但应把材料有限原因记录在案。", 11),
            ],
        ),
    ]
    for title, lines in pages:
        page = doc.new_page(width=595, height=842)
        page.insert_text((56, 62), title, fontsize=18, fontname="china-s")
        y = 110
        for text, size in lines:
            page.insert_text((56, y), text, fontsize=size, fontname="china-s")
            y += 30
    doc.save(str(pdf))
    doc.close()
    with pymupdf.open(str(pdf)) as input_doc:
        input_pages = input_doc.page_count
    case = {
        "case_id": "short_3p_selftest",
        "task": "paper_to_ppt",
        "paper": "short3.pdf",
        "template": str((fixtures / "template.pptx").resolve()),
        "deck": {"max_pages": 8, "min_evidence_pages": 3, "lang": "zh", "audience": "group_meeting", "ratio": "16:9"},
        "output_contract": common.DEFAULT_CONTRACT,
    }
    case_path = fixture_dir / "case_short_3p.json"
    write_json(case_path, case)
    work = base / "work"
    rc, _, _ = run(case_path, work, None, False)
    result = common.read_json(work / "result.json") if (work / "result.json").exists() else {}
    codes = {f.get("code") for f in result.get("failures", [])}
    actual_pdf_pages = None
    if (work / "deck.pdf").exists():
        with pymupdf.open(str(work / "deck.pdf")) as output_doc:
            actual_pdf_pages = output_doc.page_count
    checks = {
        "returncode_ok": rc == 0,
        "status_ok": result.get("status") == "ok",
        "fixture_pdf_pages_3": input_pages == 3,
        "page_count_2": result.get("page_count") == 2,
        "planned_page_count_2": result.get("planned_page_count") == 2,
        "pdf_page_count_2": result.get("pdf_page_count") == 2,
        "page_count_source_pptx": result.get("page_count_source") == "pptx",
        "output_pdf_pages_2": actual_pdf_pages == 2,
        "coverage_status_limited": result.get("coverage_status") == "limited",
        "material_limited_named": "MATERIAL_LIMITED" in codes,
        "material_limit_recorded": any(str(x).startswith("MATERIAL_LIMITED:") for x in (result.get("limits") or [])),
        "preview_present": bool(result.get("preview_ok")),
    }
    p2_case = fixtures / "cases" / "case_p2_regression.json"
    p2_work = base / "work_p2"
    p2_rc, _, _ = run(p2_case, p2_work, None, False)
    p2_result = common.read_json(p2_work / "result.json") if (p2_work / "result.json").exists() else {}
    p2_plan = common.read_json(p2_work / "page_plan.json") if (p2_work / "page_plan.json").exists() else {}
    p2_index = common.read_json(p2_work / "paper_index.json") if (p2_work / "paper_index.json").exists() else {}
    p2_pages = p2_plan.get("pages", []) or []
    p2_cover = next((pg for pg in p2_pages if pg.get("role") == "cover"), {})
    p2_title = p2_cover.get("title") or ""
    p2_claim = p2_cover.get("claim") or ""
    p2_anchor_text = " ".join(str(v.get("text", "")) for v in (p2_index.get("anchors") or {}).values())
    p2_title_clean = (
        bool(p2_title)
        and p2_title == "本研究评估了纳米载体在体外细胞模型中的递送效率与安全性"
        and not p2_title.endswith(("，", ",", "；", ";", "：", ":", "、"))
        and not p2_claim.endswith(("，", ",", "；", ";", "：", ":", "、"))
        and p2_title in p2_anchor_text
    )
    p2_norm = lambda s: re.sub(r"\s+", "", s or "").lower()
    p2_dup_pages = []
    p2_target_hits = 0
    target_key = p2_norm("只有一段短材料，response 为 12.4 mg/L")
    for pg in p2_pages:
        keys = [p2_norm(b) for b in (pg.get("bullets") or [])]
        if len(keys) != len(set(keys)):
            p2_dup_pages.append(pg.get("index"))
        p2_target_hits += sum(1 for b in (pg.get("bullets") or []) if target_key in p2_norm(b))
    p2_dedup_ok = p2_rc == 0 and not p2_dup_pages and p2_target_hits == 1
    p2_pdf_gap = None
    p2_pptx_gap = None
    try:
        pdf_path = p2_work / "deck.pdf"
        if pdf_path.exists():
            with pymupdf.open(str(pdf_path)) as d:
                spans = []
                for b in d[0].get_text("dict")["blocks"]:
                    if b.get("type") != 0:
                        continue
                    for ln in b.get("lines", []):
                        spans.extend(ln.get("spans", []))
                t_spans = [s for s in spans if float(s.get("size", 0)) >= 24.0 and "本研究评估了" in (s.get("text") or "")]
                s_spans = [s for s in spans if "课题组组会" in (s.get("text") or "")]
                if t_spans and s_spans:
                    t_bottom = max(float(s["bbox"][3]) for s in t_spans)
                    s_top = min(float(s["bbox"][1]) for s in s_spans)
                    p2_pdf_gap = round(s_top - t_bottom, 1)
        from pptx import Presentation
        if (p2_work / "deck.pptx").exists():
            prs = Presentation(str(p2_work / "deck.pptx"))
            slide = prs.slides[0]
            tsh = next((sh for sh in slide.shapes if sh.name in ("Title 1", "Title 2", "T_title", "T_title_fallback")), None)
            ssh = next((sh for sh in slide.shapes if sh.name in ("Subtitle 2", "T_sub_fallback")), None)
            if tsh is not None and ssh is not None:
                p2_pptx_gap = round((ssh.top - (tsh.top + tsh.height)) / 12700.0, 1)
    except Exception:
        pass
    checks.update(
        {
            "p2_title_trailing_comma_removed_and_traceable": p2_title_clean,
            "p2_short_material_bullets_deduped": p2_dedup_ok,
            "p2_cover_subtitle_spacing_pdf_ge_18pt": p2_pdf_gap is not None and p2_pdf_gap >= 18.0,
            "p2_cover_subtitle_spacing_pptx_ge_8pt": p2_pptx_gap is not None and p2_pptx_gap >= 8.0,
            "p2_pdf_pages_match": bool(p2_result)
            and p2_result.get("page_count") == p2_result.get("pdf_page_count")
            and p2_result.get("pdf_page_count", 0) > 0,
        }
    )

    # 交付状态与审计/验证状态拆分回归（复用现有自测条目，不增加包内文件）。
    status_root = base / "status_policy"
    if status_root.exists():
        shutil.rmtree(status_root)
    status_root.mkdir(parents=True, exist_ok=True)
    status_src = out / "case_exp_12p" / "run1"
    status_case = fixtures / "cases" / "case_exp_12p.json"
    if not (status_src / "result.json").exists():
        status_src = p2_work
        status_case = p2_case

    def _rerun_result(case_path, work_dir):
        proc = subprocess.run(
            [
                sys.executable,
                str(ROOT / "scripts" / "make_result.py"),
                "--case",
                str(case_path),
                "--work",
                str(work_dir),
                "--out",
                str(work_dir / "result.json"),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        guard = subprocess.run(
            [
                sys.executable,
                str(ROOT / "scripts" / "contract_guard.py"),
                "--case",
                str(case_path),
                "--result",
                str(work_dir / "result.json"),
                "--index",
                str(work_dir / "paper_index.json"),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        res = common.read_json(work_dir / "result.json") if (work_dir / "result.json").exists() else {}
        return proc.returncode, res, guard.returncode

    aux_dir = status_root / "aux_warning"
    shutil.copytree(status_src, aux_dir)
    aux_plan = common.read_json(aux_dir / "page_plan.json")
    for pg in aux_plan.get("pages", []):
        if pg.get("role") != "cover":
            pg.setdefault("bullets", []).append("额外审计数字 99991")
            break
    write_json(aux_dir / "page_plan.json", aux_plan)
    aux_rc, aux_res, aux_guard = _rerun_result(status_case, aux_dir)
    aux_codes = {f.get("code") for f in (aux_res.get("failures") or []) if isinstance(f, dict)}
    aux_audit = {f.get("code") for f in (aux_res.get("audit_failures") or []) if isinstance(f, dict)}
    checks["status_aux_audit_warning_ok"] = (
        aux_rc == 0
        and aux_guard == 0
        and aux_res.get("status") == "ok"
        and (aux_res.get("status_detail") or {}).get("delivery_status") == "ok"
        and (aux_res.get("status_detail") or {}).get("audit_status") == "warnings"
        and not (aux_res.get("status_detail") or {}).get("blocking_codes")
        and "SOURCE_TRACE_INCOMPLETE" in aux_codes
        and "SOURCE_TRACE_INCOMPLETE" in aux_audit
        and any(w.get("code") == "SOURCE_TRACE_INCOMPLETE" for w in (aux_res.get("warnings") or []))
    )

    nr_dir = status_root / "no_renderer"
    shutil.copytree(status_src, nr_dir)
    if (nr_dir / "deck.pdf").exists():
        (nr_dir / "deck.pdf").unlink()
    write_json(nr_dir / "pdf_report.json", {"ok": False, "reason": "NO_RENDERER:selftest", "method": "none"})
    nr_rc, nr_res, nr_guard = _rerun_result(status_case, nr_dir)
    nr_warning_codes = {w.get("code") for w in (nr_res.get("warnings") or [])}
    nr_limited = nr_res.get("verification_limited") or {}
    checks["status_no_renderer_ok_export_honest"] = (
        nr_rc == 0
        and nr_guard == 0
        and nr_res.get("status") == "ok"
        and (nr_res.get("status_detail") or {}).get("valid_pptx") is True
        and (nr_res.get("status_detail") or {}).get("valid_pdf") is False
        and (nr_res.get("status_detail") or {}).get("verification_status") == "unverified"
        and nr_res.get("pdf_path") == common.NOT_GENERATED
        and nr_res.get("pdf_page_count") == 0
        and nr_res.get("export_unverified") is True
        and nr_limited.get("export_unverified") is True
        and nr_limited.get("pdf_verified") is False
        and "NO_RENDERER" in (nr_res.get("limits") or [])
        and "PDF_NOT_RENDERED" in nr_warning_codes
    )

    table_dir = status_root / "missing_table"
    shutil.copytree(status_src, table_dir)
    from pptx import Presentation

    tprs = Presentation(str(table_dir / "deck.pptx"))
    removed_tables = 0
    for slide in tprs.slides:
        for shp in list(slide.shapes):
            if getattr(shp, "has_table", False) and shp.has_table:
                shp._element.getparent().remove(shp._element)
                removed_tables += 1
    tprs.save(str(table_dir / "deck.pptx"))
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "table_check.py"),
            "--work",
            str(table_dir),
            "--pptx",
            str(table_dir / "deck.pptx"),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    tm_rc, tm_res, tm_guard = _rerun_result(status_case, table_dir)
    checks["status_required_table_missing_partial"] = (
        removed_tables >= 1
        and tm_rc == 0
        and tm_guard == 0
        and tm_res.get("status") == "partial"
        and (tm_res.get("status_detail") or {}).get("delivery_status") == "incomplete"
        and "TABLE_MISSING" in (tm_res.get("status_detail") or {}).get("blocking_codes", [])
        and "TABLE_MISSING" in {f.get("code") for f in (tm_res.get("failures") or [])}
    )

    ov_dir = status_root / "true_overflow"
    shutil.copytree(status_src, ov_dir)
    ov_fit = common.read_json(ov_dir / "fit_report.json")
    ov_fit.setdefault("summary", {})["overflow_pages"] = [2]
    write_json(ov_dir / "fit_report.json", ov_fit)
    ov_rc, ov_res, ov_guard = _rerun_result(status_case, ov_dir)
    checks["status_true_overflow_partial"] = (
        ov_rc == 0
        and ov_guard == 0
        and ov_res.get("status") == "partial"
        and "TEXT_OVERFLOW" in (ov_res.get("status_detail") or {}).get("blocking_codes", [])
        and "BLOCKING:TEXT_OVERFLOW" in (ov_res.get("limits") or [])
    )

    target_dir = status_root / "target_mismatch"
    shutil.copytree(status_src, target_dir)
    target_plan = common.read_json(target_dir / "page_plan.json")
    target_plan.setdefault("deck", {})["target_pages"] = 99
    write_json(target_dir / "page_plan.json", target_plan)
    tg_rc, tg_res, tg_guard = _rerun_result(status_case, target_dir)
    checks["status_target_page_mismatch_partial"] = (
        tg_rc == 0
        and tg_guard == 0
        and tg_res.get("status") == "partial"
        and "PAGE_COUNT_TARGET_MISMATCH" in (tg_res.get("status_detail") or {}).get("blocking_codes", [])
    )

    bad_dir = status_root / "corrupt_deck"
    shutil.copytree(status_src, bad_dir)
    (bad_dir / "deck.pptx").write_bytes(b"not-a-valid-pptx")
    bad_rc, bad_res, _bad_guard = _rerun_result(status_case, bad_dir)
    checks["status_corrupt_deck_failed"] = (
        bad_rc == 0
        and bad_res.get("status") == "failed"
        and (bad_res.get("status_detail") or {}).get("valid_pptx") is False
        and (bad_res.get("status_detail") or {}).get("delivery_status") == "failed"
    )
    return {
        "case": "short_3p_material_limited",
        "checks": checks,
        "summary": result.get("status"),
        "stderr": "",
        "p2_regression": {
            "status": p2_result.get("status"),
            "cover_title": p2_title,
            "cover_subtitle_pdf_gap_pt": p2_pdf_gap,
            "cover_subtitle_pptx_gap_pt": p2_pptx_gap,
            "duplicate_pages": p2_dup_pages,
            "target_sentence_hits": p2_target_hits,
            "pdf_pages": p2_result.get("pdf_page_count"),
        },
        "status_policy_regression": {
            "aux_warning": {"status": aux_res.get("status"), "failures": sorted(aux_codes), "audit_failures": sorted(aux_audit), "guard_rc": aux_guard},
            "no_renderer": {"status": nr_res.get("status"), "pdf_path": nr_res.get("pdf_path"), "pdf_page_count": nr_res.get("pdf_page_count"), "verification_limited": nr_limited, "guard_rc": nr_guard},
            "missing_table": {"status": tm_res.get("status"), "blocking_codes": (tm_res.get("status_detail") or {}).get("blocking_codes"), "removed_tables": removed_tables, "guard_rc": tm_guard},
            "true_overflow": {"status": ov_res.get("status"), "blocking_codes": (ov_res.get("status_detail") or {}).get("blocking_codes"), "guard_rc": ov_guard},
            "target_mismatch": {"status": tg_res.get("status"), "blocking_codes": (tg_res.get("status_detail") or {}).get("blocking_codes"), "guard_rc": tg_guard},
            "corrupt_deck": {"status": bad_res.get("status"), "valid_pptx": (bad_res.get("status_detail") or {}).get("valid_pptx")},
        },
    }



BOUNDARY_CASES = [
    "boundary_4x3",
    "boundary_english",
    "boundary_two_column",
    "boundary_tables_unsupported",
    "boundary_long_bullet",
    "neg_table_caption_cross_page",
    "neg_table_image_only",
    "neg_table_ref_missing",
]


def _image_aspects(work):
    """独立读取 assets 图片真实宽高比，用于核对幻灯片图片比例未变形。"""
    import hashlib

    aspects = {}
    assets = Path(work) / "assets"
    if not assets.exists():
        return aspects
    for path in assets.iterdir():
        if not path.is_file():
            continue
        try:
            data = path.read_bytes()
            sha = hashlib.sha256(data).hexdigest()
            pix = __import__("pymupdf").Pixmap(str(path))
            if pix.height:
                aspects[sha] = round(pix.width / pix.height, 4)
        except Exception:
            continue
    return aspects


def _boundary_run(case_id, fixtures, work, skip_pdf=False):
    started = time.time()
    rc, summary, elapsed = run(fixtures / "cases" / ("%s.json" % case_id), work, None, skip_pdf)
    result = common.read_json(work / "result.json") if (work / "result.json").exists() else {}
    build = common.read_json(work / "build_report.json") if (work / "build_report.json").exists() else {}
    index = common.read_json(work / "paper_index.json") if (work / "paper_index.json").exists() else {}
    snapshot = common.read_json(work / "deck_snapshot.json") if (work / "deck_snapshot.json").exists() else {}
    try:
        import pymupdf

        pdf_actual = len(pymupdf.open(str(work / "deck.pdf"))) if (work / "deck.pdf").exists() else 0
        pdf_text = "".join(pg.get_text() for pg in pymupdf.open(str(work / "deck.pdf"))) if (work / "deck.pdf").exists() else ""
    except Exception:
        pdf_actual = 0
        pdf_text = ""
    aspects = _image_aspects(work)
    build_pages = {pg.get("index"): pg for pg in build.get("pages", [])}
    snap_pages = {pg.get("index"): pg for pg in snapshot.get("pages", [])}
    overflow = result.get("overflow") or {}
    pdf_overflow = {}
    if (work / "pdf_overflow.json").exists():
        pdf_overflow = common.read_json(work / "pdf_overflow.json")
    overflow_pages = set(overflow.get("real_pages") or []) | set(pdf_overflow.get("real_overflow_pages") or [])
    pages = []
    for pg in result.get("pages", []):
        pid = pg.get("index")
        bp = build_pages.get(pid, {})
        snap_page = snap_pages.get(pid, {})
        pictures = []
        for sh in snap_page.get("shapes", []):
            if str(sh.get("type", "")).startswith("PICTURE"):
                ratio = round(sh["width"] / sh["height"], 4) if sh.get("height") else None
                src_ratio = aspects.get(sh.get("image_sha256"))
                err = round(abs(ratio - src_ratio), 4) if ratio and src_ratio else None
                pictures.append({"name": sh.get("name"), "ratio": ratio, "source_ratio": src_ratio, "ratio_error": err})
        pages.append(
            {
                "index": pid,
                "role": pg.get("role"),
                "status": pg.get("status"),
                "coverage": pg.get("coverage"),
                "fit": pg.get("fit"),
                "overflow": pid in overflow_pages or bool(bp.get("overflow")),
                "deviation_codes": [d.get("code") if isinstance(d, dict) else d for d in (bp.get("deviations") or [])] if isinstance(bp.get("deviations"), list) else pg.get("deviation_codes", []),
                "bullets": bp.get("bullets"),
                "rendered_bullets": bp.get("rendered_bullets"),
                "bullet_split": bool(bp.get("bullet_split")),
                "has_picture": bool(pictures),
                "pictures": pictures,
                "table": pg.get("table"),
            }
        )
    reason_map = {}
    for t in index.get("tables", []):
        reason_map[str(t.get("number"))] = list(t.get("unsupported_reasons") or t.get("reasons") or [])
    return {
        "case_id": case_id,
        "work": str(work),
        "rc": rc,
        "guard": summary.get("guard"),
        "elapsed_seconds": elapsed,
        "wall_seconds": round(time.time() - started, 1),
        "status": result.get("status"),
        "failures": [f.get("code") for f in result.get("failures", [])],
        "failure_details": result.get("failures", []),
        "limits": result.get("limits", []),
        "pages": result.get("page_count"),
        "pdf_page_count": result.get("pdf_page_count"),
        "pdf_actual_pages": pdf_actual,
        "pdf_cjk_chars": len([c for c in pdf_text if "\u4e00" <= c <= "\u9fff"]),
        "snapshot_sha": snapshot.get("sha256") or snapshot_sha(work),
        "slide_size": result.get("slide_size"),
        "deck_ratio": result.get("deck_ratio"),
        "layout": index.get("paper", {}).get("layout"),
        "section_text": "\n".join(sec.get("text", "") for sec in index.get("sections", [])),
        "table_reasons": reason_map,
        "anchors": sorted({a for pg in result.get("pages", []) for a in (pg.get("anchors") or [])}),
        "overflow": overflow,
        "overflow_pages": sorted(overflow_pages),
        "deviations": sorted({(d.get("code") if isinstance(d, dict) else d) for pg in build.get("pages", []) for d in (pg.get("deviations") or [])}),
        "build_pages": build.get("pages", []),
        "snapshot_pages": snapshot.get("pages", []),
        "page_records": pages,
        "result": result,
        "build": build,
        "index": index,
    }


def boundary_checks(fixtures, out, repeat=3, workers=3, skip_pdf=False):
    """边界/负例夹具各重复运行并按预期断言，逐页记录覆盖/图片比例/溢出/PDF 页数。"""
    base = out / "boundary"
    base.mkdir(parents=True, exist_ok=True)
    jobs = [(cid, i) for cid in BOUNDARY_CASES for i in range(1, repeat + 1)]
    raw = {}

    def work_one(job):
        cid, i = job
        return job, _boundary_run(cid, fixtures, base / cid / ("run%d" % i), skip_pdf)

    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        for job, payload in ex.map(work_one, jobs):
            raw[job] = payload

    checks, entries = [], []
    for cid in BOUNDARY_CASES:
        runs = [raw[(cid, i)] for i in range(1, repeat + 1)]
        shas = [r["snapshot_sha"] for r in runs if r["snapshot_sha"]]
        deterministic = len(shas) == repeat and len(set(shas)) == 1
        per_run_ok = all(
            r["rc"] == 0
            and r["guard"] is True
            and r["pages"] == r["pdf_page_count"] == r["pdf_actual_pages"]
            and not r["overflow_pages"]
            and all(p["coverage"] is not None and p["coverage"] >= 0.9 for p in r["page_records"] if p["role"] != "cover")
            and all(e["ratio_error"] is None or e["ratio_error"] <= 0.05 for p in r["page_records"] for e in p["pictures"])
            and not any(code in ("BULLET_CLAMPED", "BULLET_TRUNCATED", "TEXT_TRUNCATED") for code in r["deviations"])
            for r in runs
        )
        case_ok = False
        extra = {}
        r0 = runs[0]
        if cid == "boundary_4x3":
            size = r0.get("slide_size") or [0, 0]
            ratio_val = round(size[0] / size[1], 4) if len(size) == 2 and size[1] else 0
            extra = {
                "slide_size": size,
                "ratio_value": ratio_val,
                "anchors": r0["anchors"],
            }
            case_ok = (
                r0["status"] == "ok"
                and r0["failures"] == []
                and abs(ratio_val - 4 / 3) < 0.02
                and all(a in r0["anchors"] for a in ("eq:1", "fig:1", "tab:1"))
            )
        elif cid == "boundary_english":
            extra = {"pdf_cjk_chars": r0["pdf_cjk_chars"], "failures": r0["failures"], "anchors": r0["anchors"]}
            case_ok = (
                r0["status"] == "ok"
                and r0["failures"] == []
                and r0["pdf_cjk_chars"] == 0
                and all(a in r0["anchors"] for a in ("fig:1", "tab:1"))
            )
        elif cid == "boundary_two_column":
            text = r0["section_text"]
            positions = {k: text.find(k) for k in ("LEFTCOL_START", "LEFTCOL_END", "RIGHTCOL_START", "RIGHTCOL_END", "TWOCOL_PAGE2_LEFT_END", "TWOCOL_PAGE2_RIGHT_END")}
            ordered = (
                positions["LEFTCOL_START"] >= 0
                and positions["LEFTCOL_START"] < positions["LEFTCOL_END"] < positions["RIGHTCOL_START"] < positions["RIGHTCOL_END"]
                and 0 <= positions["TWOCOL_PAGE2_LEFT_END"] < positions["TWOCOL_PAGE2_RIGHT_END"]
            )
            extra = {"layout": r0["layout"], "marker_positions": positions, "ordered": ordered}
            case_ok = r0["status"] == "ok" and r0["failures"] == [] and r0["layout"] == "two_column" and ordered and "TWO_COLUMN_COLUMN_BLOCK_ORDER" in r0["limits"]
        elif cid == "boundary_tables_unsupported":
            reasons = set()
            for rs in r0["table_reasons"].values():
                reasons.update(rs)
            reasons_text = "|".join(sorted(reasons))
            native_tables = sum(1 for pg in r0["snapshot_pages"] for sh in pg.get("shapes", []) if sh.get("table"))
            tables = r0["index"].get("tables", [])
            snapshot_hashes = {}
            for pg in r0["snapshot_pages"]:
                hs = set()
                for sh in pg.get("shapes", []):
                    if sh.get("image_sha256"):
                        hs.add(sh["image_sha256"])
                snapshot_hashes[pg.get("index")] = hs
            crops = [t for t in tables if t.get("table_mode") == "image_crop"]
            crop_pages_ok = []
            for t in crops:
                asset_path = r0["work"] + "/" + str(t.get("asset") or "")
                page_has = False
                for pg in r0["snapshot_pages"]:
                    if t.get("asset_sha256") in snapshot_hashes.get(pg.get("index"), set()):
                        page_has = True
                        break
                crop_pages_ok.append(bool(
                    t.get("asset") and (Path(asset_path)).exists() and (Path(asset_path)).stat().st_size > 0
                    and t.get("asset_sha256") and page_has and t.get("source_page") in (1, 2)
                    and t.get("crop_scope") and t.get("caption")
                ))
            extra = {"table_reasons": r0["table_reasons"], "reasons_text": reasons_text, "native_tables": native_tables,
                     "failures": r0["failures"], "table_modes": [t.get("table_mode") for t in tables],
                     "crop_pages_ok": crop_pages_ok, "limits": r0["limits"]}
            case_ok = (
                r0["status"] == "ok"
                and "TABLE_UNSUPPORTED" not in r0["failures"]
                and "TABLE_CROP_AS_IMAGE" in r0["limits"]
                and len(crops) == 3 and len(tables) == 3 and all(crop_pages_ok)
                and "MULTI_LEVEL_HEADER" in reasons_text
                and ("ROW_CELL_COUNT_MISMATCH_OR_MERGED_CELL" in reasons_text or "EMPTY_CELL_OR_MERGED_SPAN" in reasons_text)
                and "CROSS_PAGE_TABLE" in reasons_text
                and native_tables == 0
            )
        elif cid == "boundary_long_bullet":
            tokens = ["0.63", "12.450", "96.4%", "92.3%", "91.8%", "89.7%", "2.5%"]
            snap_text = ""
            split_pages = []
            for pg in r0["snapshot_pages"]:
                st_parts = []
                for sh in pg.get("shapes", []):
                    if sh.get("name") == "Content Placeholder 2":
                        st_parts.extend(sh.get("text") or [])
                if pg.get("index") == 4:
                    snap_text = "".join(st_parts)
                if any(p.get("index") == pg.get("index") and p.get("bullet_split") for p in r0["page_records"]):
                    split_pages.append(pg.get("index"))
            missing_tokens = [t for t in tokens if t not in snap_text]
            bad_dev = [c for c in r0["deviations"] if "CLAMP" in c or "TRUNC" in c]
            extra = {"tokens_missing": missing_tokens, "split_pages": split_pages, "page4_text": snap_text, "bad_deviations": bad_dev, "deviations": r0["deviations"]}
            case_ok = (
                r0["status"] == "ok"
                and r0["failures"] == []
                and bool(split_pages)
                and "BULLET_SPLIT" in r0["deviations"]
                and not missing_tokens
                and not bad_dev
                and all(t in r0["section_text"] for t in tokens)
            )
        elif cid in ("neg_table_caption_cross_page", "neg_table_image_only"):
            reasons = sorted({r for rs in r0["table_reasons"].values() for r in rs})
            native_tables = sum(1 for pg in r0["snapshot_pages"] for sh in pg.get("shapes", []) if sh.get("table"))
            tables = r0["index"].get("tables", [])
            snapshot_hashes = {}
            for pg in r0["snapshot_pages"]:
                hs = set()
                for sh in pg.get("shapes", []):
                    if sh.get("image_sha256"):
                        hs.add(sh["image_sha256"])
                snapshot_hashes[pg.get("index")] = hs
            crops = [t for t in tables if t.get("table_mode") == "image_crop"]
            crop_ok = False
            for t in crops:
                asset_path = r0["work"] + "/" + str(t.get("asset") or "")
                page_has = any(t.get("asset_sha256") in hs for hs in snapshot_hashes.values())
                crop_ok = bool(
                    t.get("asset") and Path(asset_path).exists() and Path(asset_path).stat().st_size > 0
                    and t.get("asset_sha256") and page_has and t.get("source_page")
                    and t.get("crop_scope") and t.get("caption")
                )
                if crop_ok:
                    break
            need = "CROSS_PAGE_TABLE_CAPTION" if cid == "neg_table_caption_cross_page" else "IMAGE_ONLY_TABLE"
            extra = {"failures": r0["failures"], "reasons": reasons, "native_tables": native_tables,
                     "table_modes": [t.get("table_mode") for t in tables], "crop_ok": crop_ok,
                     "limits": r0["limits"]}
            case_ok = (
                r0["status"] == "ok" and r0["failures"] == []
                and "TABLE_CROP_AS_IMAGE" in r0["limits"] and crop_ok
                and need in reasons and native_tables == 0
            )
        elif cid == "neg_table_ref_missing":
            native_tables = sum(1 for pg in r0["snapshot_pages"] for sh in pg.get("shapes", []) if sh.get("table"))
            status_detail = r0["result"].get("status_detail") or {}
            audit_codes = sorted({f.get("code") for f in (r0["result"].get("audit_failures") or []) if f.get("code")})
            warning_codes = sorted({f.get("code") for f in (r0["result"].get("warnings") or []) if f.get("code")})
            extra = {
                "failures": r0["failures"],
                "limits": r0["limits"],
                "native_tables": native_tables,
                "status_detail": status_detail,
                "audit_failure_codes": audit_codes,
                "warning_codes": warning_codes,
            }
            case_ok = (
                r0["status"] == "ok"
                and "TABLE_REF_UNRESOLVED" in r0["failures"]
                and "TABLE_REF_UNRESOLVED:9" in r0["limits"]
                and "TABLE_REF_UNRESOLVED" in audit_codes
                and "TABLE_REF_UNRESOLVED" in warning_codes
                and not status_detail.get("blocking_codes")
            )
        ok = bool(deterministic and per_run_ok and case_ok)
        checks.append({"check": "boundary:%s" % cid, "ok": ok})
        entries.append(
            {
                "case_id": cid,
                "ok": ok,
                "deterministic": deterministic,
                "per_run_ok": per_run_ok,
                "snapshot_sha": shas[0] if shas else None,
                "runs": [
                    {
                        "run": i + 1,
                        "work": r["work"],
                        "rc": r["rc"],
                        "guard": r["guard"],
                        "elapsed_seconds": r["elapsed_seconds"],
                        "status": r["status"],
                        "failures": r["failures"],
                        "limits": r["limits"],
                        "pages": r["pages"],
                        "pdf_page_count": r["pdf_page_count"],
                        "pdf_actual_pages": r["pdf_actual_pages"],
                        "snapshot_sha": r["snapshot_sha"],
                        "overflow_pages": r["overflow_pages"],
                        "deviations": r["deviations"],
                        "page_records": r["page_records"],
                    }
                    for i, r in enumerate(runs)
                ],
                **extra,
            }
        )
    write_json(out / "boundary_report.json", {"cases": entries, "checks": checks})
    return checks, entries


def v0713_regressions_check(fixtures, out):
    """v0.7.13 回归：路径别名/默认入口、CLI PDF 后端链、无渲染器诚实字段、复杂表 image_crop。"""
    import hashlib
    import os
    import shutil
    base = out / "v0713_regressions"
    if base.exists():
        shutil.rmtree(base)
    base.mkdir(parents=True, exist_ok=True)
    src_case_path = fixtures / "cases" / "case_exp_12p.json"
    src_case = common.read_json(src_case_path)
    checks = []

    # 1) paper_path/template_path 别名 + 相对嵌套 input 路径
    case_dir = base / "alias_case"
    nested = case_dir / "input" / "nested"
    nested.mkdir(parents=True, exist_ok=True)
    shutil.copy2(fixtures / "papers" / "experimental.pdf", nested / "paper.pdf")
    shutil.copy2(fixtures / "template.pptx", case_dir / "tpl.pptx")
    alias_case = dict(src_case)
    alias_case.pop("paper", None)
    alias_case.pop("template", None)
    alias_case["case_id"] = "v0713_alias"
    alias_case["paper_path"] = "input/nested/paper.pdf"
    alias_case["template_path"] = "tpl.pptx"
    alias_case_path = case_dir / "case.json"
    alias_case_path.write_text(json.dumps(alias_case, ensure_ascii=False, indent=2), encoding="utf-8")
    alias_work = base / "alias_work"
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    proc_alias = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "run_pipeline.py"), "--case", str(alias_case_path),
         "--work", str(alias_work), "--skip-pdf"], capture_output=True, text=True, encoding="utf-8", env=env)
    alias_res = common.read_json(alias_work / "result.json") if (alias_work / "result.json").exists() else {}
    alias_index = common.read_json(alias_work / "paper_index.json") if (alias_work / "paper_index.json").exists() else {}
    checks.append({
        "check": "v0713:input_alias_relative_paths",
        "ok": bool(
            proc_alias.returncode == 0
            and alias_res.get("status") == "ok"
            and alias_res.get("page_count") == alias_res.get("planned_page_count")
            and alias_res.get("page_count", 0) >= 8
            and str(alias_index.get("paper", {}).get("path", "")).endswith("input/nested/paper.pdf")
            and (alias_work / "deck.pptx").exists()
        ),
    })

    # 2) 无 --case 的默认入口探测（用环境变量指定临时 input 目录，等价 /input/case.json 入口）
    default_out = base / "default_out"
    default_work = base / "default_work"
    env_default = dict(env)
    env_default["PAPER_TO_PPT_INPUT_DIR"] = str(case_dir)
    proc_default = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "run_pipeline.py"), "--work", str(default_work),
         "--output", str(default_out), "--skip-pdf"], capture_output=True, text=True, encoding="utf-8", env=env_default)
    default_res = common.read_json(default_out / "result.json") if (default_out / "result.json").exists() else {}
    checks.append({
        "check": "v0713:default_input_discovery",
        "ok": bool(
            proc_default.returncode == 0
            and default_res.get("status") == "ok"
            and (default_out / "deck.pptx").exists()
            and (default_out / "result.json").exists()
            and (default_out / "paper_index.json").exists()
        ),
    })

    # 2b) 无 --case 且找不到 case.json：结构化失败、不裸 traceback
    empty_input = base / "empty_input"
    empty_input.mkdir(parents=True, exist_ok=True)
    env_empty = dict(env)
    env_empty["PAPER_TO_PPT_INPUT_DIR"] = str(empty_input)
    proc_empty = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "run_pipeline.py"), "--work", str(base / "empty_work"),
         "--skip-pdf"], capture_output=True, text=True, encoding="utf-8", env=env_empty)
    empty_text = (proc_empty.stdout or "") + "\n" + (proc_empty.stderr or "")
    checks.append({
        "check": "v0713:missing_case_structured_failure",
        "ok": bool(
            proc_empty.returncode != 0
            and "Traceback" not in empty_text
            and "CASE_NOT_FOUND" in empty_text
            and (base / "empty_work" / "result.json").exists()
        ),
    })

    # 3) 模拟禁用 pymupdf：pdftotext/pdfinfo/pdftoppm/pdfimages 工具链产出索引与有效 deck
    cli_work = base / "cli_work"
    env_cli = dict(env)
    env_cli["PAPER_TO_PPT_DISABLE_PYMUPDF"] = "1"
    proc_cli = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "run_pipeline.py"), "--case", str(src_case_path),
         "--work", str(cli_work), "--skip-pdf"], capture_output=True, text=True, encoding="utf-8", env=env_cli)
    cli_res = common.read_json(cli_work / "result.json") if (cli_work / "result.json").exists() else {}
    cli_index = common.read_json(cli_work / "paper_index.json") if (cli_work / "paper_index.json").exists() else {}
    cli_figs = cli_index.get("figures") or []
    cli_tabs = cli_index.get("tables") or []
    cli_paper = cli_index.get("paper") or {}
    cli_bd = cli_paper.get("backend") if isinstance(cli_paper.get("backend"), dict) else (cli_paper.get("backend_detail") or cli_paper)
    cli_assets_ok = bool(cli_figs) and all(
        f.get("asset") and (cli_work / str(f.get("asset"))).exists()
        and (cli_work / str(f.get("asset"))).stat().st_size > 0 for f in cli_figs
    ) and bool(cli_tabs) and all(
        (t.get("table_mode") == "native_text" and t.get("rows"))
        or (t.get("asset") and (cli_work / str(t.get("asset"))).exists()) for t in cli_tabs
    )
    checks.append({
        "check": "v0713:pymupdf_disabled_cli_chain",
        "ok": bool(
            proc_cli.returncode == 0
            and cli_bd.get("backend") == "cli"
            and cli_bd.get("text_tool") == "pdftotext"
            and cli_bd.get("render_tool") == "pdftoppm"
            and cli_assets_ok
            and cli_res.get("status") == "ok"
            and cli_res.get("page_count") == cli_res.get("planned_page_count")
            and cli_res.get("pdf_path") == "not_generated"
            and cli_res.get("pdf_page_count") == 0
            and cli_res.get("export_unverified") is True
            and (cli_work / "deck.pptx").exists()
        ),
    })

    # 4) 仅文本工具可用（无 pdftoppm/pdfimages）：索引保留题注/来源页，图写 unavailable_no_renderer，不生成假图
    shim = base / "text_only_bin"
    shim.mkdir(parents=True, exist_ok=True)
    for tool in ("pdftotext", "pdfinfo"):
        found = shutil.which(tool)
        if found:
            target = shim / tool
            try:
                target.symlink_to(found)
            except OSError:
                shutil.copy2(found, target)
    nr_work = base / "no_renderer_work"
    env_nr = dict(env)
    env_nr["PAPER_TO_PPT_DISABLE_PYMUPDF"] = "1"
    env_nr["PATH"] = str(shim)
    proc_nr = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "run_pipeline.py"), "--case", str(src_case_path),
         "--work", str(nr_work), "--skip-pdf"], capture_output=True, text=True, encoding="utf-8", env=env_nr)
    nr_res = common.read_json(nr_work / "result.json") if (nr_work / "result.json").exists() else {}
    nr_index = common.read_json(nr_work / "paper_index.json") if (nr_work / "paper_index.json").exists() else {}
    nr_figs = nr_index.get("figures") or []
    nr_paper = nr_index.get("paper") or {}
    nr_bd = nr_paper.get("backend") if isinstance(nr_paper.get("backend"), dict) else (nr_paper.get("backend_detail") or nr_paper)
    checks.append({
        "check": "v0713:text_only_no_renderer_ok_honest",
        "ok": bool(
            proc_nr.returncode == 0
            and nr_bd.get("backend") == "cli"
            and bool(nr_figs)
            and all(f.get("kind") == "unavailable" and f.get("asset_status") == "unavailable_no_renderer"
                    and not f.get("asset") and f.get("page") and f.get("caption") for f in nr_figs)
            and any("FIGURES_UNAVAILABLE_NO_RENDERER" in (nr_index.get("limits") or []) for _ in [0])
            and nr_index.get("sections")
            and nr_res.get("status") == "ok"
            and nr_res.get("page_count") == nr_res.get("planned_page_count")
            and nr_res.get("pdf_path") == "not_generated"
            and nr_res.get("pdf_page_count") == 0
            and nr_res.get("export_unverified") is True
            and (nr_work / "deck.pptx").exists()
            and not any(f.get("asset") for f in nr_figs)
        ),
    })

    # 5) 合并单元格/多层表头/跨页表：image_crop 证据 + status=ok（有效 deck、无其他硬缺陷）
    complex_work = base / "complex_table_work"
    proc_complex = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "run_pipeline.py"), "--case",
         str(fixtures / "cases" / "boundary_tables_unsupported.json"), "--work", str(complex_work),
         "--skip-pdf"], capture_output=True, text=True, encoding="utf-8", env=env)
    cx_res = common.read_json(complex_work / "result.json") if (complex_work / "result.json").exists() else {}
    cx_index = common.read_json(complex_work / "paper_index.json") if (complex_work / "paper_index.json").exists() else {}
    cx_plan = common.read_json(complex_work / "page_plan.json") if (complex_work / "page_plan.json").exists() else {}
    cx_tables = cx_index.get("tables") or []
    cx_crops = [t for t in cx_tables if t.get("table_mode") == "image_crop"]
    pic_hashes = {}
    try:
        from pptx import Presentation
        cprs = Presentation(str(complex_work / "deck.pptx"))
        for pidx, slide in enumerate(cprs.slides, start=1):
            hs = set()
            for shape in slide.shapes:
                try:
                    hs.add(hashlib.sha256(shape.image.blob).hexdigest())
                except Exception:
                    pass
            pic_hashes[pidx] = hs
    except Exception:
        pic_hashes = {}
    visual_ok = bool(cx_plan.get("pages")) and all(
        any(v.get("table_mode") == "image_crop" and v.get("asset") for v in (pg.get("visuals") or []))
        for pg in cx_plan.get("pages", [])
        if any(str(v.get("kind")) == "tab" for v in (pg.get("visuals") or []))
    )
    checks.append({
        "check": "v0713:complex_table_image_crop_and_ok",
        "ok": bool(
            proc_complex.returncode == 0
            and len(cx_crops) == 3 and len(cx_tables) == 3
            and all(
                t.get("asset") and (complex_work / str(t.get("asset"))).exists()
                and t.get("asset_sha256") and t.get("bbox") and t.get("source_page")
                and t.get("caption") and t.get("crop_scope")
                and any(t.get("asset_sha256") in pic_hashes.get(pidx, set()) for pidx in pic_hashes)
                for t in cx_crops
            )
            and "TABLE_CROP_AS_IMAGE" in (cx_index.get("limits") or [])
            and visual_ok
            and cx_res.get("status") == "ok"
            and cx_res.get("status_detail", {}).get("delivery_status") == "ok"
            and not cx_res.get("status_detail", {}).get("blocking_codes")
        ),
    })
    return checks


def v0714_regressions_check(fixtures, out):
    """v0.7.14 回归：致命解析失败退出码 rc=2 与后端全缺失分类 PDF_LIB_MISSING。"""
    import shutil as _shutil
    import pymupdf
    base = out / "v0714_regressions"
    if base.exists():
        _shutil.rmtree(base)
    base.mkdir(parents=True, exist_ok=True)
    src_case_path = fixtures / "cases" / "case_exp_12p.json"
    src_case = common.read_json(src_case_path)
    template = fixtures / "template.pptx"
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    checks = []

    def make_case(name, pdf_path, password=None):
        cdir = base / name
        cdir.mkdir(parents=True, exist_ok=True)
        _shutil.copy2(template, cdir / "tpl.pptx")
        c = dict(src_case)
        c.pop("template", None)
        c.pop("template_path", None)
        c["case_id"] = "v0714_" + name
        c["paper"] = pdf_path.name if Path(pdf_path).parent == cdir else str(pdf_path)
        c["template"] = "tpl.pptx"
        if password:
            c["paper_password"] = password
        cpath = cdir / "case.json"
        cpath.write_text(json.dumps(c, ensure_ascii=False, indent=2), encoding="utf-8")
        return cdir, cpath

    # 1) 无文本层 PDF：致命失败必须 rc=2 且 failure_code=NO_TEXT_LAYER
    blank_pdf = base / "blank.pdf"
    bdoc = pymupdf.open()
    bpage = bdoc.new_page(width=595, height=842)
    bpage.draw_rect(pymupdf.Rect(80, 120, 420, 360), color=(0.3, 0.3, 0.3), fill=(0.85, 0.85, 0.85))
    bdoc.save(str(blank_pdf))
    bdoc.close()
    bdir, bcase = make_case("no_text_layer", blank_pdf)
    bwork = base / "no_text_work"
    proc_b = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "run_pipeline.py"), "--case", str(bcase),
         "--work", str(bwork), "--skip-pdf"], capture_output=True, text=True, encoding="utf-8", env=env)
    bres = common.read_json(bwork / "result.json") if (bwork / "result.json").exists() else {}
    checks.append({
        "check": "v0714:no_text_layer_rc2_failed",
        "ok": bool(
            proc_b.returncode == 2
            and bres.get("status") == "failed"
            and bres.get("failure_code") == "NO_TEXT_LAYER"
            and bres.get("pptx_path") == common.NOT_GENERATED
            and not (bwork / "deck.pptx").exists()
            and "Traceback" not in ((proc_b.stdout or "") + (proc_b.stderr or ""))
        ),
    })

    # 2) 加密 PDF 无密码：致命失败必须 rc=2 且 failure_code=PDF_ENCRYPTED
    enc_pdf = base / "encrypted.pdf"
    edoc = pymupdf.open()
    epage = edoc.new_page(width=595, height=842)
    epage.insert_text((72, 100), "Encrypted fixture with text layer for v0.7.14 exit code regression.", fontsize=12)
    edoc.save(str(enc_pdf), encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="owner-r9", user_pw="user-r9")
    edoc.close()
    edir, ecase = make_case("encrypted_pdf", enc_pdf)
    ework = base / "encrypted_work"
    proc_e = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "run_pipeline.py"), "--case", str(ecase),
         "--work", str(ework), "--skip-pdf"], capture_output=True, text=True, encoding="utf-8", env=env)
    eres = common.read_json(ework / "result.json") if (ework / "result.json").exists() else {}
    checks.append({
        "check": "v0714:encrypted_pdf_rc2_failed",
        "ok": bool(
            proc_e.returncode == 2
            and eres.get("status") == "failed"
            and eres.get("failure_code") == "PDF_ENCRYPTED"
            and eres.get("pptx_path") == common.NOT_GENERATED
            and not (ework / "deck.pptx").exists()
            and "Traceback" not in ((proc_e.stdout or "") + (proc_e.stderr or ""))
        ),
    })

    # 3) 所有文本后端不可用：先探测工具，rc=2 且 PDF_LIB_MISSING，不裸 traceback
    _shutil.copy2(fixtures / "papers" / "experimental.pdf", base / "study.pdf")
    ddir, dcase = make_case("all_backends_disabled", base / "study.pdf")
    empty_bin = base / "empty_bin"
    empty_bin.mkdir(parents=True, exist_ok=True)
    fake_py = base / "fake_py"
    fake_py.mkdir(parents=True, exist_ok=True)
    (fake_py / "pypdf.py").write_text('raise ImportError("pypdf blocked in selftest")\n', encoding="utf-8")
    dwork = base / "all_backends_work"
    env_d = dict(env)
    env_d["PAPER_TO_PPT_DISABLE_PYMUPDF"] = "1"
    env_d["PATH"] = str(empty_bin)
    old_pp = env_d.get("PYTHONPATH")
    env_d["PYTHONPATH"] = str(fake_py) + ((os.pathsep + old_pp) if old_pp else "")
    proc_d = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "run_pipeline.py"), "--case", str(dcase),
         "--work", str(dwork), "--skip-pdf"], capture_output=True, text=True, encoding="utf-8", env=env_d)
    dres = common.read_json(dwork / "result.json") if (dwork / "result.json").exists() else {}
    didx = common.read_json(dwork / "paper_index.json") if (dwork / "paper_index.json").exists() else {}
    dtext = (proc_d.stdout or "") + "\n" + (proc_d.stderr or "")
    dfail = (dres.get("failures") or [{}])[0]
    checks.append({
        "check": "v0714:all_backends_disabled_pdf_lib_missing",
        "ok": bool(
            proc_d.returncode == 2
            and dres.get("status") == "failed"
            and dres.get("failure_code") == "PDF_LIB_MISSING"
            and dres.get("pptx_path") == common.NOT_GENERATED
            and not (dwork / "deck.pptx").exists()
            and "Traceback" not in dtext
            and "pdfinfo" in (dfail.get("detail") or "")
            and "pdftotext" in (dfail.get("detail") or "")
            and "pypdf" in (dfail.get("detail") or "")
            and any(f.get("code") == "PDF_LIB_MISSING" for f in (didx.get("failures") or []))
            and "not_in_PATH" in json.dumps(didx.get("failures") or [], ensure_ascii=False)
        ),
    })

    # 4) 默认入口缺失 case：继续 rc=2 / CASE_NOT_FOUND
    empty_input = base / "empty_input"
    empty_input.mkdir(parents=True, exist_ok=True)
    env_m = dict(env)
    env_m["PAPER_TO_PPT_INPUT_DIR"] = str(empty_input)
    mwork = base / "missing_case_work"
    proc_m = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "run_pipeline.py"), "--work", str(mwork), "--skip-pdf"],
        capture_output=True, text=True, encoding="utf-8", env=env_m)
    mres = common.read_json(mwork / "result.json") if (mwork / "result.json").exists() else {}
    checks.append({
        "check": "v0714:missing_case_rc2_case_not_found",
        "ok": bool(
            proc_m.returncode == 2
            and mres.get("status") == "failed"
            and mres.get("failure_code") == "CASE_NOT_FOUND"
            and "Traceback" not in ((proc_m.stdout or "") + (proc_m.stderr or ""))
        ),
    })
    return checks



def v0715_regressions_check(fixtures, out):
    """v0.7.15 回归：显式坏 case 结构化失败 + 无渲染器复合表 text_unavailable 降级与 image_crop 不回退。"""
    import shutil as _shutil
    import pymupdf as _pymupdf
    base = out / "v0715_regressions"
    if base.exists():
        _shutil.rmtree(base)
    base.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    checks = []
    required = [
        "case_id", "status", "pptx_path", "pdf_path", "page_count", "planned_page_count",
        "pdf_page_count", "page_count_source", "pages", "artifacts", "failures", "uncertainties", "limits",
    ]

    def structured_fields(res):
        return all(k in res and res.get(k) is not None for k in required)

    # 1) 显式 --case 不存在：rc2 / CASE_NOT_FOUND / 完整 13 项非空 result.json / 无 Traceback
    missing_path = base / "does_not_exist.json"
    mwork = base / "missing_case_work"
    mout = base / "missing_case_out"
    proc_m = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "run_pipeline.py"), "--case", str(missing_path),
         "--work", str(mwork), "--output", str(mout), "--skip-pdf"],
        capture_output=True, text=True, encoding="utf-8", env=env,
    )
    mres = common.read_json(mwork / "result.json") if (mwork / "result.json").exists() else {}
    mtext = (proc_m.stdout or "") + "\n" + (proc_m.stderr or "")
    mlines = [l for l in (proc_m.stdout or "").splitlines() if l.strip()]
    checks.append({
        "check": "v0715:explicit_missing_case_structured_rc2",
        "ok": bool(
            proc_m.returncode == 2
            and "Traceback" not in mtext
            and structured_fields(mres)
            and mres.get("status") == "failed"
            and mres.get("failure_code") == "CASE_NOT_FOUND"
            and any(f.get("code") == "CASE_NOT_FOUND" for f in (mres.get("failures") or []))
            and (mout / "result.json").exists()
            and len(mlines) == 1
            and json.loads(mlines[0]).get("reason") == "CASE_NOT_FOUND"
        ),
    })

    # 2) 显式 --case 损坏 JSON：rc2 / INPUT_INVALID / 结构化失败 / 无 Traceback / 无假产物
    bad_path = base / "broken_case.json"
    bad_path.write_text('{"case_id": "broken", "deck": ', encoding="utf-8")
    bwork = base / "bad_case_work"
    bout = base / "bad_case_out"
    proc_b = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "run_pipeline.py"), "--case", str(bad_path),
         "--work", str(bwork), "--output", str(bout), "--skip-pdf"],
        capture_output=True, text=True, encoding="utf-8", env=env,
    )
    bres = common.read_json(bwork / "result.json") if (bwork / "result.json").exists() else {}
    btext = (proc_b.stdout or "") + "\n" + (proc_b.stderr or "")
    blines = [l for l in (proc_b.stdout or "").splitlines() if l.strip()]
    checks.append({
        "check": "v0715:explicit_bad_json_structured_rc2",
        "ok": bool(
            proc_b.returncode == 2
            and "Traceback" not in btext
            and structured_fields(bres)
            and bres.get("status") == "failed"
            and bres.get("failure_code") == "INPUT_INVALID"
            and bres.get("pptx_path") == common.NOT_GENERATED
            and not (bwork / "deck.pptx").exists()
            and any(f.get("code") == "INPUT_INVALID" and ("JSON" in (f.get("detail") or "") or "解析" in (f.get("detail") or ""))
                    for f in (bres.get("failures") or []))
            and (bout / "result.json").exists()
            and len(blines) == 1
            and json.loads(blines[0]).get("reason") == "INPUT_INVALID"
        ),
    })

    # 3) 无渲染器且无图：复合表（缺格/多层表头）降级 text_unavailable，status=ok，figure/table limit 均存在
    text_bin = base / "text_only_bin"
    text_bin.mkdir(parents=True, exist_ok=True)
    for tool in ("pdftotext", "pdfinfo"):
        found = _shutil.which(tool)
        if found:
            target = text_bin / tool
            try:
                target.symlink_to(found)
            except OSError:
                _shutil.copy2(found, target)
    fake_py = base / "fake_py"
    fake_py.mkdir(parents=True, exist_ok=True)
    (fake_py / "pypdf.py").write_text('raise ImportError("pypdf blocked in selftest")\n', encoding="utf-8")
    synth_pdf = base / "complex_table_no_fig.pdf"
    sdoc = _pymupdf.open()
    spage = sdoc.new_page(width=595, height=842)
    for x, y, txt, size in [
        (50, 80, "Complex table without renderer", 16),
        (50, 115, "This report summarizes baseline measurements collected during the replication run for three groups.", 10),
        (50, 160, "Table 1. Baseline measurements by treatment group", 10),
        (50, 190, "Group", 9), (220, 190, "Treatment period", 9),
        (50, 212, "Control", 9), (220, 212, "Day 1", 9), (380, 212, "low dose", 9),
        (50, 234, "Treated", 9), (220, 234, "1.2", 9), (380, 234, "high dose", 9),
        (50, 270, "Section 2 Results", 14),
        (50, 300, "The treated group increased from 1.2 to 3.4 across the measured period in this text-only fixture.", 10),
        (50, 320, "Further analysis confirms that baseline measurements remain stable for all three groups.", 10),
    ]:
        spage.insert_text((x, y), txt, fontsize=size)
    sdoc.save(str(synth_pdf))
    sdoc.close()
    scase_dir = base / "synth_case"
    scase_dir.mkdir(parents=True, exist_ok=True)
    _shutil.copy2(fixtures / "template.pptx", scase_dir / "tpl.pptx")
    synth_case = {
        "case_id": "v0715_synth_no_renderer_complex",
        "paper": "complex_table_no_fig.pdf",
        "template": "tpl.pptx",
        "deck": {"max_pages": 5, "min_evidence_pages": 1},
    }
    _shutil.copy2(synth_pdf, scase_dir / "complex_table_no_fig.pdf")
    scase_path = scase_dir / "case.json"
    scase_path.write_text(json.dumps(synth_case, ensure_ascii=False, indent=2), encoding="utf-8")
    env_text = dict(env)
    env_text["PAPER_TO_PPT_DISABLE_PYMUPDF"] = "1"
    env_text["PATH"] = str(text_bin)
    old_pp = env_text.get("PYTHONPATH")
    env_text["PYTHONPATH"] = str(fake_py) + ((os.pathsep + old_pp) if old_pp else "")
    swork = base / "synth_work"
    proc_s = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "run_pipeline.py"), "--case", str(scase_path),
         "--work", str(swork), "--skip-pdf"],
        capture_output=True, text=True, encoding="utf-8", env=env_text,
    )
    sres = common.read_json(swork / "result.json") if (swork / "result.json").exists() else {}
    sidx = common.read_json(swork / "paper_index.json") if (swork / "paper_index.json").exists() else {}
    stabs = sidx.get("tables") or []
    slims = sres.get("limits") or []
    silims = sidx.get("limits") or []
    sfail = {f.get("code") for f in (sres.get("failures") or [])}
    splan = common.read_json(swork / "page_plan.json") if (swork / "page_plan.json").exists() else {}
    s_visuals = [
        v for pg in (splan.get("pages") or [])
        for v in (pg.get("visuals") or []) if v.get("kind") == "tab" or str(v.get("anchor_id") or "").startswith("tab:")
    ]
    checks.append({
        "check": "v0715:no_renderer_complex_table_text_unavailable_ok",
        "ok": bool(
            proc_s.returncode == 0
            and sres.get("status") == "ok"
            and not (sres.get("status_detail") or {}).get("blocking_codes")
            and len(stabs) == 1
            and all(
                t.get("kind") == "table"
                and t.get("table_mode") == "text_unavailable"
                and t.get("asset_status") == "unavailable_no_renderer"
                and not t.get("asset")
                and t.get("columns") == [] and t.get("rows") == []
                and t.get("caption") and t.get("source_page") and t.get("context")
                and t.get("unsupported_reasons")
                for t in stabs
            )
            and "TABLE_TEXT_UNAVAILABLE" in slims
            and "TABLE_TEXT_UNAVAILABLE" in silims
            and "FIGURES_UNAVAILABLE_NO_RENDERER" in slims
            and "FIGURES_UNAVAILABLE_NO_RENDERER" in silims
            and "TABLE_MISSING" not in sfail
            and "TABLE_MISSING" not in slims
            and "BLOCKING:TABLE_MISSING" not in slims
            and all(v.get("table_mode") == "text_unavailable" and not v.get("asset") for v in s_visuals)
            and not list((swork / "assets").glob("table_*.png"))
            and (swork / "deck.pptx").exists()
        ),
    })

    # 4) 有渲染器时复杂表仍优先 image_crop，不被 text_unavailable 替代
    cwork = base / "crop_work"
    proc_c = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "run_pipeline.py"), "--case",
         str(fixtures / "cases" / "boundary_tables_unsupported.json"), "--work", str(cwork), "--skip-pdf"],
        capture_output=True, text=True, encoding="utf-8", env=env,
    )
    cres = common.read_json(cwork / "result.json") if (cwork / "result.json").exists() else {}
    cidx = common.read_json(cwork / "paper_index.json") if (cwork / "paper_index.json").exists() else {}
    ctabs = cidx.get("tables") or []
    checks.append({
        "check": "v0715:complex_table_image_crop_preserved",
        "ok": bool(
            proc_c.returncode == 0
            and cres.get("status") == "ok"
            and len(ctabs) == 3
            and all(
                t.get("kind") == "table" and t.get("table_mode") == "image_crop"
                and t.get("asset") and (cwork / str(t.get("asset"))).exists()
                and t.get("asset_sha256") and t.get("bbox") and t.get("source_page") and t.get("caption")
                for t in ctabs
            )
            and "TABLE_CROP_AS_IMAGE" in (cres.get("limits") or [])
            and "TABLE_CROP_AS_IMAGE" in (cidx.get("limits") or [])
        ),
    })

    # 5) 文本可用但无渲染器：复杂表保留题注/来源页/上下文，不生成伪表与假图
    twork = base / "text_only_boundary_work"
    proc_t = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "run_pipeline.py"), "--case",
         str(fixtures / "cases" / "boundary_tables_unsupported.json"), "--work", str(twork), "--skip-pdf"],
        capture_output=True, text=True, encoding="utf-8", env=env_text,
    )
    tres = common.read_json(twork / "result.json") if (twork / "result.json").exists() else {}
    tidx = common.read_json(twork / "paper_index.json") if (twork / "paper_index.json").exists() else {}
    ttabs = tidx.get("tables") or []
    tfigs = tidx.get("figures") or []
    tplan = common.read_json(twork / "page_plan.json") if (twork / "page_plan.json").exists() else {}
    t_visuals = [
        v for pg in (tplan.get("pages") or []) for v in (pg.get("visuals") or [])
        if v.get("kind") == "tab" or str(v.get("anchor_id") or "").startswith("tab:")
    ]
    checks.append({
        "check": "v0715:text_only_captions_no_fake_table",
        "ok": bool(
            proc_t.returncode == 0
            and tres.get("status") == "ok"
            and len(ttabs) == 3
            and all(
                t.get("kind") == "table" and t.get("table_mode") == "text_unavailable"
                and t.get("asset_status") == "unavailable_no_renderer"
                and not t.get("asset") and t.get("caption") and t.get("source_page")
                and "context" in t and t.get("unsupported_reasons")
                for t in ttabs
            )
            and all(
                f.get("kind") == "unavailable" and f.get("asset_status") == "unavailable_no_renderer"
                and not f.get("asset") and f.get("caption") and f.get("page")
                for f in tfigs
            )
            and "TABLE_TEXT_UNAVAILABLE" in (tres.get("limits") or [])
            and "FIGURES_UNAVAILABLE_NO_RENDERER" in (tres.get("limits") or [])
            and "TABLE_MISSING" not in {f.get("code") for f in (tres.get("failures") or [])}
            and all(v.get("table_mode") == "text_unavailable" and not v.get("asset") for v in t_visuals)
            and not list((twork / "assets").glob("*.png"))
            and (twork / "deck.pptx").exists()
        ),
    })
    return checks


def v0716_regressions_check(fixtures, out):
    """v0.7.16 回归：truthy 但无可用网格/带网格细分原因的复合表也必须输出 COMPLEX_TABLE_GRID_UNRELIABLE。"""
    import shutil as _shutil
    import pymupdf as _pymupdf
    base = out / "v0716_regressions"
    if base.exists():
        _shutil.rmtree(base)
    base.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    checks = []

    # 无渲染器隔离环境：PATH 仅保留 pdfinfo/pdftotext，PYTHONPATH 阻断 pypdf，并禁用 pymupdf
    text_bin = base / "text_only_bin"
    text_bin.mkdir(parents=True, exist_ok=True)
    for tool in ("pdftotext", "pdfinfo"):
        found = _shutil.which(tool)
        if found:
            target = text_bin / tool
            try:
                target.symlink_to(found)
            except OSError:
                _shutil.copy2(found, target)
    fake_py = base / "fake_py"
    fake_py.mkdir(parents=True, exist_ok=True)
    (fake_py / "pypdf.py").write_text('raise ImportError("pypdf blocked in selftest")\n', encoding="utf-8")
    env_text = dict(env)
    env_text["PAPER_TO_PPT_DISABLE_PYMUPDF"] = "1"
    env_text["PATH"] = str(text_bin)
    old_pp = env_text.get("PYTHONPATH")
    env_text["PYTHONPATH"] = str(fake_py) + ((os.pathsep + old_pp) if old_pp else "")

    # 运行期自造双层表头 + 缺格 + 空单元格 PDF：parse_table_grid 返回 truthy dict 且带三项细分原因
    complex_pdf = base / "truthy_grid_complex.pdf"
    cdoc = _pymupdf.open()
    cpage = cdoc.new_page(width=612, height=792)
    for x, y, txt, size in [
        (72, 42, "Introduction", 13),
        (72, 68, "This synthetic report contains a small observational cohort and no patient data.", 10),
        (72, 82, "The study compared two treatment cohorts over a two year follow up interval.", 10),
        (72, 96, "The primary aim was to demonstrate a complex table layout for tests.", 10),
        (72, 121, "Methods", 13),
        (72, 146, "Participants were assigned to cohort Alpha or Beta and assessed at baseline.", 10),
        (72, 160, "Summary measurements were recorded as means and changes from baseline values.", 10),
        (72, 174, "All numbers are synthetic and generated deterministically.", 10),
        (72, 199, "Results", 13),
        (72, 224, "This synthetic study evaluated 25 participants across two treatment cohorts.", 10),
        (72, 238, "The following grid summarizes merged-cell outcomes and follow-up measurements.", 10),
        (72, 262, "Table 1. Complex merged-cell cohort summary", 10),
        (76, 282, "Cohort", 9), (226, 282, "Baseline", 9), (346, 282, "Followup", 9), (466, 282, "Change", 9),
        (76, 302, "Group", 9), (226, 302, "Mean", 9), (346, 302, "Mean", 9), (466, 302, "Delta", 9),
        (76, 322, "Alpha", 9), (226, 322, "12.5", 9), (346, 322, "9.4", 9), (466, 322, "-3.1", 9),
        (76, 342, "Beta", 9), (346, 342, "11.2", 9), (466, 342, "+1.8", 9),
        (76, 362, "Gamma", 9), (226, 362, "8.7", 9), (346, 362, "7.9", 9), (466, 362, "-0.8", 9),
        (72, 425, "Discussion", 13),
        (72, 450, "The table above uses two header levels and one intentionally blank cell.", 10),
        (72, 464, "These synthetic values should not be interpreted as experimental evidence.", 10),
        (72, 478, "The layout is intentionally compact so table grid parsing cannot be trusted.", 10),
    ]:
        cpage.insert_text((x, y), txt, fontsize=size)
    cdoc.save(str(complex_pdf))
    cdoc.close()
    cdir = base / "complex_case"
    cdir.mkdir(parents=True, exist_ok=True)
    _shutil.copy2(fixtures / "template.pptx", cdir / "tpl.pptx")
    _shutil.copy2(complex_pdf, cdir / "complex.pdf")
    ccase_path = cdir / "case.json"
    ccase_path.write_text(json.dumps({
        "case_id": "v0716_truthy_grid_complex",
        "paper": "complex.pdf",
        "template": "tpl.pptx",
        "deck": {"max_pages": 5, "min_evidence_pages": 1},
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    cwork = base / "complex_text_only_work"
    proc_c = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "run_pipeline.py"), "--case", str(ccase_path),
         "--work", str(cwork), "--skip-pdf"],
        capture_output=True, text=True, encoding="utf-8", env=env_text,
    )
    cres = common.read_json(cwork / "result.json") if (cwork / "result.json").exists() else {}
    cidx = common.read_json(cwork / "paper_index.json") if (cwork / "paper_index.json").exists() else {}
    ctabs = cidx.get("tables") or []
    ctab = ctabs[0] if len(ctabs) == 1 else {}
    creasons = list(ctab.get("unsupported_reasons") or [])
    cdetail = list(ctab.get("unsupported_reasons_detail") or [])
    c_limits = cres.get("limits") or []
    ci_limits = cidx.get("limits") or []
    c_codes = {f.get("code") for f in (cres.get("failures") or [])}
    cplan = common.read_json(cwork / "page_plan.json") if (cwork / "page_plan.json").exists() else {}
    c_visuals = [
        v for pg in (cplan.get("pages") or []) for v in (pg.get("visuals") or [])
        if v.get("kind") == "tab" or str(v.get("anchor_id") or "").startswith("tab:")
    ]
    checks.append({
        "check": "v0716:truthy_empty_grid_text_unavailable_exact_complex",
        "ok": bool(
            proc_c.returncode == 0
            and cres.get("status") == "ok"
            and not (cres.get("status_detail") or {}).get("blocking_codes")
            and len(ctabs) == 1
            and ctab.get("id") == "tab:1"
            and ctab.get("kind") == "table"
            and ctab.get("table_mode") == "text_unavailable"
            and ctab.get("asset_status") == "unavailable_no_renderer"
            and ctab.get("asset") is None
            and ctab.get("columns") == [] and ctab.get("rows") == []
            and ctab.get("caption") == "Table 1. Complex merged-cell cohort summary"
            and ctab.get("source_page") == 1
            and bool(ctab.get("context"))
            and creasons == ["COMPLEX_TABLE_GRID_UNRELIABLE"]
            and "ROW_CELL_COUNT_MISMATCH_OR_MERGED_CELL" in cdetail
            and "EMPTY_CELL_OR_MERGED_SPAN" in cdetail
            and "MULTI_LEVEL_HEADER" in cdetail
            and "TABLE_TEXT_UNAVAILABLE" in c_limits
            and "TABLE_TEXT_UNAVAILABLE:tab:1" in c_limits
            and "FIGURES_UNAVAILABLE_NO_RENDERER" in c_limits
            and "TABLE_TEXT_UNAVAILABLE" in ci_limits
            and "FIGURES_UNAVAILABLE_NO_RENDERER" in ci_limits
            and "TABLE_MISSING" not in c_codes
            and "TABLE_MISSING" not in c_limits
            and "TABLE_MISSING" not in ci_limits
            and "BLOCKING:TABLE_MISSING" not in c_limits
            and "BLOCKING:TABLE_MISSING" not in ci_limits
            and all(v.get("table_mode") == "text_unavailable" and not v.get("asset") for v in c_visuals)
            and not list((cwork / "assets").glob("table_*.png"))
            and (cwork / "deck.pptx").exists()
        ),
    })

    # 同一 truthy 网格在有渲染器时仍走 image_crop，并保留细分原因与 COMPLEX token
    rwork = base / "complex_render_work"
    proc_r = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "run_pipeline.py"), "--case", str(ccase_path),
         "--work", str(rwork), "--skip-pdf"],
        capture_output=True, text=True, encoding="utf-8", env=env,
    )
    rres = common.read_json(rwork / "result.json") if (rwork / "result.json").exists() else {}
    ridx = common.read_json(rwork / "paper_index.json") if (rwork / "paper_index.json").exists() else {}
    rtabs = ridx.get("tables") or []
    rtab = rtabs[0] if len(rtabs) == 1 else {}
    rreasons = list(rtab.get("unsupported_reasons") or [])
    rasset = rwork / str(rtab.get("asset") or "")
    checks.append({
        "check": "v0716:truthy_grid_image_crop_preserved",
        "ok": bool(
            proc_r.returncode == 0
            and rres.get("status") == "ok"
            and len(rtabs) == 1
            and rtab.get("kind") == "table"
            and rtab.get("table_mode") == "image_crop"
            and rtab.get("asset_status") == "ok"
            and rtab.get("asset") and rasset.exists() and rasset.stat().st_size > 0
            and rtab.get("asset_sha256")
            and "TABLE_CROP_AS_IMAGE" in (rres.get("limits") or [])
            and "TABLE_CROP_AS_IMAGE" in (ridx.get("limits") or [])
            and "COMPLEX_TABLE_GRID_UNRELIABLE" in rreasons
            and "ROW_CELL_COUNT_MISMATCH_OR_MERGED_CELL" in rreasons
            and "EMPTY_CELL_OR_MERGED_SPAN" in rreasons
            and "MULTI_LEVEL_HEADER" in rreasons
        ),
    })

    # 正常简单表（可用 rows/columns、无细分原因）保持 native_text，不误判为复杂表
    simple_pdf = base / "simple_native_table.pdf"
    sdoc = _pymupdf.open()
    spage = sdoc.new_page(width=612, height=792)
    for x, y, txt, size in [
        (72, 42, "Simple Table Report", 14),
        (72, 72, "Introduction", 13),
        (72, 96, "This synthetic report describes a straightforward experiment with complete observations.", 10),
        (72, 110, "The report contains a simple two column table whose cells are fully populated.", 10),
        (72, 124, "All numbers are synthetic and generated deterministically for testing purposes.", 10),
        (72, 150, "Methods", 13),
        (72, 174, "Participants were assigned to two groups and measured at the end of the study.", 10),
        (72, 188, "Measurements were recorded with consistent units and no missing entries.", 10),
        (72, 202, "The simple table below is suitable for native text grid extraction.", 10),
        (72, 228, "Results", 13),
        (72, 252, "The following simple table summarizes the measurement values for both groups.", 10),
        (72, 266, "Table 1. Simple measurements", 10),
        (76, 290, "Group", 9), (300, 290, "Value", 9),
        (76, 310, "Control", 9), (300, 310, "1.2", 9),
        (76, 330, "Treated", 9), (300, 330, "3.4", 9),
        (72, 370, "Discussion", 13),
        (72, 394, "The observed values are synthetic and are not experimental evidence.", 10),
        (72, 408, "The layout is simple and the table grid is parsed reliably by the native text path.", 10),
    ]:
        spage.insert_text((x, y), txt, fontsize=size)
    sdoc.save(str(simple_pdf))
    sdoc.close()
    sdir = base / "simple_case"
    sdir.mkdir(parents=True, exist_ok=True)
    _shutil.copy2(fixtures / "template.pptx", sdir / "tpl.pptx")
    _shutil.copy2(simple_pdf, sdir / "simple.pdf")
    scase_path = sdir / "case.json"
    scase_path.write_text(json.dumps({
        "case_id": "v0716_simple_native_table",
        "paper": "simple.pdf",
        "template": "tpl.pptx",
        "deck": {"max_pages": 5, "min_evidence_pages": 1},
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    nwork = base / "simple_native_work"
    proc_n = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "run_pipeline.py"), "--case", str(scase_path),
         "--work", str(nwork), "--skip-pdf"],
        capture_output=True, text=True, encoding="utf-8", env=env_text,
    )
    nres = common.read_json(nwork / "result.json") if (nwork / "result.json").exists() else {}
    nidx = common.read_json(nwork / "paper_index.json") if (nwork / "paper_index.json").exists() else {}
    ntabs = nidx.get("tables") or []
    ntab = ntabs[0] if len(ntabs) == 1 else {}
    checks.append({
        "check": "v0716:simple_native_table_not_misclassified",
        "ok": bool(
            proc_n.returncode == 0
            and nres.get("status") == "ok"
            and len(ntabs) == 1
            and ntab.get("kind") == "text_grid"
            and ntab.get("table_mode") == "native_text"
            and ntab.get("columns") == ["Group", "Value"]
            and ntab.get("rows") == [["Control", "1.2"], ["Treated", "3.4"]]
            and list(ntab.get("unsupported_reasons") or []) == []
            and "COMPLEX_TABLE_GRID_UNRELIABLE" not in list(ntab.get("unsupported_reasons") or [])
            and "TABLE_TEXT_UNAVAILABLE" not in (nres.get("limits") or [])
            and "TABLE_MISSING" not in {f.get("code") for f in (nres.get("failures") or [])}
        ),
    })
    return checks


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixtures", default="selftest/_fixtures")
    ap.add_argument("--out", default="selftest/_run/selftest")
    ap.add_argument("--repeat", type=int, default=3)
    ap.add_argument("--skip-pdf", action="store_true")
    ap.add_argument("--section", choices=["core", "boundary", "all"], default="all")
    ap.add_argument("--workers", type=int, default=3)
    args = ap.parse_args()

    fixtures = (ROOT / args.fixtures).resolve()
    out = (ROOT / args.out).resolve()
    if not (fixtures / "cases").exists():
        subprocess.run([sys.executable, str(ROOT / "selftest" / "make_fixtures.py"), "--out", str(fixtures)], check=True)

    checks = []
    report = {"fixtures": str(fixtures), "repeat": args.repeat, "cases": [], "edge": [], "env": {}}
    if args.section == "boundary":
        bchecks, bentries = boundary_checks(fixtures, out, args.repeat, args.workers, args.skip_pdf)
        report["boundary"] = bentries
        report["checks"] = bchecks
        report["passed"] = len([c for c in bchecks if c["ok"]])
        report["failed"] = len([c for c in bchecks if not c["ok"]])
        report["residual_failures"] = [c["check"] for c in bchecks if not c["ok"]]
        report["contract_violations"] = [c["check"] for c in bchecks if not c["ok"]]
        report["determinism"] = all(c["deterministic"] for c in bentries) if bentries else False
        report["ok"] = report["failed"] == 0
        write_json(out / "test_report.json", report)
        print(json.dumps({"passed": report["passed"], "failed": report["failed"], "determinism": report["determinism"]}, ensure_ascii=False))
        return 0 if report["ok"] else 1

    try:
        import pymupdf

        report["env"]["pdf_engine"] = "pymupdf %s" % pymupdf.__doc__.strip()
    except ImportError:
        report["env"]["pdf_engine"] = "missing"
    try:
        import pptx

        report["env"]["python_pptx"] = pptx.__version__
    except ImportError:
        report["env"]["python_pptx"] = "missing"

    def main_job(job):
        case_id, i = job
        work = out / case_id / ("run%d" % i)
        rc, summary, elapsed = run(fixtures / "cases" / ("%s.json" % case_id), work, None, args.skip_pdf)
        sha = snapshot_sha(work)
        result = common.read_json(work / "result.json") if (work / "result.json").exists() else {}
        pages = result.get("page_count", 0)
        return case_id, i, {
            "run": i,
            "rc": rc,
            "status": result.get("status"),
            "pages": pages,
            "slot_fill_rate": result.get("evidence", {}).get("slot_fill_rate"),
            "content_coverage": result.get("evidence", {}).get("content_coverage"),
            "pdf": common.is_generated(result.get("pdf_path")),
            "guard": summary.get("guard"),
            "snapshot_sha": sha,
            "seconds": elapsed,
        }

    main_jobs = [(case_id, i) for case_id in MAIN_CASES for i in range(1, args.repeat + 1)]
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
        done_main = list(ex.map(main_job, main_jobs))
    by_case = {}
    for case_id, i, item in done_main:
        by_case.setdefault(case_id, []).append(item)
    for case_id in MAIN_CASES:
        runs = sorted(by_case.get(case_id, []), key=lambda r: r["run"])
        entry = {"case_id": case_id, "runs": runs, "deterministic": False, "passed": False}
        shas = [r["snapshot_sha"] for r in runs if r["snapshot_sha"]]
        entry["deterministic"] = len(shas) == args.repeat and len(set(shas)) == 1
        entry["passed"] = (
            entry["deterministic"]
            and all(r["rc"] == 0 and r["guard"] and r["status"] == "ok" for r in runs)
            and all(r["pages"] > 0 for r in runs)
        )
        checks.append({"check": "main:%s" % case_id, "ok": entry["passed"]})
        report["cases"].append(entry)

    def edge_job(case_id):
        work = out / "edge" / case_id
        rc, summary, elapsed = run(fixtures / "cases" / ("%s.json" % case_id), work, None, args.skip_pdf)
        result = common.read_json(work / "result.json") if (work / "result.json").exists() else {}
        deviations = common.read_json(work / "deviations.json") if (work / "deviations.json").exists() else {"items": []}
        pdf_report = common.read_json(work / "pdf_report.json") if (work / "pdf_report.json").exists() else {}
        return case_id, work, rc, summary, elapsed, result, deviations, pdf_report

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
        done_edge = list(ex.map(edge_job, EDGE_CASES))
    for case_id, work, rc, summary, elapsed, result, deviations, pdf_report in done_edge:
        codes = {f.get("code") for f in result.get("failures", [])}
        dev_codes = {d.get("code") for d in deviations.get("items", [])}
        expect = {"case_id": case_id, "rc": rc, "status": result.get("status"), "pages": result.get("page_count"), "seconds": elapsed}

        if case_id == "edge_no_body_placeholder":
            expect["expectation"] = "缺正文占位符时用文本框替代并记录偏差"
            ok = result.get("status") in ("ok", "partial") and "BODY_PLACEHOLDER_MISSING" in dev_codes
        elif case_id == "edge_missing_font":
            fonts = pdf_report.get("fonts", [])
            expect["fonts"] = fonts
            expect["expectation"] = "模板字体缺失时不崩，导出件记录实际替换字体"
            if args.skip_pdf or not fonts:
                ok = result.get("status") in ("ok", "partial")
            else:
                ok = result.get("status") in ("ok", "partial") and not any("SourceHanSerif" in f for f in fonts)
        elif case_id == "edge_page_limit_4":
            expect["expectation"] = "页数上限 4 时页数不超限"
            ok = (result.get("page_count") or 99) <= 4 and result.get("status") in ("ok", "partial")
        else:
            expect["expectation"] = "加密 PDF 未提供密码时明确失败，不产出假 PPT，且契约必填字段非 null"
            required = (common.load_case(fixtures / "cases" / ("%s.json" % case_id)).get("output_contract") or {}).get("required_fields") or []
            null_fields = [f for f in required if result.get(f) is None]
            artifacts = result.get("artifacts") or {}
            dangling = [k for k, v in artifacts.items() if v is not None and not Path(str(v)).exists()]
            contract_ok = (
                result.get("status") == "failed"
                and not null_fields
                and result.get("pptx_path") == common.NOT_GENERATED
                and result.get("pdf_path") == common.NOT_GENERATED
                and result.get("pdf_page_count") == 0
                and result.get("page_count") == 0
                and result.get("page_count_source") == "none"
                and result.get("pages") == []
                and not dangling
                and any(str(x).startswith("no_deck_generated:") for x in (result.get("limits") or []))
                and not (work / "deck.pptx").exists()
                and not (work / "deck.pdf").exists()
            )
            expect["contract"] = {
                "required_total": len(required),
                "null_fields": null_fields,
                "dangling_artifacts": dangling,
                "pptx_path": result.get("pptx_path"),
                "pdf_path": result.get("pdf_path"),
                "pdf_page_count": result.get("pdf_page_count"),
                "page_count_source": result.get("page_count_source"),
            }
            ok = contract_ok and "PDF_ENCRYPTED" in codes and summary.get("guard") is True
        expect["ok"] = bool(ok)
        checks.append({"check": "edge:%s" % case_id, "ok": bool(ok)})
        report["edge"].append(expect)

    report["checks"] = checks
    insuff = insufficient_case_check(fixtures, out)
    report["insufficient_case"] = insuff
    checks.append({"check": "edge:short_3p_material_limited", "ok": all(insuff["checks"].values())})
    page_check = page_count_checks(fixtures, out)
    checks.append(page_check)
    report["page_count_case"] = page_check
    status_checks = page_status_semantics_check(fixtures, out)
    checks.extend(status_checks)
    report["page_status_cases"] = status_checks
    typo_check = import_typography_check(fixtures, out)
    checks.append(typo_check)
    report["typography_case"] = typo_check
    report["capabilities"] = capability_checks(fixtures, out)
    checks.extend(report["capabilities"])
    new_checks = v0713_regressions_check(fixtures, out)
    report["v0713_regressions"] = new_checks
    checks.extend(new_checks)
    new_checks_14 = v0714_regressions_check(fixtures, out)
    report["v0714_regressions"] = new_checks_14
    checks.extend(new_checks_14)
    new_checks_15 = v0715_regressions_check(fixtures, out)
    report["v0715_regressions"] = new_checks_15
    checks.extend(new_checks_15)
    new_checks_16 = v0716_regressions_check(fixtures, out)
    report["v0716_regressions"] = new_checks_16
    checks.extend(new_checks_16)
    boundary_det = True
    if args.section in ("boundary", "all"):
        bchecks, bentries = boundary_checks(fixtures, out, args.repeat, args.workers, args.skip_pdf)
        checks.extend(bchecks)
        report["boundary"] = bentries
        boundary_det = all(c["deterministic"] for c in bentries) if bentries else False
    report["passed"] = len([c for c in checks if c["ok"]])
    report["failed"] = len([c for c in checks if not c["ok"]])
    report["residual_failures"] = [c["check"] for c in checks if not c["ok"]]
    report["contract_violations"] = [c["check"] for c in checks if not c["ok"]]
    report["determinism"] = (all(c["deterministic"] for c in report["cases"]) if report["cases"] else True) and boundary_det
    report["ok"] = report["failed"] == 0
    write_json(out / "test_report.json", report)
    print(json.dumps({"passed": report["passed"], "failed": report["failed"], "determinism": report["determinism"]}, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())