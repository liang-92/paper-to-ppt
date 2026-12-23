"""第一步：解析论文，建立可回溯的证据索引 paper_index.json。

用法：
    python scripts/paper_index.py --case case.json --work work
参数：
    --case   输入 case.json（含 paper 路径与 output_contract）
    --work   工作目录，索引写 work/paper_index.json，图件写 work/assets/
    --dpi    图件裁剪渲染分辨率，默认 200
返回：
    stdout 一行 JSON 摘要 {ok, sections, figures, tables, equations, layout, out}
    paper_index.json 结构见 references/evidence-spec.md
退出码：
    0 正常；2 加密或无法解析（索引仍写出，failures 记录原因）
"""

from __future__ import annotations

import argparse
import io
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import common
from common import find_numbers, norm_space, normalize_number, sha256_file, split_sentences, write_json

try:
    import pymupdf as _native_pymupdf
except ImportError:
    try:
        import fitz as _native_pymupdf
    except ImportError:
        _native_pymupdf = None
pymupdf = _native_pymupdf

SECTION_WORDS = (
    "摘要|abstract|关键词|keywords|引言|前言|绪论|introduction|背景|background|"
    "相关工作|related work|方法|methods?|材料与方法|materials and methods|"
    "实验|experiments?|结果|results?|讨论|discussions?|结论|conclusions?|"
    "局限|limitations?|展望|future work|参考文献|references|致谢|acknowledg"
)

CAP_FIG_RE = re.compile(r"^\s*(?:图|Figure|Fig\.?)\s*([0-9]+(?:[.\-][0-9]+)?)\s*[：:.、]?\s*(.*)$", re.I)
CAP_TAB_RE = re.compile(r"^\s*(?:表|Table)\s*([0-9]+(?:[.\-][0-9]+)?)\s*[：:.、]?\s*(.*)$", re.I)
NUM_HEAD_RE = re.compile(r"^\s*(\d+(?:\.\d+){0,2})[\s、.]*(\S.{0,48})$")
EQ_NO_RE = re.compile(r"\(\s*(\d{1,3})\s*\)\s*$")


def is_cjk(ch):
    return bool(ch) and ord(ch) > 0x2E80


def smart_append(text, piece):
    """按行拼接正文：中文之间不加空格，英文之间加一个空格，避免断行留下空格噪声。"""
    piece = (piece or "").strip()
    if not piece:
        return text
    if not text:
        return piece
    if is_cjk(text[-1]) or is_cjk(piece[0]):
        return text + piece
    return text + " " + piece


def join_parts(lines):
    text = ""
    for line in lines:
        text = smart_append(text, line["text"])
    return text


def order_two_column(lines, page_width):
    """双栏按栏块排序：全宽行切分栏带，栏带内先左栏自上而下，再右栏自上而下。"""
    if not lines:
        return []
    mid = page_width / 2.0
    ordered, band = [], []

    def flush():
        if not band:
            return
        band.sort(
            key=lambda l: (
                1 if l["bbox"][0] >= page_width * 0.45 else 0,
                round(l["bbox"][1], 1),
                l["bbox"][0],
            )
        )
        ordered.extend(band)
        band.clear()

    for line in sorted(lines, key=lambda l: (round(l["bbox"][1], 1), l["bbox"][0])):
        x0, _, x1, _ = line["bbox"]
        width = x1 - x0
        full_width = width >= page_width * 0.60 or (x0 < page_width * 0.20 and x1 > page_width * 0.80)
        if full_width:
            flush()
            ordered.append(line)
        else:
            band.append(line)
    flush()
    return ordered


def line_objects(page):
    out = []
    data = page.get_text("dict")
    for block in data.get("blocks", []):
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            spans = [s for s in line.get("spans", []) if s.get("text", "").strip()]
            if not spans:
                continue
            text = norm_space("".join(s["text"] for s in spans))
            if not text:
                continue
            size = max(round(s["size"] * 2) / 2 for s in spans)
            font = spans[0].get("font", "")
            bold = ("bold" in font.lower()) or bool(spans[0].get("flags", 0) & 16)
            out.append(
                {
                    "text": text,
                    "size": size,
                    "bold": bold,
                    "bbox": [round(v, 2) for v in line["bbox"]],
                    "page": page.number + 1,
                    "font": font,
                }
            )
    out.sort(key=lambda l: (round(l["bbox"][1], 1), l["bbox"][0]))
    return out


def body_size(lines):
    weight = {}
    for line in lines:
        weight[line["size"]] = weight.get(line["size"], 0) + len(line["text"])
    if not weight:
        return 10.0
    return max(weight.items(), key=lambda kv: kv[1])[0]


def is_heading(line, base):
    text = line["text"]
    if len(text) > 90:
        return False
    # 带句读的行是正文；字号明显更大时才算标题
    if ("。" in text or "，" in text) and line["size"] < base * 1.25:
        return False
    stripped = text.rstrip("。：:.")
    if line["size"] >= base * 1.12 and len(stripped) <= 60:
        return True
    if line["bold"] and line["size"] >= base and len(stripped) <= 40:
        return True
    lowered = stripped.lower()
    if len(stripped) <= 30 and re.search(r"^(%s)$" % SECTION_WORDS, lowered):
        return True
    m = NUM_HEAD_RE.match(stripped)
    if not m:
        return False
    number, tail = m.group(1), m.group(2).strip()
    if "。" in tail or "，" in tail or "；" in tail:
        return False
    if ":" in tail or "：" in tail or "至" in tail or "比" in tail:
        return False  # 浓度比、时间区间这类正文被断行后容易伪装成编号标题
    if len(tail) > 26 or not tail:
        return False
    if re.match(r"^([A-Za-z%°℃]|eV|mg|mL|min|mm|kg)", tail):
        return False
    levels = number.count(".") + 1
    if levels > 3:
        return False
    if levels >= 2 and line["size"] < base * 1.05 and not line["bold"]:
        return False
    if line["size"] < base * 0.98:
        return False
    return True


def heading_number(text):
    m = NUM_HEAD_RE.match(text.strip())
    if m:
        return m.group(1)
    return ""


def detect_layout(lines, page_width):
    if not lines:
        return "empty"
    left_lines, right_lines = [], []
    for line in lines:
        x0, y0, x1, y1 = line["bbox"]
        width = x1 - x0
        if width < page_width * 0.18 or width > page_width * 0.50:
            continue  # 排除短标签/单元格与全宽正文行
        if x0 < page_width * 0.35:
            left_lines.append(line)
        elif x0 > page_width * 0.48:
            right_lines.append(line)
    if len(left_lines) >= 3 and len(right_lines) >= 3:
        mid = [l for l in lines if page_width * 0.45 <= l["bbox"][0] <= page_width * 0.55]
        if len(mid) <= max(3, len(lines) * 0.20):
            l_top = min(l["bbox"][1] for l in left_lines)
            l_bot = max(l["bbox"][3] for l in left_lines)
            r_top = min(l["bbox"][1] for l in right_lines)
            r_bot = max(l["bbox"][3] for l in right_lines)
            overlap = max(0.0, min(l_bot, r_bot) - max(l_top, r_top))
            span = min(l_bot - l_top, r_bot - r_top)
            if span > 0 and overlap >= span * 0.35:
                return "two_column"
    return "single_column"


