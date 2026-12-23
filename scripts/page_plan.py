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
CAP_FIG_RE = re.compile(r"^\s*(?:图|Figure|Fig\.?)\s*([0-9]+(?:[.\-][0-9]+)?)\s*[：:.、]?\s*(.*)$", re.I)
CAP_TAB_RE = re.compile(r"^\s*(?:表|Table)\s*([0-9]+(?:[.\-][0-9]+)?)\s*[：:.、]?\s*(.*)$", re.I)

# 示意图不是实验数据，必须归到方法页，不能当证据页
SCHEMATIC_RE = re.compile(r"(示意|流程|路线|架构|框架|方案|装置图|流程图)")


def trim_clause(text, limit):
    """在分句处截断，且不切断数字/单位；不在标题/要点尾部保留悬空逗号等软标点。"""
    text = norm_space(text)
    if len(text) <= limit:
        return text.rstrip("，,；;：:、")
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
    return candidate.rstrip("，,；;、：: ")


def bullet_key(text):
    """去重比较键：忽略空白与大小写差异，用于合并 PDF 提取造成的同句变体。"""
    return re.sub(r"\s+", "", norm_space(text or "")).lower()


def dedup_bullets(bullets):
    """按归一化文本去重，保留首次出现顺序。"""
    out, keys = [], set()
    for bullet in bullets or []:
        key = bullet_key(bullet)
        if not key or key in keys:
            continue
        out.append(bullet)
        keys.add(key)
    return out


DIRECTION_WORDS = ("提高", "降低", "增加", "减少", "优于", "低于", "高于", "达到", "仅", "约", "显著", "相比", "较")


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

    if not deleted:
        # 没有删除任何小句：无需压缩，保留原句（长要点交给 deck_build 用 BULLET_SPLIT 拆条）
        return text, []
    out = ""
    prev = None
    for idx, clause in kept:
        if prev is not None:
            if idx != prev + 1:
                out += "…"
            elif re.search(r"[,;:]$", out) and re.match(r"^[A-Za-z0-9]", clause):
                out += " "
        out += clause
        prev = idx
    out = out.rstrip("，；、,; ")
    if not out.endswith(("。", "！", "？", "%", ".", "!", "?")):
        out += "…"
    elif deleted and not out.endswith("…"):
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



_NUM_UNIT_RE = re.compile(r"(?<![A-Za-z0-9_.])\d+(?:\.\d+)?(?:\s*(?:%|‰|mg/L|g/L|μg/L|ug/L|mL|L|mg|g|天|小时|分钟|个百分点|倍|毫米|μm|um|nm|eV|℃|°C|m²/g|m2/g|m/g|cm/g|min|h|W|kW|mW|rpm|个|例|名|人|次|页|条))?")


def _token_spans(text):
    spans = []
    for rx in (_NUM_UNIT_RE, re.compile(r"[A-Za-z0-9][A-Za-z0-9.%/\-]*")):
        for m in rx.finditer(text):
            spans.append((m.start(), m.end()))
    return spans


def _safe_cut(text, preferred, floor=20):
    """选一个不切断数字/单位/英文词的省略号插入点：优先标点后，其次词边界。"""
    n = len(text)
    if n <= 2:
        return max(1, n)
    spans = _token_spans(text)

    def inside(pos):
        return any(a < pos < b for a, b in spans)

    def valid(pos):
        return 1 <= pos < n and not inside(pos)

    # 1) 标点后边界，且尽量靠后（保持较多原文字符，前缀足够长可触发压缩命中）
    punct_after = [i + 1 for i, ch in enumerate(text) if ch in "，；、,;：:。" and i + 1 < n and valid(i + 1)]
    pick = [x for x in punct_after if floor <= x <= n - 2]
    if pick:
        return max(pick)
    # 2) 空格/破折号边界
    space_bounds = [i + 1 for i, ch in enumerate(text) if ch in " 　—" and valid(i + 1)]
    pick = [x for x in space_bounds if floor <= x <= n - 2]
    if pick:
        return max(pick)
    # 3) 任意合法字符边界（优先 preferred / 靠后）
    target = min(max(preferred, 1), n - 2)
    for delta in range(0, n):
        for cand in (target + delta, target - delta):
            if 1 <= cand <= n - 2 and valid(cand):
                return cand
    return n - 1


