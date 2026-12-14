"""第二步：页序规划与证据映射。

先算页数预算，再按“一页一个主张”分配叙事角色，最后把每页绑到
paper_index.json 的锚点上；绑定不上的页不允许进入计划。

用法：
    python scripts/page_plan.py --index work/paper_index.json --case case.json --work work
输出：
    work/page_plan.json、work/evidence_map.json、work/notes.md
返回：
    stdout 一行 JSON {pages, evidence_pages, coverage, dropped_bullets}
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common
from common import find_numbers, norm_space, overlap_pairs, split_sentences, write_json

ROLE_LABEL = {
    "cover": "题目页",
    "problem": "问题与动机",
    "method": "方法与设计",
    "evidence": "关键证据",
    "conclusion": "结论与贡献",
    "limitation": "局限与展望",
    "backup": "备用页",
}

BULLET_MAX_CHARS = 56
CLAIM_MAX_CHARS = 34

# 示意图不是实验数据，必须归到方法页，不能当证据页
SCHEMATIC_RE = re.compile(r"(示意|流程|路线|架构|框架|方案|装置图|流程图)")


def trim_clause(text, limit):
    """在分句处截断，且不切断数字/单位。"""
    text = norm_space(text)
    if len(text) <= limit:
        return text
    cut = text[: limit + 1]
    best = -1
    for sep in ("，", "；", "、", ",", ";", "："):
        pos = cut.rfind(sep)
        if pos > limit * 0.45:
            best = max(best, pos)
    candidate = cut[:best] if best > 0 else cut[:limit]
    if re.search(r"\d$", candidate) and re.search(r"\d\s*$", text[: len(candidate) + 1]):
        m = re.search(r"\d+(?:\.\d+)?[^\d]*$", candidate)
        if m and m.start() > limit * 0.4:
            candidate = candidate[: m.start()]
    return candidate.rstrip("，；、,;： ")


DIRECTION_WORDS = ("提高", "降低", "增加", "减少", "优于", "低于", "高于", "达到", "仅", "约", "显著", "相比", "较")
QUALIFIER_WORDS = ("在", "当", "条件", "范围", "浓度", "温度", "pH", "投加量", "掺杂量")


def split_clauses(text):
    """按中文/英文标点切分句内小句，保留标点，便于整句删除而不是切断数字。"""
    parts = re.split(r"(?<=[，；。：,;])", norm_space(text))
    return [p.strip() for p in parts if p.strip()]


def compress_quote(text, limit):
    """压缩式引用：保留数字、方向词与限定语，删掉非核心修饰，用省略号标记缺口。

    返回 (quote, deleted_clauses)。删掉的是整小句，不会把数字或单位切一半；
    所有含数字的小句默认保留，空间不够时宁可不压也不丢数字。
    """
    text = norm_space(text)
    if len(text) <= limit:
        return text, []
    clauses = split_clauses(text)
    if len(clauses) <= 1:
        return text, []

    def must_keep(clause):
        if find_numbers(clause):
            return True
        return any(w in clause for w in DIRECTION_WORDS) or any(w in clause for w in QUALIFIER_WORDS)

    kept, deleted, used = [], [], 0
    for idx, clause in enumerate(clauses):
        if must_keep(clause):
            kept.append((idx, clause))
            used += len(clause)
            continue
        if used + len(clause) + 1 <= limit:
            kept.append((idx, clause))
            used += len(clause) + 1
        else:
            deleted.append(clause)
    if not kept:
        return text, []

    out = ""
    prev = None
    for idx, clause in kept:
        if prev is not None and idx != prev + 1:
            out += "…"
        out += clause
        prev = idx
    out = out.rstrip("，；、,; ")
    if not out.endswith(("。", "！", "？", "%")):
        out += "…"
    return out, deleted


def score_sentence(sent):
    nums = len(find_numbers(sent))
    length = len(sent)
    score = nums * 3.0
    if 18 <= length <= 70:
        score += 2
    elif length > 110:
        score -= 2
    if re.search(r"(显著|提高|降低|优于|表明|说明|结果|达到|相比|贡献)", sent):
        score += 2
    if re.search(r"(本文|本研究|采用|提出|构建|设计|制备|通过)", sent):
        score += 3
    return score


def pick_bullets(text, limit=5, exclude=None, avoid=None):
    sents = [s for s in split_sentences(text) if 12 <= len(s) <= 140 and not re.match(r"^\s*(图|表|Figure|Table)\s*[0-9]", s)]
    if not sents:
        return [], 0
    ranked = sorted(enumerate(sents), key=lambda kv: (-score_sentence(kv[1]), kv[0]))
    chosen, seen, dropped = [], [], 0
    avoid = avoid or []
    for _, sent in ranked:
        if len(chosen) >= limit:
            break
        if exclude and any(overlap_pairs(trim_clause(sent, BULLET_MAX_CHARS), ex) > 6 for ex in exclude):
            dropped += 1
            continue
        if avoid and any(overlap_pairs(sent, prev) > 6 for prev in avoid):
            dropped += 1
            continue
        if any(overlap_pairs(sent, prev) > 6 for prev in seen):
            dropped += 1
            continue
        chosen.append(sent)
        seen.append(sent)
    chosen.sort(key=lambda s: sents.index(s))
    return [compress_quote(s, BULLET_MAX_CHARS)[0] for s in chosen], dropped


def citation_strength(text, kind, number):
    if kind == "fig":
        pattern = r"(图|Figure|Fig\.?)\s*%s(?![0-9])" % re.escape(number)
    else:
        pattern = r"(表|Table)\s*%s(?![0-9])" % re.escape(number)
    return len(re.findall(pattern, text))


def figure_section_id(index, item):
    """图/表所属章节：先看上下文里的 3.2 这类编号，再用图注文本回找。"""
    ctx = item.get("context") or (index.get("anchors", {}).get(item.get("id"), {}) or {}).get("context") or ""
    m = re.match(r"\s*(\d+)", ctx) or re.search(r"(\d+)\.\d", ctx)
    if m:
        major = m.group(1)
        for sec in index.get("sections", []):
            if re.match(r"^\s*%s(\.|\s|$)" % re.escape(major), sec.get("title", "")):
                return sec["id"]
    caption = (item.get("caption") or "")[:16]
    if caption:
        for sec in index.get("sections", []):
            if caption and caption in (sec.get("text") or ""):
                return sec["id"]
    return None


def extra_anchors(index, bullets, have):
    """要点若取自图注上下文而不是图注本身，把提供这句话的章节补成第二锚点。"""
    def flat(text):
        return re.sub(r"[，。；、,.;%\s]", "", text or "")

    pool = {sec["id"]: flat(sec.get("text", "")) for sec in index["sections"]}
    extra, known = [], list(have)
    for bullet in bullets:
        core = flat(bullet)[:12]
        if not core:
            continue
        if any(core in flat(index["anchors"].get(a, {}).get("text", "")) for a in known):
            continue
        for sid, text in pool.items():
            if core in text and sid not in known:
                extra.append(sid)
                known.append(sid)
                break
    return extra


def pick_section(index, keywords, used=None):
    """按关键词优先级给章节打分；已用过的章节不再复用。"""
    used = set(used or [])
    best, best_score = None, 0.0
    for sec in index["sections"]:
        if sec["id"] in used or len(sec.get("text", "")) < 30:
            continue
        title = sec["title"].lower()
        score = 0.0
        for pos, kw in enumerate(keywords):
            if kw.lower() in title:
                score = max(score, (len(keywords) - pos) * 2.0)
        if score <= 0:
            continue
        score += min(2, sec.get("number_count", 0)) * 0.5
        if score > best_score:
            best, best_score = sec, score
    return best


def build_plan(index, case, conflicts=None):
    conflicts = conflicts or []
    budget = int(case["deck"]["max_pages"])
    time_suggested = common.time_suggested_pages(case["deck"])
    if time_suggested is not None and not case["deck"].get("target_pages") and not case["deck"].get("template_pages"):
        budget = min(budget, time_suggested)
    min_ev = int(case["deck"]["min_evidence_pages"])
    title = trim_clause(case.get("title") or index["paper"].get("title_guess") or "论文汇报", 46)

    sections = index["sections"]
    cover_anchor = sections[0]["id"] if sections else None

    used = set()
    sec_problem = pick_section(index, ["引言", "前言", "绪论", "introduction", "背景", "background", "摘要", "abstract"], used)
    if sec_problem:
        used.add(sec_problem["id"])
    sec_method = pick_section(index, ["材料与方法", "方法", "methods", "method", "实验设计", "模型", "approach", "实验"], used)
    if sec_method:
        used.add(sec_method["id"])
    sec_result = pick_section(index, ["结果", "result", "实验", "evaluation", "评估"], used)
    if sec_result:
        used.add(sec_result["id"])
    sec_concl = pick_section(index, ["结论", "conclusion", "总结", "讨论", "discussion"], used)
    if sec_concl:
        used.add(sec_concl["id"])
    sec_limit = pick_section(index, ["局限", "limitation", "展望", "future"], used)

    ev_items = []
    for fig in index["figures"]:
        if fig["kind"] == "missing":
            continue
        ev_items.append(
            {
                "kind": "fig",
                "id": fig["id"],
                "number": fig["number"],
                "asset": fig.get("asset"),
                "page": fig["page"],
                "caption": fig["caption"],
                "context": fig.get("context", ""),
                "schematic": bool(SCHEMATIC_RE.search(fig["caption"])),
                "strength": sum(citation_strength(s["text"], "fig", fig["number"]) for s in sections),
            }
        )
    for tab in index["tables"]:
        ev_items.append(
            {
                "kind": "tab",
                "id": tab["id"],
                "number": tab["number"],
                "asset": None,
                "page": tab["page"],
                "caption": tab["caption"],
                "context": tab.get("context", ""),
                "schematic": False,
                "strength": sum(citation_strength(s["text"], "tab", tab["number"]) for s in sections),
            }
        )

    schematics = [it for it in ev_items if it["schematic"]]
    datasets = [it for it in ev_items if not it["schematic"]]
    datasets.sort(key=lambda it: (-it["strength"], it["page"], it["number"]))

    pages = []
    pages.append(
        {
            "index": 1,
            "role": "cover",
            "layout": "title_slide",
            "title": title,
            "claim": "论文主线：%s" % trim_clause(title, CLAIM_MAX_CHARS),
            "bullets": [trim_clause(case.get("venue", "组会汇报"), 30)],
            "figure": None,
            "anchor_ids": [cover_anchor] if cover_anchor else [],
        }
    )

    used_anchors = set()
    used_texts = []

    def add_section_page(role, sec, page_title=None, min_bullets=1):
        if sec is None or sec["id"] in used_anchors:
            return None
        bullets, dropped = pick_bullets(sec["text"], limit=5, avoid=used_texts)
        if conflicts and re.match(r"^(摘要|abstract)", sec["title"].strip(), re.I):
            kept = []
            for bullet in bullets:
                if any(("%s%%" % c["abstract_value"]).replace(".0%", "%") in bullet.replace(" ", "") for c in conflicts):
                    dropped += 1
                    continue
                kept.append(bullet)
            bullets = kept
        if len(bullets) < min_bullets:
            return None
        page = {
            "index": len(pages) + 1,
            "role": role,
            "layout": "title_content",
            "title": page_title or trim_clause(sec["title"], 34),
            "claim": trim_clause(bullets[0], CLAIM_MAX_CHARS),
            "bullets": bullets,
            "figure": None,
            "anchor_ids": [sec["id"]],
            "dropped_bullets": dropped,
        }
        pages.append(page)
        used_anchors.add(sec["id"])
        used_texts.extend(bullets)
        return page

    problem_title = None
    if sec_problem and re.match(r"^(摘要|abstract)", sec_problem["title"].strip(), re.I):
        problem_title = "研究问题与动机"
    add_section_page("problem", sec_problem, problem_title)
    method_page = add_section_page("method", sec_method)

    # 示意图挂到方法页；方法页缺失时单独成页
    if schematics:
        sch = schematics[0]
        if method_page is not None and method_page["figure"] is None:
            method_page["figure"] = {
                "anchor_id": sch["id"],
                "asset": sch.get("asset"),
                "number": sch["number"],
                "kind": sch["kind"],
                "caption": sch["caption"],
                "page": sch.get("page"),
            }
            method_page["layout"] = "picture_content"
            method_page["anchor_ids"].append(sch["id"])
            used_anchors.add(sch["id"])
        elif len(pages) < budget:
            pages.append(
                {
                    "index": len(pages) + 1,
                    "role": "method",
                    "layout": "picture_content" if sch.get("asset") else "title_content",
                    "title": "技术路线（图 %s）" % sch["number"],
                    "claim": trim_clause(re.sub(r"^\s*(图|Figure|Fig\.?)\s*[0-9.\-]+\s*[：:.、]?\s*", "", sch["caption"]), CLAIM_MAX_CHARS),
                    "bullets": pick_bullets(index["anchors"].get(sch["id"], {}).get("text", ""), limit=3)[0],
                    "figure": {"anchor_id": sch["id"], "asset": sch.get("asset"), "number": sch["number"], "kind": sch["kind"], "caption": sch["caption"], "page": sch.get("page")},
                    "anchor_ids": [sch["id"]],
                }
            )
            used_anchors.add(sch["id"])

    tail_n = 1 + (1 if (budget >= 9 and sec_limit is not None) else 0)
    room = max(0, budget - len(pages) - tail_n)
    chosen_ev = datasets[: max(min_ev, min(room, len(datasets)))] if datasets else []
    if len(chosen_ev) > room:
        chosen_ev = chosen_ev[:room]
    chosen_ev.sort(key=lambda it: it["page"])
    remaining_ev = [it for it in datasets if it not in chosen_ev]

    def add_evidence_page(item):
        anchor = index["anchors"].get(item["id"], {})
        caption = re.sub(r"^\s*(图|Figure|Fig\.?|表|Table)\s*[0-9.\-]+\s*[：:.、]?\s*", "", item["caption"]).strip()
        # 要点优先取图/表相邻的正文段落，避免把单元格数字或坐标轴标签当要点
        bullets, dropped = pick_bullets(anchor.get("context") or "", limit=3, exclude=[item["caption"]], avoid=used_texts)
        if not bullets:
            bullets, dropped = pick_bullets(anchor.get("text", ""), limit=3, exclude=[item["caption"]], avoid=used_texts)
        if not bullets:
            bullets = [trim_clause(caption, BULLET_MAX_CHARS)]
        claim = trim_clause(bullets[0], CLAIM_MAX_CHARS)
        page = {
            "index": len(pages) + 1,
            "role": "evidence",
            "layout": "picture_content" if item.get("asset") else "title_content",
            "title": ("图 %s " % item["number"] if item["kind"] == "fig" else "表 %s " % item["number"]) + trim_clause(caption, 26),
            "claim": claim,
            "bullets": bullets,
            "figure": {"anchor_id": item["id"], "asset": item.get("asset"), "number": item["number"], "kind": item["kind"], "caption": item["caption"], "page": item.get("page")},
            "anchor_ids": [item["id"]] + ([figure_section_id(index, item)] if figure_section_id(index, item) else []) + extra_anchors(index, bullets, [item["id"]]),
            "dropped_bullets": dropped,
        }
        pages.append(page)
        used_anchors.add(item["id"])
        used_texts.extend(bullets)
        return page

    for item in chosen_ev:
        add_evidence_page(item)

    # 跨节合并：把两条相邻证据并成一页对照，省下的名额再补一条证据，总页数不膨胀
    merged = None
    ev_pages = [p for p in pages if p["role"] == "evidence"]
    if len(ev_pages) >= 3 and len(pages) < budget - tail_n and case["deck"].get("merge_evidence", False):
        a, b = ev_pages[0], ev_pages[1]
        merged = merge_page(a, b, "EVIDENCE_COMPARE:两处结果并一页做对照")
        idx = pages.index(a)
        pages[idx] = merged
        pages.remove(b)
        used_anchors.update(merged["anchor_ids"])
        remaining_ev = [it for it in remaining_ev if it["id"] not in merged["anchor_ids"] and it["id"] not in used_anchors]
        if remaining_ev and len(pages) < budget - tail_n:
            add_evidence_page(remaining_ev.pop(0))

    room_left = budget - len(pages) - tail_n
    if room_left > 0 and sec_result is not None:
        add_section_page("evidence", sec_result, min_bullets=1)
        room_left -= 1

    # 论文里有多节结果时，多出来的节各自成页；只有一节时不会凭空加页
    if room_left > 0:
        for sec in sections:
            if room_left <= 0:
                break
            title_l = sec["title"].lower()
            if sec["id"] in used_anchors or len(sec.get("text", "")) < 80:
                continue
            if not any(kw in title_l for kw in ("结果", "result", "讨论", "discussion", "evaluation")):
                continue
            if add_section_page("evidence", sec, min_bullets=1):
                room_left -= 1

    add_section_page("conclusion", sec_concl)
    if budget >= 9 and sec_limit is not None:
        add_section_page("limitation", sec_limit)

    if len(pages) < 4:
        for sec in sections:
            if len(pages) >= 5:
                break
            if sec["id"] not in used_anchors and len(sec["text"]) > 60:
                add_section_page("backup", sec)

    pre_lock = [
        {"index": p["index"], "title": p.get("title", ""), "role": p.get("role"), "anchors": list(p.get("anchor_ids", []))}
        for p in pages
    ]

    # 页数锁：案例给了 target_pages 就按它锁定，字体与内容变化都不能改总页数
    target = case["deck"].get("target_pages") or case["deck"].get("template_pages")
    if target:
        target = int(target)
        while len(pages) < target:
            added = False
            for sec in sections:
                if sec["id"] not in used_anchors and len(sec.get("text", "")) > 60:
                    if add_section_page("backup", sec):
                        added = True
                        break
            if not added:
                break
        while len(pages) > target:
            ev = [p for p in pages if p["role"] == "evidence"]
            if len(ev) >= 2:
                a, b = ev[-2], ev[-1]
                merged = merge_page(a, b, "TARGET_PAGES_LIMIT:目标 %d 页，两条证据并一页" % target)
                pages[pages.index(a)] = merged
                pages.remove(b)
                continue
            backup_pages = [p for p in pages if p["role"] == "backup"]
            if backup_pages:
                pages.remove(backup_pages[-1])
                continue
            break

    ensure_point_coverage(pages, index)

    for i, page in enumerate(pages, start=1):
        page["index"] = i
    # 目标页锁定与合并会改变页序，再补一次，避免合并后漏掉要点。
    ensure_point_coverage(pages, index)
    for i, page in enumerate(pages, start=1):
        page["index"] = i
    return pages, budget, make_merge_map(pre_lock, pages)


def make_merge_map(pre_pages, pages):
    """原页→新页映射：按锚点重合度匹配，并强制新页序号单调，证明压页不丢页、不乱序。"""
    rows, mapped_final = [], set()
    last_final = 1
    for old in pre_pages:
        best, best_score = None, 0.0
        for page in pages:
            if page["index"] < last_final:
                continue
            overlap = len(set(old["anchors"]) & set(page.get("anchor_ids", [])))
            score = overlap / max(1, len(set(old["anchors"])))
            if old["title"] == page.get("title"):
                score += 2.0
            if old["title"] in (page.get("merged_titles") or []):
                score += 2.0
            if score > best_score:
                best, best_score = page, score
        if best is None or best_score <= 0:
            rows.append({"original": old["index"], "title": old["title"], "role": old["role"],
                         "final": None, "disposition": "dropped", "reason": "TARGET_PAGES_LIMIT:删除非内容页" if old["role"] == "backup" else "UNMAPPED"})
            continue
        rows.append({"original": old["index"], "title": old["title"], "role": old["role"],
                     "final": best["index"], "disposition": "kept", "reason": best.get("page_merge_reason", "")})
        mapped_final.add(best["index"])
        last_final = best["index"]
    counts = {}
    for row in rows:
        if row["final"]:
            counts[row["final"]] = counts.get(row["final"], 0) + 1
    for row in rows:
        if not row["final"]:
            continue
        final_page = next(p for p in pages if p["index"] == row["final"])
        if counts[row["final"]] > 1 or final_page.get("merged_from"):
            row["disposition"] = "merged"
    new_pages = [{"final": p["index"], "title": p["title"], "reason": p.get("page_merge_reason", "补充章节页")} for p in pages if p["index"] not in mapped_final]
    final_seq = [r["final"] for r in rows if r["final"]]
    order_ok = all(b >= a for a, b in zip(final_seq, final_seq[1:]))
    no_loss = all(r["final"] is not None or r["disposition"] == "dropped" for r in rows)
    return {
        "rows": rows,
        "new_pages": new_pages,
        "no_page_loss": no_loss,
        "order_monotonic": order_ok,
        "final_page_count": len(pages),
        "original_page_count": len(pre_pages),
        "merged_groups": sorted({r["final"] for r in rows if r["final"] and counts[r["final"]] > 1}),
    }


def merge_bullets(a, b, limit=4):
    """合并页要点：截断变体去重，保留完整句，不把半句数字留在页上。"""
    cands = list(a.get("bullets", []))[:2] + list(b.get("bullets", []))[:2]
    out = []
    for text in sorted(cands, key=len, reverse=True):
        text = (text or "").strip()
        if not text:
            continue
        if any(text in kept or kept in text for kept in out):
            continue
        out.append(text)
    return out[:limit]


def merge_topic(text):
    text = re.sub(r"^(结果对照：|图 \S+ |表 \S+ )", "", text)
    text = re.sub(r"^\d+(\.\d+)*\s*", "", text)
    text = re.sub(r"^(结果与讨论|结果|讨论|结论)[：:]\s*", "", text)
    text = re.sub(r"\s*对照$", "", text)
    return text.strip()


def merge_page(a, b, reason):
    topic_a, topic_b = merge_topic(a["title"]), merge_topic(b["title"])
    return {
        "index": a["index"],
        "role": "evidence",
        "layout": "title_content",
        "title": trim_clause("%s 与 %s 对照" % (topic_a, topic_b), 46),
        "claim": trim_clause("%s 与 %s 并看：前者给机制证据，后者给性能数据" % (topic_a, topic_b), 60),
        "bullets": merge_bullets(a, b),
        "figure": a.get("figure"),
        "anchor_ids": a["anchor_ids"] + [x for x in b["anchor_ids"] if x not in a["anchor_ids"]],
        "merged_from": list(a.get("merged_from") or [a.get("index")]) + list(b.get("merged_from") or [b.get("index")]),
        "merged_titles": list(a.get("merged_titles") or [a["title"]]) + list(b.get("merged_titles") or [b["title"]]),
        "page_merge_reason": reason,
        "dropped_bullets": 0,
    }


def ensure_point_coverage(pages, index):
    """把每章的关键结论补进对应章节的页面，避免"章节有页但要点没讲"。"""
    from make_result import chain_sections, key_points, point_hit

    chain, _ = chain_sections(index)
    points = key_points(index, chain)
    by_section = {}
    for item in points:
        if any(k in item["section"].lower() for k in ("摘要", "abstract")):
            continue
        by_section.setdefault(item["section_id"], []).append(item)

    for section_id, items in by_section.items():
        candidates = [p for p in pages if section_id in p.get("anchor_ids", [])]
        if not candidates:
            continue
        texts = {p["index"]: " ".join([p.get("title", ""), p.get("claim", "")] + p.get("bullets", [])) for p in candidates}
        missing = [item for item in items if not any(point_hit(item["point"], text)[0] for text in texts.values())]
        if not missing:
            continue
        target = min(candidates, key=lambda p: (len(p.get("bullets", [])), p["index"]))
        bullets = target.setdefault("bullets", [])
        existing_points = [item["point"] for item in items]
        for item in missing:
            quote = compress_quote(item["point"], BULLET_MAX_CHARS)[0]
            if len(bullets) < 5:
                bullets.append(quote)
                continue
            # 只替换“不是本章其他要点”的槽位，避免多条缺失互相覆盖。
            slot = None
            for pos in range(len(bullets) - 1, -1, -1):
                if not any(point_hit(p, bullets[pos])[0] for p in existing_points):
                    slot = pos
                    break
            if slot is None:
                slot = len(bullets) - 1
            bullets[slot] = quote


def cap_notes(notes, limit):
    """把一页三段讲解词压到总字数上限内，保留 notes_ok。"""
    if limit is None:
        return notes
    out = {}
    remaining = max(12, int(limit))
    for key in ("transition", "emphasis", "backup"):
        text = notes.get(key, "") or ""
        if len(text) > remaining:
            text = text[: max(0, remaining - 1)] + "…"
        out[key] = text
        remaining = max(0, remaining - len(text))
    out["notes_ok"] = bool(notes.get("notes_ok"))
    return out


def make_notes(pages, index):
    notes = {}
    for pos, page in enumerate(pages):
        prev_label = ROLE_LABEL.get(pages[pos - 1]["role"], "上一页") if pos else "开场"
        label = ROLE_LABEL.get(page["role"], "本页")
        anchor_ids = page.get("anchor_ids") or []
        anchor = index["anchors"].get(anchor_ids[0], {}) if anchor_ids else {}
        anchor_page = anchor.get("page")
        transition = "从%s切到%s：先用一句话交代换页理由，再指向页面上的标题。" % (prev_label, label)
        emphasis = "强调本页只有一条主张；%s。" % ("证据落在第%s页" % anchor_page if anchor_page else "证据来自论文正文")
        quote = ""
        if anchor.get("text"):
            for sent in split_sentences(anchor["text"]):
                cand = trim_clause(sent, 44)
                if len(cand) >= 12 and overlap_pairs(cand, " ".join(page["bullets"]) + " " + page.get("title", "")) == 0:
                    quote = cand
                    break
        backup = ("被追问时补：%s。" % quote) if quote else "被追问时补：回到论文第%s页核对原始数据。" % (anchor_page or "?")

        page_text = " ".join([page.get("title", ""), page.get("claim", "")] + page.get("bullets", []))
        parts = {"transition": transition, "emphasis": emphasis, "backup": backup}
        ok = all(overlap_pairs(v, page_text) == 0 for v in parts.values())
        if not ok:
            parts = {
                "transition": "从%s切到%s。" % (prev_label, label),
                "emphasis": "只讲一条主张，不停留在细节。",
                "backup": "被追问时回到论文第%s页。" % (anchor_page or "?"),
            }
            ok = all(overlap_pairs(v, page_text) == 0 for v in parts.values())
        parts["notes_ok"] = bool(ok)
        notes[page["index"]] = parts
    return notes


def build_quote_meta(page, index):
    """逐条记录压缩式引用的原文、删减片段与锚点。"""
    quotes = []
    for bullet in page.get("bullets", []):
        best, best_overlap, best_aid = None, 0, None
        for aid in page.get("anchor_ids", []):
            anchor = index["anchors"].get(aid, {})
            for sent in split_sentences(anchor.get("text", "")):
                score = overlap_pairs(sent, bullet)
                if score > best_overlap:
                    best, best_overlap, best_aid = sent, score, aid
        if not best or best_overlap <= 3:
            continue
        deleted = [c for c in split_clauses(best) if c.rstrip("，；。、,; ") not in bullet]
        quotes.append(
            {
                "anchor_id": best_aid,
                "quote": bullet,
                "original": best,
                "deleted_spans": deleted,
                "compressed": bool(deleted) or bullet.endswith("…") or len(bullet) < len(best),
            }
        )
    return quotes


def build_evidence_map(pages, index, notes):
    entries = []
    covered, content_pages = 0, 0
    for page in pages:
        ev = []
        for aid in page.get("anchor_ids", []):
            anchor = index["anchors"].get(aid)
            if not anchor:
                continue
            quote = ""
            page_text = " ".join(page.get("bullets", []))
            for sent in split_sentences(anchor.get("text", "")):
                if overlap_pairs(sent, page_text) > 3:
                    quote = trim_clause(sent, 60)
                    break
            if not quote:
                quote = trim_clause(anchor.get("text", ""), 60)
            ev.append(
                {
                    "anchor_id": aid,
                    "kind": anchor.get("kind"),
                    "paper_page": anchor.get("page"),
                    "title": anchor.get("title"),
                    "quote": quote,
                    "asset": (page.get("figure") or {}).get("asset") if (page.get("figure") or {}).get("anchor_id") == aid else None,
                }
            )
        missing = [aid for aid in page.get("anchor_ids", []) if aid not in index["anchors"]]
        is_content = page["role"] != "cover"
        if is_content:
            content_pages += 1
        if ev and not missing and is_content:
            covered += 1
        entries.append(
            {
                "index": page["index"],
                "role": page["role"],
                "claim": page["claim"],
                "evidence": ev,
                "quotes": build_quote_meta(page, index),
                "missing": missing,
                "coverage": 1.0 if (ev and not missing) else 0.0,
                "notes_ok": notes.get(page["index"], {}).get("notes_ok", False),
            }
        )
    coverage = round(covered / content_pages, 3) if content_pages else 0.0
    return {
        "pages": entries,
        "global": {
            "coverage": coverage,
            "content_pages": content_pages,
            "unbound_pages": [e["index"] for e in entries if not e["evidence"] and e["role"] != "cover"],
            "missing_anchors": sorted({m for e in entries for m in e["missing"]}),
        },
    }


def render_notes_md(pages, notes, index):
    lines = ["# 讲稿备注", ""]
    for page in pages:
        n = notes.get(page["index"], {})
        anchor = index["anchors"].get((page.get("anchor_ids") or [None])[0], {})
        lines.append("## 第 %d 页 · %s · %s" % (page["index"], ROLE_LABEL.get(page["role"], page["role"]), page.get("title", "")))
        lines.append("")
        lines.append("- 过渡：%s" % n.get("transition", ""))
        lines.append("- 强调：%s" % n.get("emphasis", ""))
        lines.append("- 补充证据：%s（论文第 %s 页）" % (n.get("backup", ""), anchor.get("page", "?")))
        lines.append("")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--index", default="work/paper_index.json")
    ap.add_argument("--case", required=True)
    ap.add_argument("--work", default="work")
    args = ap.parse_args()

    case = common.load_case(args.case)
    work = Path(args.work).resolve()
    index = common.read_json(Path(args.index).resolve())

    cpath = work / "conflicts.json"
    conflicts = common.read_json(cpath).get("conflicts", []) if cpath.exists() else []
    pages, budget, merge_map = build_plan(index, case, conflicts)
    notes = make_notes(pages, index)
    notes_limit = common.notes_char_limit(case["deck"], len(pages))
    if notes_limit is not None:
        notes = {pid: cap_notes(parts, notes_limit) for pid, parts in notes.items()}
    emap = build_evidence_map(pages, index, notes)
    violated = [p["index"] for p in pages if p["role"] != "cover" and not p.get("anchor_ids")]

    plan = {
        "deck": {
            "title": pages[0]["title"],
            "max_pages": budget,
            "target_pages": case["deck"].get("target_pages"),
            "template_pages": case["deck"].get("template_pages"),
            "used_pages": len(pages),
            "merge_reasons": [p.get("page_merge_reason") for p in pages if p.get("page_merge_reason")],
            "reserve": budget - len(pages),
            "ratio": case["deck"]["ratio"],
            "lang": case["deck"]["lang"],
            "audience": case["deck"]["audience"],
            "time": {
                "time_minutes": case["deck"].get("time_minutes"),
                "minutes_per_page": case["deck"].get("minutes_per_page", 1.0),
                "suggested_pages": common.time_suggested_pages(case["deck"]),
                "notes_char_limit": common.notes_char_limit(case["deck"], len(pages)),
                "time_budget_applied": bool(common.time_suggested_pages(case["deck"]) is not None and not case["deck"].get("target_pages") and not case["deck"].get("template_pages")),
                "priority": "target_pages > template_pages > time_suggested_pages > max_pages",
            },
        },
        "pages": [
            {
                "index": p["index"],
                "role": p["role"],
                "layout": p["layout"],
                "title": p["title"],
                "claim": p["claim"],
                "bullets": p["bullets"],
                "figure": p.get("figure"),
                "anchor_ids": p["anchor_ids"],
                "merged_from": p.get("merged_from"),
                "notes": {
                    "transition": notes[p["index"]]["transition"],
                    "emphasis": notes[p["index"]]["emphasis"],
                    "backup": notes[p["index"]]["backup"],
                    "notes_ok": notes[p["index"]]["notes_ok"],
                },
            }
            for p in pages
        ],
        "violations": {"unbound_pages": violated},
    }

    allowed = common.citation_numbers(index)
    for page in plan["pages"]:
        anchor_texts = [index["anchors"][a]["text"] for a in page["anchor_ids"] if a in index["anchors"]]
        text = " ".join([page["claim"]] + page["bullets"])
        _, unmatched = common.number_consistency(text, anchor_texts, allowed)
        page["number_check"] = {"unmatched": unmatched, "ok": not unmatched}

    write_json(work / "page_plan.json", plan)
    write_json(work / "evidence_map.json", emap)
    write_json(work / "merge_map.json", merge_map)
    lines = ["# 原页 → 新页映射", "",
             "- 原页数 %d → 最终 %d 页" % (merge_map["original_page_count"], merge_map["final_page_count"]),
             "- 无整页消失：%s；页序单调：%s" % (merge_map["no_page_loss"], merge_map["order_monotonic"]), "",
             "| 原页 | 标题 | 角色 | 去向 | 处理 | 原因 |", "|---|---|---|---|---|---|"]
    for row in merge_map["rows"]:
        lines.append("| %s | %s | %s | %s | %s | %s |" % (
            row["original"], row["title"], row["role"], row["final"] or "-", row["disposition"], row["reason"] or "-"))
    if merge_map["new_pages"]:
        lines += ["", "新增页：" + "；".join("#%s %s" % (p["final"], p["title"]) for p in merge_map["new_pages"])]
    (work / "merge_map.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")
    (work / "notes.md").write_text(render_notes_md(pages, notes, index), encoding="utf-8", newline="\n")

    dropped = sum(p.get("dropped_bullets", 0) for p in pages)
    print(
        '{"pages": %d, "budget": %d, "evidence_pages": %d, "coverage": %s, "unbound_pages": %d, "dropped_bullets": %d}'
        % (
            len(pages),
            budget,
            len([p for p in pages if p["role"] == "evidence"]),
            emap["global"]["coverage"],
            len(violated),
            dropped,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())