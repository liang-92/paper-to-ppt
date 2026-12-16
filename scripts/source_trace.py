"""内容溯源与逐字保真检查。

每页输出三类证据：
1. 标题、要点、图分别来自哪个锚点/图号/论文页；
2. 页面数字是否在绑定锚点原文里逐字出现（含单位）；
3. 正文图号引用能否回指到具体 figure 锚点。

用法：
    python scripts/source_trace.py --work work
输出：
    work/source_trace.json、work/source_trace.md
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common
from common import find_numbers, citation_numbers, norm_space, write_json

FIG_REF = re.compile(r"(?:如|见|参见)?\s*图\s*(\d+)")


def _text(value):
    return norm_space(str(value or ""))


def _anchor(index, aid):
    return (index.get("anchors") or {}).get(aid, {})


def _anchor_text(index, aid):
    a = _anchor(index, aid)
    return _text(a.get("text") or a.get("context") or "")


def _page_anchor_ids(page):
    return [a for a in page.get("anchor_ids", []) if a]


def _first_anchor(index, page):
    for aid in _page_anchor_ids(page):
        a = _anchor(index, aid)
        if a:
            return aid, a
    return None, {}


def _locate(text, index, page, fallback=True):
    """返回 (anchor_id, status, quote)。先逐字，再压缩前缀，最后退回页首锚点。"""
    text = _text(text)
    if not text:
        return None, "empty", ""
    for aid in _page_anchor_ids(page):
        src = _anchor_text(index, aid)
        if text in src:
            return aid, "verbatim", text
    if "…" in text:
        prefix = text.split("…", 1)[0].strip()
        if len(prefix) >= 12:
            for aid in _page_anchor_ids(page):
                src = _anchor_text(index, aid)
                if prefix in src:
                    return aid, "compressed", text
    if not fallback:
        return None, "unmapped", ""
    aid, a = _first_anchor(index, page)
    if aid:
        return aid, "derived_from_anchor", _text(a.get("text") or a.get("context") or "")[:120]
    return None, "unmapped", ""


def _figure_anchor(index, fid):
    for f in index.get("figures", []):
        if f.get("id") == fid:
            return f
    return {}


def _page_numbers(text, index, page, citations):
    items = []
    for num in find_numbers(text):
        raw = _text(num.get("raw"))
        key = num.get("key")
        if not raw:
            continue
        anchor_id, anchor = None, {}
        for aid in _page_anchor_ids(page):
            src = _anchor_text(index, aid)
            if raw in src:
                anchor_id, anchor = aid, _anchor(index, aid)
                break
        if not anchor_id:
            for aid in _page_anchor_ids(page):
                src = _anchor_text(index, aid)
                if key and key in {n.get("key") for n in find_numbers(src)}:
                    anchor_id, anchor = aid, _anchor(index, aid)
                    break
        status = "verbatim" if anchor_id and raw in _anchor_text(index, anchor_id) else ("unit_mismatch" if anchor_id else "missing")
        items.append({
            "raw": raw,
            "number": num.get("value"),
            "unit": num.get("unit"),
            "anchor_id": anchor_id,
            "paper_page": anchor.get("page"),
            "status": status,
            "is_citation": bool(key in citations),
        })
    return items


def build(index, plan, emap=None, table_report=None):
    citations = citation_numbers(index)
    figures = {f.get("number"): f for f in index.get("figures", []) if f.get("number") is not None}
    tab_checks = {c.get("page"): c for c in (table_report or {}).get("tab_page_checks", []) or []}
    pages = []
    all_numbers = []
    all_bullets = []
    all_figs = []
    section_refs = []
    for sec in index.get("sections", []):
        for m in FIG_REF.finditer(_text(sec.get("text", ""))):
            section_refs.append({
                "number": m.group(1),
                "source_section": sec.get("id"),
                "source_section_title": sec.get("title"),
                "source_page": sec.get("page"),
                "ref_text": _text(sec.get("text", ""))[max(0, m.start() - 36):m.end() + 36],
                "target_anchor": "fig:%s" % m.group(1),
                "deck_pages": [],
                "resolved": False,
            })
    for page in plan.get("pages", []):
        pid = page.get("index")
        title = _text(page.get("title"))
        claim = _text(page.get("claim"))
        title_aid, title_status, title_quote = _locate(title, index, page)
        claim_aid, claim_status, claim_quote = _locate(claim, index, page)
        bullets = []
        for b in page.get("bullets", []):
            text = _text(b)
            aid, status, quote = _locate(text, index, page, fallback=False)
            if status == "unmapped" and page.get("role") == "cover":
                status = "audience_context"
            a = _anchor(index, aid)
            bullets.append({
                "text": text,
                "anchor_id": aid,
                "anchor_title": a.get("title"),
                "paper_page": a.get("page"),
                "status": status,
                "quote": quote,
            })
            all_bullets.append((pid, status))
        nums = _page_numbers(" ".join([title, claim] + [_text(b) for b in page.get("bullets", [])]), index, page, citations)
        for n in nums:
            n["page"] = pid
        all_numbers.extend(nums)
        fig = page.get("figure") or {}
        fig_num = str(fig.get("number") or "")
        fig_item = None
        if fig:
            fa = _anchor(index, fig.get("anchor_id"))
            if not fa:
                fa = _figure_anchor(index, fig.get("anchor_id"))
            is_tab = fig.get("kind") == "tab" or str(fig.get("anchor_id") or "").startswith("tab:")
            tab_rendered = None
            if is_tab and table_report is not None:
                tab_rendered = bool((tab_checks.get(pid) or {}).get("ok"))
            fig_item = {
                "page": pid,
                "anchor_id": fig.get("anchor_id"),
                "number": fig_num,
                "caption": fig.get("caption"),
                "paper_page": fig.get("page") or fa.get("page"),
                "asset": fig.get("asset") or fa.get("asset"),
                "caption_verbatim": bool(fig.get("caption") and _text(fig.get("caption")) in _anchor_text(index, fig.get("anchor_id"))),
                "table_rendered": tab_rendered,
                "bound": bool(fig.get("anchor_id") and fa and (tab_rendered is not False)),
            }
            all_figs.append(fig_item)
        refs = []
        if fig_item and fig_item.get("caption"):
            refs.append({
                "page": pid,
                "number": fig_num,
                "text": fig_item["caption"],
                "source": "caption",
                "resolved": bool(fig_item["bound"] and fig_item["caption_verbatim"]),
                "target_anchor": fig_item.get("anchor_id"),
            })
        for txt in [claim] + [_text(b) for b in page.get("bullets", [])]:
            for m in FIG_REF.finditer(txt):
                num = m.group(1)
                refs.append({
                    "page": pid,
                    "number": num,
                    "text": txt[max(0, m.start() - 36):m.end() + 36],
                    "source": "page_text",
                    "resolved": num in figures or (fig_item and num == fig_num),
                    "target_anchor": ("fig:%s" % num) if num in figures else (fig_item or {}).get("anchor_id"),
                })
        for r in section_refs:
            if r["source_section"] in page.get("anchor_ids", []) and r["number"] == fig_num:
                r["deck_pages"].append(pid)
                r["resolved"] = True
        pages.append({
            "page": pid,
            "role": page.get("role"),
            "title": title,
            "title_source": {"anchor_id": title_aid, "anchor_title": _anchor(index, title_aid).get("title"), "paper_page": _anchor(index, title_aid).get("page"), "status": title_status, "quote": title_quote},
            "claim_source": {"anchor_id": claim_aid, "anchor_title": _anchor(index, claim_aid).get("title"), "paper_page": _anchor(index, claim_aid).get("page"), "status": claim_status, "quote": claim_quote},
            "bullets": bullets,
            "figure": fig_item,
            "figure_refs": refs,
            "numbers": nums,
        })
    for r in section_refs:
        if not r["deck_pages"]:
            for p in pages:
                f = p.get("figure") or {}
                if str(f.get("number") or "") == r["number"]:
                    r["deck_pages"].append(p["page"])
                    r["resolved"] = True
    total_numbers = len([n for n in all_numbers if not n.get("is_citation")])
    passed_numbers = len([n for n in all_numbers if not n.get("is_citation") and n["status"] == "verbatim"])
    citation_count = len([n for n in all_numbers if n.get("is_citation")])
    mapped_bullets = len([1 for _, s in all_bullets if s in ("verbatim", "compressed")])
    context_bullets = len([1 for _, s in all_bullets if s == "audience_context"])
    figures_bound = len([f for f in all_figs if f["bound"] and f["caption_verbatim"]])
    refs_total = len(section_refs) + sum(len(p["figure_refs"]) for p in pages)
    refs_ok = len([r for r in section_refs if r["resolved"]]) + sum(1 for p in pages for r in p["figure_refs"] if r["resolved"])
    summary = {
        "pages": len(pages),
        "bullets_total": len(all_bullets),
        "bullets_mapped": mapped_bullets,
        "bullets_context": context_bullets,
        "numbers_total": total_numbers,
        "numbers_verbatim": passed_numbers,
        "number_pass_rate": round(passed_numbers / max(1, total_numbers), 4),
        "citation_numbers": citation_count,
        "figures_total": len(all_figs),
        "figures_bound": figures_bound,
        "figure_refs_total": refs_total,
        "figure_refs_resolved": refs_ok,
        "figure_ref_pass_rate": round(refs_ok / max(1, refs_total), 4) if refs_total else 1.0,
        "unmapped_bullets": [{"page": p, "status": s} for p, s in all_bullets if s not in ("verbatim", "compressed", "audience_context")],
        "missing_numbers": [n for n in all_numbers if n["status"] != "verbatim" and not n["is_citation"]],
    }
    summary["pass"] = bool(mapped_bullets + context_bullets == len(all_bullets) and passed_numbers == total_numbers and figures_bound == len(all_figs) and (refs_total == 0 or refs_ok == refs_total))
    md_lines = [
        "# 页面来源与逐字保真",
        "",
        "| 页 | 标题来源 | 要点逐字 | 数字逐字 | 图/表 | 图号回指 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for p in pages:
        nb = len([b for b in p["bullets"] if b["status"] in ("verbatim", "compressed")])
        nn_ok = len([n for n in p["numbers"] if n["status"] == "verbatim"])
        nn = len(p["numbers"])
        f = p.get("figure")
        fig_txt = (("表%s" if (f.get("anchor_id") or "").startswith("tab:") else "图%s") % f.get("number")) if f else "—"
        refs = p.get("figure_refs", [])
        ref_txt = ("%d/%d" % (len([r for r in refs if r["resolved"]]), len(refs))) if refs else "—"
        md_lines.append("| %d | %s / %s | %d/%d | %d/%d | %s | %s |" % (
            p["page"], p["title_source"].get("anchor_id") or "—", p["title_source"].get("status"),
            nb, len(p["bullets"]), nn_ok, nn, fig_txt, ref_txt))
    md_lines += ["", "汇总：要 %d/%d，数字 %d/%d，图 %d/%d，图号回指 %d/%d，pass=%s" % (
        mapped_bullets, len(all_bullets), passed_numbers, total_numbers, figures_bound, len(all_figs), refs_ok, refs_total, summary["pass"])]
    return {"pages": pages, "summary": summary, "section_figure_refs": section_refs, "markdown": "\n".join(md_lines) + "\n"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", required=True)
    args = ap.parse_args()
    work = Path(args.work).resolve()
    index = common.read_json(work / "paper_index.json")
    plan = common.read_json(work / "page_plan.json")
    emap = common.read_json(work / "evidence_map.json") if (work / "evidence_map.json").exists() else {}
    table_report = common.read_json(work / "table_check.json") if (work / "table_check.json").exists() else None
    result = build(index, plan, emap, table_report)
    write_json(work / "source_trace.json", {k: v for k, v in result.items() if k != "markdown"})
    (work / "source_trace.md").write_text(result["markdown"], encoding="utf-8", newline="\n")
    print(json.dumps(result["summary"], ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())