def nonwhite_ratio(page, clip):
    pix = page.get_pixmap(clip=clip, dpi=72)
    data = pix.samples
    if not data:
        return 0.0
    dark = 0
    total = 0
    step = max(1, len(data) // 40000)
    for i in range(0, len(data) - 3, 4 * step):
        total += 1
        if data[i] < 245 or data[i + 1] < 245 or data[i + 2] < 245:
            dark += 1
    return dark / total if total else 0.0


def crop_asset(page, rect, assets_dir, name, dpi):
    rect = pymupdf.Rect(rect) & page.rect
    if rect.is_empty or rect.height < 8 or rect.width < 8:
        return None
    doc = getattr(page, "doc", None)
    if doc is not None and getattr(doc, "renderer_available", True) is False:
        return None
    try:
        if nonwhite_ratio(page, rect) < 0.004:
            return None
        pix = page.get_pixmap(clip=rect, dpi=dpi)
    except Exception:
        return None
    path = assets_dir / name
    pix.save(str(path))
    return path


def embedded_image_asset(doc, page, rect, assets_dir, name):
    """无页面渲染器时尝试直接提取嵌入位图作为表格证据；拿不到返回 None。"""
    try:
        target = pymupdf.Rect(rect)
        best = None
        for img in page.get_images(full=True):
            xref = img[0]
            try:
                data = doc.extract_image(xref)
                rects = page.get_image_rects(xref)
            except Exception:
                continue
            if not data or not data.get("image"):
                continue
            for ir in rects:
                rr = pymupdf.Rect(ir)
                inter = rr & target
                if inter.is_empty or inter.get_area() < 400:
                    continue
                area = inter.get_area()
                if best is None or area > best[0]:
                    best = (area, data)
        if best is not None:
            data = best[1]
            ext = (data.get("ext") or "png").lower()
            path = assets_dir / (name.rsplit(".", 1)[0] + "." + ext)
            path.write_bytes(data["image"])
            return path
    except Exception:
        return None
    return None


def collect_page(page, base, lines=None):
    lines = lines if lines is not None else line_objects(page)
    figures, tables, equations = [], [], []
    consumed = set()

    for idx, line in enumerate(lines):
        text = line["text"]
        mfig = CAP_FIG_RE.match(text)
        mtab = CAP_TAB_RE.match(text)
        ref_like = re.match(r"^\s*(?:图|Figure|Fig\.?|表|Table)\s*[0-9.\-]+\s*(?:给出|展示|显示|表明|说明|比较|为|是|可见|中|所示)", text, re.I)
        if mfig and not ref_like and not mfig.group(2).strip():
            nxt = lines[idx + 1]["text"] if idx + 1 < len(lines) else ""
            if re.match(r"^\s*(?:给出|展示|显示|表明|说明|比较|为|是|可见)", nxt) or nxt.rstrip().endswith("。"):
                ref_like = True
        if mfig and len(text) <= 200 and not ref_like:
            figures.append({"number": mfig.group(1), "caption": text, "line": line, "idx": idx})
            consumed.add(idx)
        elif mtab and len(text) <= 200 and not ref_like:
            tables.append({"number": mtab.group(1), "caption": text, "line": line, "idx": idx})
            consumed.add(idx)
        elif EQ_NO_RE.search(text) and len(text) <= 60 and re.search(r"[=≈≠<>≤≥∑∫]", text):
            equations.append({"number": EQ_NO_RE.search(text).group(1), "text": text, "line": line})
            consumed.add(idx)

    # 编号单独占一行、公式另起一行（或公式本身是位图）时，按同一水平线配对
    taken = {eq["line"]["bbox"][1] for eq in equations}
    for idx, line in enumerate(lines):
        m = re.fullmatch(r"\(\s*(\d{1,3})\s*\)", line["text"].strip())
        if not m or idx in consumed:
            continue
        y_center = (line["bbox"][1] + line["bbox"][3]) / 2
        mate = None
        for j, cand in enumerate(lines):
            if j == idx or j in consumed:
                continue
            c_center = (cand["bbox"][1] + cand["bbox"][3]) / 2
            if abs(c_center - y_center) <= 10 and cand["bbox"][2] < line["bbox"][0] and re.search(r"[=≈≠<>≤≥∑∫]", cand["text"]):
                mate = cand
                break
        if mate is not None:
            equations.append({"number": m.group(1), "text": mate["text"], "line": mate})
            consumed.add(lines.index(mate))
        else:
            equations.append({"number": m.group(1), "text": "", "line": line, "image": True})
        consumed.add(idx)
    return lines, figures, tables, equations, consumed


def table_text_grid_reasons(grid, raw_counts):
    """结构启发式：合并/缺格、空单元格、多层表头均视为文本网格无法可靠还原。"""
    reasons = []
    ncol = len(grid[0]) if grid else 0
    if any(c != ncol for c in raw_counts or []):
        reasons.append("ROW_CELL_COUNT_MISMATCH_OR_MERGED_CELL")
    if any(not norm_space(str(v)) for row in (grid[1:] if len(grid) > 1 else []) for v in row):
        reasons.append("EMPTY_CELL_OR_MERGED_SPAN")
    if len(grid) >= 3:
        first = all(not re.search(r"\d", str(c)) for c in grid[0])
        second = all(not re.search(r"\d", str(c)) for c in grid[1])
        if first and second and ncol >= 2:
            reasons.append("MULTI_LEVEL_HEADER")
    return reasons


def parse_table_grid(lines, caption_line):
    """从表注相邻的多列文本行还原表格网格：同一水平带 >=2 个单元格成行，连续多列行成表。

    仅处理文本层可还原的简单表格；返回 None 时调用方退回 text_region 记录并降级处理。
    合并单元格、缺格或多层表头在 unsupported_reasons 记录原因，并裁剪表格区域为 image_crop 证据（无渲染器时 text_unavailable）。
    """
    cap = caption_line["bbox"]
    cand = []
    for line in lines:
        box = line["bbox"]
        if box[1] < cap[3] and box[3] > cap[1]:
            continue  # 与表注同一水平带
        text = line["text"].strip()
        if not text or len(text) > 40 or text.endswith("。"):
            continue
        if len(text) > 10 and "。" in text:
            continue
        if CAP_FIG_RE.match(text) or CAP_TAB_RE.match(text):
            continue
        cand.append(line)

    rows = []
    for line in sorted(cand, key=lambda l: ((l["bbox"][1] + l["bbox"][3]) / 2.0, l["bbox"][0])):
        yc = (line["bbox"][1] + line["bbox"][3]) / 2.0
        for row in rows:
            if abs(row["y"] - yc) <= 4.0:
                row["cells"].append(line)
                row["y"] = sum((c["bbox"][1] + c["bbox"][3]) / 2.0 for c in row["cells"]) / len(row["cells"])
                break
        else:
            rows.append({"y": yc, "cells": [line]})
    # 同一水平带内把紧邻的拆分行（如单位 "(m" + "/g)"）合并为一个单元格。
    for row in rows:
        merged = []
        for cell in sorted(row["cells"], key=lambda c: c["bbox"][0]):
            if merged and cell["bbox"][0] - merged[-1]["bbox"][2] <= 14:
                prev = merged[-1]
                prev["text"] = (prev["text"] + " " + cell["text"]).strip()
                prev["bbox"] = [
                    min(prev["bbox"][0], cell["bbox"][0]),
                    min(prev["bbox"][1], cell["bbox"][1]),
                    max(prev["bbox"][2], cell["bbox"][2]),
                    max(prev["bbox"][3], cell["bbox"][3]),
                ]
            else:
                merged.append(dict(cell))
        row["cells"] = merged
    multi = [r for r in rows if len(r["cells"]) >= 2]
    if not multi:
        return None
    multi.sort(key=lambda r: r["y"])

    def gap_to_caption(row):
        top = min(c["bbox"][1] for c in row["cells"])
        bot = max(c["bbox"][3] for c in row["cells"])
        if bot <= cap[1]:
            return cap[1] - bot
        if top >= cap[3]:
            return top - cap[3]
        return 0.0

    seed = min(multi, key=gap_to_caption)
    if gap_to_caption(seed) > 120:
        return None
    idx = multi.index(seed)
    block = [seed]

    def row_span(row):
        return min(c["bbox"][1] for c in row["cells"]), max(c["bbox"][3] for c in row["cells"])

    seed_below = row_span(seed)[0] >= cap[3] - 1
    for j in range(idx - 1, -1, -1):
        if seed_below and row_span(multi[j])[1] <= cap[1] + 1:
            break
        if multi[j + 1]["y"] - multi[j]["y"] <= 45:
            block.insert(0, multi[j])
        else:
            break
    for j in range(idx + 1, len(multi)):
        if (not seed_below) and row_span(multi[j])[0] >= cap[3] - 1:
            break
        if multi[j]["y"] - multi[j - 1]["y"] <= 45:
            block.append(multi[j])
        else:
            break

    xs = sorted(c["bbox"][0] for row in block for c in row["cells"])
    clusters = []
    for x in xs:
        if clusters and x - clusters[-1][-1] <= 12:
            clusters[-1].append(x)
        else:
            clusters.append([x])
    col_x = [min(c) for c in clusters]
    ncol = len(col_x)
    if ncol < 2:
        return None
    grid = []
    used = []
    raw_counts = [len(row["cells"]) for row in block]
    for row in block:
        vals = [""] * ncol
        for cell in sorted(row["cells"], key=lambda c: c["bbox"][0]):
            ci = min(range(ncol), key=lambda i: abs(cell["bbox"][0] - col_x[i]))
            vals[ci] = (vals[ci] + " " + cell["text"]).strip() if vals[ci] else cell["text"]
            used.append(cell)
        grid.append(vals)
    if len(grid) < 2 or any(not v for v in grid[0]):
        return None
    x0 = min(c["bbox"][0] for c in used)
    y0 = min(c["bbox"][1] for c in used)
    x1 = max(c["bbox"][2] for c in used)
    y1 = max(c["bbox"][3] for c in used)
    return {
        "columns": grid[0],
        "rows": grid[1:],
        "row_count": len(grid),
        "col_count": ncol,
        "bbox": [round(x0, 1), round(y0, 1), round(x1, 1), round(y1, 1)],
        "grid_lines": used,
        "raw_row_counts": raw_counts,
        "unsupported_reasons": table_text_grid_reasons(grid, raw_counts),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--case", default=None)
    ap.add_argument("--work", default=None)
    ap.add_argument("--dpi", type=int, default=200)
    args = ap.parse_args()

    case_path = common.discover_case_path(args.case)
    work = Path(args.work).resolve() if args.work else Path("/app/work")
    try:
        work.mkdir(parents=True, exist_ok=True)
    except Exception:
        work = Path.cwd() / "work"
        work.mkdir(parents=True, exist_ok=True)
    assets = work / "assets"
    assets.mkdir(parents=True, exist_ok=True)
    paper_path = Path("")
    index = {
        "paper": {
            "path": "",
            "sha256": None,
            "pages": 0,
            "encrypted": False,
            "title_guess": "",
            "layout": "unknown",
        },
        "sections": [],
        "figures": [],
        "tables": [],
        "equations": [],
        "anchors": {},
        "failures": [],
        "limits": [],
    }
    if case_path is None:
        index["failures"].append({"code": "CASE_NOT_FOUND", "detail": "未提供 --case，且 /input/case.json 与 /input/input/case.json 均不存在"})
        write_json(work / "paper_index.json", index)
        print('{"ok": false, "reason": "CASE_NOT_FOUND"}')
        return 2
    args.case = str(case_path)
    try:
        case = common.load_case(args.case)
    except common.CaseLoadError as exc:
        index["failures"].append({"code": exc.code, "detail": exc.detail})
        write_json(work / "paper_index.json", index)
        print(json.dumps({"ok": False, "reason": exc.code, "detail": exc.detail}, ensure_ascii=False))
        return 2
    case_dir = Path(args.case).resolve().parent
    try:
        paper_path = common.resolve_paper_input(case, case_dir)
    except common.InputResolutionError as exc:
        index["failures"].append({"code": exc.code, "detail": exc.detail, "candidates": exc.candidates})
        write_json(work / "paper_index.json", index)
        print(json.dumps({"ok": False, "reason": exc.code, "candidates": exc.candidates}, ensure_ascii=False))
        return 2
    index["paper"]["path"] = str(paper_path)
    index["paper"]["sha256"] = sha256_file(paper_path) if paper_path.exists() else None

    try:
        doc = common.PdfCompat.open(str(paper_path), case_dir=case_dir)
    except common.PdfBackendError as exc:
        code = exc.code if exc.code in ("PDF_LIB_MISSING", "INDEX_FAILED") else "INDEX_FAILED"
        index["failures"].append({"code": code, "detail": exc.detail})
        write_json(work / "paper_index.json", index)
        print(json.dumps({"ok": False, "reason": code, "detail": exc.detail}, ensure_ascii=False))
        return 2
    except Exception as exc:
        index["failures"].append({"code": "INDEX_FAILED", "detail": "PDF 打开失败：%s" % exc})
        write_json(work / "paper_index.json", index)
        print('{"ok": false, "reason": "INDEX_FAILED"}')
        return 2
    if getattr(doc, "_r8_backend", None) != "pymupdf":
        globals()["pymupdf"] = common.PdfCompat
    index["paper"]["backend"] = getattr(doc, "backend_detail", {"backend": "pymupdf"})
    index["paper"]["pages"] = doc.page_count
    if getattr(doc, "needs_pass", False):
        index["paper"]["encrypted"] = True
        password = case.get("paper_password") or ""
        if not password or not doc.authenticate(password):
            index["failures"].append(
                {"code": "PDF_ENCRYPTED", "detail": "PDF 需要密码，未提供有效 paper_password"}
            )
            write_json(work / "paper_index.json", index)
            print('{"ok": false, "reason": "PDF_ENCRYPTED", "pages": %d}' % doc.page_count)
            return 2
    if not getattr(doc, "renderer_available", True):
        if "NO_PAGE_RENDERER:pdf_images_only" not in index["limits"]:
            index["limits"].append("NO_PAGE_RENDERER:pdf_images_only")

    all_lines = []
    per_page = {}
    two_column_pages = []
    for page in doc:
        lines = line_objects(page)
        if detect_layout(lines, page.rect.width) == "two_column":
            lines = order_two_column(lines, page.rect.width)
            two_column_pages.append(page.number + 1)
        per_page[page.number + 1] = lines
        all_lines.extend(lines)

    text_chars = sum(len(l.get("text", "").strip()) for l in all_lines)
    index["paper"]["text_chars"] = text_chars
    if not all_lines or text_chars < 20:
        index["failures"].append(
            {"code": "NO_TEXT_LAYER", "detail": "PDF 无可用文字层（总字符数 %d），拒绝生成泛化封面" % text_chars}
        )
        write_json(work / "paper_index.json", index)
        print('{"ok": false, "reason": "NO_TEXT_LAYER", "text_chars": %d}' % text_chars)
        return 2
    base = body_size(all_lines)
    index["paper"]["body_size"] = base
    index["paper"]["layout"] = detect_layout(
        [l for l in per_page.get(1, []) if abs(l["size"] - base) < 0.6], doc[0].rect.width
    )
    if two_column_pages and index["paper"]["layout"] != "two_column":
        index["paper"]["layout"] = "two_column"
    index["paper"]["layout_order"] = "column_blocks" if two_column_pages else "reading_order"
    index["paper"]["two_column_pages"] = two_column_pages
    index["paper"]["two_column_sort"] = "column_blocks_full_width_separators" if two_column_pages else None

    # 首页页眉区：大字号标题与作者行，不参与章节识别
    front_idx = set()
    title_parts = []
    for idx, line in enumerate(per_page.get(1, [])):
        if line["bbox"][1] < 160 and line["size"] >= base * 1.4:
            front_idx.add(idx)
            title_parts.append(line["text"])
        elif line["bbox"][1] < 210 and line["size"] < base * 1.0:
            front_idx.add(idx)
    index["paper"]["title_guess"] = norm_space(join_parts([{"text": t} for t in title_parts])) if title_parts else ""

    # 章节树：按阅读顺序把标题之间的正文归到该节
    section = None
    counters = {"fig": 0, "tab": 0, "eq": 0}
    for pno in range(1, doc.page_count + 1):
        page = doc[pno - 1]
        lines, figs, tabs, eqs, consumed = collect_page(page, base, per_page.get(pno))
        if pno == 1:
            consumed = set(consumed) | front_idx

        # 表格网格：表注相邻的多列文本行还原成行列，同时把单元格行从正文里剔除
        grid_by_tab = {}
        grid_line_ids = set()
        for item in tabs:
            grid = parse_table_grid(lines, item["line"])
            if grid:
                grid_by_tab[id(item)] = grid
                grid_line_ids.update(id(l) for l in grid["grid_lines"])

        # 正文行：排除图注、表注、图内标签与表格单元格（字号明显偏小）
        body = [
            l
            for l in lines
            if l["size"] >= base * 0.88
            and not CAP_FIG_RE.match(l["text"])
            and not CAP_TAB_RE.match(l["text"])
            and id(l) not in grid_line_ids
        ]

        for item in figs:
            counters["fig"] += 1
            aid = "fig:%s" % item["number"].replace(".", "-")
            line = item["line"]
            top_limit = page.rect.y0 + 24
            region_top = max(top_limit, line["bbox"][1] - 330)
            prev = [l for l in body if l["bbox"][3] <= line["bbox"][1] - 2]
            if prev:
                region_top = max(top_limit, max(l["bbox"][3] for l in prev) + 4)
            rect = (page.rect.x0 + 30, region_top, page.rect.x1 - 30, line["bbox"][1] - 3)
            r = pymupdf.Rect(rect)
            drawings = page.get_drawings()
            drawing_hits = 0
            for d in drawings:
                if d.get("rect") is not None and not pymupdf.Rect(d["rect"]).is_empty:
                    if pymupdf.Rect(d["rect"]).intersects(r):
                        drawing_hits += 1
            # 优先提取 PDF 内嵌原图 bytes + 真实 bbox，避免固定裁剪框改变宽高比。
            best = None
            for img in page.get_images(full=True):
                xref = img[0]
                try:
                    data = doc.extract_image(xref)
                except Exception:
                    continue
                if not data or not data.get("image"):
                    continue
                for ir in page.get_image_rects(xref):
                    rr = pymupdf.Rect(ir)
                    inter = rr & r
                    if inter.is_empty or inter.width < 8 or inter.height < 8:
                        continue
                    area = inter.width * inter.height
                    if best is None or area > best["area"]:
                        best = {"area": area, "data": data, "rect": rr, "xref": xref, "w": img[2], "h": img[3]}
            image_hits = 1 if best else 0
            figure_bbox = None
            source_w = source_h = None
            asset = None
            asset_status = "ok"
            page_renderer_ok = getattr(getattr(page, "doc", None), "renderer_available", True)
            if best:
                ext = (best["data"].get("ext") or "png").lower()
                asset = assets / ("%s_p%d.%s" % (aid.replace(":", "_"), pno, ext))
                asset.write_bytes(best["data"]["image"])
                figure_bbox = [round(best["rect"].x0, 1), round(best["rect"].y0, 1), round(best["rect"].x1, 1), round(best["rect"].y1, 1)]
                source_w = best["data"].get("width") or best["w"]
                source_h = best["data"].get("height") or best["h"]
                kind, extract, note = "raster", "embedded_image", "从 PDF 提取嵌入原图 bytes 与真实 bbox，按原图宽高比 contain 缩放"
            else:
                # 矢量图或无法提取内嵌图时，按图注上方 drawing 实际 bbox 紧裁剪，保持 bbox 自身宽高比。
                cand_rects = [pymupdf.Rect(d["rect"]) for d in drawings if d.get("rect") is not None and not pymupdf.Rect(d["rect"]).is_empty and pymupdf.Rect(d["rect"]).intersects(r)]
                if cand_rects:
                    u = cand_rects[0]
                    for cr in cand_rects[1:]:
                        u |= cr
                    if u.height >= 24 and u.width >= 24:
                        r = pymupdf.Rect(u.x0 - 2, u.y0 - 2, u.x1 + 2, u.y1 + 2) & page.rect
                asset = crop_asset(page, r, assets, "%s_p%d.png" % (aid.replace(":", "_"), pno), args.dpi)
                figure_bbox = [round(r.x0, 1), round(r.y0, 1), round(r.x1, 1), round(r.y1, 1)]
                if asset is not None:
                    try:
                        pix = pymupdf.Pixmap(str(asset))
                        source_w, source_h = pix.width, pix.height
                    except Exception:
                        source_w, source_h = None, None
                if asset is None:
                    if not page_renderer_ok:
                        kind, extract, note = "unavailable", "none", "文本后端可用但页面渲染/图像裁剪工具不可用；保留题注与来源页锚点，不生成假图"
                        asset_status = "unavailable_no_renderer"
                        if "FIGURES_UNAVAILABLE_NO_RENDERER" not in index["limits"]:
                            index["limits"].append("FIGURES_UNAVAILABLE_NO_RENDERER")
                    else:
                        kind, extract, note = "missing", "none", "图注上方区域为空且无可用内嵌图，判为图缺失"
                        index["failures"].append({"code": "FIG_EXTRACT_FAILED", "detail": "%s 第%d页" % (aid, pno)})
                else:
                    kind = "vector" if drawing_hits else "mixed"
                    extract, note = "figure_bbox_clip", "按图注上方 drawing 实际 bbox 裁剪渲染，未重绘、未改变 bbox 宽高比"
            aspect = round(float(source_w) / float(source_h), 4) if source_w and source_h else None
            index["figures"].append(
                {
                    "id": aid,
                    "number": item["number"],
                    "caption": item["caption"],
                    "page": pno,
                    "bbox": [round(v, 1) for v in line["bbox"]],
                    "figure_bbox": figure_bbox,
                    "source_width": source_w,
                    "source_height": source_h,
                    "aspect": aspect,
                    "asset": common.rel_posix(asset, work) if asset else None,
                    "asset_sha256": sha256_file(asset) if asset else None,
                    "asset_status": asset_status,
                    "kind": kind,
                    "extract": extract,
                    "note": note,
                    "context": join_parts(prev[-4:])[:600] if prev else "",
                    "drawing_hits": drawing_hits,
                    "image_hits": image_hits,
                }
            )

        for item in tabs:
            counters["tab"] += 1
            aid = "tab:%s" % item["number"].replace(".", "-")
            line = item["line"]
            page_renderer_ok = getattr(getattr(page, "doc", None), "renderer_available", True)
            body_below = [l for l in body if l["bbox"][1] > line["bbox"][3] + 2]
            bottom = min(page.rect.y1 - 30, line["bbox"][3] + 210)
            if body_below:
                bottom = min(bottom, body_below[0]["bbox"][1] - 2)
            clip = pymupdf.Rect(page.rect.x0 + 30, line["bbox"][3], page.rect.x1 - 30, bottom)
            region_text = norm_space(page.get_text("text", clip=clip))
            # 表格上下文：优先取表前引出该表的段落，其次表后段落
            context = ""
            above = [l for l in body if l["bbox"][3] <= line["bbox"][1] - 2]
            if above:
                context = join_parts(above[-4:])[:600]
            elif body_below:
                context = join_parts(body_below[:4])[:600]
            grid = grid_by_tab.get(id(item))
            grid_columns = (grid or {}).get("columns") or []
            grid_rows = (grid or {}).get("rows") or []
            grid_has_usable_cells = bool(
                grid
                and grid_columns
                and grid_rows
                and all(str(c).strip() for c in grid_columns)
                and any(any(str(c).strip() for c in row) for row in grid_rows)
            )
            grid_unreliable = bool(
                grid and (not grid_has_usable_cells or (grid.get("unsupported_reasons") or []))
            )
            grid_text = ""
            if grid:
                grid_text = " ".join(list(grid_columns) + [" ".join(r) for r in grid_rows])
            special_reason = None
            if not grid:
                # 纯图片表格：题注下方区域只有位图/绘图，没有文字表格
                image_rect = pymupdf.Rect(page.rect.x0 + 30, line["bbox"][3] + 2, page.rect.x1 - 30, bottom)
                has_image = False
                if not image_rect.is_empty:
                    for img in page.get_images(full=True):
                        try:
                            for ir in page.get_image_rects(img[0]):
                                rr = pymupdf.Rect(ir)
                                inter = rr & image_rect
                                if not inter.is_empty and inter.get_area() >= 400:
                                    has_image = True
                                    break
                        except Exception:
                            continue
                        if has_image:
                            break
                drawing_area = 0.0
                if not has_image and not image_rect.is_empty:
                    for d in page.get_drawings():
                        rr = d.get("rect")
                        if rr is None:
                            continue
                        rr = pymupdf.Rect(rr)
                        if rr.is_empty:
                            continue
                        inter = rr & image_rect
                        if not inter.is_empty:
                            drawing_area += inter.get_area()
                has_region_text = bool(str(region_text or "").strip())
                nonwhite_ok = False
                if not has_image and not has_region_text and not image_rect.is_empty and page_renderer_ok:
                    try:
                        nonwhite_ok = nonwhite_ratio(page, image_rect) >= 0.04
                    except Exception:
                        nonwhite_ok = False
                if has_image or drawing_area >= 1200 or nonwhite_ok:
                    special_reason = "IMAGE_ONLY_TABLE"
                elif not has_region_text:
                    if line["bbox"][1] > page.rect.height * 0.55 and pno < doc.page_count:
                        # 表注在页面底部，表格主体跨到下一页（“续表 N”或下一页顶部多列/多行）
                        nxt_page = doc[pno]
                        nxt_lines = line_objects(nxt_page)
                        top_lines = [l for l in nxt_lines if l["bbox"][1] < nxt_page.rect.height * 0.45]
                        continued = any(
                            re.search(
                                r"(?:续表\s*%s\b|(?:Table|表)\s*%s\b.*(?:continued|续))"
                                % (re.escape(str(item["number"])), re.escape(str(item["number"]))),
                                l["text"],
                                re.I,
                            )
                            for l in top_lines
                        )
                        multi_rows = 0
                        seen_y = []
                        for l in top_lines:
                            yc = round((l["bbox"][1] + l["bbox"][3]) / 2.0, 1)
                            if any(abs(yc - y0) <= 4 for y0 in seen_y):
                                multi_rows += 1
                            else:
                                seen_y.append(yc)
                        if continued or (len(top_lines) >= 4 and multi_rows >= 2):
                            special_reason = "CROSS_PAGE_TABLE_CAPTION"
                        else:
                            continue
                    else:
                        # 只有题注句式“表 2 汇总了…”而无表格区域/数据，属误识别题注，不作为表锚点
                        continue
                if special_reason is None and has_region_text:
                    # 区域有文本但网格无法可靠还原（合并单元格/多层表头/缺格等）：
                    # 不再落成 columns=[]/rows=[] 的 native_text 空表，走 text_unavailable 或 image_crop。
                    special_reason = "COMPLEX_TABLE_GRID_UNRELIABLE"
            if special_reason is None and grid_unreliable:
                # grid 为 truthy 但 rows/columns 为空，或带 unsupported_reasons 无法可靠还原：
                # 与 grid 缺失分支统一标成复杂/不可靠网格，走 text_unavailable 或 image_crop。
                special_reason = "COMPLEX_TABLE_GRID_UNRELIABLE"
            detailed_reasons = list((grid or {}).get("unsupported_reasons") or [])
            reasons = list(detailed_reasons)
            if special_reason and special_reason not in reasons:
                reasons.append(special_reason)
            table_mode = "native_text"
            asset = None
            crop_bbox = None
            crop_scope = None
            crop_page_no = pno
            columns, rows = [], []
            kind = "table"
            published_reasons = list(reasons)
            unsupported_reasons_detail = []
            if reasons:
                table_mode = "text_unavailable"
                crop_page = page
                if special_reason == "CROSS_PAGE_TABLE_CAPTION" and pno < doc.page_count:
                    crop_page = doc[pno]
                    crop_page_no = pno + 1
                    crop_rect = pymupdf.Rect(crop_page.rect.x0 + 24, crop_page.rect.y0 + 24, crop_page.rect.x1 - 24, crop_page.rect.y1 * 0.58)
                    crop_scope = "next_page_top_region"
                elif grid and grid.get("bbox"):
                    gb = grid["bbox"]
                    crop_rect = pymupdf.Rect(page.rect.x0 + 24, max(page.rect.y0 + 24, gb[1] - 8), page.rect.x1 - 24, min(page.rect.y1 - 24, gb[3] + 8))
                    crop_scope = "full_page_multi_column" if pno in two_column_pages else "table_band"
                    if pno in two_column_pages:
                        crop_rect = pymupdf.Rect(page.rect.x0 + 12, page.rect.y0 + 12, page.rect.x1 - 12, page.rect.y1 - 12)
                elif special_reason == "IMAGE_ONLY_TABLE":
                    crop_rect = pymupdf.Rect(page.rect.x0 + 24, line["bbox"][3] + 2, page.rect.x1 - 24, min(page.rect.y1 - 24, line["bbox"][3] + 360))
                    crop_scope = "table_region"
                else:
                    crop_rect = pymupdf.Rect(page.rect.x0 + 12, page.rect.y0 + 12, page.rect.x1 - 12, page.rect.y1 - 12)
                    crop_scope = "full_page"
                crop_rect = pymupdf.Rect(crop_rect) & crop_page.rect
                crop_bbox = [round(crop_rect.x0, 1), round(crop_rect.y0, 1), round(crop_rect.x1, 1), round(crop_rect.y1, 1)]
                base_name = "table_%s.png" % str(item["number"]).replace(".", "-")
                if (assets / base_name).exists():
                    base_name = "table_%s_p%d.png" % (str(item["number"]).replace(".", "-"), crop_page_no)
                if getattr(getattr(crop_page, "doc", None), "renderer_available", True):
                    asset = crop_asset(crop_page, crop_rect, assets, base_name, args.dpi)
                if asset is None:
                    asset = embedded_image_asset(doc, crop_page, crop_rect, assets, base_name)
                if asset is not None:
                    table_mode = "image_crop"
                    if "TABLE_CROP_AS_IMAGE" not in index["limits"]:
                        index["limits"].append("TABLE_CROP_AS_IMAGE")
                else:
                    table_mode = "text_unavailable"
                    if "COMPLEX_TABLE_GRID_UNRELIABLE" in reasons:
                        detailed = [r for r in reasons if r != "COMPLEX_TABLE_GRID_UNRELIABLE"]
                        published_reasons = ["COMPLEX_TABLE_GRID_UNRELIABLE"]
                        if detailed:
                            unsupported_reasons_detail = detailed
                    if "TABLE_TEXT_UNAVAILABLE" not in index["limits"]:
                        index["limits"].append("TABLE_TEXT_UNAVAILABLE")
                    tag = "TABLE_TEXT_UNAVAILABLE:%s" % aid
                    if tag not in index["limits"]:
                        index["limits"].append(tag)
                    if common.contract_requires_native_table(case):
                        index["failures"].append({
                            "code": "NATIVE_TABLE_REQUIRED_UNMET",
                            "detail": "契约要求原生表格，但 %s 结构无法可靠还原且图像不可用：%s" % (aid, ",".join(reasons)),
                            "table_id": aid,
                        })
            else:
                kind = "text_grid" if grid else "text_region"
                columns = grid["columns"] if grid else []
                rows = grid["rows"] if grid else []
            table_bbox = crop_bbox if crop_bbox else [round(v, 1) for v in line["bbox"]]
            table_entry = {
                "id": aid,
                "number": item["number"],
                "caption": item["caption"],
                "page": pno,
                "source_page": crop_page_no,
                "bbox": table_bbox,
                "caption_bbox": [round(v, 1) for v in line["bbox"]],
                "text": (grid_text or region_text)[:1200],
                "context": context,
                "kind": kind if reasons else kind,
                "table_mode": table_mode,
                "asset": common.rel_posix(asset, work) if asset else None,
                "asset_sha256": sha256_file(asset) if asset else None,
                "asset_status": "ok" if asset else ("unavailable_no_renderer" if not page_renderer_ok else "unavailable_no_image"),
                "crop_bbox": crop_bbox,
                "crop_scope": crop_scope,
                "columns": columns,
                "rows": rows,
                "grid_bbox": grid["bbox"] if grid else None,
                "unsupported_reasons": published_reasons,
                "source_row_counts": (grid or {}).get("raw_row_counts") or [],
            }
            if unsupported_reasons_detail:
                table_entry["unsupported_reasons_detail"] = unsupported_reasons_detail
            index["tables"].append(table_entry)
            if section is not None:
                section["text"] = smart_append(section["text"], item["caption"])

        for item in eqs:
            counters["eq"] += 1
            line = item["line"]
            aid = "eq:%s" % item["number"]
            eq_asset = None
            eq_bbox = None
            eq_note = ""
            eq_context = ""
            if item.get("image"):
                nb = line["bbox"]
                band = pymupdf.Rect(page.rect.x0 + 36, nb[1] - 24, max(page.rect.x0 + 80, nb[0] - 4), nb[3] + 24)
                hits = []
                for d in page.get_drawings():
                    rr = d.get("rect")
                    if rr is None:
                        continue
                    rr = pymupdf.Rect(rr)
                    if rr.is_empty and rr.width < 0.5 and rr.height < 0.5:
                        continue
                    inter = rr & band
                    if not inter.is_empty and inter.width >= 2 and inter.height >= 2:
                        hits.append(inter)
                for img in page.get_images(full=True):
                    try:
                        for ir in page.get_image_rects(img[0]):
                            rr = pymupdf.Rect(ir)
                            inter = rr & band
                            if not inter.is_empty and inter.width >= 8 and inter.height >= 8:
                                hits.append(inter)
                    except Exception:
                        continue
                if hits:
                    u = pymupdf.Rect(min(r.x0 for r in hits), min(r.y0 for r in hits), max(r.x1 for r in hits), max(r.y1 for r in hits))
                    u = pymupdf.Rect(u.x0 - 3, u.y0 - 3, u.x1 + 3, u.y1 + 3) & page.rect
                else:
                    u = band
                eq_asset = crop_asset(page, u, assets, "eq_%s_p%d.png" % (item["number"].replace(".", "-"), pno), args.dpi)
                if eq_asset is not None:
                    eq_bbox = [round(u.x0, 1), round(u.y0, 1), round(u.x1, 1), round(u.y1, 1)]
                    eq_note = "公式为位图，裁剪保留原图并绑定 eq:%s 锚点，未重排公式" % item["number"]
                else:
                    eq_note = "公式为位图但裁剪区域为空，仅保留编号锚点"
            nearby = [l for l in body if abs((l["bbox"][1] + l["bbox"][3]) / 2.0 - (line["bbox"][1] + line["bbox"][3]) / 2.0) <= 90]
            eq_context = join_parts(nearby[:3])[:400]
            index["equations"].append(
                {
                    "id": aid,
                    "number": item["number"],
                    "page": pno,
                    "text": item["text"] or eq_context or ("式 (%s)" % item["number"]),
                    "context": eq_context,
                    "bbox": [round(v, 1) for v in line["bbox"]],
                    "equation_bbox": eq_bbox,
                    "asset": common.rel_posix(eq_asset, work) if eq_asset else None,
                    "asset_sha256": sha256_file(eq_asset) if eq_asset else None,
                    "kind": "image" if item.get("image") else "text",
                    "note": eq_note or ("公式为文本层，保留编号与上下文" if not item.get("image") else ""),
                }
            )

        consumed_ids = {id(lines[i]) for i in consumed}
        for line in body:
            if id(line) in consumed_ids:
                continue
            if is_heading(line, base):
                num = heading_number(line["text"])
                level = num.count(".") + 1 if num else 1
                sid = "sec:%s" % (num if num else re.sub(r"\s+", "-", line["text"])[:16])
                if any(s["id"] == sid for s in index["sections"]):
                    sid = "%s-%d" % (sid, len(index["sections"]))
                section = {
                    "id": sid,
                    "level": level,
                    "number": num,
                    "title": line["text"],
                    "page": pno,
                    "text": "",
                }
                index["sections"].append(section)
            elif section is not None:
                section["text"] = smart_append(section["text"], line["text"])

    # 跨页表：下一页顶部重复表头/出现“续表”时，标记 TABLE_UNSUPPORTED，不把半张表当完整表。
    for tab in index["tables"]:
        pno = tab.get("page") or 0
        if pno < 1 or pno >= doc.page_count:
            continue
        nxt = per_page.get(pno + 1, [])
        page_h = doc[pno - 1].rect.height
        top = [l for l in nxt if l["bbox"][1] < page_h * 0.42]
        if len(top) < 3:
            continue
        headers = [norm_space(c) for c in (tab.get("columns") or []) if norm_space(c)]
        header_hits = bool(headers) and sum(1 for h in headers[:2] if any(h in norm_space(l["text"]) for l in top)) >= min(2, len(headers))
        row_ys = {round(l["bbox"][1] / 4.0) for l in top if l.get("size", 0) >= base * 0.82}
        continued_caption = any(
            re.search(
                r"(?:续表\s*%s\b|(?:Table|表)\s*%s\b.*(?:continued|续))"
                % (re.escape(str(tab.get("number") or "")), re.escape(str(tab.get("number") or ""))),
                l["text"],
                re.I,
            )
            for l in nxt[:16]
        )
        if continued_caption or (header_hits and len(row_ys) >= 2):
            reasons = tab.setdefault("unsupported_reasons", [])
            if tab.get("table_mode") == "text_unavailable" and reasons == ["COMPLEX_TABLE_GRID_UNRELIABLE"]:
                detail = tab.setdefault("unsupported_reasons_detail", [])
                if "CROSS_PAGE_TABLE" not in detail:
                    detail.append("CROSS_PAGE_TABLE")
            elif "CROSS_PAGE_TABLE" not in reasons:
                reasons.append("CROSS_PAGE_TABLE")
            if tab.get("table_mode") in ("image_crop", "text_unavailable"):
                if tab.get("table_mode") == "text_unavailable" and common.contract_requires_native_table(case):
                    index["failures"].append({
                        "code": "NATIVE_TABLE_REQUIRED_UNMET",
                        "detail": "契约要求原生表格，但 %s 跨页且图像不可用" % tab.get("id"),
                    })
                continue
            tab["kind"] = "table"
            tab["columns"] = []
            tab["rows"] = []
            pg = doc[pno - 1]
            gb = tab.get("grid_bbox")
            if gb:
                cbox = pymupdf.Rect(pg.rect.x0 + 24, max(pg.rect.y0 + 24, gb[1] - 8), pg.rect.x1 - 24, min(pg.rect.y1 - 24, gb[3] + 8))
                scope = "cross_page_first_table_band"
            else:
                cbox = pymupdf.Rect(pg.rect.x0 + 12, pg.rect.y0 + 12, pg.rect.x1 - 12, pg.rect.y1 - 12)
                scope = "cross_page_full_page"
            cbox = pymupdf.Rect(cbox) & pg.rect
            base_name = "table_%s_p%d.png" % (str(tab.get("number")).replace(".", "-"), pno)
            asset = None
            if getattr(getattr(pg, "doc", None), "renderer_available", True):
                asset = crop_asset(pg, cbox, assets, base_name, args.dpi)
            if asset is None:
                asset = embedded_image_asset(doc, pg, cbox, assets, base_name)
            tab["bbox"] = [round(cbox.x0, 1), round(cbox.y0, 1), round(cbox.x1, 1), round(cbox.y1, 1)]
            tab["crop_bbox"] = tab["bbox"]
            tab["crop_scope"] = scope
            if asset is not None:
                tab["table_mode"] = "image_crop"
                tab["asset"] = common.rel_posix(asset, work)
                tab["asset_sha256"] = sha256_file(asset)
                tab["asset_status"] = "ok"
                if "TABLE_CROP_AS_IMAGE" not in index["limits"]:
                    index["limits"].append("TABLE_CROP_AS_IMAGE")
            else:
                tab["table_mode"] = "text_unavailable"
                tab["asset"] = None
                tab["asset_sha256"] = None
                tab["asset_status"] = "unavailable_no_renderer" if not getattr(getattr(pg, "doc", None), "renderer_available", True) else "unavailable_no_image"
                if "TABLE_TEXT_UNAVAILABLE" not in index["limits"]:
                    index["limits"].append("TABLE_TEXT_UNAVAILABLE")
                tag = "TABLE_TEXT_UNAVAILABLE:%s" % tab.get("id")
                if tag not in index["limits"]:
                    index["limits"].append(tag)
                if common.contract_requires_native_table(case):
                    index["failures"].append({
                        "code": "NATIVE_TABLE_REQUIRED_UNMET",
                        "detail": "契约要求原生表格，但 %s 跨页且图像不可用" % tab.get("id"),
                    })

    # 章节正文压缩空格，生成 anchor 表
    for sec in index["sections"]:
        sec["text"] = norm_space(sec["text"])
        sec["sentence_count"] = len(split_sentences(sec["text"]))
        sec["number_count"] = len(find_numbers(sec["text"]))
        index["anchors"][sec["id"]] = {
            "kind": "section",
            "title": sec["title"],
            "page": sec["page"],
            "text": sec["text"][:2000],
        }

    for fig in index["figures"]:
        mention = ""
        for sec in index["sections"]:
            pattern = r"(图|Figure|Fig\.?)\s*%s(?![0-9])" % re.escape(fig["number"])
            if re.search(pattern, sec["text"]):
                sents = [s for s in split_sentences(sec["text"]) if re.search(pattern, s)]
                mention = sents[0] if sents else ""
                break
        index["anchors"][fig["id"]] = {
            "kind": "figure",
            "title": "图 %s" % fig["number"],
            "page": fig["page"],
            "text": (fig["caption"] + " " + (mention or fig.get("context", ""))).strip()[:1200],
            "context": mention or fig.get("context", ""),
        }

    for tab in index["tables"]:
        index["anchors"][tab["id"]] = {
            "kind": "table",
            "title": "表 %s" % tab["number"],
            "page": tab["page"],
            "text": (tab["caption"] + " " + tab["text"] + " " + tab.get("context", ""))[:1600],
            "context": tab.get("context", ""),
        }

    for eq in index["equations"]:
        index["anchors"][eq["id"]] = {
            "kind": "equation",
            "title": "式 (%s)" % eq["number"],
            "page": eq["page"],
            "text": ((eq.get("context") or "") + " " + (eq.get("text") or "式 (%s)" % eq["number"])).strip()[:1200],
            "context": eq.get("context") or "",
            "asset": eq.get("asset"),
            "equation_bbox": eq.get("equation_bbox"),
        }

    if not index["sections"]:
        index["failures"].append({"code": "NO_SECTION", "detail": "未识别到任何章节标题，正文按页兜底"})
        for pno, lines in per_page.items():
            text = norm_space(" ".join(l["text"] for l in lines))
            index["sections"].append(
                {"id": "sec:p%d" % pno, "level": 1, "number": "", "title": "第%d页" % pno, "page": pno, "text": text}
            )
            index["anchors"]["sec:p%d" % pno] = {"kind": "section", "title": "第%d页" % pno, "page": pno, "text": text[:2000]}

    if not index["figures"] and not index["tables"]:
        index["limits"].append("论文未识别到图或表，证据页只能引用章节与数字")

    # 同一编号被正文引用与图注各命中一次时，保留信息量更大的那条，避免同名锚点重复
    def dedupe(items):
        best = {}
        for item in items:
            key = item["number"]
            if key not in best or len(item.get("caption", "")) > len(best[key].get("caption", "")) or (
                item.get("kind") != "missing" and best[key].get("kind") == "missing"
            ):
                best[key] = item
        return sorted(best.values(), key=lambda x: (x.get("page") or 0, x["number"]))

    index["figures"] = dedupe(index["figures"])
    index["tables"] = dedupe(index["tables"])
    if not index["figures"] and not getattr(doc, "renderer_available", True):
        if "FIGURES_UNAVAILABLE_NO_RENDERER" not in index["limits"]:
            index["limits"].append("FIGURES_UNAVAILABLE_NO_RENDERER")

    # 正文引用的表号必须能在当前索引 tables 找到；不存在则报 TABLE_REF_UNRESOLVED，不静默放过。
    known_table_numbers = {str(t.get("number")) for t in index["tables"]}
    table_ref_re = re.compile(r"(?:(?<![代发列外图仪手表])表|\bTable)\s*([0-9]+(?:[.\-][0-9]+)?)", re.I)
    unresolved_tables = {}
    for sec in index["sections"]:
        for m in table_ref_re.finditer(sec.get("text") or ""):
            num = m.group(1)
            if num not in known_table_numbers:
                unresolved_tables.setdefault(num, {"table_number": num, "pages": [], "sections": []})
                if sec.get("page") not in unresolved_tables[num]["pages"]:
                    unresolved_tables[num]["pages"].append(sec.get("page"))
                if sec.get("id") not in unresolved_tables[num]["sections"]:
                    unresolved_tables[num]["sections"].append(sec.get("id"))
    for num, info in sorted(unresolved_tables.items()):
        detail = "正文引用表 %s，但 tables 索引中不存在该表号/表锚点" % num
        failure = {
            "code": "TABLE_REF_UNRESOLVED",
            "detail": detail,
            "table_number": num,
            "pages": info["pages"],
            "sections": info["sections"],
            "reason": "TABLE_REF_UNRESOLVED",
        }
        index["failures"].append(failure)
        tag = "TABLE_REF_UNRESOLVED:%s" % num
        if tag not in index["limits"]:
            index["limits"].append(tag)

    index["counts"] = {
        "sections": len(index["sections"]),
        "figures": len(index["figures"]),
        "tables": len(index["tables"]),
        "equations": len(index["equations"]),
        "missing_figures": len([f for f in index["figures"] if f["kind"] == "missing"]),
    }
    out = write_json(work / "paper_index.json", index)
    print(
        '{"ok": true, "sections": %d, "figures": %d, "tables": %d, "equations": %d, "layout": "%s", "out": "%s"}'
        % (
            index["counts"]["sections"],
            index["counts"]["figures"],
            index["counts"]["tables"],
            index["counts"]["equations"],
            index["paper"]["layout"],
            out.replace("\\", "/"),
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())