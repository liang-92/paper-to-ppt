---
name: paper-to-ppt
description: 论文 PDF 或起始 deck 转可放映、可编辑、可回溯的学术 PPT：证据索引、页数锁定、模板建稿、PDF 实测。
---

# paper-to-ppt

包体：v0.7.11，50 个文本文件；合规字节以 `scripts/compliance_check.py` 实测为准。长说明见 `USAGE.md`、`LIMITS.md` 与 `references/`。

## 适用与输入

论文 PDF + 模板 → 组会/开题/中期/答辩，也接已有 deck 改版式；一页一个主张，逐条可回溯到章节/图表/数字。不适用演讲稿、海报或无原文编造 PPT。

`case.json` 必填 `case_id`、`paper`、`template`、`deck.max_pages`；可选 `deck.target_pages`、`deck.template_pages`、`deck.time_minutes`、`deck.minutes_per_page`、`deck.lang`、`deck.audience`、`deck.merge_evidence`、`starting_deck`、`paper_password`。模板按实际宽高支持 16:9 与 4:3，`result.json` 记 `deck_ratio`/`slide_size`。

## 步骤

1. 证据索引：`python scripts/paper_index.py --case case.json --work work`
   输出 `paper_index.json`（章节、图表注、公式、锚点、`assets/`）。图按图注裁原图并核宽高比；位图公式裁剪并建 `eq:` 锚点；双栏按栏块排序（先左栏后右栏，全宽行切分栏带），`paper.layout_order=column_blocks`；合并/缺格、多层表头、跨页表输出 `TABLE_UNSUPPORTED` 且不生成伪表。`conflict_check.py` 对齐量纲，同量纲差 ≥0.2 记冲突，跨量纲记 `dimension_mismatches`。
2. 页序：`python scripts/page_plan.py --case case.json --work work --index work/paper_index.json`
   页数优先级 `target_pages > template_pages > time_suggested_pages > max_pages`；`time_minutes` 推导冲突写 `limits`。锁定后不改页数；超长要点在正文规划阶段压缩引用，页码与引文写入 `evidence_map.json`；页面标题/claim 清理尾部悬空软标点（保留原文可追溯前缀），要点按空白归一化键去重。讨论等主线章节因页数受限未单列页时，挂到结论页并补锚点与要点，避免静默漏章。
3. 导入现有 deck：`python scripts/starting_deck.py --case case.json --work work --out work/deck.pptx`（只改几何/字号/页序，不改文字，记 `import_report.json`）；无 `starting_deck` 走第 4 步。
4. 建稿：`python scripts/deck_build.py --case case.json --work work --out work/deck.pptx`
   删除模板自带页并记 `template_slides_removed`；只写模板占位符，偏离写 `deviations.json`；封面标题区为正文预留高度，副标题与标题保持间距。中文字体链失败时英文降级、原文进备注与 `source_text`。超长要点按分句拆条（`BULLET_SPLIT`）并重选字号，禁止截断成 `BULLET_CLAMPED`；图/公式按比例缩放，图注带源页码。
5. 导出：`python scripts/pdf_export.py --pptx work/deck.pptx --pdf work/deck.pdf --report work/pdf_report.json`
   渲染链 `office-renderer → soffice → PowerPoint COM`；全缺返回 3，记 `NO_RENDERER`、`pdf_path="not_generated"`、`pdf_page_count=0`。`renderer_is_stub=true` 不算真实渲染证明。
6. 核对：`fit_check.py`、`pdf_overflow.py`、`table_check.py`、`source_trace.py`。
   表格溢出记 `TABLE_OVERFLOW`，`tab:`/`fig:` 缺真实产物记 `TABLE_MISSING`/`FIGURE_MISSING`，`tab:N` 正文引用缺对应表题记 `TABLE_REF_UNRESOLVED`，数字不可追溯记 `NUMBER_UNTRACEABLE`，来源链不完整记 `SOURCE_TRACE_INCOMPLETE`；这些与 `NO_SECTION`、`POINT_COVERAGE_LOW`、`TABLE_UNSUPPORTED`、目标页数失配均为阻断项：有有效稿时顶层 `partial`，无有效稿 `failed`。
7. 出结果：`make_result.py` 后 `contract_guard.py` 返回 0 才交付；一键 `python scripts/run_pipeline.py --case case.json --work work`。

## 状态与覆盖口径

- `status`：`failed`=无有效输出或硬输入错误；`partial`=有有效输出但存在任一阻断码；`ok`=有有效输出且无阻断码。所有阻断码同步写入 `failures` 与 `limits`（`BLOCKING:<CODE>`），三者不得矛盾。
- 要点级阈值固定 `POINT_COVERAGE_MIN=0.9`：可评要点为 0 时 `point_coverage=null`、`evaluable=false`，不误报 `POINT_COVERAGE_LOW`；有可评要点且低于 0.9 必报失败并降 `partial`。
- 短材料：`material.coverage_status=limited` 只表示材料量有限（可用章节 <2、正文 <800 字、证据页 <3，且未设 target_pages），单列 `MATERIAL_LIMITED`；只要章节/要点覆盖达阈值，主状态保持 `ok`。`target_pages=3` 的短材料案例输出 3 页，覆盖口径与 `page_count_source=pptx` 不回退。
- `page_count`=最终成稿实际页数（优先 PPTX，仅 PDF 取 PDF，否则 0）；`page_count_source ∈ {pptx,pdf,none}`；`planned_page_count` 单列计划页数，`pdf_page_count` 单列 PDF 实际页数。
- 覆盖分名分义：`coverage_status` 仅材料充分性；`slot_fill_rate` 锚点槽位填满率；`content_coverage` 要点命中率；见 `coverage_semantics`。

## 失败出口与产物

失败出口（`PDF_ENCRYPTED`、`NO_TEXT_LAYER`、`INDEX_FAILED`、`PLAN_FAILED` 等）13 项必填字段全部非 null：`pptx_path`/`pdf_path` 写 `"not_generated"` 哨兵，`page_count`/`planned_page_count`/`pdf_page_count` 为 `0`，`page_count_source="none"`，`pages=[]`，`limits` 含 `PIPELINE_ABORTED` 与 `no_deck_generated:<CODE>`；`artifacts` 只收录真实存在的文件（无产物为 `{}` 并记 `NO_ARTIFACTS_GENERATED`），不得生成空 deck 充数。

## 输出与自查

主产物：`deck.pptx`、`deck.pdf`、`paper_index.json`、`page_plan.json`、`evidence_map.json`、`import_report.json`、`result.json`；`result.json` 含 `status_detail`、`failures`、`limits`、`pages`、`source_trace`、`notes_audit`、`template_audit`、`figure_ref_audit`、`coverage_semantics`。

自查顺序：`contract_guard.py` 返回 0；`fit_report.json`、`pdf_overflow.json`、`table_check.json` 无溢出/缺表；抽查 ≥5 页把 `claim`/`quote` 对回论文页码并核 `deleted_spans` 未删数字；确认 `narrative.clarity_pass`、`notes_audit.pass`、`page_anchor_summary.page_anchor_pass`、`figure_ref_audit.numbering_ok`；跑 `selftest/run_selftest.py --section core --workers 4` 与 `--section boundary --workers 4`（8 类边界×3 次，报告 `boundary_report.json`）及 `selftest/independent_assertions.py`（不 import 生成器，输出 `independent_assertions.json`），均写入运行 `--out` 目录；`starting_deck_test.py`、`time_test.py` 全绿。基线对照用 `baseline_compare.py`。