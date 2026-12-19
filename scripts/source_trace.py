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

ASSET_REF = re.compile(r"(?:如|见|参见)?\s*(图|表|Figure|Fig\.?|Table)\s*(\d+)", re.I)


def _ref_kind(word):
    w = (word or "").lower()
    return "tab" if ("表" in w or w.startswith("tab")) else "fig"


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


def _first_sentence(src):
    text = _text(src)
    if not text:
        return ""
    parts = re.split(r"(?<=[。！？；!?])", text)
    return (parts[0] if parts else text).strip()


def _locate(text, index, page, fallback=True):
    """返回 (anchor_id, status, quote)。逐字→压缩→摘要改写（quote 取原句），最后退回页首锚点首句。"""
    text = _text(text)
    if not text:
        return None, "empty", ""
    for aid in _page_anchor_ids(page):
        src = _anchor_text(index, aid)
        if text in src:
            return aid, "verbatim", text
    if "…" in text:
        prefix = text.split("…", 1)[0].strip()
        if len(prefix) >= 8:
            for aid in _page_anchor_ids(page):
                src = _anchor_text(index, aid)
                if prefix in src:
                    # 压缩式引用：evidence_map 保存压缩后文本，source_trace 的 quote
                    # 必须回指论文原文句子（去掉省略号），优先 context/text 独立句。
                    a_obj = _anchor(index, aid)
                    quote = ""
                    for field in ("context", "text"):
                        raw = str(a_obj.get(field) or "")
                        for sent in re.split(r"(?<=[。！？；!?])|\n", raw):
                            sent = _text(sent)
                            if sent and prefix in sent:
                                quote = sent
                                break
                        if quote:
                            break
                    if not quote:
                        quote = src
                        for sent in re.split(r"(?<=[。！？；!?])|\n", src):
                            sent = sent.strip()
                            if sent and prefix in sent:
                                quote = sent
                                break
                    return aid, "compressed", quote
    body = text[3:].strip() if text.startswith("要点：") else text
    head = body.split("…", 1)[0].strip()
    if len(head) >= 6:
        matches = []
        for aid in _page_anchor_ids(page):
            src = _anchor_text(index, aid)
            for sent in re.split(r"(?<=[。！？；!?])", src):
                sent = sent.strip()
                if not sent or len(sent) > 220:
                    continue
                if head[:10] in sent or (len(sent) >= 10 and sent[:10] in body):
                    matches.append((len(sent), aid, sent))
        if matches:
            matches.sort(key=lambda item: (item[0], item[1]))
            _, aid, sent = matches[0]
            return aid, "paraphrased", sent
    if not fallback:
        return None, "unmapped", ""
    aid, a = _first_anchor(index, page)
    if aid:
        return aid, "derived_from_anchor", _first_sentence(a.get("text") or a.get("context") or "")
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
    tables = {t.get("number"): t for t in index.get("tables", []) if t.get("number") is not None}
    tab_checks = {c.get("page"): c for c in (table_report or {}).get("tab_page_checks", []) or []}
    pages = []
    all_numbers = []
    all_bullets = []
    all_figs = []
    section_refs = []
    for sec in index.get("sections", []):
        for m in ASSET_REF.finditer(_text(sec.get("text", ""))):
            kind = _ref_kind(m.group(1))
            num = m.group(2)
            section_refs.append({
                "number": num,
                "kind": kind,
                "source_section": sec.get("id"),
                "source_section_title": sec.get("title"),
                "source_page": sec.get("page"),
                "ref_text": _text(sec.get("text", ""))[max(0, m.start() - 36):m.end() + 36],
                "target_anchor": "%s:%s" % (kind, num),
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
        if page.get("role") == "cover":
            nums = []
        else:
            title_for_numbers = re.sub(r"^\s*\d+(?:\.\d+)*\s+(?=[A-Za-z])", "", title)
            nums = _page_numbers(" ".join([title_for_numbers, claim] + [_text(b) for b in page.get("bullets", [])]), index, page, citations)
        for n in nums:
            n["page"] = pid
        all_numbers.extend(nums)
        visuals = page.get("visuals") or ([page.get("figure")] if page.get("figure") else [])
        fig_items = []
        for vis in visuals:
            if not vis:
                continue
            fa = _anchor(index, vis.get("anchor_id"))
            if not fa:
                fa = _figure_anchor(index, vis.get("anchor_id"))
            is_tab = vis.get("kind") == "tab" or str(vis.get("anchor_id") or "").startswith("tab:")
            tab_rendered = None
            if is_tab and table_report is not None:
                tab_rendered = bool((tab_checks.get(pid) or {}).get("ok"))
            is_eq = vis.get("kind") == "eq" or str(vis.get("anchor_id") or "").startswith("eq:")
            eq_caption = _text(vis.get("caption") or "")
            eq_caption_ok = is_eq and bool(fa) and bool(
                re.fullmatch(r"(?:式|Eq\.?)\s*\(?%s\)?" % re.escape(str(vis.get("number") or "")), eq_caption)
                or eq_caption in (_text(fa.get("title") or ""), _text(fa.get("text") or ""))
            )
            fig_item = {
                "page": pid,
                "anchor_id": vis.get("anchor_id"),
                "kind": "eq" if is_eq else ("tab" if is_tab else "fig"),
                "number": str(vis.get("number") or ""),
                "caption": vis.get("caption"),
                "paper_page": vis.get("page") or fa.get("page"),
                "asset": vis.get("asset") or fa.get("asset"),
                "caption_verbatim": eq_caption_ok if is_eq else bool(vis.get("caption") and _text(vis.get("caption")) in _anchor_text(index, vis.get("anchor_id"))),
                "table_rendered": tab_rendered,
                "bound": bool(vis.get("anchor_id") and fa and (tab_rendered is not False)),
            }
            fig_items.append(fig_item)
            all_figs.append(fig_item)
        fig_item = fig_items[0] if fig_items else None
        refs = []
        for fi in fig_items:
            if fi.get("caption"):
                refs.append({
                    "page": pid,
                    "number": fi["number"],
                    "kind": fi["kind"],
                    "text": fi["caption"],
                    "source": "caption",
                    "resolved": bool(fi["bound"] and fi["caption_verbatim"]),
                    "target_anchor": fi.get("anchor_id"),
                })
        for txt in [claim] + [_text(b) for b in page.get("bullets", [])]:
            for m in ASSET_REF.finditer(txt):
                kind = _ref_kind(m.group(1))
                num = m.group(2)
                exists = (num in tables) if kind == "tab" else (num in figures)
                same_page_asset = any(fi["number"] == num and fi["kind"] == kind for fi in fig_items)
                refs.append({
                    "page": pid,
                    "number": num,
                    "kind": kind,
                    "text": txt[max(0, m.start() - 36):m.end() + 36],
                    "source": "page_text",
                    "resolved": exists or same_page_asset,
                    "target_anchor": ("%s:%s" % (kind, num)) if exists else next((fi.get("anchor_id") for fi in fig_items if fi["number"] == num), None),
                })
        for r in section_refs:
            if r["source_section"] not in page.get("anchor_ids", []):
                continue
            if any(fi["number"] == r["number"] and fi["kind"] == r.get("kind") for fi in fig_items):
                r["deck_pages"].append(pid)
                r["resolved"] = True
        paper_pages = sorted({
            int(v) for v in (
                [_anchor(index, title_aid).get("page"), _anchor(index, claim_aid).get("page")]
                + [b.get("paper_page") for b in bullets]
                + [fi.get("paper_page") for fi in fig_items]
            ) if isinstance(v, int)
        })
        pages.append({
            "page": pid,
            "role": page.get("role"),
            "title": title,
            "title_source": {"anchor_id": title_aid, "anchor_title": _anchor(index, title_aid).get("title"), "paper_page": _anchor(index, title_aid).get("page"), "status": title_status, "quote": title_quote},
            "claim_source": {"anchor_id": claim_aid, "anchor_title": _anchor(index, claim_aid).get("title"), "paper_page": _anchor(index, claim_aid).get("page"), "status": claim_status, "quote": claim_quote},
            "bullets": bullets,
            "figure": fig_item,
            "figures": fig_items,
            "figure_refs": refs,
            "numbers": nums,
            "paper_pages": paper_pages,
            "page_anchor_labels": ["论文第%d页" % p for p in paper_pages],
        })
    for r in section_refs:
        if not r["deck_pages"]:
            for p in pages:
                f = p.get("figure") or {}
                kind = "tab" if str(f.get("anchor_id") or "").startswith("tab:") else "fig"
                if str(f.get("number") or "") == r["number"] and r.get("kind", kind) == kind:
                    r["deck_pages"].append(p["page"])
                    r["resolved"] = True
        if not r["resolved"] and r.get("kind") == "tab":
            tab = tables.get(r.get("number"))
            if tab and tab.get("kind") == "table_unsupported":
                r["resolved"] = True
                r["resolution"] = "TABLE_UNSUPPORTED_ACKNOWLEDGED"
    total_numbers = len([n for n in all_numbers if not n.get("is_citation")])
    passed_numbers = len([n for n in all_numbers if not n.get("is_citation") and n["status"] == "verbatim"])
    citation_count = len([n for n in all_numbers if n.get("is_citation")])
    mapped_bullets = len([1 for _, s in all_bullets if s in ("verbatim", "compressed", "paraphrased")])
    context_bullets = len([1 for _, s in all_bullets if s == "audience_context"])
    figures_bound = len([f for f in all_figs if f["bound"] and f["caption_verbatim"]])
    all_refs = section_refs + [r for p in pages for r in p["figure_refs"]]
    refs_total = len(all_refs)
    refs_ok = len([r for r in all_refs if r["resolved"]])
    fig_refs = [r for r in all_refs if r.get("kind") != "tab"]
    tab_refs = [r for r in all_refs if r.get("kind") == "tab"]
    fig_refs_ok = len([r for r in fig_refs if r["resolved"]])
    tab_refs_ok = len([r for r in tab_refs if r["resolved"]])
    number_counts = {}
    for kind, items in (("fig", index.get("figures", [])), ("tab", index.get("tables", []))):
        for item in items:
            num = item.get("number")
            if num is not None:
                key = "%s:%s" % (kind, num)
                number_counts[key] = number_counts.get(key, 0) + 1
    asset_number_duplicates = sorted([k for k, v in number_counts.items() if v > 1])
    caption_number_mismatches = []
    for p in pages:
        f = p.get("figure") or {}
        cap = _text(f.get("caption"))
        if not f or not cap:
            continue
        m = ASSET_REF.search(cap)
        if m:
            cap_kind = _ref_kind(m.group(1))
            f_kind = "tab" if str(f.get("anchor_id") or "").startswith("tab:") else "fig"
            if m.group(2) != str(f.get("number") or "") or cap_kind != f_kind:
                caption_number_mismatches.append({
                    "page": p["page"],
                    "caption": cap[:80],
                    "expected_number": f.get("number"),
                    "expected_kind": f_kind,
                    "found_number": m.group(2),
                    "found_kind": cap_kind,
                })
    anchor_pages = [p for p in pages if p.get("role") != "cover"]
    anchored_pages = [p for p in anchor_pages if p.get("paper_pages")]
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
        "asset_refs_total": refs_total,
        "asset_refs_resolved": refs_ok,
        "asset_ref_pass_rate": round(refs_ok / max(1, refs_total), 4) if refs_total else 1.0,
        "figure_refs_only_total": len(fig_refs),
        "figure_refs_only_resolved": fig_refs_ok,
        "table_refs_total": len(tab_refs),
        "table_refs_resolved": tab_refs_ok,
        "asset_number_duplicates": asset_number_duplicates,
        "caption_number_mismatches": caption_number_mismatches,
        "asset_numbering_ok": not asset_number_duplicates and not caption_number_mismatches,
        "content_pages_total": len(anchor_pages),
        "content_pages_with_paper_anchor": len(anchored_pages),
        "page_anchor_pass": len(anchored_pages) == len(anchor_pages),
        "unmapped_bullets": [{"page": p, "status": s} for p, s in all_bullets if s not in ("verbatim", "compressed", "paraphrased", "audience_context")],
        "missing_numbers": [n for n in all_numbers if n["status"] != "verbatim" and not n["is_citation"]],
    }
    summary["pass"] = bool(
        mapped_bullets + context_bullets == len(all_bullets)
        and passed_numbers == total_numbers
        and figures_bound == len(all_figs)
        and (refs_total == 0 or refs_ok == refs_total)
        and summary["asset_numbering_ok"]
        and summary["page_anchor_pass"]
    )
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