---
name: paper-to-ppt
description: 论文 PDF 或起始 deck 转可放映、可编辑、可回溯的学术 PPT。
---

# paper-to-ppt

包体：v0.7.16，50 个文本文件；合规以包根 `compliance_check.py` 为准。

## 适用与输入

论文 PDF + 模板 → 组会/开题/中期/答辩，也接已有 deck 改版式；一页一主张，逐条回溯章节/图表/数字。不适用演讲稿、海报或无原文编造。

`case.json` 必填 `case_id`、`deck.max_pages` 与论文/模板路径；论文键兼容 `paper/material/material_pdf/paper_path/paper_pdf/pdf/source_pdf/input_pdf`，模板兼容 `template/template_path/template_pptx/deck_template`，起始 deck 兼容 `starting_deck/starting_pptx/source_deck`。相对路径按 `case.json` 目录及 `input/`、父级 `input/` 解析；缺省在 case 目录与 `/input` 递归找唯一 PDF（排除模板/起始 deck），多解优先名含 paper/material/input，仍多解记结构化的 `PDF_INPUT_AMBIGUOUS` 并列候选；模板缺省找唯一非源 `.pptx`，否则结构化失败。可选 `target_pages`、`template_pages`、`time_minutes`、`minutes_per_page`、`lang`、`audience`、`merge_evidence`、`paper_password`；支持 16:9/4:3，记 `deck_ratio`/`slide_size`。

默认入口：未给 `--case` 探测 `/input/case.json` 或 `/input/input/case.json`；`--work` 默认 `/app/work`；`--output` 缺省且 `/app/output` 存在时同步产物；显式参数优先。无 case/显式 --case 缺失/坏 JSON 写结构化失败 rc2，不裸异常。

## 步骤

1. 索引：`python scripts/paper_index.py --case case.json --work work`
   输出 `paper_index.json`（章节、图表注、锚点、`assets/`）。PDF 后端链：`pymupdf/fitz → environment/resources.yaml` 的 `pdf-text-tool`/`pdf-render-tool` `→ pdftotext -layout/pdfinfo/pdftoppm/pdfimages → pypdf`（仅文本）；全部文本后端不可用、无文本层或加密无正确密码才 failed 并写结构化错误码。文本可用但无渲染/裁剪工具时仍产索引：图留题注与页码，写 `kind="unavailable"`、`asset_status="unavailable_no_renderer"`、limits `FIGURES_UNAVAILABLE_NO_RENDERER`。图按题注裁图并核宽高比；位图公式裁图并建 `eq:` 锚点；双栏按栏块排序，`layout_order=column_blocks`。复杂表不再写 `TABLE_UNSUPPORTED`：有渲染或嵌入图时把表区裁为 `assets/table_<n>.png`，记 `kind="table"`、`table_mode="image_crop"`、`asset/asset_sha256/bbox/source_page/caption/crop_scope`，limits 记 `TABLE_CROP_AS_IMAGE`；规划插入证据图并配原表题注、编号、来源页，不造伪表。无渲染/图像不可用且网格不可靠（grid 为空或 rows/columns 为空）时保留 `table_mode="text_unavailable"`、`unsupported_reasons=["COMPLEX_TABLE_GRID_UNRELIABLE"]`（细分原因入 `unsupported_reasons_detail`）、题注与来源页、limits `TABLE_TEXT_UNAVAILABLE`，不硬阻断；仅契约明确要求原生表未满足记 `NATIVE_TABLE_REQUIRED_UNMET`。`conflict_check.py` 对齐量纲，同量纲差 ≥0.2 记冲突，跨量纲记 `dimension_mismatches`。
2. 页序：`python scripts/page_plan.py --case case.json --work work --index work/paper_index.json`
   页数优先级 `target_pages > template_pages > time_suggested_pages > max_pages`；`time_minutes` 推导冲突写 `limits`；锁定后不改页数；超长要点压缩引用，页码/引文写 `evidence_map.json`；标题/claim 清理尾部悬空软标点并保留可追溯前缀，要点按空白归一化键去重；受限未单列章节挂到结论页并补锚点。`starting_deck` 走 `starting_deck.py`（只改几何/字号/页序，不改文字，记 `import_report.json`）。
3. 建稿：`python scripts/deck_build.py --case case.json --work work --out work/deck.pptx`
   删除模板自带页并记 `template_slides_removed`；只写模板占位符，偏离写 `deviations.json`；封面标题区为正文预留高度，副标题与标题保持间距；中文字体链失败英文降级、原文进备注与 `source_text`；超长要点按分句拆条（`BULLET_SPLIT`）并重选字号，禁止 `BULLET_CLAMPED`；图表按比例缩放，图注带源页码；`image_crop` 表以图配题注插入，`text_unavailable` 表只留题注说明。