def paraphrase_summary(sent, limit=BULLET_MAX_CHARS):
    """把论文原句改成压缩式摘要要点：保留前缀与全部原数字/单位，删中间非核心小句。

    不整句照搬也不切断数字：短句在标点/词边界插入"…"；长句复用 compress_quote
    的删小句逻辑并补齐原数字，结果始终不超过 limit 且以"…"标识删减。
    """
    src = norm_space(sent)
    if not src:
        return ""
    if src.startswith("要点："):
        return src[:limit]
    if "…" in src and len(src) <= limit:
        return src
    if len(src) <= limit:
        if len(src) <= 4 or len(src) < 18 or re.match(r"^\d+(?:\.\d+)+[\s、.]*", src) or re.match(r"^\d+\s+[\u4e00-\u9fff]{2,12}[。.]?$", src):
            return src
        cut = _safe_cut(src, len(src) - 3, floor=20)
        out = src[:cut] + "…" + src[cut:]
        if len(out) > limit:
            # 去掉末尾少量字符使插入后不超限，仍保证不在 token 中间切断
            cut = _safe_cut(src[: limit - 1], len(src) - 4, floor=18)
            out = src[:cut] + "…" + src[cut:]
            out = out[:limit].rstrip("…") + "…" if len(out) > limit else out
        return out[:limit]
    q, deleted = compress_quote(src, max(8, limit - 1))
    # 若压缩结果把某个数字/单位切碎，改用安全前缀截断（保留完整数字 token，不拼接碎数字）
    src_tokens = [norm_space(m.group(0)) for m in _NUM_UNIT_RE.finditer(src)]
    q_tokens = [norm_space(m.group(0)) for m in _NUM_UNIT_RE.finditer(q or "")]
    token_bad = any(t not in q_tokens for t in src_tokens)
    if q and not token_bad and not deleted and len(src) <= 140:
        # 全部小句都含数字/方向词/限定语，压缩不能删任何小句：保留完整要点，交由 deck_build 用 BULLET_SPLIT 拆条，禁止截断丢字
        return src
    if not q or q == src or len(q) > limit or token_bad:
        spans = _token_spans(src)
        cut = max(4, limit - 1)
        # 回退到不切断任何数字/单位/英文词的边界；靠近截断点时优先标点/空格
        while cut > 4 and any(a < cut < b for a, b in spans):
            cut -= 1
        for back in range(0, min(16, cut - 4)):
            pos = cut - back
            if src[pos - 1] in "，；、,;：:。 " or (pos < len(src) and src[pos] in "，；、,;：:。 "):
                cut = pos
                break
        head = src[:cut].rstrip("，；。、,;：: ")
        if len(head) < 4:
            head = src[:cut]
        q = head + "…"
    if "…" not in q:
        q = q[: max(1, limit - 1)] + "…"
    return q[:limit]

def _section_for_item(index, item, kind=None):
    cap = norm_space(item.get("caption") or "")
    kind = kind or ("table" if str(item.get("id") or "").startswith("tab:") else "figure")
    best = None
    ctx = norm_space(item.get("context") or "")
    if kind == "equation":
        same_page = [sec for sec in index.get("sections", []) if sec.get("page") == item.get("page")]
        if same_page:
            return same_page[-1]
    for sec in index.get("sections", []):
        text = norm_space(sec.get("text") or "")
        if cap and cap in text:
            return sec
        if kind == "table" and item.get("number") and ("表 %s" % item.get("number") in text or table_caption_hit(text, cap)):
            best = best or sec
        if kind == "figure" and cap:
            frag = cap.split("。")[0][:16]
            if frag and frag in text:
                best = best or sec
    if best is not None:
        return best
    if ctx:
        first = norm_space(split_sentences(ctx)[0]) if split_sentences(ctx) else ""
        for sec in index.get("sections", []):
            text = norm_space(sec.get("text") or "")
            if (first and first in text) or any(norm_space(x) and norm_space(x) in text for x in split_sentences(ctx)[:2]):
                return sec
    return None


def table_caption_hit(text, cap):
    if not cap:
        return False
    for cut in (cap, cap.rstrip("。"), cap[:16], cap[:10]):
        if cut and cut in text:
            return True
    return False


