"""独立断言入口：不 import 包内生成器，独立核对 evidence_map 覆盖率、数字/图号一致性、备注不抄正文。

用法：
    python3 selftest/independent_assertions.py --fixtures selftest/_fixtures --out selftest/_run/independent
输出：
    <out>/independent_assertions.json，逐项记录 pass/fail、输入路径与耗时。
依赖：标准库 + python-pptx + pymupdf；流水线仅通过 subprocess 调用。
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CASES = ["case_exp_12p", "boundary_4x3", "boundary_english", "boundary_long_bullet"]
SENTINELS = {"", "not_generated", "none", None}


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8")) if Path(path).exists() else {}


def norm_text(text):
    return re.sub(r"[\s，。；：、,.;:!?！？（）()\[\]【】\"'“”‘’·\-—_/]+", "", text or "").lower()


def ngrams(text, n=12):
    t = norm_text(text)
    return {t[i : i + n] for i in range(max(0, len(t) - n + 1))}


def independent_check_run(case_id, work):
    """返回本运行目录内的三类独立断言（不调用 scripts/ 任何模块）。"""
    paths = {
        "work": str(work),
        "result": str(work / "result.json"),
        "paper_index": str(work / "paper_index.json"),
        "page_plan": str(work / "page_plan.json"),
        "evidence_map": str(work / "evidence_map.json"),
        "pptx": str(work / "deck.pptx"),
        "pdf": str(work / "deck.pdf"),
    }
    result = load_json(work / "result.json")
    index = load_json(work / "paper_index.json")
    plan = load_json(work / "page_plan.json")
    emap = load_json(work / "evidence_map.json")
    assertions = []

    def add(cat, name, ok, inputs, detail=None):
        assertions.append(
            {
                "id": "%s:%s" % (case_id, name),
                "category": cat,
                "case_id": case_id,
                "pass": bool(ok),
                "inputs": inputs,
                "detail": detail or {},
            }
        )

    # 0) 所有产物路径必须指向当前运行目录且存在，不沿用旧证据
    anchors = index.get("anchors", {}) or {}
    path_problems = []
    current = work.resolve()
    for key, val in (result.get("artifacts") or {}).items():
        if val in SENTINELS:
            continue
        p = Path(str(val))
        rp = p.resolve() if p.is_absolute() else (work / p).resolve()
        if not rp.is_relative_to(current) or not rp.exists():
            path_problems.append({"key": key, "path": str(val)})
    for key in ("pptx_path", "pdf_path", "preview_path"):
        val = result.get(key)
        if val in SENTINELS:
            continue
        p = Path(str(val))
        rp = p.resolve() if p.is_absolute() else (work / p).resolve()
        if not rp.is_relative_to(current) or not rp.exists():
            path_problems.append({"key": key, "path": str(val)})
    for key in ("paper_index", "page_plan", "evidence_map"):
        if not Path(paths[key]).exists():
            path_problems.append({"key": key, "path": paths[key]})
    p2_issues = []
    for pg in plan.get("pages", []) or []:
        for field in ("title", "claim"):
            val = str(pg.get(field) or "").rstrip()
            if val.endswith(("，", ",", "；", ";", "：", ":", "、")):
                p2_issues.append({"page": pg.get("index"), "field": field, "value": val})
        seen_bullets = set()
        for b in pg.get("bullets") or []:
            key = re.sub(r"\s+", "", str(b or "")).lower()
            if key in seen_bullets:
                p2_issues.append({"page": pg.get("index"), "duplicate_bullet": b})
            seen_bullets.add(key)
    cover_gap_pdf = None
    cover_gap_pptx = None
    try:
        from pptx import Presentation

        prs = Presentation(str(work / "deck.pptx"))
        if prs.slides:
            slide = prs.slides[0]
            tsh = next((sh for sh in slide.shapes if sh.name in ("Title 1", "Title 2", "T_title", "T_title_fallback")), None)
            ssh = next((sh for sh in slide.shapes if sh.name in ("Subtitle 2", "T_sub_fallback")), None)
            if tsh is not None and ssh is not None:
                cover_gap_pptx = round((ssh.top - (tsh.top + tsh.height)) / 12700.0, 1)
                if cover_gap_pptx < 8.0:
                    p2_issues.append({"cover_title_subtitle_gap_pt": cover_gap_pptx})
            else:
                p2_issues.append({"cover_shapes_missing": True})
    except Exception as exc:
        p2_issues.append({"pptx_inspect_error": str(exc)[:120]})
    try:
        import pymupdf

        pdf_path = work / "deck.pdf"
        if pdf_path.exists():
            with pymupdf.open(str(pdf_path)) as doc:
                spans = []
                for block in doc[0].get_text("dict")["blocks"]:
                    if block.get("type") != 0:
                        continue
                    for line in block.get("lines", []):
                        spans.extend(line.get("spans", []))
                sizes = [float(s.get("size", 0)) for s in spans]
                if sizes:
                    max_size = max(sizes)
                    title_spans = [s for s in spans if float(s.get("size", 0)) >= max_size - 0.1]
                    title_bottom = max(float(s["bbox"][3]) for s in title_spans)
                    rest = [s for s in spans if float(s["bbox"][1]) > title_bottom - 0.5 and float(s.get("size", 0)) < max_size - 1.0]
                    if rest:
                        sub_top = min(float(s["bbox"][1]) for s in rest)
                        cover_gap_pdf = round(sub_top - title_bottom, 1)
                        if cover_gap_pdf < 12.0:
                            p2_issues.append({"cover_title_pdf_subtitle_gap_pt": cover_gap_pdf})
    except Exception as exc:
        p2_issues.append({"pdf_inspect_error": str(exc)[:120]})
    add(
        "current_run_paths",
        "current_run_paths",
        not path_problems and not p2_issues,
        list(paths.values()),
        {
            "problems": path_problems,
            "p2_issues": p2_issues,
            "cover_title_subtitle_gap_pptx_pt": cover_gap_pptx,
            "cover_title_pdf_next_text_gap_pt": cover_gap_pdf,
        },
    )

    # 1) evidence_map 覆盖率独立核对
    em_pages = emap.get("pages", []) or []
    plan_pages = plan.get("pages", []) or []
    missing_anchor_ids = []
    empty_pages = []
    low_pages = []
    quote_page_bad = []
    for pg in em_pages:
        pid = pg.get("index")
        ev = pg.get("evidence") or []
        if pg.get("role") != "cover" and (pg.get("coverage") is None or pg.get("coverage", 0) < 0.9):
            low_pages.append({"page": pid, "coverage": pg.get("coverage")})
        if pg.get("role") != "cover" and not ev:
            empty_pages.append(pid)
        for item in ev:
            aid = item.get("anchor_id")
            if aid not in anchors:
                missing_anchor_ids.append({"page": pid, "anchor_id": aid})
            src_page = item.get("paper_page")
            if pg.get("role") != "cover" and not isinstance(src_page, int):
                quote_page_bad.append({"page": pid, "anchor_id": aid, "paper_page": src_page})
    global_em = emap.get("global") or {}
    em_ok = (
        len(em_pages) == result.get("page_count") == len(plan_pages)
        and not missing_anchor_ids
        and not empty_pages
        and not low_pages
        and not quote_page_bad
        and not (global_em.get("missing_anchors") or [])
        and not (global_em.get("unbound_pages") or [])
        and (global_em.get("coverage") if global_em.get("coverage") is not None else 0) >= 0.9
        and (result.get("evidence") or {}).get("slot_fill_rate") == 1.0
        and (result.get("evidence") or {}).get("content_coverage", 0) >= 0.9
    )
    add(
        "evidence_map_coverage",
        "evidence_map_coverage",
        em_ok,
        [paths["evidence_map"], paths["page_plan"], paths["paper_index"], paths["result"]],
        {
            "pages": len(em_pages),
            "global_coverage": global_em.get("coverage"),
            "missing_anchor_ids": missing_anchor_ids,
            "empty_pages": empty_pages,
            "low_pages": low_pages,
            "quote_page_bad": quote_page_bad,
            "slot_fill_rate": (result.get("evidence") or {}).get("slot_fill_rate"),
            "content_coverage": (result.get("evidence") or {}).get("content_coverage"),
        },
    )

    # 2) 数字/图号一致性独立核对
    anchor_texts = "\n".join(str(v.get("text", "")) for v in anchors.values())
    num_re = re.compile(r"\d+(?:\.\d+)?%?")
    tokens = []
    for pg in plan_pages:
        if pg.get("role") == "cover":
            continue
        blob = " ".join([pg.get("title") or "", pg.get("claim") or ""] + list(pg.get("bullets") or []))
        for m in num_re.finditer(blob):
            tok = m.group(0)
            if tok not in tokens:
                tokens.append(tok)
    missing_tokens = [t for t in tokens if t not in anchor_texts]
    num_check = result.get("number_check") or {}
    fig_items = (result.get("figure_refs") or {}).get("items") or []
    unresolved_refs = []
    for item in fig_items:
        aid = item.get("target_anchor")
        if not item.get("resolved") or (aid and aid not in anchors) or (not aid):
            unresolved_refs.append(item)
    index_figs = index.get("figures", []) or []
    index_tabs = index.get("tables", []) or []
    index_eqs = index.get("equations", []) or []
    index_nums = (
        {("fig", str(x.get("number"))) for x in index_figs}
        | {("tab", str(x.get("number"))) for x in index_tabs}
        | {("eq", str(x.get("number"))) for x in index_eqs}
    )
    ref_num_bad = []
    for item in fig_items:
        if (str(item.get("kind")), str(item.get("number"))) not in index_nums:
            ref_num_bad.append({"kind": item.get("kind"), "number": item.get("number"), "page": item.get("page")})
    fig_audit = result.get("figure_ref_audit") or {}
    fig_audit_ok = (
        fig_audit.get("numbering_ok") is True
        and not (fig_audit.get("caption_number_mismatches") or [])
        and not (fig_audit.get("number_duplicates") or [])
        and fig_audit.get("asset_refs_resolved") == fig_audit.get("asset_refs_total")
        and fig_audit.get("figure_refs_resolved") == fig_audit.get("figure_refs_total")
        and fig_audit.get("table_refs_resolved") == fig_audit.get("table_refs_total")
    )
    index_caption_bad = []
    for item in index_figs + index_tabs:
        cap = str(item.get("caption") or "")
        num = str(item.get("number") or "")
        if num and not re.search(r"(?:图|表|Figure|Fig\.?|Table)\s*%s(?:\D|$)" % re.escape(num), cap, re.I):
            index_caption_bad.append({"number": num, "caption": cap})
    num_ok = (
        bool(num_check.get("pass"))
        and not (num_check.get("missing_numbers") or [])
        and num_check.get("numbers_total") == num_check.get("numbers_verbatim")
        and not (num_check.get("caption_number_mismatches") or [])
        and bool(num_check.get("asset_numbering_ok"))
        and not missing_tokens
        and not unresolved_refs
        and not ref_num_bad
        and not index_caption_bad
        and bool(fig_items)
        and fig_audit_ok
    )
    add(
        "number_figure_consistency",
        "number_figure_consistency",
        num_ok,
        [paths["result"], paths["paper_index"], paths["page_plan"]],
        {
            "number_pass": num_check.get("pass"),
            "numbers_total": num_check.get("numbers_total"),
            "numbers_verbatim": num_check.get("numbers_verbatim"),
            "missing_numbers": num_check.get("missing_numbers"),
            "caption_number_mismatches": num_check.get("caption_number_mismatches"),
            "plan_tokens": tokens,
            "missing_tokens_in_anchors": missing_tokens,
            "figure_refs_total": len(fig_items),
            "index_figures": len(index_figs),
            "index_tables": len(index_tabs),
            "ref_num_bad": ref_num_bad,
            "figure_ref_audit_ok": fig_audit_ok,
            "figure_ref_audit": fig_audit,
            "unresolved_refs": unresolved_refs,
            "index_caption_bad": index_caption_bad,
        },
    )

    # 3) 备注不抄正文：直接读当前 pptx 的 notes 与 slide 文本做 12-gram 独立比对
    notes_bad = []
    notes_rows = []
    try:
        from pptx import Presentation

        prs = Presentation(str(work / "deck.pptx"))
        for i, slide in enumerate(prs.slides, start=1):
            body_parts = []
            for sh in slide.shapes:
                if getattr(sh, "has_text_frame", False) and sh.has_text_frame:
                    body_parts.append(sh.text_frame.text or "")
            body = "\n".join(body_parts)
            notes = ""
            if getattr(slide, "has_notes_slide", False):
                notes = slide.notes_slide.notes_text_frame.text or ""
            overlap = len(ngrams(notes, 12) & ngrams(body, 12))
            notes_rows.append({"page": i, "notes_chars": len(notes), "overlap_ngrams": overlap, "notes_present": bool(notes.strip())})
            if not notes.strip() or overlap > 0:
                notes_bad.append({"page": i, "notes_present": bool(notes.strip()), "overlap_ngrams": overlap})
        pptx_pages = len(prs.slides)
    except Exception as exc:
        pptx_pages = 0
        notes_bad.append({"exception": str(exc)})
    notes_audit = result.get("notes_audit") or {}
    notes_ok = (
        bool(notes_audit.get("pass"))
        and notes_audit.get("duplicate_count") == 0
        and not notes_bad
        and pptx_pages == result.get("page_count")
    )
    add(
        "notes_not_copy_body",
        "notes_not_copy_body",
        notes_ok,
        [paths["pptx"], paths["result"]],
        {
            "pptx_pages": pptx_pages,
            "notes_audit_pass": notes_audit.get("pass"),
            "duplicate_count": notes_audit.get("duplicate_count"),
            "bad_pages": notes_bad,
            "rows": notes_rows,
        },
    )
    return assertions, {
        "case_id": case_id,
        "work": str(work),
        "status": result.get("status"),
        "failures": [f.get("code") for f in result.get("failures", [])],
        "pages": result.get("page_count"),
        "pdf_page_count": result.get("pdf_page_count"),
        "result": result,
        "plan": plan,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixtures", default="selftest/_fixtures")
    ap.add_argument("--out", default="selftest/_run/independent")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    started = time.time()
    fixtures = (ROOT / args.fixtures).resolve() if not Path(args.fixtures).is_absolute() else Path(args.fixtures).resolve()
    out = (ROOT / args.out).resolve() if not Path(args.out).is_absolute() else Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    if not (fixtures / "cases").exists():
        subprocess.run([sys.executable, str(ROOT / "selftest" / "make_fixtures.py"), "--out", str(fixtures)], check=True)
    jobs = []
    for cid in CASES:
        work = out / cid
        if work.exists():
            shutil.rmtree(work)
        work.mkdir(parents=True, exist_ok=True)
        jobs.append((cid, fixtures / "cases" / ("%s.json" % cid), work))

    def run_job(job):
        cid, case_path, work = job
        t0 = time.time()
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "run_pipeline.py"), "--case", str(case_path), "--work", str(work)],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        return cid, work, proc.returncode, round(time.time() - t0, 1), (proc.stdout or "").strip().splitlines()[-1:], proc.stderr[-300:]

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as ex:
        run_info = list(ex.map(run_job, jobs))
    assertions = []
    summaries = {}
    for cid, work, rc, sec, stdout_tail, stderr_tail in run_info:
        asserts, summary = independent_check_run(cid, work)
        assertions.extend(asserts)
        summary["rc"] = rc
        summary["seconds"] = sec
        summary["stdout_tail"] = stdout_tail
        summary["stderr_tail"] = stderr_tail
        summaries[cid] = summary

    # 针对边界案例的独立契约断言
    r4 = summaries.get("boundary_4x3", {}).get("result", {})
    size = r4.get("slide_size") or [0, 0]
    ratio = round(size[0] / size[1], 4) if len(size) == 2 and size[1] else 0
    anchors4 = {a for pg in r4.get("pages", []) for a in (pg.get("anchors") or [])}
    assertions.append(
        {
            "id": "boundary_4x3:slide_ratio_and_anchors",
            "category": "boundary_contract",
            "case_id": "boundary_4x3",
            "pass": bool(r4.get("status") == "ok" and r4.get("failures") == [] and abs(ratio - 4 / 3) < 0.02 and {"eq:1", "fig:1", "tab:1"} <= anchors4),
            "inputs": [str(out / "boundary_4x3" / x) for x in ("result.json", "paper_index.json", "page_plan.json")],
            "detail": {"slide_size": size, "ratio": ratio, "anchors": sorted(anchors4), "failures": r4.get("failures")},
        }
    )
    reng = summaries.get("boundary_english", {}).get("result", {})
    try:
        import pymupdf

        pdf_path = out / "boundary_english" / "deck.pdf"
        cjk = len([c for c in "".join(p.get_text() for p in pymupdf.open(str(pdf_path))) if "\u4e00" <= c <= "\u9fff"]) if pdf_path.exists() else -1
    except Exception:
        cjk = -1
    assertions.append(
        {
            "id": "boundary_english:english_only_no_cjk",
            "category": "boundary_contract",
            "case_id": "boundary_english",
            "pass": bool(reng.get("status") == "ok" and reng.get("failures") == [] and cjk == 0),
            "inputs": [str(out / "boundary_english" / "deck.pdf"), str(out / "boundary_english" / "result.json")],
            "detail": {"pdf_cjk_chars": cjk, "failures": reng.get("failures")},
        }
    )
    rl = summaries.get("boundary_long_bullet", {}).get("result", {})
    plan_l = summaries.get("boundary_long_bullet", {}).get("plan", {})
    tokens = ["0.63", "12.450", "96.4%", "92.3%", "91.8%", "89.7%", "2.5%"]
    pptx_text = []
    split_pages = []
    try:
        from pptx import Presentation

        prs = Presentation(str(out / "boundary_long_bullet" / "deck.pptx"))
        for i, slide in enumerate(prs.slides, start=1):
            for sh in slide.shapes:
                if getattr(sh, "has_text_frame", False) and sh.has_text_frame:
                    pptx_text.append(sh.text_frame.text or "")
        build = load_json(out / "boundary_long_bullet" / "build_report.json")
        split_pages = [pg.get("index") for pg in build.get("pages", []) if pg.get("bullet_split")]
        dev_codes = sorted({d for pg in build.get("pages", []) for d in (pg.get("deviations") or [])})
    except Exception:
        dev_codes = []
    joined = "\n".join(pptx_text)
    missing_tokens = [t for t in tokens if t not in joined]
    bad_dev = [c for c in dev_codes if "CLAMP" in c or "TRUNC" in c]
    assertions.append(
        {
            "id": "boundary_long_bullet:bullet_split_keeps_tokens",
            "category": "boundary_contract",
            "case_id": "boundary_long_bullet",
            "pass": bool(rl.get("status") == "ok" and rl.get("failures") == [] and split_pages and "BULLET_SPLIT" in dev_codes and not missing_tokens and not bad_dev),
            "inputs": [str(out / "boundary_long_bullet" / x) for x in ("deck.pptx", "build_report.json", "result.json")],
            "detail": {"split_pages": split_pages, "deviations": dev_codes, "missing_tokens": missing_tokens, "bad_deviations": bad_dev},
        }
    )

    passed = len([a for a in assertions if a["pass"]])
    failed = len([a for a in assertions if not a["pass"]])
    elapsed = round(time.time() - started, 2)
    report = {
        "script": "selftest/independent_assertions.py",
        "imports_generator": False,
        "inputs": {"fixtures": str(fixtures), "out": str(out)},
        "assertions": assertions,
        "passed": passed,
        "failed": failed,
        "ok": failed == 0,
        "elapsed_seconds": elapsed,
        "cases": summaries,
    }
    (out / "independent_assertions.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    for a in assertions:
        print("%s %s inputs=%s" % ("PASS" if a["pass"] else "FAIL", a["id"], ",".join(a["inputs"])))
    print(json.dumps({"passed": passed, "failed": failed, "ok": failed == 0, "elapsed_seconds": elapsed}, ensure_ascii=False))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
