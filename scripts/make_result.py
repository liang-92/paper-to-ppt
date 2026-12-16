"""第五步：按 output_contract 组装 result.json。

用法：
    python scripts/make_result.py --case case.json --work work --pdf work/deck.pdf
说明：
    --pdf 传 pdf_report.json 路径；渲染器不可用时传空，result.json 的 pdf_path 记 null
    并在 limits 里写 NO_RENDERER，不伪造导出件。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common
import source_trace
import starting_deck
from common import sha256_file, write_json

CHAIN_KW = ("摘要", "abstract", "引言", "introduction", "前言", "方法", "method", "材料", "结果", "result", "讨论", "discussion", "结论", "conclusion")
EXCLUDE_KW = ("参考文献", "references", "致谢", "acknowledg", "作者简介", "附录", "appendix")


def pdf_page_count(path):
    """最终 PDF 的实际页数；没有文件或读不了时返回 None，不用计划页数顶替。"""
    path = Path(path)
    if not path.exists():
        return None
    try:
        import pymupdf

        with pymupdf.open(str(path)) as doc:
            return doc.page_count
    except Exception:
        return None


def chain_sections(index):
    """论证链章节：摘要/引言/方法/结果/讨论/结论；参考文献、致谢、附录不进分母。"""
    chain, excluded = [], []
    for sec in index.get("sections", []):
        title = (sec.get("title") or "").strip()
        low = title.lower()
        if len(sec.get("text", "")) < 30:
            continue
        if any(kw in low for kw in EXCLUDE_KW):
            excluded.append({"id": sec["id"], "title": title, "why": "参考文献/致谢/附录，不属于论证链"})
            continue
        if any(kw in low for kw in CHAIN_KW):
            chain.append(sec)
        else:
            excluded.append({"id": sec["id"], "title": title, "why": "非论证链章节，未计入分母"})
    return chain, excluded


STOP_CHARS = set("，。；：、（）()《》%“”‘’ 的 了 与 和 及 对 在 为 是 中 上 下 由 于 而 也 都 可 以 该 这 那 其 之 一 二 三 四 五 六 七 八 九 十")


def _content_chars(text):
    return {c for c in (text or "") if c not in STOP_CHARS and not c.isspace()}


def char_cover(point, page_text):
    base = _content_chars(point)
    if not base:
        return 0.0
    return len(base & _content_chars(page_text)) / len(base)


NUMBER_RULE = "number"
DIRECTION_WORDS = ("提高", "降低", "增加", "减少", "上升", "下降", "增强", "减弱", "达到", "降至", "升至", "优于", "劣于", "提升", "缩短", "延长")
QUALIFIER_WORDS = ("但", "然而", "仅", "局限于", "受限于", "条件下", "范围内", "可能", "需进一步", "不足", "下降", "除非", "只在")
CONCLUSION_WORDS = ("表明", "说明", "因此", "结论", "显著", "贡献", "证实", "显示")


def _rule_of(sentence, rule):
    if rule == NUMBER_RULE:
        return bool(common.find_numbers(sentence))
    if rule == "direction":
        return any(word in sentence for word in DIRECTION_WORDS)
    if rule == "qualifier":
        return any(word in sentence for word in QUALIFIER_WORDS)
    return any(word in sentence for word in CONCLUSION_WORDS)


def key_points(index, chain, per_section=3):
    """每章抽 2–3 个要点；三条规则各优先一次，再按结论词补齐。

    规则 1 number：含数字的定量结论；
    规则 2 direction：含提高/降低/达到等方向词；
    规则 3 qualifier：含但/仅/受限于/条件下等限定语。
    三条规则轮转取句，避免“有数字的句子优先”让讨论章天然吃亏。
    """
    out = []
    for sec in chain:
        if any(k in sec.get("title", "").lower() for k in ("摘要", "abstract")):
            continue
        sents = [s for s in common.split_sentences(sec.get("text", "")) if 20 <= len(s) <= 180]
        if not sents:
            continue
        used = set()
        picked = []
        for rule in ("number", "direction", "qualifier"):
            for pos, sent in enumerate(sents):
                if pos in used:
                    continue
                if _rule_of(sent, rule):
                    picked.append((pos, sent, rule))
                    used.add(pos)
                    break
        if len(picked) < per_section:
            ranked = sorted(
                [(pos, sent) for pos, sent in enumerate(sents) if pos not in used],
                key=lambda kv: (-(len(common.find_numbers(kv[1])) * 2 + sum(2 for c in CONCLUSION_WORDS if c in kv[1]) + (1 if 25 <= len(kv[1]) <= 90 else 0)), kv[0]),
            )
            for pos, sent in ranked[: per_section - len(picked)]:
                picked.append((pos, sent, "conclusion"))
        picked = sorted(picked[:per_section], key=lambda row: row[0])
        for pos, sent, rule in picked:
            out.append({"section": sec["title"], "section_id": sec["id"], "point": sent, "rule": rule, "sentence_index": pos + 1})
    return out


def point_hit(point, text):
    """要点是否落在页面上：共享数字且字符覆盖 ≥0.5，或字符覆盖 ≥0.72。

    压缩式引用带“…”时，只要删除后剩余前缀仍是原句前缀且长度 ≥20，
    视为命中；删减片段由 evidence_map 的 deleted_spans 负责核验。
    """
    pnums = {n["key"] for n in common.find_numbers(point)}
    cv = char_cover(point, text)
    shared = bool(pnums) and bool(pnums & {n["key"] for n in common.find_numbers(text)})
    if "…" in (text or ""):
        for segment in text.split("…"):
            segment = segment.strip()
            tail = re.split(r"[。；;]", segment)[-1].strip()
            for candidate in (segment, tail):
                if len(candidate) >= 20 and point.startswith(candidate):
                    return True, max(cv, 0.72), shared
    return ((shared and cv >= 0.5) or cv >= 0.72), cv, shared


def point_coverage(index, chain, plan, work):
    points = key_points(index, chain)
    pages = plan.get("pages", [])
    rows, covered = [], 0
    for item in points:
        point = item["point"]
        pnums = {n["key"] for n in common.find_numbers(point)}
        best, best_page, best_text = 0.0, None, ""
        for page in pages:
            if item["section_id"] not in page.get("anchor_ids", []):
                continue  # 要点必须落在引用该章节的页上，防止结论页复述数字把全篇都算覆盖
            text = " ".join([page.get("title", ""), page.get("claim", "")] + page.get("bullets", []))
            cv = char_cover(point, text)
            shared = len(pnums & {n["key"] for n in common.find_numbers(text)})
            score = cv + (0.15 if shared else 0)
            if score > best:
                best, best_page, best_text = score, page["index"], text
        hit, _, shared_ok = point_hit(point, best_text)
        if hit:
            covered += 1
        rows.append(
            {
                "section": item["section"],
                "point": point,
                "rule": item.get("rule"),
                "sentence_index": item.get("sentence_index"),
                "page": best_page if hit else None,
                "covered": bool(hit),
                "best_score": round(best, 2),
                "shared_numbers": shared_ok,
            }
        )
    total = len(rows)
    rate = round(covered / total, 3) if total else 0.0
    section_counts = {}
    for row in rows:
        entry = section_counts.setdefault(row["section"], {"points": 0, "rules": {}, "covered": 0})
        entry["points"] += 1
        entry["rules"][row.get("rule") or "unknown"] = entry["rules"].get(row.get("rule") or "unknown", 0) + 1
        if row["covered"]:
            entry["covered"] += 1
    report = {
        "definition": "每章按三条规则各优先一次抽 2–3 条：含数字、含方向词、含限定语；不足三条时用结论词补齐。命中需共享数字且字符覆盖 ≥0.5，或字符覆盖 ≥0.72",
        "rules": {
            "number": "含数字的定量结论优先",
            "direction": "含提高/降低/增加/减少/达到/降至/升至/优于等方向词优先",
            "qualifier": "含但/然而/仅/受限于/条件下/范围内/可能/需进一步等限定语优先",
            "conclusion": "三条规则不足时用表明/说明/因此/结论/显著等结论词补齐",
        },
        "threshold": 0.9,
        "point_coverage": rate,
        "counts": {"points": total, "covered": covered, "missed": total - covered},
        "section_counts": section_counts,
        "rows": rows,
    }
    lines = [
        "# 要点级覆盖",
        "",
        "- 定义：%s" % report["definition"],
        "- 结果：%d / %d = %s（阈值 0.9）" % (covered, total, rate),
        "",
        "## 分母构成",
        "",
        "| 章节 | 抽取条数 | 规则分布 | 命中 |",
        "| --- | --- | --- | --- |",
    ]
    for section, entry in section_counts.items():
        rules = "、".join("%s=%d" % (k, v) for k, v in sorted(entry["rules"].items()))
        lines.append("| %s | %d | %s | %d |" % (section, entry["points"], rules, entry["covered"]))
    lines.extend([
        "",
        "## 逐条清单",
        "",
        "| 章节 | 要点 | 规则 | 落在第几页 | 覆盖 |",
        "| --- | --- | --- | --- | --- |",
    ])
    for r in rows:
        point = (r["point"] or "").replace("|", "\\|")
        lines.append("| %s | %s | %s | %s | %s |" % (r["section"], point, r.get("rule"), r["page"] or "—", "是" if r["covered"] else "否"))
    write_json(work / "section_coverage_points.json", report)
    (work / "section_coverage_points.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return report


def coverage_report(index, plan, work):
    chain, excluded = chain_sections(index)
    cited = {a for p in plan["pages"] for a in p.get("anchor_ids", []) if a.startswith("sec:")}
    covered = [s for s in chain if s["id"] in cited]
    uncovered = []
    for sec in chain:
        if sec["id"] in cited:
            continue
        title = sec["title"]
        if any(kw in title for kw in ("局限", "展望", "future", "limitation")):
            why = "限制/展望类内容，可在提问环节口头补充"
            risk = "低：不影响问题→方法→结果→结论主线"
        elif any(kw in title for kw in ("方法", "method", "材料")):
            why = "方法细节，主方法页已覆盖同一节的要点"
            risk = "低：复现细节留给论文正文"
        else:
            why = "未进入任何页面的锚点"
            risk = "中：该节结论若只在结论页出现，追问时可能断链"
        uncovered.append({"section": title, "id": sec["id"], "why": why, "chain_risk": risk})
    total = len(chain)
    rate = round(len(covered) / total, 3) if total else 0.0
    report = {
        "denominator": "论证链章节：摘要/引言/方法/结果/讨论/结论六类，排除参考文献、致谢、附录；按章节计，不按段落要点计",
        "chain_sections": [s["title"] for s in chain],
        "covered_sections": [s["title"] for s in covered],
        "uncovered": uncovered,
        "excluded_sections": excluded,
        "section_coverage": rate,
        "counts": {"chain": total, "covered": len(covered), "uncovered": len(uncovered)},
    }
    pc = point_coverage(index, chain, plan, work)
    report["point_coverage"] = pc["point_coverage"]
    report["point_counts"] = pc["counts"]
    report["point_threshold"] = pc["threshold"]
    lines = [
        "# section_coverage 明细",
        "",
        "- 分母口径：%s" % report["denominator"],
        "- 结果：%d / %d = %s" % (len(covered), total, rate),
        "",
        "## 未覆盖章节",
        "",
    ]
    if uncovered:
        lines += ["| 章节 | 为什么可以不进 | 断链风险 |", "| --- | --- | --- |"]
        for item in uncovered:
            lines.append("| %s | %s | %s |" % (item["section"], item["why"], item["chain_risk"]))
    else:
        lines.append("无：论证链章节全部被至少一页引用。")
    lines += ["", "## 不计入分母的章节", ""]
    if excluded:
        lines += ["| 章节 | 原因 |", "| --- | --- |"]
        for item in excluded:
            lines.append("| %s | %s |" % (item["title"], item["why"]))
    else:
        lines.append("无。")
    lines += [
        "",
        "## 要点级覆盖",
        "",
        "- 结果：%d / %d = %s（阈值 0.9）" % (pc["counts"]["covered"], pc["counts"]["points"], pc["point_coverage"]),
        "- 明细见 `section_coverage_points.md`；章节级 1.0 只作兜底，内容完整看要点级。",
    ]
    (work / "section_coverage.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    write_json(work / "section_coverage.json", report)
    return report


def deck_font_stats(pptx_path):
    """把字号统计写进 result.json，平台只读 result.json 也能看到。"""
    if not pptx_path.exists():
        return {}
    try:
        from pptx import Presentation

        return starting_deck.font_stats(Presentation(str(pptx_path)))
    except Exception:
        return {}


def deck_template_stats(pptx_path):
    """记录产物是否仍在使用模板版式/占位符，防止“纯文本框重建”被误判为模板适配。"""
    if not pptx_path.exists():
        return {"layout_pages": 0, "placeholder_pages": 0, "textbox_only_pages": 0, "layouts": []}
    try:
        from pptx import Presentation

        prs = Presentation(str(pptx_path))
        layouts = []
        placeholder_pages = 0
        textbox_only_pages = 0
        for idx, slide in enumerate(prs.slides, 1):
            ph = [s for s in slide.shapes if s.is_placeholder]
            tb = [s for s in slide.shapes if not s.is_placeholder and s.shape_type == 17]
            if ph:
                placeholder_pages += 1
            else:
                textbox_only_pages += 1
            layouts.append(
                {
                    "page": idx,
                    "layout": slide.slide_layout.name,
                    "placeholders": [s.placeholder_format.idx for s in ph],
                    "placeholder_count": len(ph),
                    "textbox_count": len(tb),
                }
            )
        return {
            "layout_pages": len(layouts),
            "placeholder_pages": placeholder_pages,
            "textbox_only_pages": textbox_only_pages,
            "layouts": layouts,
        }
    except Exception:
        return {"layout_pages": 0, "placeholder_pages": 0, "textbox_only_pages": 0, "layouts": []}


def build_result(case, work):
    plan = common.read_json(work / "page_plan.json")
    index = common.read_json(work / "paper_index.json")
    emap = common.read_json(work / "evidence_map.json")
    fit = common.read_json(work / "fit_report.json")
    deviations = common.read_json(work / "deviations.json")
    pdf_report = None
    if (work / "pdf_report.json").exists():
        pdf_report = common.read_json(work / "pdf_report.json")

    pptx = work / "deck.pptx"
    pdf = work / "deck.pdf"
    font_metrics = deck_font_stats(pptx)
    template_stats = deck_template_stats(pptx)
    pdf_pages = pdf_page_count(pdf)
    pdf_ok = bool(pdf_report and pdf_report.get("ok") and pdf.exists() and pdf_pages is not None)

    emap_pages = {p["index"]: p for p in emap["pages"]}
    fit_pages = {p["index"]: p for p in fit["pages"]}
    dev_pages = {}
    all_dev_pages = {}
    for item in deviations["items"]:
        all_dev_pages.setdefault(item["page"], []).append(item["code"])
        if item.get("severity", "warn") == "warn":
            dev_pages.setdefault(item["page"], []).append(item["code"])
    deviation_pages = sorted(all_dev_pages)
    warn_pages = sorted(dev_pages)
    info_only_pages = sorted(set(deviation_pages) - set(warn_pages))

    table_report = common.read_json(work / "table_check.json") if (work / "table_check.json").exists() else {}
    table_by_page = {}
    for row in table_report.get("rows", []) or []:
        info = table_by_page.setdefault(row.get("page"), {"tables": 0, "rows": 0, "cols": 0})
        info["tables"] += 1
        info["rows"] = max(info["rows"], row.get("rows", 0))
        info["cols"] = max(info["cols"], row.get("cols", 0))

    pages = []
    for page in plan["pages"]:
        pid = page["index"]
        fp = fit_pages.get(pid, {})
        ep = emap_pages.get(pid, {})
        anchors = page.get("anchor_ids", [])
        status = "ok"
        if fp.get("status") == "degraded" or dev_pages.get(pid):
            status = "degraded"
        if not anchors and page["role"] != "cover":
            status = "failed"
        pages.append(
            {
                "index": pid,
                "role": page["role"],
                "claim": page["claim"],
                "anchors": anchors,
                "fit": "overflow" if fp.get("overflow") else ("ok" if fp else "unknown"),
                "notes_ok": bool(page.get("notes", {}).get("notes_ok")),
                "status": status,
                "table": table_by_page.get(pid),
                "coverage": ep.get("coverage", 0.0),
                "quotes": ep.get("quotes", []),
                "source_text": {
                    "title": page.get("title"),
                    "claim": page.get("claim"),
                    "bullets": page.get("bullets", []),
                    "figure_caption": (page.get("figure") or {}).get("caption"),
                },
                "deviations": dev_pages.get(pid, []),
                "deviation_codes": all_dev_pages.get(pid, []),
            }
        )

    degraded_page_indexes = sorted(p["index"] for p in pages if p["status"] == "degraded")
    all_pages_degraded = bool(pages) and all(p["status"] == "degraded" for p in pages)

    evidence_page_indexes = sorted(
        p["index"] for p in pages if p["role"] == "evidence" and p["anchors"]
    )
    usable_sections = [
        s
        for s in index.get("sections", [])
        if len(s.get("text", "")) >= 30 and not re.match(r"^第\d+页$", s.get("title", ""))
    ]
    text_chars = sum(len(s.get("text", "")) for s in index.get("sections", []))
    min_evidence_pages = int((case.get("deck") or {}).get("min_evidence_pages") or 0)
    insufficient_reasons = []
    if any(f.get("code") == "NO_SECTION" for f in index.get("failures", [])):
        insufficient_reasons.append("NO_SECTIONS_RECOGNIZED")
    if len(usable_sections) < 2:
        insufficient_reasons.append("USABLE_SECTIONS_LT_2")
    if text_chars < 800:
        insufficient_reasons.append("TEXT_VOLUME_LT_800")
    if len(evidence_page_indexes) < min_evidence_pages:
        insufficient_reasons.append(
            "EVIDENCE_PAGES_%d_LT_MIN_%d" % (len(evidence_page_indexes), min_evidence_pages)
        )
    insufficient = bool(insufficient_reasons) and pptx.exists()
    material = {
        "paper_pages": index.get("paper", {}).get("pages"),
        "usable_sections": len(usable_sections),
        "text_chars": text_chars,
        "figures": len(index.get("figures", [])),
        "tables": len(index.get("tables", [])),
        "evidence_pages": len(evidence_page_indexes),
        "min_evidence_pages": min_evidence_pages,
        "coverage_status": "insufficient_evidence" if insufficient else "sufficient",
        "insufficient_reasons": insufficient_reasons,
    }

    failures = []
    for f in index.get("failures", []):
        failures.append(f)
    if not pdf_ok:
        failures.append({"code": "PDF_NOT_RENDERED", "detail": "未找到可用渲染器，未生成 PDF"})
    page_count = pdf_pages if pdf_pages is not None else len(pages)
    if pdf_pages is not None and pdf_pages != len(pages):
        failures.append(
            {
                "code": "PAGE_COUNT_MISMATCH",
                "detail": "计划 %d 页，最终 PDF 实际 %d 页" % (len(pages), pdf_pages),
            }
        )
    for pid in fit["summary"]["overflow_pages"]:
        failures.append({"code": "TEXT_OVERFLOW", "detail": "第%d页文本框溢出" % pid})
    for pid in emap["global"]["unbound_pages"]:
        failures.append({"code": "PAGE_UNBOUND", "detail": "第%d页无证据锚点" % pid})

    limits = list(index.get("limits", []))
    if insufficient:
        failures.append(
            {
                "code": "INSUFFICIENT_EVIDENCE",
                "detail": "材料不足：%s；已生成可预览的最小稿，但不把短材料伪装成完整演示"
                % ",".join(insufficient_reasons),
            }
        )
        limits.append("INSUFFICIENT_EVIDENCE")
        limits.append("INSUFFICIENT_EVIDENCE_REASONS:%s" % ",".join(insufficient_reasons))
    if not pdf_ok:
        limits.append("NO_RENDERER")
    if index["paper"].get("layout") == "two_column":
        limits.append("TWO_COLUMN_LAYOUT_ORDER_APPROXIMATE")
    if all_pages_degraded:
        limits.append("ALL_PAGES_DEGRADED")
        failures.append(
            {
                "code": "ALL_PAGES_DEGRADED",
                "detail": "%d/%d 页 pages[].status=degraded；全部页面都有真实版面降级，偏差明细见 deviations.json"
                % (len(degraded_page_indexes), len(pages)),
            }
        )
    elif degraded_page_indexes:
        failures.append(
            {
                "code": "PAGE_DEGRADED",
                "detail": "%d/%d 页 pages[].status=degraded：第 %s 页；未达到全部页面降级"
                % (len(degraded_page_indexes), len(pages), "、".join(str(i) for i in degraded_page_indexes)),
            }
        )

    build = common.read_json(work / "build_report.json") if (work / "build_report.json").exists() else {}
    import_report = common.read_json(work / "import_report.json") if (work / "import_report.json").exists() else {}
    typography = build.get("typography") or (import_report or {}).get("typography") or {}
    if typography.get("fallback_reason"):
        limits.append("FONT_FALLBACK:%s" % typography.get("fallback_reason"))
    if typography.get("cjk_ok") is False:
        limits.append("ENGLISH_ONLY_DECK")
        failures.append({"code": "CJK_FONT_MISSING", "detail": "系统无覆盖汉字的字体：幻灯片英文渲染，中文原文完整保留在备注与 source_text"})
    time_info = (plan.get("deck") or {}).get("time") or {}
    if time_info.get("time_minutes"):
        suggested = time_info.get("suggested_pages")
        target = (plan.get("deck") or {}).get("target_pages")
        max_pages = (plan.get("deck") or {}).get("max_pages")
        if suggested and max_pages and suggested > max_pages and not target:
            limits.append("TIME_PAGE_CONFLICT:%s>%s" % (suggested, max_pages))
        if target and suggested and int(target) != int(suggested):
            limits.append("TIME_TARGET_CONFLICT:target=%s,time=%s" % (target, suggested))
    overflow = common.read_json(work / "pdf_overflow.json") if (work / "pdf_overflow.json").exists() else {}
    estimated = fit["summary"]["overflow_pages"]
    real = overflow.get("real_overflow_pages")
    if real is not None:
        for pid in sorted(set(real) - set(estimated)):
            failures.append({"code": "TEXT_OVERFLOW_REAL", "detail": "第%d页实测越界（PDF 文本层）" % pid})
    sections = [s for s in index.get("sections", []) if len(s.get("text", "")) >= 30]
    cited = {a for p in plan["pages"] for a in p.get("anchor_ids", []) if a.startswith("sec:")}
    cov_report = coverage_report(index, plan, work)
    table_report = common.read_json(work / "table_check.json") if (work / "table_check.json").exists() else {}
    source_report = source_trace.build(index, plan, emap, table_report)
    section_coverage = cov_report["section_coverage"]
    for pid in table_report.get("overflow_pages", []) or []:
        failures.append({"code": "TABLE_OVERFLOW", "detail": "第%d页表格行高累计越过安全区" % pid})
    for pid in table_report.get("missing_table_pages", []) or []:
        failures.append(
            {
                "code": "TABLE_MISSING",
                "detail": "第%d页带 tab: 锚点但没有真实表格（页面上 tables=0 或行列/非空行不足）" % pid,
            }
        )

    uncertainties = []
    if insufficient:
        uncertainties.append("材料不足以支撑完整演示：%s" % "、".join(insufficient_reasons))
    if index["paper"].get("encrypted"):
        uncertainties.append("加密 PDF，仅按提供密码解析")
    warn_count = len([d for d in deviations["items"] if d.get("severity", "warn") == "warn"])
    if warn_count:
        uncertainties.append("模板占位符不足 %d 处，已按同一套边距规则替代并记录偏差" % warn_count)
    if not index.get("figures"):
        uncertainties.append("未提取到图，证据页依赖表与章节文本")

    if cov_report["counts"]["chain"] < 1:
        failures.append({"code": "NO_SECTION", "detail": "未识别到可用的论证链章节"})
    if cov_report["point_coverage"] < 0.9:
        failures.append({"code": "POINT_COVERAGE_LOW", "detail": "要点级覆盖 %s < 0.9" % cov_report["point_coverage"]})
    integrity = build.get("integrity") or {}
    if integrity.get("english_only") and not integrity.get("assert_ok"):
        failures.append({"code": "NOTES_SOURCE_MISMATCH", "detail": "备注汉字数 != 原文汉字数"})

    if not source_report["summary"]["pass"]:
        failures.append({"code": "SOURCE_TRACE_INCOMPLETE", "detail": "页面来源、数字逐字或图号回指未全部通过，详见 page_sources/number_check/figure_refs"})
    hard_fail = any(f["code"] in ("PDF_ENCRYPTED", "PDF_LIB_MISSING") for f in failures)
    contract_enum = (case.get("output_contract") or {}).get("status_enum") or common.DEFAULT_CONTRACT["status_enum"]
    if not pptx.exists() or hard_fail:
        status = "failed"
    elif insufficient:
        # 平台契约若只允许 ok/partial/failed，降级为 partial，但 coverage_status 仍明确写出不足。
        status = "insufficient_evidence" if "insufficient_evidence" in contract_enum else "partial"
    else:
        status = "partial" if (not pdf_ok or failures) else "ok"
    conflict_report = common.read_json(work / "conflicts.json") if (work / "conflicts.json").exists() else {}

    result = {
        "case_id": case["case_id"],
        "task": case.get("task", "paper_to_ppt"),
        "status": status,
        "pptx_path": str(pptx) if pptx.exists() else None,
        "pdf_path": str(pdf) if pdf_ok else None,
        "preview_path": pdf_report.get("preview_png") if pdf_ok and pdf_report else None,
        "preview_ok": bool(pdf_report and pdf_report.get("preview_ok")),
        "page_count": page_count,
        "pdf_page_count": pdf_pages,
        "page_count_source": "pdf" if pdf_pages is not None else "plan",
        "template_slides_removed": build.get("template_slides_removed"),
        "degraded_pages": len(degraded_page_indexes),
        "degraded_page_indexes": degraded_page_indexes,
        "deviation_pages": len(deviation_pages),
        "deviation_page_indexes": deviation_pages,
        "warn_pages": len(warn_pages),
        "warn_page_indexes": warn_pages,
        "info_only_page_indexes": info_only_pages,
        "all_pages_degraded": all_pages_degraded,
        "evidence_page_indexes": evidence_page_indexes,
        "coverage_status": material["coverage_status"],
        "material": material,
        "template_layout_pages": template_stats.get("layout_pages", 0),
        "template_placeholder_pages": template_stats.get("placeholder_pages", 0),
        "template_textbox_only_pages": template_stats.get("textbox_only_pages", 0),
        "template_layouts": template_stats.get("layouts", []),
        "pages": pages,
        "page_sources": source_report["pages"],
        "number_check": source_report["summary"],
        "figure_refs": {
            "summary": {
                "total": source_report["summary"]["figure_refs_total"],
                "resolved": source_report["summary"]["figure_refs_resolved"],
                "pass_rate": source_report["summary"]["figure_ref_pass_rate"],
            },
            "items": [r for p in source_report["pages"] for r in p.get("figure_refs", [])] + source_report.get("section_figure_refs", []),
        },
        "artifacts": {
            "paper_index": str(work / "paper_index.json"),
            "page_plan": str(work / "page_plan.json"),
            "evidence_map": str(work / "evidence_map.json"),
            "notes": str(work / "notes.md"),
            "deck_snapshot": str(work / "deck_snapshot.json"),
            "fit_report": str(work / "fit_report.json"),
            "deviations": str(work / "deviations.json"),
            "preview": pdf_report.get("preview_png") if pdf_report else None,
        },
        "failures": failures,
        "uncertainties": uncertainties,
        "limits": limits,
        "versions": [
            {"stage": "build", "pptx_sha256": sha256_file(pptx) if pptx.exists() else None},
            {"stage": "export", "pdf_sha256": sha256_file(pdf) if pdf_ok else None},
            {"stage": "snapshot", "structure_sha256": fit["summary"].get("snapshot_sha256")},
        ],
        "evidence": {
            "coverage": emap["global"]["coverage"],
            "coverage_status": material["coverage_status"],
            "coverage_definition": "槽位填满率：有锚点的内容页 / 内容页总数，反映预算是否被填满，不反映论文要点是否讲到",
            "slot_fill_rate": emap["global"]["coverage"],
            "evidence_page_coverage": round(len(evidence_page_indexes) / max(1, min_evidence_pages), 3),
            "evidence_page_coverage_definition": "有证据锚点的 evidence 页数 / deck.min_evidence_pages；材料不足时此值小于 1",
            "section_coverage": section_coverage,
            "section_coverage_definition": "章节级兜底：被至少一页引用的论证链章节 / 论证链章节总数（排除参考文献、致谢、附录）；内容是否完整以 point_coverage 为准",
            "section_coverage_detail": {"section_coverage": cov_report["section_coverage"], "counts": cov_report["counts"], "uncovered": cov_report["uncovered"], "excluded": cov_report["excluded_sections"]},
            "point_coverage": cov_report["point_coverage"],
            "point_coverage_definition": "每章抽 2–3 个关键结论/关键数字，命中需共享数字且字符覆盖 ≥0.5，或字符覆盖 ≥0.72",
            "point_coverage_threshold": 0.9,
            "point_coverage_detail": common.read_json(work / "section_coverage_points.json"),
            "content_complete": cov_report["point_coverage"] >= 0.9,
            "content_pages": emap["global"]["content_pages"],
            "source_trace": source_report["summary"],
        },
        "typography": {
            "requested": typography.get("requested"),
            "chosen": typography.get("chosen"),
            "available": typography.get("available"),
            "cjk_ok": typography.get("cjk_ok"),
            "english_only": bool(build.get("english_only")),
            "translation_mode": "numeric_skeleton" if build.get("english_only") else None,
            "content_integrity": {
                "notes_cjk": integrity.get("notes_cjk"),
                "source_cjk": integrity.get("source_cjk"),
                "assert_ok": integrity.get("assert_ok"),
                "definition": "英文降级时备注保留中文原文，备注汉字数必须等于 source_text 汉字数",
            },
            "required_chars": typography.get("required_chars"),
            "fallback_chain": typography.get("chain", []),
            "fallback_reason": typography.get("fallback_reason"),
            "coverage": typography.get("coverage", []),
            "font_floor_pt": font_metrics.get("font_floor_pt"),
            "deck_min_font_pt": font_metrics.get("deck_min_font_pt"),
            "text_min_font_pt": font_metrics.get("text_min_font_pt"),
            "caption_min_font_pt": font_metrics.get("caption_min_font_pt"),
            "pages_at_font_floor": font_metrics.get("pages_at_font_floor", []),
            "pages_at_font_floor_count": font_metrics.get("pages_at_font_floor_count", 0),
        },
        "overflow": {
            "estimated_pages": estimated,
            "real_pages": real,
            "text_over_image_pages": overflow.get("text_over_image_pages", []),
            "agree": overflow.get("agree_with_estimate"),
            "definition": "estimated 用字体度量估文本框高度；real 用 PDF 文本层 bbox 与页面安全区比对；不一致以 real 为准",
        },
        "conflicts": conflict_report.get("conflicts", []),
        "dimension_mismatches": conflict_report.get("dimension_mismatches", []),
        "render": {
            "pdf_checked": bool(fit["pdf"].get("checked")),
            "fonts": (pdf_report or {}).get("fonts", []),
            "pages": (pdf_report or {}).get("pages"),
        },
        "environment": (pdf_report or {}).get("environment") or {},
        "import": common.read_json(work / "import_report.json") if (work / "import_report.json").exists() else None,
        "time": (plan.get("deck") or {}).get("time"),
    }
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--work", default="work")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    case = common.load_case(args.case)
    work = Path(args.work).resolve()
    result = build_result(case, work)
    out = Path(args.out).resolve() if args.out else work / "result.json"
    write_json(out, result)
    print(json.dumps({"result": str(out), "status": result["status"], "pages": result["page_count"], "pdf": bool(result["pdf_path"])}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())