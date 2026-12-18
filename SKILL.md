---
name: paper-to-ppt
description: 论文 PDF 或起始 deck 转可放映、可编辑、可回溯的学术 PPT：证据索引、页数锁定、模板建稿、PDF 实测。
---

# paper-to-ppt

包体：v0.7.8，50 个文本文件；包内未压缩总字节以根 `compliance_check.py` 实测为准；根 `gain_report.json` 为主用例 naive 基线 vs 技能对照（含原始输出与指标）。

## 适用

论文 PDF + 模板 → 组会/开题/中期/答辩；也接已有 deck 的改版式。判据：一页一个主张，可回溯到图表/章节/数据。不适用：演讲稿、海报、无原文“凭主题编 PPT”。

## 输入

`case.json` 必填 `case_id`、`paper`、`template`、`deck.max_pages`；可选 `deck.target_pages`、`deck.template_pages`、`deck.time_minutes`、`deck.minutes_per_page`、`deck.lang`、`deck.audience`、`deck.merge_evidence`、`starting_deck`、`paper_password`。

## 步骤

1. 证据索引：`python scripts/paper_index.py --case case.json --work work`
   出 `paper_index.json`（章节、图表注、公式、锚点、`assets/*.png`）。图按图注裁剪，失败记 `FIG_EXTRACT_FAILED`；`conflict_check.py` 先对齐量纲，同量纲差 ≥0.2 记冲突，跨量纲记 `dimension_mismatches`，数据为准。
2. 页序：`python scripts/page_plan.py --case case.json --work work --index work/paper_index.json`
   页数优先级 `target_pages > template_pages > time_suggested_pages > max_pages`；`time_minutes` 按每分钟一页或 `minutes_per_page` 推导建议，冲突写 `limits`。锁定后字体与换行不改总页数。超页先缩字号（有地板）→减要点→最后合并且写 `page_merge_reason`。要点默认抽取原句；超长用压缩式引用，保留数字、方向词、限定语，缺口写“…”，每条 quote 记 `anchor_id/quote/original/deleted_spans/compressed`。
3. 导入现有 deck：`python scripts/starting_deck.py --case case.json --work work --out work/deck.pptx`
   读页序与每页文本，算逐页内容签名，只改几何/字号/页序，不改文字；`content_signature_pass=true`，`layout_changes` 记改动页数。无 `starting_deck` 时走第 4 步。
4. 建稿：`python scripts/deck_build.py --case case.json --work work --out work/deck.pptx`
   模板只提供版式：建稿前删除模板自带幻灯片，记 `template_slides_removed`；计划 8 页只输出 8 页。字体链：Microsoft YaHei → Noto Sans CJK SC → Source Han Sans SC → WenQuanYi Zen Hei → SimHei → SimSun → PingFang SC → Arial Unicode MS → DejaVu Sans → Calibri → Arial；无中文字体时英文降级，中文原文完整进备注与 `source_text`，失败记 `NOTES_SOURCE_MISMATCH` 或中文方块 `CJK_FONT_MISSING`，不阻断主状态。只写占位符，偏差进 `deviations.json`（按 code 汇总进 `template_audit`）；页脚右侧加角色标签 `T_role_tag`；图片按比例缩放。
5. 导出：`python scripts/pdf_export.py --pptx work/deck.pptx --pdf work/deck.pdf --report work/pdf_report.json`
   渲染链 `office-renderer → 本机 soffice → PowerPoint COM`，三级尝试写入 `environment`；全缺返回 3、`limits` 记 `NO_RENDERER`、`pdf_path=not_generated`、`pdf_page_count=0`，有效 pptx 存在时主状态仍 `ok`。成功后渲染 `preview.png`，`preview_ok=false` 不算真实预览。`renderer_is_stub=true` 只算桩，平台门禁只认 `false` 且 `selected` 为 `libreoffice`/`powerpoint_com`。
6. 三重核对：`fit_check.py`、`pdf_overflow.py`、`table_check.py`。估算与实测不一致以实测为准记 `TEXT_OVERFLOW_REAL`；表格溢出记 `TABLE_OVERFLOW`；`tab:`/`fig:` 锚点缺真实表或图记 `TABLE_MISSING`/`FIGURE_MISSING` 并进入阻断（有有效稿时顶层 `partial`）；数字逐字溯源不完整记 `SOURCE_TRACE_INCOMPLETE` 阻断；无文字层直接 `failed`。`source_trace.py` 核对图表编号唯一、图注编号一致、正文图表引用与论文页码锚点；这些检查写入 limits/failures；图/表引用未解析、来源不完整或页数少于目标等阻断项使顶层状态为 `partial`，其余只记录。
7. 出结果：`make_result.py`，再 `contract_guard.py` 返回 0 才交付。一键：`python scripts/run_pipeline.py --case case.json --work work`。