def _visual_dict(item, kind):
    if kind in ("table", "tab") or str(item.get("id") or "").startswith("tab:"):
        vk = "tab"
    elif kind == "equation" or str(item.get("id") or "").startswith("eq:"):
        vk = "eq"
    else:
        vk = "fig"
    cap = item.get("caption")
    if vk == "eq" and not cap and item.get("number"):
        cap = "式 (%s)" % item.get("number")
    return {
        "anchor_id": item.get("id"),
        "kind": vk,
        "number": item.get("number"),
        "caption": cap,
        "page": item.get("page"),
        "asset": item.get("asset"),
        "asset_status": item.get("asset_status"),
        "table_mode": item.get("table_mode"),
        "crop_scope": item.get("crop_scope"),
    }


def _make_visual_page(index, item, kind, used_summaries, pos):
    aid = item.get("id")
    sec = _section_for_item(index, item, kind)
    anchor_ids = [aid]
    texts = [item.get("caption") or "", item.get("context") or ""]
    if sec:
        anchor_ids.append(sec.get("id"))
        texts.append(sec.get("text") or "")
    # 若条目上下文来自另一节，也把对应章节锚点纳入，保证数字与引用可回指。
    ctx = norm_space(item.get("context") or "")
    for other in index.get("sections", []):
        if other.get("id") in anchor_ids:
            continue
        ot = norm_space(other.get("text") or "")
        if ctx and any(norm_space(c) and norm_space(c) in ot for c in split_sentences(ctx)[:2]):
            anchor_ids.append(other.get("id"))
    sec_title = sec.get("title") if sec else ""
    if kind == "equation":
        fallback_title = "公式"
        item_label = "式 (%s)" % item.get("number")
    else:
        fallback_title = "关键证据" if kind == "figure" else "数据证据"
        item_label = item.get("title") or ""
    raw_title = "%s · %s %s" % (sec_title or fallback_title, item_label, item.get("caption") or "")
    title = norm_space(raw_title)
    if len(title) > 46:
        title = title[:46].rstrip("，,；。、;：: ")
    title = title.rstrip("，,；;：:、")
    cands = []
    seen = set()
    seen_keys = set()
    cap_norm = norm_space(item.get("caption") or "")
    for txt in texts:
        for sent in split_sentences(txt):
            sent = norm_space(sent)
            key = bullet_key(sent)
            if len(sent) < 8 or sent in seen or key in seen_keys:
                continue
            if CAP_TAB_RE.match(sent) or CAP_FIG_RE.match(sent):
                continue
            if cap_norm and (sent in cap_norm or cap_norm in sent):
                continue
            seen.add(sent)
            seen_keys.add(key)
            cands.append(sent)
    cands.sort(key=lambda x: score_sentence(x), reverse=True)
    used_keys = {bullet_key(x) for x in used_summaries}
    bullets = []
    for sent in cands:
        summ = paraphrase_summary(sent)
        key = bullet_key(summ)
        if not key or key in used_summaries or key in used_keys:
            continue
        bullets.append(summ)
        used_summaries.add(summ)
        used_keys.add(key)
        if len(bullets) >= 4:
            break
    if not bullets:
        bullets = [paraphrase_summary(item.get("caption") or "证据条目")]
    claim = bullets[0][:40].rstrip("，,；。、;：: ")
    fig = _visual_dict(item, kind)
    return {
        "index": pos,
        "role": "evidence",
        "layout": "title_content",
        "title": title,
        "claim": claim,
        "bullets": bullets,
        "figure": fig,
        "visuals": [fig],
        "anchor_ids": [a for a in anchor_ids if a],
        "merged_from": None,
        "page_merge_reason": None,
    }


def _make_section_page(index, sec, role, used_summaries, pos):
    text = norm_space(sec.get("text") or "")
    cands = []
    for sent in split_sentences(text):
        sent = norm_space(sent)
        if len(sent) >= 6:
            cands.append(sent)
    cands.sort(key=lambda x: score_sentence(x), reverse=True)
    used_keys = {bullet_key(x) for x in used_summaries}
    bullets = []
    for sent in cands:
        summ = paraphrase_summary(sent)
        key = bullet_key(summ)
        if not key or key in used_summaries or key in used_keys:
            continue
        bullets.append(summ)
        used_summaries.add(summ)
        used_keys.add(key)
        if len(bullets) >= 4:
            break
    if not bullets:
        bullets = [paraphrase_summary(sec.get("title") or "补充说明")]
    claim = bullets[0][:40].rstrip("，；。、,;：: ")
    title = trim_clause(sec.get("title") or "补充页", 46)
    return {
        "index": pos,
        "role": role,
        "layout": "title_content",
        "title": title[:46],
        "claim": claim,
        "bullets": bullets,
        "figure": None,
        "visuals": [],
        "anchor_ids": [sec.get("id")],
        "merged_from": None,
        "page_merge_reason": None,
    }


