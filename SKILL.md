---
name: paper-to-ppt
description: 论文 PDF 或起始 deck 转可放映、可编辑、可回溯的学术 PPT：证据索引、页数锁定、模板建稿、PDF 实测。
---

# paper-to-ppt

包体：v0.7.2，50 个文本文件；包内未压缩总字节 450,952（以包根 `compliance_check.py` 实测为准）；根目录 `gain_report.json` 为三例真实增益与耗时汇总。

## 适用

论文 PDF + 模板 → 组会/开题/中期/答辩；也接已有 deck 的改版式。判据：一页一个主张，可回溯到图表/章节/数据。不适用：演讲稿、海报、无原文“凭主题编 PPT”。

## 输入

`case.json` 必填 `case_id`、`paper`、`template`、`deck.max_pages`；可选 `deck.target_pages`、`deck.template_pages`、`deck.time_minutes`、`deck.minutes_per_page`、`deck.lang`、`deck.audience`、`deck.merge_evidence`、`starting_deck`、`paper_password`。

## 步骤

1. 证据索引：`python scripts/paper_index.py --case case.json --work work`
   出 `paper_index.json`（章节、图表注、公式、锚点、`assets/*.png`）。图按图注裁剪，失败记 `FIG_EXTRACT_FAILED`；`conflict_check.py` 先对齐量纲（%对%、百分点对百分点），同量纲差 ≥0.2 记冲突，跨量纲记 `dimension_mismatches`，数据为准。
2. 页序：`python scripts/page_plan.py --case case.json --work work --index work/paper_index.json`
   页数优先级 `target_pages > template_pages > time_suggested_pages > max_pages`；`time_minutes` 按每分钟一页或 `minutes_per_page` 推导建议，冲突写 `limits`。锁定后字体与换行不改总页数。超页先缩字号（有地板）→减要点→最后合并且写 `page_merge_reason`。压页出 `merge_map.json`，要求 `no_page_loss` 与 `order_monotonic`。
   要点默认抽取原句；超长用压缩式引用：保留数字、方向词、限定语，删非核心小句，缺口写“…”，每条 quote 记 `anchor_id/quote/original/deleted_spans/compressed`，锚点仍指原句。`make_mapping.py` 出 `mapping.md`。
3. 导入现有 deck：`python scripts/starting_deck.py --case case.json --work work --out work/deck.pptx`
   `starting_deck` 存在时读页序与每页文本，算逐页内容签名，诊断版式，只改几何/字号/页序，不改文字；8 页可回到 8 页，`content_signature_pass=true`，`layout_changes` 记改动页数。`--only-page N` 只改一页，其余页结构哈希与 slide XML 不变。无 `starting_deck` 时走第 4 步从零建稿。
4. 建稿：`python scripts/deck_build.py --case case.json --work work --out work/deck.pptx`
   模板只提供版式：建稿前删除模板自带幻灯片，记 `template_slides_removed`；计划 8 页就只输出 8 页，不把模板示例页带进产物。
   字体链：Microsoft YaHei → Noto Sans CJK SC → Source Han Sans SC → WenQuanYi Zen Hei → SimHei → SimSun → PingFang SC → Arial Unicode MS → DejaVu Sans → Calibri → Arial；fontTools 逐字验 charmap，`DECK_FONT_BLOCK`/`DECK_FONT_DIRS` 可覆盖，选中项写 `typography`。
   无中文字体时英文降级：幻灯片用“术语+数值+方向”骨架承载论点，中文原文完整进 speaker notes 与 `page.source_text`，断言 `notes_cjk == source_cjk`，失败记 `NOTES_SOURCE_MISMATCH`；PDF 不许出现汉字方块，记 `CJK_FONT_MISSING`、`status=partial`。
   只写占位符，几何不适用时按同一边距新排并写 `deviations.json`；图片按比例缩放。
