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

`evidence_map.json` 的 `coverage` 口径：非封面/题目页中，至少有一条证据且 `missing` 为空的页占比。`result.json` 顶层不再复用含糊的 numeric `coverage` 别名：`coverage_status`（`limited/sufficient`）只表示材料充分性，`slot_fill_rate` 是页面锚点槽位填满率，`content_coverage` 是要点命中率，三者由 `coverage_semantics` 统一说明且不互相替代。

## result.json

必填（与 `output_contract.required_fields` 一致）：
`case_id, status, pptx_path, pdf_path, page_count, planned_page_count, pdf_page_count, page_count_source, pages, artifacts, failures, uncertainties, limits`。
另含 `task, versions, evidence, status_detail, warnings, audit_failures, verification_limited, export_unverified, pdf_required, narrative, notes_audit, template_audit, page_anchor_summary, figure_ref_audit, coverage_semantics, render`。
页数语义（对齐契约）：顶层 `page_count` = 最终成稿实际页数（PPTX 实际页数；仅 PDF 时取 PDF 页数；无输出为 0），`page_count_source ∈ {"pptx","pdf","none"}`；`planned_page_count` 单列计划页数，实际成稿与计划不同记交付阻断 `PAGE_COUNT_PLAN_VARIANCE`；`pdf_page_count` 只记最终 PDF 实际页数（未导出为 `0`，见失败出口表），与 `page_count` 不一致时在 `warnings`/`audit_failures` 与 `limits` 记录辅助告警 `PAGE_COUNT_MISMATCH`。
`pages[]` 必填键：`index, role, claim, anchors, fit, notes_ok, status`，另有 `coverage, deviations, anchor_pages, page_anchor_labels, anchor_quotes`。

证据增强字段：`narrative` 校验主线角色链、页脚角色标签与主张唯一性；`notes_audit` 统计备注与当页正文 12-gram 重合（应为 0）；`template_audit` 按 code 汇总占位符偏差；`page_anchor_summary` 与逐页 `anchor_pages` 给出论文页码锚点；`figure_ref_audit` 核对图/表编号唯一、图注编号一致、正文图/表引用可解析；这些非通过项写入 `warnings`/`audit_failures` 与 `limits`，不自动改交付状态。`status_detail` 分列 `delivery_status`/`audit_status`/`verification_status`，并列出 `blocking_codes`/`audit_failure_codes`/`warning_codes`。

`status` 判定：解析致命失败、加密无密码、无文字层（`NO_TEXT_LAYER`）、缺文件（`INDEX_FAILED`）或无有效 `deck.pptx` → `failed` 且不生成假稿；有效稿存在但存在交付硬缺陷（`NO_SECTION`/`TABLE_MISSING`/`FIGURE_MISSING`/`TABLE_OVERFLOW`/`TEXT_OVERFLOW`/`TEXT_OVERFLOW_REAL`/`NOTES_SOURCE_MISMATCH`/`PAGE_COUNT_TARGET_MISMATCH`/`PAGE_COUNT_PLAN_VARIANCE`/目标下 `EVIDENCE_PAGES_LT_MIN`/`NATIVE_TABLE_REQUIRED_UNMET`/`PDF_EXPORT_FAILED`）→ `partial`；无交付硬缺陷 → `ok`。复杂表（合并单元格/缺格/多层表头/跨页续表/纯图片表）以 `table_mode="image_crop"` 的 `assets/table_<n>.png` 证据页承载（limits `TABLE_CROP_AS_IMAGE`），无渲染/图像时写 `table_mode="text_unavailable"`、limits `TABLE_TEXT_UNAVAILABLE`，旧 `table_unsupported` 仅审计告警；`TABLE_REF_UNRESOLVED`、`SOURCE_TRACE_INCOMPLETE`、`NUMBER_UNTRACEABLE`、`POINT_COVERAGE_LOW`、无明确目标时的证据页不足、PDF 实际页数偏差、材料有限（`MATERIAL_LIMITED`）、无渲染器或桩渲染均只写 `warnings`/`audit_failures`/`verification_limited` 与 `limits`，不改主状态；`export_unverified=true` 时 `pdf_path="not_generated"`、`pdf_page_count=0` 诚实记录。

失败出口的必填字段（契约按 JSON 类型判缺失，null 视为缺失，因此失败时也不能留 null）：

| 字段 | 失败出口取值 | 说明 |
| --- | --- | --- |
| `status` | `"failed"` | 解析期终止、硬输入错误 |
| `pptx_path` / `pdf_path` | `"not_generated"` | 显式哨兵字符串，表示未生成该产物；不得写 null，也不得生成空 deck 指向它 |
| `pdf_page_count` | `0` | 未导出 PDF 时的整数占位 |
| `page_count` / `planned_page_count` | `0` | 无成稿、无计划 |
| `page_count_source` | `"none"` | 与无产物一致 |
| `pages` | `[]` | 无页级信息 |
| `artifacts` | 只含真实存在的文件（可为 `{}`） | 不存在的键置 null 或删除，并在 `limits` 用 `ARTIFACTS_PARTIAL:*` / `NO_ARTIFACTS_GENERATED` 说明 |
| `limits` | 必含 `PIPELINE_ABORTED` 与 `no_deck_generated:<CODE>` | CODE 与 `failures[].code` 一致；失败边界还必须声明 `PIPELINE_ABORTED` |

`pdf_path` 为 `not_generated` 时 `limits` 必须含 `NO_RENDERER`、`RENDERER_STUB_UNVERIFIED` 或 `PIPELINE_ABORTED`，契约守卫会检查这一条。`not_generated` 只用于顶层两个产物路径，`artifacts.*` 不允许使用该哨兵。

## 数字一致性

- 数字键 = 去千分位、统一负号的数值 + 单位（`98.6%`、`0.5g/L`、`512m²/g` 分别独立比较），不做取整、不做单位换算。
- 白名单 = 图表公式编号 ∪ 章节编号；页脚页码与图注编号不参与比较。
- 页面上出现锚点原文里没有的数字 → `numbers_traceable=false`，该页 `status=degraded`，并在 `fit_report.json` 列出未匹配键。