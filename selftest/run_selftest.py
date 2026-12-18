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
import shutil
import subprocess
import sys
import time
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

    work = base / "conflict"
    rc, _, _ = run(fixtures / "cases" / "case_conflict.json", work, None, True)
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
    rc_rate, _, _ = run(fixtures / "cases" / "case_conflict_rate.json", work_rate, None, True)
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
    cmd = [sys.executable, str(ROOT / "scripts" / "run_pipeline.py"), "--case", str(fixtures / "cases" / "case_exp_12p.json"), "--work", str(work)]
    env = dict(**__import__("os").environ)
    env["DECK_FONT_BLOCK"] = "Microsoft YaHei"
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", env=env)
    result = common.read_json(work / "result.json") if (work / "result.json").exists() else {}
    typo = result.get("typography", {})
    overflow = result.get("overflow", {})
    ok = (
        proc.returncode == 0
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
    run(fixtures / "cases" / "case_exp_merge.json", work, None, True)
    plan = common.read_json(work / "page_plan.json") if (work / "page_plan.json").exists() else {"pages": []}
    merged = [p["index"] for p in plan.get("pages", []) if p.get("merged_from")]
    items.append({"check": "capability:merged_page", "ok": bool(merged), "detail": {"merged_pages": merged}})

    target8 = base / "target8"
    run(fixtures / "cases" / "case_exp_8p.json", target8, None, True)
    short = common.read_json(target8 / "result.json") if (target8 / "result.json").exists() else {}
    long_work = base / "long"
    run(fixtures / "cases" / "case_long_12p.json", long_work, None, True)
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
    for tag, block in (("default", None), ("simhei", "Microsoft YaHei"), ("nocjk", "Microsoft YaHei,Noto Sans CJK SC,Source Han Sans SC,WenQuanYi Zen Hei,SimHei,SimSun,Arial Unicode MS,PingFang SC")):
        w = base / ("lock_" + tag)
        env = dict(**__import__("os").environ)
        if block:
            env["DECK_FONT_BLOCK"] = block
        subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "run_pipeline.py"), "--case", str(fixtures / "cases" / "case_exp_8p.json"), "--work", str(w)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            env=env,
        )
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
    run(fixtures / "cases" / "case_long_8p.json", w, None, True)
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
    # 不允许 null（平台按缺失处理）。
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
    """独立 3 页短材料夹具：对齐官方 short_3p 行为，生成 2 页稿与 2 页 PDF，status=ok。"""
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
    return {"case": "short_3p_material_limited", "checks": checks, "summary": result.get("status"), "stderr": ""}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixtures", default="selftest/_fixtures")
    ap.add_argument("--out", default="selftest/_run/selftest")
    ap.add_argument("--repeat", type=int, default=3)
    ap.add_argument("--skip-pdf", action="store_true")
    args = ap.parse_args()

    fixtures = (ROOT / args.fixtures).resolve()
    out = (ROOT / args.out).resolve()
    if not (fixtures / "cases").exists():
        subprocess.run([sys.executable, str(ROOT / "selftest" / "make_fixtures.py"), "--out", str(fixtures)], check=True)

    checks = []
    report = {"fixtures": str(fixtures), "repeat": args.repeat, "cases": [], "edge": [], "env": {}}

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

    for case_id in MAIN_CASES:
        entry = {"case_id": case_id, "runs": [], "deterministic": False, "passed": False}
        shas = []
        for i in range(1, args.repeat + 1):
            work = out / case_id / ("run%d" % i)
            rc, summary, elapsed = run(fixtures / "cases" / ("%s.json" % case_id), work, None, args.skip_pdf)
            sha = snapshot_sha(work)
            result = common.read_json(work / "result.json") if (work / "result.json").exists() else {}
            pages = result.get("page_count", 0)
            entry["runs"].append(
                {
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
            )
            if sha:
                shas.append(sha)
        entry["deterministic"] = len(shas) == args.repeat and len(set(shas)) == 1
        entry["passed"] = (
            entry["deterministic"]
            and all(r["rc"] == 0 and r["guard"] and r["status"] == "ok" for r in entry["runs"])
            and all(r["pages"] > 0 for r in entry["runs"])
        )
        checks.append({"check": "main:%s" % case_id, "ok": entry["passed"]})
        report["cases"].append(entry)

    for case_id in EDGE_CASES:
        work = out / "edge" / case_id
        rc, summary, elapsed = run(fixtures / "cases" / ("%s.json" % case_id), work, None, args.skip_pdf)
        result = common.read_json(work / "result.json") if (work / "result.json").exists() else {}
        deviations = common.read_json(work / "deviations.json") if (work / "deviations.json").exists() else {"items": []}
        pdf_report = common.read_json(work / "pdf_report.json") if (work / "pdf_report.json").exists() else {}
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
    report["passed"] = len([c for c in checks if c["ok"]])
    report["failed"] = len([c for c in checks if not c["ok"]])
    report["determinism"] = all(c["deterministic"] for c in report["cases"]) if report["cases"] else False
    report["ok"] = report["failed"] == 0
    write_json(out / "test_report.json", report)
    print(json.dumps({"passed": report["passed"], "failed": report["failed"], "determinism": report["determinism"]}, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())