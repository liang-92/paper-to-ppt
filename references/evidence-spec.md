# 证据索引与数据结构规范

所有路径相对 `--work` 目录；所有 JSON 为 UTF-8、两空格缩进、键名排序，便于逐版 diff。

## paper_index.json

```json
{
  "paper": {"path": "...", "sha256": "...", "pages": 3, "encrypted": false,
            "title_guess": "...", "body_size": 10.5, "layout": "single_column"},
  "sections": [{"id": "sec:3", "level": 1, "number": "3", "title": "3 结果与讨论",
                "page": 1, "text": "…", "sentence_count": 9, "number_count": 14}],
  "figures":  [{"id": "fig:2", "number": "2", "caption": "图2 …", "page": 2, "bbox": [56,432,234,442],
                "asset": "assets/fig_2_p2.png", "asset_sha256": "…",
                "kind": "vector", "extract": "page_clip", "note": "…",
                "context": "图注上方正文", "drawing_hits": 5, "image_hits": 0}],
  "tables":   [{"id": "tab:1", "number": "1", "caption": "表1 …", "page": 2,
                "text": "单元格文本", "context": "引出该表的段落", "kind": "text_grid",
                "columns": ["条件", "降解率"], "rows": [["5% N, 350 ℃", "96.4%"]],
                "grid_bbox": [100, 290, 370, 350]}],
  "equations":[{"id": "eq:1", "number": "1", "page": 1, "text": "L(γ)=…",
                "kind": "text|image", "note": "公式为位图时保留编号"}],
  "anchors":  {"fig:2": {"kind": "figure", "title": "图 2", "page": 2, "text": "…", "context": "…"}},
  "counts":   {"sections": 6, "figures": 3, "tables": 1, "equations": 0, "missing_figures": 0},
  "failures": [{"code": "FIG_EXTRACT_FAILED", "detail": "fig:3 第2页"}],
  "limits":   ["TWO_COLUMN_LAYOUT_ORDER_APPROXIMATE"]
}
```

锚点 `anchors[id].text` 是**唯一合法证据文本**：页面上的每个数字都必须能在绑定锚点的 `text` 里找到。
`context` 是图注/表注相邻段落，专门供要点抽取使用，避免把坐标轴标签或单元格当成结论。
表项 `kind=text_grid` 表示已从文本层还原出 `columns`/`rows`，`deck_build.py` 会据此插入真实 `python-pptx` 表格；无法还原网格时为 `kind=text_region` 且 `columns/rows` 为空，`table_check.json` 对该页记 `missing_table_pages`，`result.json` 记 `TABLE_MISSING`。`source_trace` 对 `tab:` 锚点的绑定要求 `table_rendered=true`（以 `table_check.json` 的 `tab_page_checks[].ok` 为准），仅有文本锚点不算绑定；`result.pages[].table` 记录该页真实表格的 `{tables, rows, cols}`。

## page_plan.json

```json
{"deck": {"title": "...", "max_pages": 12, "used_pages": 8, "reserve": 4,
          "ratio": "16:9", "lang": "zh", "audience": "group_meeting"},
 "pages": [{"index": 1, "role": "cover", "layout": "title_slide", "title": "...",
            "claim": "...", "bullets": ["..."],
            "figure": {"anchor_id": "fig:1", "asset": "assets/fig_1_p1.png", "number": "1",
                       "kind": "fig", "caption": "图1 …"},
            "anchor_ids": ["fig:1"],
            "notes": {"transition": "...", "emphasis": "...", "backup": "...", "notes_ok": true}}],
 "violations": {"unbound_pages": []}}
```

## evidence_map.json

```json
{"pages": [{"index": 4, "role": "evidence", "claim": "...", "coverage": 1.0, "notes_ok": true,
            "evidence": [{"anchor_id": "tab:1", "kind": "table", "paper_page": 2,
                          "title": "表 1", "quote": "…", "asset": null}],
            "missing": []}],
 "global": {"coverage": 1.0, "content_pages": 7, "unbound_pages": [], "missing_anchors": []}}
```

`coverage` 口径：非题目页中，至少有一条证据且 `missing` 为空的页占比。

## result.json

必填（与 `output_contract.required_fields` 一致）：
`case_id, status, pptx_path, pdf_path, page_count, pages, artifacts, failures, uncertainties, limits`。
另含 `task, versions, evidence, render`。
`pages[]` 必填键：`index, role, claim, anchors, fit, notes_ok, status`，另有 `coverage, deviations`。

`status` 判定：解析致命失败或无 pptx → `failed`；无 PDF 或存在 failures → `partial`；否则 `ok`。
`pdf_path=null` 时 `limits` 必须含 `NO_RENDERER` 或 `PIPELINE_ABORTED`，契约守卫会检查这一条。

## 数字一致性

- 数字键 = 去千分位、统一负号的数值 + 单位（`98.6%`、`0.5g/L`、`512m²/g` 分别独立比较），不做取整、不做单位换算。
- 白名单 = 图表公式编号 ∪ 章节编号；页脚页码与图注编号不参与比较。
- 页面上出现锚点原文里没有的数字 → `numbers_traceable=false`，该页 `status=degraded`，并在 `fit_report.json` 列出未匹配键。