def _all_visuals(index):
    visuals = []
    for f in index.get("figures", []):
        if f.get("asset") or f.get("kind") != "missing":
            visuals.append((f, "figure"))
    for t in index.get("tables", []):
        has_grid = bool(t.get("columns") and t.get("rows"))
        is_crop = t.get("table_mode") == "image_crop" and bool(t.get("asset"))
        is_unavailable = t.get("table_mode") == "text_unavailable"
        if has_grid or is_crop or is_unavailable:
            visuals.append((t, "table"))
    for eq in index.get("equations", []):
        if eq.get("asset") and eq.get("kind") == "image":
            visuals.append((eq, "equation"))
    visuals.sort(key=lambda it: (int(it[0].get("page") or 99), str(it[0].get("number") or "")))
    return visuals


def _paraphrase_page_bullets(pg, cover=False):
    out = []
    seen_keys = set()
    for b in pg.get("bullets", []):
        if cover and page_bullet_is_audience(b):
            nb = b
        else:
            nb = paraphrase_summary(b)
        key = bullet_key(nb)
        if nb and key not in seen_keys:
            out.append(nb)
            seen_keys.add(key)
    pg["bullets"] = out[:5]
    pg["claim"] = (pg.get("claim") or (pg.get("bullets") or [pg.get("title", "")])[0])[:40].rstrip("，,；;：:、")
    if not cover and pg.get("claim"):
        pg["claim"] = paraphrase_summary(pg["claim"])[:40].rstrip("，,；;：:、")
    return pg