## 输出

`deck.pptx`、`deck.pdf`、`paper_index.json`、`page_plan.json`、`evidence_map.json`、`import_report.json`、`result.json`。

`result.json`：顶层 `page_count` = 最终成稿实际页数（PPTX 实际页数；仅 PDF 时取 PDF 页数；无输出为 0），`page_count_source ∈ {pptx,pdf,none}`；`planned_page_count` 单列计划页数，`pdf_page_count` 单列 PDF 实际页数；计划与最终不一致记 `PAGE_COUNT_PLAN_VARIANCE`，最终成稿与 PDF 不一致记 `PAGE_COUNT_MISMATCH`，均不改主状态。另含 `narrative`（主线/角色链/清晰度）、`notes_audit`（备注与正文 12-gram 重合）、`template_audit`（占位符偏差汇总）、`page_anchor_summary`/页内 `anchor_pages`/`page_anchor_labels`、`figure_ref_audit`、`coverage_semantics`。`degraded_pages` 只数 `pages[].status=degraded`；`deviation_pages` 数任意偏差条目；`all_pages_degraded` 必须等于 `all(p.status=="degraded")`，只有该条件成立才记 `ALL_PAGES_DEGRADED`。

覆盖口径统一：`material.coverage_status`/`material_status` 只表示材料充分性（`limited/sufficient`）；`slot_fill_rate` 是页面锚点槽位填满率；`content_coverage` 是要点命中率；`evidence` 不再输出含糊的 numeric `coverage` 别名。三者分名分义，见 `coverage_semantics`。

基线对照：`python scripts/baseline_compare.py --case case.json --work work` 生成同输入 naive 摘要贴页 `baseline.pptx`、`baseline_raw.json`（基线/技能逐页文本与快照哈希）和 `gain_report.json`，基线先清空模板自带页，优先摘要章节、否则最长章节。

## 降级

加密无密码或无有效输出才 `failed`；有 `paper_password` 正常解析。失败出口的 13 项必填字段一律非 null：`pptx_path`/`pdf_path` 写 `"not_generated"` 哨兵、`pdf_page_count`/`page_count`/`planned_page_count` 写 `0`、`page_count_source="none"`、`pages=[]`，`limits` 同时写 `PIPELINE_ABORTED` 与 `no_deck_generated:<CODE>`；`artifacts` 只引用真实文件（无产物时为 `{}` 并记 `NO_ARTIFACTS_GENERATED`），不得生成空 deck 充数。材料量有限（可用章节 <2、正文 <800 字、证据页 <3，且未设 target_pages）只写 `material.coverage_status=limited`、`material.material_notes`、`MATERIAL_LIMITED` 到 failures/limits，仍照常出稿并保持主状态 `ok`，不新增状态枚举。无中文字体保原文、英文渲染；无渲染器只记 `NO_RENDERER`，`pdf_path` 写 `not_generated`、`pdf_page_count=0`，有效 pptx 存在时主状态仍 `ok`。页数≤`target_pages`/`max_pages`；PDF 实际页数偏差只记 `PAGE_COUNT_MISMATCH`，有效稿不降级。

## 自查

1. `contract_guard.py` 返回 0。
2. `fit_report.json` 溢出列表为空，且 `pdf_overflow.json.real_overflow_pages`、`table_check.json.overflow_pages`、`table_check.json.missing_table_pages` 为空；带 `tab:` 锚点的页有真实表格。
3. 抽查 ≥5 页，把 `claim` 与 `quote` 对回论文页码；压缩引用核对 `deleted_spans` 未删数字/方向词；核对 `narrative.clarity_pass`、`notes_audit.pass`、`page_anchor_summary.page_anchor_pass`、`figure_ref_audit.numbering_ok`。
4. `selftest/run_selftest.py`、`starting_deck_test.py`、`time_test.py` 全绿；短材料独立夹具对齐官方 `short_3p`：3 页输入出 2 页稿与 2 页 PDF（`page_count=planned_page_count=pdf_page_count=2`、`page_count_source="pptx"`、`status=ok`）。