4. 导出：`python scripts/pdf_export.py --pptx work/deck.pptx --pdf work/deck.pdf --report work/pdf_report.json`
   渲染链 `office-renderer → soffice → PowerPoint COM`；全缺返回 3，记 `NO_RENDERER`、`pdf_path="not_generated"`、`pdf_page_count=0`、`export_unverified=true`，不伪造 PDF；仅契约明确要求 PDF 且转换器实际可用但导出失败/损坏才记 `PDF_EXPORT_FAILED`。
5. 核对：`fit_check.py`、`pdf_overflow.py`、`table_check.py`、`source_trace.py`；阻断与辅助审计口径见下节，审计项只写 `warnings`/`audit_failures`/`limits`。
6. 收口：`make_result.py` 后 `contract_guard.py` 返回 0 才交付；一键 `python scripts/run_pipeline.py --case case.json --work work`。

## 状态与覆盖口径

- `status` 聚合交付与审计/验证状态：`failed`=无有效 deck 或硬输入错误；`partial`=有效 deck 且有真实交付硬缺陷；`ok`=有效 deck 且无硬缺陷。`status_detail` 分列 `delivery_status`/`audit_status`/`verification_status`；辅助审计进 `warnings`/`audit_failures`，渲染缺失/桩渲染/PDF 未验证进 `verification_limited` 与 `export_unverified`，不降 `partial`。
- 交付硬缺陷：deck 缺失/不可开、必需图/表缺失、必需章节完全缺失（`NO_SECTION`）、真实溢出、页数不符目标或计划（`PAGE_COUNT_TARGET_MISMATCH`/`PAGE_COUNT_PLAN_VARIANCE`）、`NOTES_SOURCE_MISMATCH`、契约要求 PDF 且转换器可用但导出失败、契约要求原生表未满足（`NATIVE_TABLE_REQUIRED_UNMET`）。复杂表由 `image_crop` 证据页或 `text_unavailable` 题注承载，不再阻断；旧索引 `table_unsupported` 仅审计告警（契约要求原生表时转 `NATIVE_TABLE_REQUIRED_UNMET`）。`TABLE_REF_UNRESOLVED`、`SOURCE_TRACE_INCOMPLETE`、`NUMBER_UNTRACEABLE`、`POINT_COVERAGE_LOW`、PDF 页数偏差只进 `warnings`/`audit_failures`/`limits`。
- `POINT_COVERAGE_MIN=0.9`：可评要点为 0 时 `point_coverage=null`、`evaluable=false`，不误报；低覆盖写 `POINT_COVERAGE_LOW` 到 `warnings`/`audit_failures`，不降级。
- 短材料：`coverage_status=limited` 仅材料量有限（可用章节 <2、正文 <800 字、证据页 <3 且未设 target_pages），单列 `MATERIAL_LIMITED`；无真实必需章节缺失且 deck 有效时保持 `ok`；`target_pages=3` 短材料输出 3 页。
- `page_count`=最终成稿页数（优先 PPTX，其次 PDF，否则 0），`page_count_source ∈ {pptx,pdf,none}`；`planned_page_count`、`pdf_page_count` 分列；`PAGE_COUNT_MISMATCH` 仅导出验证偏差，`PAGE_COUNT_PLAN_VARIANCE` 为交付硬缺陷。`coverage_status`/`slot_fill_rate`/`content_coverage` 分名分义，见 `coverage_semantics`。

## 失败出口与产物

失败出口（`PDF_ENCRYPTED`/`PDF_NO_TEXT`/`PDF_LIB_MISSING`/`INDEX_FAILED`/`PLAN_FAILED`/`CASE_NOT_FOUND` 等）13 项必填字段非 null：`pptx_path`/`pdf_path` 为 `"not_generated"`，页数字段为 `0`，`page_count_source="none"`，`pages=[]`，`limits` 含 `PIPELINE_ABORTED` 与 `no_deck_generated:<CODE>`；`artifacts` 只收真实文件。

主产物：`deck.pptx`、`deck.pdf`、`paper_index.json`、`page_plan.json`、`evidence_map.json`、`import_report.json`、`result.json`（含 `status_detail`/`warnings`/`audit_failures`/`verification_limited` 与审计字段）。自查：`contract_guard.py` 返回 0；无溢出/缺表（`image_crop` 按 `asset_sha256` 核对页面图）；抽查 ≥5 页回对论文页码并核 `deleted_spans` 未删数字；确认 `narrative.clarity_pass`、`notes_audit.pass`、`page_anchor_pass`、`numbering_ok`；跑 `selftest/run_selftest.py --section core --workers 4`、`--section boundary --workers 4`（8 类×3 次，`boundary_report.json`）、`selftest/independent_assertions.py`（输出 `independent_assertions.json`）；`starting_deck_test.py`、`time_test.py` 全绿；基线对照用 `baseline_compare.py`。