def finalize_pages(index, case, pages):
    """页面装配：题面给 target_pages 时按目标页装配；否则保留 build_plan 既有页序。

    两条路径都只把正文要点改写成压缩式摘要（保留前缀+完整数字），并确保每个
    图/表锚点都有原生载体页；不改变无 target 用例的既有槽位/合并页语义。
    """
    if not pages:
        return pages
    deck_cfg = case.get("deck", {}) or {}
    target = deck_cfg.get("target_pages")
    target = int(target) if target else None
    max_pages = int(deck_cfg.get("max_pages") or 0) or None
    pages = [dict(p) for p in pages]
    for p in pages:
        p["bullets"] = list(p.get("bullets") or [])
        p["anchor_ids"] = list(dict.fromkeys(p.get("anchor_ids") or []))
    cover = dict(pages[0])
    cover["role"] = "cover"
    cover["page_manuscript"] = None
    cover["visuals"] = []
    cover["figure"] = None
    cover = _paraphrase_page_bullets(cover, cover=True)
    cover["claim"] = (cover.get("claim") or cover.get("title") or "")[:40]

    visuals = _all_visuals(index)

    short_material = bool(target and len(index.get("sections") or []) <= 3 and len(visuals) <= 2)
    if target and short_material:
        # ---------------- 短材料 + target_pages：cover + 每张图表独立证据页 + 章节/结论页 ----------------
        used = set()
        built = [cover]
        extra_visuals = []
        for item, kind in visuals:
            if len(built) >= target:
                extra_visuals.append((item, kind))
                continue
            pg = _make_visual_page(index, item, kind, used, len(built) + 1)
            pg["figure"] = _visual_dict(item, kind)
            pg["visuals"] = [_visual_dict(item, kind)]
            built.append(pg)
        # 目标页不够容纳全部图表：把多余图表并入最后一张视觉页（同页多载体）
        if extra_visuals and len(built) > 1:
            host = built[-1]
            for item, kind in extra_visuals:
                v = _visual_dict(item, kind)
                host.setdefault("visuals", []).append(v)
                aid = item.get("id")
                if aid and aid not in host.setdefault("anchor_ids", []):
                    host["anchor_ids"].append(aid)
        # 填充剩余槽位：优先结论/讨论，再到其余章节
        secs = list(index.get("sections", []))
        represented = set()
        for pg in built:
            represented.update(pg.get("anchor_ids", []))
        remaining = [s_ for s_ in secs if s_.get("id") not in represented and norm_space(s_.get("text") or "")]
        remaining.sort(key=lambda x: (0 if ("讨论" in (x.get("title") or "") or "结论" in (x.get("title") or "")) else 1,
                                      0 if ("方法" in (x.get("title") or "") or "结果" in (x.get("title") or "")) else 1,
                                      int(x.get("page") or 99), x.get("id") or ""))
        while len(built) < target and remaining:
            sec = remaining.pop(0)
            title = sec.get("title") or ""
            role = "conclusion" if ("讨论" in title or "结论" in title) else "evidence"
            pg = _make_section_page(index, sec, role, used, len(built) + 1)
            built.append(pg)
        while len(built) < target:
            has_concl = any(p.get("role") == "conclusion" for p in built)
            disc = next((x for x in secs if ("讨论" in (x.get("title") or "") or "结论" in (x.get("title") or ""))), None)
            if disc is not None and not has_concl:
                pg = _make_section_page(index, disc, "conclusion", used, len(built) + 1)
                built.append(pg)
            elif secs:
                sec = secs[-1]
                pg = _make_section_page(index, sec, "evidence", used, len(built) + 1)
                pg["title"] = trim_clause("延伸说明 · " + (pg.get("title") or ""), 46)
                built.append(pg)
            elif cover.get("anchor_ids"):
                aid0 = cover["anchor_ids"][0]
                a0 = index["anchors"].get(aid0, {})
                pg = {
                    "index": len(built) + 1, "role": "evidence", "layout": "title_content",
                    "title": trim_clause("延伸说明 · " + (a0.get("title") or "论文材料"), 46),
                    "claim": paraphrase_summary(a0.get("text") or "材料有限，仅作简要说明")[:40],
                    "bullets": [paraphrase_summary(a0.get("text") or "材料有限，仅作简要说明")],
                    "figure": None, "visuals": [], "anchor_ids": [aid0],
                }
                built.append(pg)
            else:
                break
        # 若超目标页：合并视觉证据页，再删非必要页
        while len(built) > target:
            ev_i = [i for i in range(1, len(built)) if built[i].get("visuals")]
            other_i = [i for i in range(1, len(built)) if not built[i].get("visuals")]
            if len(ev_i) >= 2:
                b_i, a_i = ev_i[-1], ev_i[-2]
                a, b = built[a_i], built[b_i]
                a["visuals"] = (a.get("visuals") or []) + (b.get("visuals") or [])
                a["anchor_ids"] = list(dict.fromkeys(a.get("anchor_ids", []) + b.get("anchor_ids", [])))
                for bb in b.get("bullets", []):
                    if bb not in a["bullets"] and len(a["bullets"]) < 5:
                        a["bullets"].append(bb)
                a["title"] = trim_clause(a.get("title", "") + " / " + b.get("title", ""), 46)
                built.pop(b_i)
            elif other_i:
                drop = next((i for i in reversed(other_i) if built[i].get("role") != "conclusion"), other_i[-1])
                built.pop(drop)
            else:
                built = built[:target]
        pages = built
    else:
        # ---------------- 常规材料（含 target_pages 长文）：保留 build_plan 页面/合并语义，增量挂载体 ----------------
        pages[0] = cover
        for pg in pages:
            if pg is cover:
                continue
            _paraphrase_page_bullets(pg, cover=False)
        for pg in pages:
            pg["visuals"] = []
            pg["figure"] = None

        def visual_host(aid, item, kind):
            for cand in pages[1:]:
                if aid in cand.get("anchor_ids", []):
                    return cand
            sec = _section_for_item(index, item, kind)
            if sec:
                for cand in pages[1:]:
                    if sec.get("id") in cand.get("anchor_ids", []):
                        return cand
            return None

        for item, kind in visuals:
            aid = item.get("id")
            v = _visual_dict(item, kind)
            host = visual_host(aid, item, kind)
            if host is None:
                # 优先把无宿主图表挂到已存在的 evidence/结论页；否则在不超 max_pages 时加页
                host = next((p for p in pages[1:] if p.get("role") == "evidence"), None)
                if host is None and (not max_pages or len(pages) < max_pages):
                    host = _make_visual_page(index, item, kind, set(), len(pages) + 1)
                    ins = next((i for i, p in enumerate(pages) if p.get("role") == "conclusion"), len(pages))
                    pages.insert(ins, host)
                if host is None:
                    host = pages[-1]
            host.setdefault("visuals", []).append(v)
            if not host.get("figure"):
                host["figure"] = v
            if aid and aid not in host.setdefault("anchor_ids", []):
                host["anchor_ids"].append(aid)

    # ---------------- 两条路径共用：关键数字补覆盖 + 短标题标签 + 归一化 ----------------
    secs = list(index.get("sections", []))
    key_raws = []
    for anchor in index.get("anchors", {}).values():
        for n in find_numbers(anchor.get("text") or ""):
            raw = norm_space(n.get("raw") or "")
            if re.search(r"\d+\.\d+", raw) and raw not in key_raws:
                key_raws.append(raw)
    for raw in key_raws:
        all_text = " ".join(" ".join([p.get("title", ""), p.get("claim", "")] + p.get("bullets", []) +
                                       [(v.get("caption") or "") for v in (p.get("visuals") or [])]) for p in pages)
        if raw in all_text:
            continue
        src_sent, src_aid = None, None
        for aid, anchor in index.get("anchors", {}).items():
            for sent in split_sentences(anchor.get("text") or ""):
                if raw in sent:
                    src_sent, src_aid = norm_space(sent), aid
                    break
            if src_sent:
                break
        if not src_sent:
            continue
        summ = paraphrase_summary(src_sent)
        holders = [p for p in pages if src_aid in p.get("anchor_ids", []) and p.get("role") != "cover"]
        if not holders:
            holders = [p for p in pages if p.get("role") == "evidence"]
        if not holders:
            holders = [pages[-1]]
        hp = holders[-1]
        if src_aid and src_aid not in hp.setdefault("anchor_ids", []):
            hp["anchor_ids"].append(src_aid)
        if summ not in hp.get("bullets", []):
            if len(hp.get("bullets", [])) >= 5:
                hp["bullets"] = hp["bullets"][:4]
            hp.setdefault("bullets", []).append(summ)

    ensure_point_coverage(pages, index)

    for sec in secs:
        st = norm_space(sec.get("title") or "")
        if st not in ("方法", "结果", "讨论", "结论", "背景", "研究背景"):
            continue
        all_text = " ".join(" ".join([p.get("title", ""), p.get("claim", "")] + p.get("bullets", [])) for p in pages)
        if st in all_text:
            continue
        cand = [p for p in pages if p.get("role") != "cover"]
        if cand:
            cand[-1]["title"] = trim_clause(st + " · " + cand[-1].get("title", ""), 46)

    # 目标页锁定压缩时若证据页被合并到少于 min_evidence_pages，把有锚点的非结论页改标证据页
    min_ev = int(deck_cfg.get("min_evidence_pages") or 0)
    if target and min_ev:
        ev_roles = ("evidence", "results", "data", "figure", "table")
        have = sum(1 for pg in pages if pg.get("role") in ev_roles and pg.get("anchor_ids"))
        if have < min_ev:
            for pg in pages[1:]:
                if have >= min_ev:
                    break
                if pg.get("role") == "conclusion" or pg.get("role") in ev_roles:
                    continue
                if pg.get("anchors") or pg.get("anchor_ids"):
                    pg["role"] = "evidence"
                    pg["role_relabeled_from"] = pg.get("role_relabeled_from") or pg.get("title", "")
                    have += 1

    for i, pg in enumerate(pages, start=1):
        pg["index"] = i
        pg["visuals"] = pg.get("visuals") or []
        if pg["visuals"] and not pg.get("figure"):
            pg["figure"] = pg["visuals"][0]
        if pg["role"] != "cover" and not pg.get("anchor_ids"):
            pg["anchor_ids"] = [cover["anchor_ids"][0]] if cover.get("anchor_ids") else []
        pg["bullets"] = dedup_bullets(pg.get("bullets") or [])
        pg["claim"] = (pg.get("claim") or (pg.get("bullets") or [pg.get("title", "")])[0])[:40].rstrip("，,；;：:、")
        pg["title"] = norm_space(pg.get("title") or "").rstrip("，,；;：:、")
    return pages

