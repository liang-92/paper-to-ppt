"""第三步：按页序规划与模板建稿，输出 pptx、结构化快照、偏差记录。

只写占位符，不改母版；占位符缺失或几何不适用时，按同一套边距规则新排，
并把偏差写进 work/deviations.json。图片按原始宽高比缩放，绝不拉伸。

用法：
    python scripts/deck_build.py --case case.json --work work --out work/deck.pptx
输出：
    work/deck.pptx、work/deck_snapshot.json、work/deviations.json、work/build_report.json
返回：
    stdout 一行 JSON {slides, deviations, degraded_pages, snapshot_sha}
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common
import fonts
from common import TextMeasurer, norm_space, sha256_json, write_json

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import PP_PLACEHOLDER
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Pt

LAYOUT_HINTS = {
    "title_slide": ["title slide", "标题幻灯片", "标题页"],
    "title_content": ["title and content", "标题和内容", "内容和标题", "正文"],
    "picture_content": ["title and content", "标题和内容", "内容和标题", "正文"],
}

FONT_STEPS = [28, 26, 24, 22, 20, 18, 17, 16, 15, 14, 13, 12]
EMU = 12700

# info 只记录模板归一化动作，warn 才影响页面状态
INFO_CODES = {
    "BODY_BOX_RESIZED",
    "FOOTER_TEXTBOX",
    "CAPTION_TEXTBOX",
    "PICTURE_PLACEHOLDER_FILLED",
    "PICTURE_NO_PLACEHOLDER",
    "TABLE_INSERTED",
    "TABLE_CROP_AS_IMAGE",
    "TABLE_TEXT_UNAVAILABLE",
    "FIGURE_UNAVAILABLE_NO_RENDERER",
    "CAPTION_ONLY",
    "BULLET_SPLIT",
}

TABLE_EN = {
    "条件": "Condition",
    "降解率": "Degradation",
    "降解率(%)": "Degradation (%)",
    "样品": "Sample",
    "比表面积 (m/g)": "Surface area (m/g)",
    "比表面积(m2/g)": "Surface area (m2/g)",
    "孔容 (cm/g)": "Pore volume (cm/g)",
    "禁带宽度 (eV)": "Band gap (eV)",
    "尿素(g)": "Urea (g)",
    "投加量(g/L)": "Dosage (g/L)",
    "速率常数(min-1)": "Rate constant (min-1)",
    "产物": "Product",
    "底盘": "Chassis",
    "产量": "Titer",
    "年份": "Year",
    "数据集": "Dataset",
    "节点数": "Nodes",
    "边数": "Edges",
    "纯 TiO": "Pure TiO2",
    "纯 TiO2": "Pure TiO2",
    "酿酒酵母": "S. cerevisiae",
    "大肠杆菌": "E. coli",
    "青蒿酸": "Artemisinic acid",
    "柚皮素": "Naringenin",
    "紫杉醇前体": "Taxol precursor",
    "人参皂苷 CK": "Ginsenoside CK",
    "未改性生物炭": "Raw biochar",
    "复合材料": "Composite",
}


def pt(v):
    return Emu(int(round(v * EMU)))


def theme_info(prs):
    major, minor, accent = "Calibri", "Calibri", "1F3864"
    for part in prs.part.package.iter_parts():
        if str(part.partname).endswith("theme1.xml"):
            xml = part.blob.decode("utf-8", "ignore")
            m = re.search(r"<a:majorFont>.*?<a:latin typeface=\"([^\"]*)\"", xml, re.S)
            if m and m.group(1):
                major = m.group(1)
            m = re.search(r"<a:minorFont>.*?<a:latin typeface=\"([^\"]*)\"", xml, re.S)
            if m and m.group(1):
                minor = m.group(1)
            m = re.search(r"<a:accent1>\s*<a:srgbClr val=\"([0-9A-Fa-f]{6})\"", xml, re.S)
            if m:
                accent = m.group(1)
            break
    return {"major": major, "minor": minor, "accent": accent}


def find_layout(prs, kind):
    hints = LAYOUT_HINTS.get(kind, [])
    for layout in prs.slide_layouts:
        name = (layout.name or "").lower()
        if any(h.lower() in name for h in hints):
            return layout
    return prs.slide_layouts[5] if len(prs.slide_layouts) > 5 else prs.slide_layouts[-1]


def placeholder_by_type(slide, types):
    for ph in slide.placeholders:
        try:
            if ph.placeholder_format.type in types:
                return ph
        except ValueError:
            continue
    return None


def clear_template_slides(prs):
    """模板只提供版式，不把模板自带的示例页带进产物。"""
    removed = len(prs.slides)
    for sld_id in list(prs.slides._sldIdLst):
        r_id = sld_id.rId
        prs.slides._sldIdLst.remove(sld_id)
        try:
            prs.part.drop_rel(r_id)
        except KeyError:
            pass
    return removed


def style_runs(shape, font_name, size, bold=False, color=None, align=PP_ALIGN.LEFT, spacing=1.0):
    tf = shape.text_frame
    tf.word_wrap = True
    for p in tf.paragraphs:
        p.alignment = align
        p.line_spacing = spacing
        p.space_after = Pt(6)
        for r in p.runs:
            r.font.name = font_name
            r.font.size = Pt(size)
            r.font.bold = bold
            if color is not None:
                r.font.color.rgb = color


def fill_lines(shape, lines, font_name, size, bold=False, color=None, align=PP_ALIGN.LEFT):
    tf = shape.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.TOP
    tf.clear()
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = 1.0
        p.space_after = Pt(6)
        run = p.add_run()
        run.text = line
        run.font.name = font_name
        run.font.size = Pt(size)
        run.font.bold = bold
        if color is not None:
            run.font.color.rgb = color


def place(shape, left, top, width, height):
    shape.left, shape.top, shape.width, shape.height = pt(left), pt(top), pt(width), pt(height)


def box_inside(shape):
    """文本框内部可用宽高（扣掉默认内边距）。"""
    return max(24.0, shape.width / EMU - 14.4), max(18.0, shape.height / EMU - 14.4)


def choose_size(measurer, lines, width, height, ceiling=26):
    need = 0.0
    size = FONT_STEPS[-1]
    for size in FONT_STEPS:
        if size > ceiling:
            continue
        need = 0.0
        for line in lines:
            need += measurer.lines_needed(line or " ", size, width) * size * 1.32 + 6
        if need <= height:
            return size, need
    return size, need


def image_size(path):
    from PIL import Image

    with Image.open(path) as img:
        return img.size


def fit_picture(area_left, area_top, area_width, area_height, path):
    w, h = image_size(path)
    ratio = w / h if h else 1.6
    pw = area_width
    ph = pw / ratio
    if ph > area_height:
        ph = area_height
        pw = ph * ratio
    return area_left + (area_width - pw) / 2, area_top + (area_height - ph) / 2, pw, ph


def has_cjk(text):
    return any("\u4e00" <= ch <= "\u9fff" for ch in (text or ""))


def en_cell(text):
    text = norm_space(text or "")
    if not has_cjk(text):
        return text
    if text in TABLE_EN:
        return TABLE_EN[text]
    stripped = re.sub(r"[\u4e00-\u9fff]+", " ", text)
    stripped = norm_space(stripped).strip(" ()")
    return stripped or "item"


def table_from_index(index, anchor_id):
    for tab in index.get("tables", []):
        if tab.get("id") != anchor_id:
            continue
        cols = [c for c in (tab.get("columns") or []) if str(c).strip()]
        rows = [[str(c) for c in r] for r in (tab.get("rows") or []) if any(str(c).strip() for c in r)]
        if len(cols) >= 2 and rows:
            return {"columns": cols, "rows": rows}
    return None


def table_text(table):
    return " ".join(table["columns"] + [" ".join(r) for r in table["rows"]])


def add_data_table(slide, table, left, top, width, max_height, theme, font_size=14.0):
    """把从论文文本层还原的表写成真正的 python-pptx 表格，行列与源文本逐字一致。"""
    cols = table["columns"]
    rows = table["rows"]
    ncols = len(cols)
    nrows = 1 + len(rows)
    row_h = 34.0 if nrows <= 4 else 30.0
    if row_h * nrows > max_height:
        row_h = max(18.0, max_height / nrows)
    height = row_h * nrows
    shape = slide.shapes.add_table(nrows, ncols, pt(left), pt(top), pt(width), pt(height))
    shape.name = "T_table"
    tbl = shape.table
    first_w = width * (0.42 if ncols == 2 else 0.28)
    rest_w = (width - first_w) / max(1, ncols - 1)
    for ci in range(ncols):
        tbl.columns[ci].width = pt(first_w if ci == 0 else rest_w)
    for ri in range(nrows):
        tbl.rows[ri].height = pt(row_h)
        values = cols if ri == 0 else rows[ri - 1]
        for ci in range(ncols):
            cell = tbl.cell(ri, ci)
            cell.text = values[ci] if ci < len(values) else ""
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_left = pt(6)
            cell.margin_right = pt(6)
            cell.margin_top = pt(2)
            cell.margin_bottom = pt(2)
            for p in cell.text_frame.paragraphs:
                p.alignment = PP_ALIGN.LEFT
                for r in p.runs:
                    r.font.name = theme["minor"]
                    r.font.size = Pt(font_size)
                    r.font.bold = ri == 0
    return nrows, ncols


def _hard_split_clause(measurer, text, size, width, max_lines):
    """超长单句按可容纳字符数硬拆，优先标点且不切断数字/单位；不丢任何字符。"""
    if measurer.lines_needed(text, size, width) <= max_lines:
        return [text]
    out = []
    rest = text
    while rest and measurer.lines_needed(rest, size, width) > max_lines:
        lo, hi = 1, len(rest)
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if measurer.lines_needed(rest[:mid], size, width) <= max_lines:
                lo = mid
            else:
                hi = mid - 1
        cut = max(1, lo)
        for pos in range(cut, max(1, cut - 14), -1):
            if rest[pos - 1] in "，；、,;：:。 ":
                cut = pos
                break
        while cut > 1 and cut < len(rest) and (
            (rest[cut - 1].isdigit() or rest[cut - 1] in ".%")
            and (rest[cut].isdigit() or rest[cut] in ".%")
        ):
            cut -= 1
        cut = max(1, cut)
        out.append(rest[:cut])
        rest = rest[cut:]
    if rest:
        out.append(rest)
    return out


def split_long_bullets(measurer, bullets, size, width, max_lines=5):
    """超过五行的要点按分句拆成多条独立要点，而非截断丢弃后半句。"""
    out, split_count = [], 0
    for bullet in bullets:
        if measurer.lines_needed(bullet or " ", size, width) <= max_lines:
            out.append(bullet)
            continue
        segments = [p for p in re.split(r"(?<=[。！？；;!?，,、])", bullet) if p]
        chunks, cur = [], ""
        for seg in segments:
            cand = cur + seg
            if cur and measurer.lines_needed(cand, size, width) > max_lines:
                chunks.append(cur)
                cur = seg
            else:
                cur = cand
        if cur:
            chunks.append(cur)
        pieces = []
        for chunk in chunks:
            pieces.extend(_hard_split_clause(measurer, chunk, size, width, max_lines))
        out.extend(pieces)
        split_count += max(0, len(pieces) - 1)
    return out, split_count


EN_ROLE = {
    "cover": "Title",
    "problem": "Problem",
    "method": "Method",
    "evidence": "Evidence",
    "conclusion": "Conclusion",
    "limitation": "Limitation",
    "backup": "Backup",
}
ROLE_CN = {
    "cover": "题目页",
    "problem": "问题与动机",
    "method": "方法与设计",
    "evidence": "关键证据",
    "conclusion": "结论与贡献",
    "limitation": "局限与展望",
    "backup": "补充材料",
}


def plan_text(plan):
    parts = []
    for page in plan.get("pages", []):
        parts.extend([page.get("title") or "", page.get("claim") or ""])
        parts.extend(str(b or "") for b in (page.get("bullets") or []))
        figure = page.get("figure") or {}
        parts.append(figure.get("caption") or "")
    return " ".join(parts)


EN_TERMS = [
    ("降解率", "degradation efficiency"),
    ("去除率", "removal efficiency"),
    ("矿化", "mineralization"),
    ("投加量", "dosage"),
    ("初始浓度", "initial concentration"),
    ("浓度", "concentration"),
    ("循环", "cycling"),
    ("稳定性", "stability"),
    ("比表面积", "surface area"),
    ("孔容", "pore volume"),
    ("孔径", "pore size"),
    ("禁带宽度", "band gap"),
    ("速率常数", "rate constant"),
    ("抑制率", "inhibition"),
    ("溶出", "leaching"),
]

NUM_RE = re.compile(r"[0-9]+(?:\.[0-9]+)?\s*(?:%|mg/L|g/L|min-1|min|h|℃|eV|m2/g|nm|mL|W|mg|g)?")


def cjk_count(text):
    return len([c for c in (text or "") if "\u4e00" <= c <= "\u9fff"])


def en_skeleton(text):
    """把一句中文要点压成英文数字骨架：术语 + 数值，保留方向，细节留给 notes。"""
    numbers = [m.group(0).strip() for m in NUM_RE.finditer(text or "")]
    numbers = list(dict.fromkeys(numbers))[:6]
    terms = [en for zh, en in EN_TERMS if zh in (text or "")]
    direction = "up" if re.search(r"(提高|增至|升至|增加)", text or "") else ("down" if re.search(r"(降低|降至|减少|下降)", text or "") else "")
    if terms:
        head = ", ".join(terms[:2])
        body = "Key data: " + ", ".join(numbers) if numbers else "see notes"
        return "%s - %s%s" % (head, body, (" (%s)" % direction) if direction else "")
    if numbers:
        return "Key data: " + ", ".join(numbers) + ((" (%s)" % direction) if direction else "")
    return "Point: see notes for the source sentence."


def english_only(plan, index):
    """没有中文字体时的降级：幻灯片英文承载论点，中文原文完整进 notes 与 source_text。

    标题换成 Slide N + 角色，主张/要点用术语 + 数字骨架；图注换成 Fig./Table。
    原文先存进 page["source_text"]，构建时写进备注，保证 notes 汉字数 == 原文汉字数。
    """
    for i, page in enumerate(plan.get("pages", []), start=1):
        page["source_text"] = {
            "title": page.get("title", ""),
            "claim": page.get("claim", ""),
            "bullets": list(page.get("bullets", [])),
            "figure_caption": (page.get("figure") or {}).get("caption", ""),
            "table": "",
        }
        role = EN_ROLE.get(page.get("role"), "Slide")
        anchor = index.get("anchors", {}).get((page.get("anchor_ids") or [None])[0], {})
        page["title"] = "Slide %d - %s" % (i, role)
        en_bullets = [en_skeleton(b) for b in page.get("bullets", [])]
        page["claim"] = en_bullets[0] if en_bullets else "See paper page %s" % (anchor.get("page") or "?")
        page["bullets"] = en_bullets or ["Point: see notes."]
        fig_objs = []
        if page.get("figure"):
            fig_objs.append(page["figure"])
        for v in page.get("visuals") or []:
            if v:
                fig_objs.append(v)
        for figure in fig_objs:
            vk = figure.get("kind")
            if vk == "eq":
                figure["caption"] = "Eq. (%s) (paper p.%s)" % (figure.get("number"), figure.get("page"))
            elif vk == "fig":
                figure["caption"] = "Fig. %s (paper p.%s)" % (figure.get("number"), figure.get("page"))
            else:
                figure["caption"] = "Table %s (paper p.%s)" % (figure.get("number"), figure.get("page"))
        done_tabs = set()
        for figure in fig_objs:
            if figure.get("kind") == "tab":
                aid = figure.get("anchor_id")
                if aid in done_tabs:
                    continue
                done_tabs.add(aid)
                tab = next((t for t in index.get("tables", []) if t.get("id") == aid), None)
                if tab and tab.get("columns") and tab.get("rows"):
                    orig = {"columns": list(tab["columns"]), "rows": [list(r) for r in tab["rows"]]}
                    page["source_text"]["table"] = table_text(orig)
                    tab["columns"] = [en_cell(c) for c in orig["columns"]]
                    tab["rows"] = [[en_cell(c) for c in r] for r in orig["rows"]]
    return plan


def build(case, work, out_path):
    plan = common.read_json(work / "page_plan.json")
    index = common.read_json(work / "paper_index.json")
    template_path = Path(case["template"])
    if not template_path.is_absolute():
        template_path = Path(case["_case_dir"]) / template_path
    prs = Presentation(str(template_path))
    template_slides_removed = clear_template_slides(prs)

    theme = theme_info(prs)
    typo = fonts.resolve(theme["minor"], plan_text(plan))
    english_fallback = not typo.get("cjk_ok", True)
    if english_fallback:
        plan = english_only(plan, index)
    english_labels = bool(english_fallback or str((plan.get("deck") or {}).get("lang", "zh")).lower().startswith("en"))
    if typo.get("chosen"):
        theme["major"] = typo["chosen"]
        theme["minor"] = typo["chosen"]
    accent = None
    try:
        accent = RGBColor.from_string(theme["accent"].upper())
    except Exception:
        accent = None

    slide_w = prs.slide_width / EMU
    slide_h = prs.slide_height / EMU
    ratio_value = slide_w / slide_h if slide_h else 0
    if abs(ratio_value - 4.0 / 3.0) <= 0.06:
        slide_ratio = "4:3"
    elif abs(ratio_value - 16.0 / 9.0) <= 0.06:
        slide_ratio = "16:9"
    else:
        slide_ratio = "custom"
    margin = 46.0
    measurer = TextMeasurer(typo.get("font_file"))
    deviations = []
    report = []

    for page in plan["pages"]:
        layout = find_layout(prs, page["layout"])
        slide = prs.slides.add_slide(layout)
        page_dev = []
        shown = list(page.get("bullets", []))
        split_count = 0

        title_ph = placeholder_by_type(slide, [PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE])
        body_ph = placeholder_by_type(slide, [PP_PLACEHOLDER.BODY, PP_PLACEHOLDER.OBJECT, PP_PLACEHOLDER.SUBTITLE])

        title_size = 40 if page["role"] == "cover" else 28
        cover_title_bottom = None
        if title_ph is not None:
            tw, th = box_inside(title_ph)
            title_size, title_need = choose_size(measurer, [page["title"]], tw, th, ceiling=title_size)
            if page["role"] == "cover":
                cover_title_left = title_ph.left / EMU
                cover_title_top = title_ph.top / EMU
                cover_title_width = title_ph.width / EMU
                cover_title_height = max(56.0, title_need + 14.0)
                place(title_ph, cover_title_left, cover_title_top, cover_title_width, cover_title_height)
                cover_title_bottom = cover_title_top + cover_title_height
            fill_lines(title_ph, [page["title"]], theme["major"], title_size, bold=True)
        else:
            box = slide.shapes.add_textbox(pt(margin), pt(margin), pt(slide_w - 2 * margin), pt(56))
            box.name = "T_title_fallback"
            tw, th = box_inside(box)
            title_size, title_need = choose_size(measurer, [page["title"]], tw, th, ceiling=title_size)
            if page["role"] == "cover":
                cover_title_height = max(56.0, title_need + 14.0)
                place(box, margin, margin, slide_w - 2 * margin, cover_title_height)
                cover_title_bottom = margin + cover_title_height
            fill_lines(box, [page["title"]], theme["major"], title_size, bold=True)
            page_dev.append("TITLE_PLACEHOLDER_MISSING")

        visuals = page.get("visuals") or ([page.get("figure")] if page.get("figure") else [])
        pic_items, table_items = [], []
        for vis in visuals:
            if not vis:
                continue
            if vis.get("kind") == "tab" or str(vis.get("anchor_id") or "").startswith("tab:"):
                tmode = vis.get("table_mode")
                if tmode == "image_crop":
                    a_path = work / vis.get("asset") if vis.get("asset") else None
                    if a_path and a_path.exists():
                        pic_items.append((vis, a_path))
                        page_dev.append("TABLE_CROP_AS_IMAGE")
                    else:
                        page_dev.append("TABLE_DATA_MISSING")
                elif tmode == "text_unavailable":
                    page_dev.append("TABLE_TEXT_UNAVAILABLE")
                else:
                    tbl = table_from_index(index, vis.get("anchor_id"))
                    if tbl:
                        table_items.append((vis, tbl))
                    else:
                        if vis.get("asset_status") == "unavailable_no_renderer" and not vis.get("asset"):
                            page_dev.append("TABLE_TEXT_UNAVAILABLE")
                        else:
                            page_dev.append("TABLE_DATA_MISSING")
            else:
                a_path = work / vis.get("asset") if vis.get("asset") else None
                if a_path and a_path.exists():
                    pic_items.append((vis, a_path))
                elif vis.get("asset_status") == "unavailable_no_renderer":
                    page_dev.append("FIGURE_UNAVAILABLE_NO_RENDERER")
                else:
                    page_dev.append("FIGURE_ASSET_MISSING")
        has_pic = bool(pic_items)
        has_table = bool(table_items)
        if not visuals and page.get("figure"):
            page_dev.append("FIGURE_ASSET_MISSING")
        table = table_items[0][1] if table_items else None
        figure = table_items[0][0] if (not pic_items and table_items) else ((pic_items[0][0] if pic_items else (visuals[0] if visuals else {})))
        page_table = None

        if page["role"] == "cover":
            wanted_top = (cover_title_bottom + 18.0) if cover_title_bottom is not None else 150.0
            subtitle_top = min(max(150.0, wanted_top), slide_h - 140.0)
            if body_ph is not None:
                place(body_ph, margin, subtitle_top, slide_w - 2 * margin, 90)
                fill_lines(body_ph, page["bullets"], theme["minor"], 20)
                page_dev.append("BODY_BOX_RESIZED")
            else:
                box = slide.shapes.add_textbox(pt(margin), pt(subtitle_top), pt(slide_w - 2 * margin), pt(90))
                box.name = "T_sub_fallback"
                fill_lines(box, page["bullets"], theme["minor"], 20)
                page_dev.append("SUBTITLE_PLACEHOLDER_MISSING")
            size_used = 20
        else:
            top = 112.0
            has_visual = has_pic or has_table
            bottom_reserve = 96.0 if has_visual else 58.0
            body_h = slide_h - top - bottom_reserve
            pic_area = table_area = None
            if has_visual:
                text_w = (slide_w - 2 * margin) * 0.45 - 12
                pic_left = margin + text_w + 24
                pic_w = slide_w - margin - pic_left
                if has_pic and has_table:
                    pic_area = (pic_left, top, pic_w, body_h * 0.48)
                    table_area = (pic_left, top + body_h * 0.48 + 8, pic_w, max(58.0, body_h * 0.52 - 8))
                elif has_pic:
                    pic_area = (pic_left, top, pic_w, body_h)
                else:
                    table_area = (pic_left, top, pic_w, body_h)
            else:
                text_w = slide_w - 2 * margin

            body_width = max(24.0, text_w - 14.4)
            size_used, _ = choose_size(measurer, page["bullets"], body_width, max(18.0, body_h - 14.4))
            shown, split_count = split_long_bullets(measurer, page["bullets"], size_used, body_width)
            if split_count:
                size_used, _ = choose_size(measurer, shown, body_width, max(18.0, body_h - 14.4))
            if body_ph is not None:
                place(body_ph, margin, top, text_w, body_h)
                fill_lines(body_ph, shown, theme["minor"], size_used)
                page_dev.append("BODY_BOX_RESIZED")
            else:
                box = slide.shapes.add_textbox(pt(margin), pt(top), pt(text_w), pt(body_h))
                box.name = "T_body_fallback"
                fill_lines(box, shown, theme["minor"], size_used)
                page_dev.append("BODY_PLACEHOLDER_MISSING")
            if split_count:
                page_dev.append("BULLET_SPLIT")

            for pvis, passet in pic_items:
                left, pic_top, pw, ph = fit_picture(*pic_area, str(passet))
                pic_ph = placeholder_by_type(slide, [PP_PLACEHOLDER.PICTURE])
                if pic_ph is not None and "BODY_PLACEHOLDER_MISSING" not in page_dev:
                    place(pic_ph, left, pic_top, pw, ph)
                    pic_ph.insert_picture(str(passet))
                    page_dev.append("PICTURE_PLACEHOLDER_FILLED")
                else:
                    slide.shapes.add_picture(str(passet), pt(left), pt(pic_top), pt(pw), pt(ph))
                    page_dev.append("PICTURE_NO_PLACEHOLDER")

            if has_table:
                v_left, v_top, v_w, v_h = table_area
                nrows, ncols = add_data_table(slide, table, v_left, v_top + 4, v_w, max(54.0, v_h - 8), theme)
                page_table = {"rows": nrows, "cols": ncols, "source": "text_grid"}
                page_dev.append("TABLE_INSERTED")

            caption_only = any(
                v.get("table_mode") == "text_unavailable" or v.get("asset_status") == "unavailable_no_renderer"
                for v in visuals
            )
            if visuals and (has_pic or has_table or caption_only):
                if caption_only and not (has_pic or has_table):
                    page_dev.append("CAPTION_ONLY")
                caps = []
                for v in visuals:
                    c = norm_space(v.get("caption") or "")
                    if not c and v.get("kind") == "eq":
                        c = ("Eq. (%s)" if english_labels else "式 (%s)") % v.get("number")
                    if c:
                        caps.append(c)
                if caps:
                    cap = slide.shapes.add_textbox(pt(margin), pt(slide_h - 82), pt(slide_w - 2 * margin), pt(24))
                    cap.name = "T_caption"
                    cap.text_frame.word_wrap = True
                    caption_text = ("; " if english_labels else "；").join(caps)[:150]
                    pages_seen = [str(v.get("page")) for v in visuals if v.get("page")]
                    if pages_seen:
                        caption_text += (" (paper p.%s)" % ",".join(pages_seen)) if english_labels else ("（源：第 %s 页）" % ",".join(pages_seen))
                    cap.text_frame.text = caption_text
                    style_runs(cap, theme["minor"], 10)
                    page_dev.append("CAPTION_TEXTBOX")

        footer = slide.shapes.add_textbox(pt(margin), pt(slide_h - 30), pt(slide_w - 2 * margin), pt(16))
        footer.name = "T_footer"
        footer.text_frame.word_wrap = False
        footer_title = plan["deck"]["title"][:26] if not english_labels else "Paper deck"
        footer.text_frame.text = "%s · %d / %d" % (footer_title, page["index"], len(plan["pages"]))
        style_runs(footer, theme["minor"], 9)
        page_dev.append("FOOTER_TEXTBOX")

        role_label = EN_ROLE.get(page["role"], "Slide") if english_labels else ROLE_CN.get(page["role"], page["role"])
        role_tag = slide.shapes.add_textbox(pt(slide_w - margin - 104), pt(slide_h - 30), pt(104), pt(16))
        role_tag.name = "T_role_tag"
        role_tag.text_frame.word_wrap = False
        role_tag.text_frame.text = role_label
        for p in role_tag.text_frame.paragraphs:
            p.alignment = PP_ALIGN.RIGHT
        style_runs(role_tag, theme["minor"], 9)

        notes = page.get("notes", {})
        if english_fallback and page.get("source_text"):
            src = page["source_text"]
            notes_text = "\n".join(
                [src.get("title", ""), src.get("claim", "")]
                + list(src.get("bullets", []))
                + [src.get("figure_caption", ""), src.get("table", "")]
            ).strip()
        else:
            if english_labels:
                notes_lines = [
                    "Transition: " + notes.get("transition", ""),
                    "Emphasis: " + notes.get("emphasis", ""),
                    "Backup: " + notes.get("backup", ""),
                ]
            else:
                notes_lines = [
                    "过渡：" + notes.get("transition", ""),
                    "强调：" + notes.get("emphasis", ""),
                    "补充证据：" + notes.get("backup", ""),
                ]
            notes_text = "\n".join([l for l in notes_lines if l.split(":", 1)[-1].split("：", 1)[-1].strip()])
        slide.notes_slide.notes_text_frame.text = notes_text

        for code in page_dev:
            deviations.append(
                {"page": page["index"], "code": code, "severity": "info" if code in INFO_CODES else "warn"}
            )
        report.append(
            {
                "index": page["index"],
                "role": page["role"],
                "role_tag": role_label,
                "layout": layout.name,
                "body_size": size_used,
                "bullets": len(page["bullets"]),
                "rendered_bullets": len(shown),
                "bullet_split": bool(split_count),
                "has_picture": has_pic,
                "has_table": has_table,
                "table": page_table,
                "deviations": page_dev,
                "notes_cjk": cjk_count(notes_text),
                "source_cjk": cjk_count("\n".join(
                    [page.get("source_text", {}).get("title", ""), page.get("source_text", {}).get("claim", "")]
                    + list(page.get("source_text", {}).get("bullets", []))
                    + [page.get("source_text", {}).get("figure_caption", ""), page.get("source_text", {}).get("table", "")]
                )) if page.get("source_text") else None,
            }
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out_path))

    snapshot = snapshot_deck(out_path)
    write_json(work / "deck_snapshot.json", snapshot)
    write_json(work / "deviations.json", {"items": deviations, "count": len(deviations)})
    integrity = {
        "english_only": bool(english_fallback),
        "notes_cjk": sum((r.get("notes_cjk") or 0) for r in report),
        "source_cjk": sum((r.get("source_cjk") or 0) for r in report) if english_fallback else None,
        "assert_ok": (sum((r.get("notes_cjk") or 0) for r in report) == sum((r.get("source_cjk") or 0) for r in report)) if english_fallback else None,
    }
    write_json(work / "build_report.json", {"pages": report, "integrity": integrity, "theme": theme, "typography": typo, "english_only": english_fallback, "slide": [slide_w, slide_h], "slide_ratio": slide_ratio, "ratio_value": round(ratio_value, 4), "pptx": str(out_path), "template_slides_removed": template_slides_removed})
    print(
        json.dumps(
            {
                "slides": len(plan["pages"]),
                "template_slides_removed": template_slides_removed,
                "deviations": len(deviations),
                "deviation_pages": len({d["page"] for d in deviations}),
                "warn_pages": len({d["page"] for d in deviations if d.get("severity", "warn") == "warn"}),
                "snapshot_sha": snapshot["sha256"],
            },
            ensure_ascii=False,
        )
    )
    return snapshot


def snapshot_deck(path):
    """结构化快照：页级文本、版面、图片引用、备注，用于逐页 diff 与回退。"""
    prs = Presentation(str(path))
    pages = []
    for idx, slide in enumerate(prs.slides, start=1):
        shapes = []
        for sh in slide.shapes:
            entry = {
                "name": sh.name,
                "type": str(sh.shape_type),
                "left": round(sh.left / EMU, 1),
                "top": round(sh.top / EMU, 1),
                "width": round(sh.width / EMU, 1),
                "height": round(sh.height / EMU, 1),
            }
            if sh.has_text_frame:
                entry["text"] = [p.text for p in sh.text_frame.paragraphs]
                sizes = sorted({round(r.font.size.pt, 1) for p in sh.text_frame.paragraphs for r in p.runs if r.font.size})
                entry["font_sizes"] = sizes
            if getattr(sh, "has_table", False) and sh.has_table:
                tbl = sh.table
                entry["table"] = {
                    "rows": len(tbl.rows),
                    "cols": len(tbl.columns),
                    "cells": [[tbl.cell(r, c).text for c in range(len(tbl.columns))] for r in range(len(tbl.rows))],
                }
            if "PICTURE" in str(sh.shape_type):
                entry["image_sha256"] = hashlib.sha256(sh.image.blob).hexdigest()
            shapes.append(entry)
        notes = slide.notes_slide.notes_text_frame.text if slide.has_notes_slide else ""
        pages.append({"index": idx, "layout": slide.slide_layout.name, "shapes": shapes, "notes": notes})
    return {
        "slide_size": [round(prs.slide_width / EMU, 1), round(prs.slide_height / EMU, 1)],
        "page_count": len(pages),
        "pages": pages,
        "master_sha256": master_hash(prs),
        "sha256": sha256_json(pages),
    }


def master_hash(prs):
    parts = []
    for part in prs.part.package.iter_parts():
        name = str(part.partname)
        if "slideMaster" in name or "slideLayout" in name or "theme" in name:
            parts.append(name + ":" + hashlib.sha256(part.blob).hexdigest()[:16])
    return hashlib.sha256(("|".join(sorted(parts))).encode("utf-8")).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", required=True)
    ap.add_argument("--work", default="work")
    ap.add_argument("--out", default="work/deck.pptx")
    args = ap.parse_args()
    try:
        case = common.load_case(args.case)
    except common.CaseLoadError as exc:
        print(json.dumps({"ok": False, "reason": exc.code, "detail": exc.detail}, ensure_ascii=False))
        return 2
    case["_case_dir"] = str(Path(args.case).resolve().parent)
    work = Path(args.work).resolve()
    out = Path(args.out).resolve()
    build(case, work, out)
    return 0


if __name__ == "__main__":
    sys.exit(main())