5. 导出：`python scripts/pdf_export.py --pptx work/deck.pptx --pdf work/deck.pdf --report work/pdf_report.json`
   渲染链 `office-renderer → 本机 soffice → PowerPoint COM`，三级尝试写入 `environment`；全缺返回 3、`ok=false`、`status=partial`、`NO_RENDERER`，不伪造。成功后从最终 PDF 第一页渲染 `preview.png`，`preview_ok=false` 不算真实预览。
   渲染器身份必须写清：`renderer_is_stub=true` 只算桩，不能当平台真机证据；平台门禁只认 `renderer_is_stub=false` 且 `selected` 为 `libreoffice`/`powerpoint_com` 的结果。
6. 三重核对：`fit_check.py`（字宽估算）、`pdf_overflow.py`（PDF 文本层实测 bbox + 文字压图）、`table_check.py`（表格行高累计越页脚 + 带 `tab:` 锚点的页断言真实表格 `tables>=1`、`rows/cols>=2`、`nonempty_rows>=2`）。估算与实测不一致以实测为准记 `TEXT_OVERFLOW_REAL`，表格溢出记 `TABLE_OVERFLOW`；`tab:` 页缺表进 `missing_table_pages`、退出码 5、`make_result.py` 记 `TABLE_MISSING` 并置 `partial`。
7. 出结果：`make_result.py`，再 `contract_guard.py` 返回 0 才交付。一键：`python scripts/run_pipeline.py --case case.json --work work`。

## 输出

`deck.pptx`、`deck.pdf`、`paper_index.json`、`page_plan.json`、`evidence_map.json`、`import_report.json`、`result.json`。

`result.json`：`status`、`page_count`、`pdf_page_count`、`page_count_source`、`preview_path`、`template_slides_removed`、`degraded_pages/degraded_page_indexes`、`deviation_pages/deviation_page_indexes`、`warn_pages/warn_page_indexes`、`all_pages_degraded`、`template_layout_pages/template_placeholder_pages/template_textbox_only_pages`、`pages[]`、`failures`、`limits`、`typography`、`overflow`、`conflicts`、`environment`、`import`、`time`、`evidence.point_coverage`。`page_count` 从最终 PDF 实际页数读；PDF 页数与计划页数不一致记 `PAGE_COUNT_MISMATCH`、`status=partial`，不得写 `ok`。`degraded_pages` 只数 `pages[].status=degraded`；`deviation_pages` 数任意 `deviations.json` 条目；`all_pages_degraded` 必须等于 `all(p.status=="degraded" for p in pages)`，只有该条件成立才记 `ALL_PAGES_DEGRADED`。`template_textbox_only_pages=0` 表示仍在使用模板版式与占位符。

三个覆盖口径：`coverage` 是槽位填满率，1.0 只说明每页挂了锚点；`section_coverage` 是论证链章节覆盖率，参考文献、致谢、附录不计分母；`point_coverage` 每章按“含数字、含方向词、含限定语”各优先一次抽 2–3 条，不足用结论词补齐，≥0.9 才算内容完整，低于记 `POINT_COVERAGE_LOW`。

## 降级

加密无密码 `failed`；有 `paper_password` 正常解析。材料量不足（可用章节 <2、正文 <800 字、证据页 <3）写 `status=insufficient_evidence` 与 `coverage_status=insufficient_evidence`，仍出稿但不冒充 `ok`；平台契约仅三态时降级 `partial`，保留原因。无中文字体保原文、英文渲染；无渲染器 `partial`。页数≤`target_pages`/`max_pages`。

## 自查

1. `contract_guard.py` 返回 0。
2. `fit_report.json` 溢出列表为空，且 `pdf_overflow.json.real_overflow_pages`、`table_check.json.overflow_pages`、`table_check.json.missing_table_pages` 为空；带 `tab:` 锚点的页有真实表格（`tables>=1`，源追溯 `table_rendered=true`）。
3. 抽查 ≥5 页，把 `claim` 与 `quote` 对回论文页码；压缩引用核对 `deleted_spans` 未删数字/方向词。
4. `selftest/run_selftest.py`、`starting_deck_test.py`、`time_test.py` 全绿；页数用例覆盖“计划 8 页、模板 11 页”和“PDF 实际 11 页、计划 8 页”，后者必须 `PAGE_COUNT_MISMATCH`。