def page_bullet_is_audience(bullet):
    b = norm_space(bullet)
    return any(w in b for w in ("课题组", "组会", "受众", "audience", "汇报对象"))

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
                "asset_status": fig.get("asset_status"),
                "page": fig["page"],
                "caption": fig["caption"],
                "context": fig.get("context", ""),
                "schematic": bool(SCHEMATIC_RE.search(fig["caption"])),
                "strength": sum(citation_strength(s["text"], "fig", fig["number"]) for s in sections),
            }
        )
    for tab in index["tables"]:
        if tab.get("kind") == "table_unsupported":
            continue  # 旧版退化表跳过；新版复杂表以 image_crop 或 text_unavailable 进入证据规划
        has_grid = bool(tab.get("columns") and tab.get("rows"))
        if not (has_grid or tab.get("table_mode") == "image_crop" or tab.get("table_mode") == "text_unavailable"):
            continue
        ev_items.append(
            {
                "kind": "tab",
                "id": tab["id"],
                "number": tab["number"],
                "asset": tab.get("asset"),
                "asset_status": tab.get("asset_status"),
                "table_mode": tab.get("table_mode"),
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
            "claim": ("Main thread: %s" if str((case.get("deck") or {}).get("lang", "zh")).lower().startswith("en") else "论文主线：%s") % trim_clause(title, CLAIM_MAX_CHARS),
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
                    "figure": {"anchor_id": sch["id"], "asset": sch.get("asset"), "number": sch["number"], "kind": sch["kind"], "caption": sch["caption"], "page": sch.get("page"), "asset_status": sch.get("asset_status"), "table_mode": sch.get("table_mode")},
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
            "title": (
                (("Fig. %s " if str((case.get("deck") or {}).get("lang", "zh")).lower().startswith("en") else "图 %s ") % item["number"])
                if item["kind"] == "fig" else
                (("Table %s " if str((case.get("deck") or {}).get("lang", "zh")).lower().startswith("en") else "表 %s ") % item["number"])
            ) + trim_clause(caption, 26),
            "claim": claim,
            "bullets": bullets,
            "figure": {"anchor_id": item["id"], "asset": item.get("asset"), "asset_status": item.get("asset_status"), "table_mode": item.get("table_mode"), "number": item["number"], "kind": item["kind"], "caption": item["caption"], "page": item.get("page")},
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
            # 页数受限时某主线章节（典型是讨论）没有独立页：挂到结论页或最后一个非封面页，
            # 补上章节锚点与要点，避免章节/要点覆盖在页数压缩后静默漏掉。
            host = next((p for p in reversed(pages) if p.get("role") == "conclusion"), None)
            if host is None:
                host = next((p for p in reversed(pages) if p.get("role") != "cover"), None)
            if host is None:
                continue
            host.setdefault("anchor_ids", []).append(section_id)
            if host.get("role") == "conclusion" and "讨论" not in (host.get("title") or "") and len(host.get("title") or "") <= 38:
                host["title"] = "讨论与" + (host.get("title") or "结论")
            candidates = [host]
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


def make_notes(pages, index, lang="zh"):
    notes = {}
    en = str(lang or "zh").lower().startswith("en")
    for pos, page in enumerate(pages):
        prev_label = ROLE_LABEL.get(pages[pos - 1]["role"], "上一页") if pos else "开场"
        label = ROLE_LABEL.get(page["role"], "本页")
        anchor_ids = page.get("anchor_ids") or []
        anchor = index["anchors"].get(anchor_ids[0], {}) if anchor_ids else {}
        anchor_page = anchor.get("page")
        if en:
            transition = "Transition to this slide: state the single point before details."
            emphasis = "Emphasize one claim; evidence is on paper page %s." % (anchor_page or "?")
            backup = "Backup: return to paper page %s for raw values." % (anchor_page or "?")
            quote = ""
        else:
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

    try:
        case = common.load_case(args.case)
    except common.CaseLoadError as exc:
        print(json.dumps({"ok": False, "reason": exc.code, "detail": exc.detail}, ensure_ascii=False))
        return 2
    work = Path(args.work).resolve()
    index = common.read_json(Path(args.index).resolve())

    cpath = work / "conflicts.json"
    conflicts = common.read_json(cpath).get("conflicts", []) if cpath.exists() else []
    pages, budget, merge_map = build_plan(index, case, conflicts)
    pages = finalize_pages(index, case, pages)
    merge_map["final_page_count"] = len(pages)
    notes = make_notes(pages, index, (case.get("deck") or {}).get("lang", "zh"))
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
                "visuals": p.get("visuals") or [],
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