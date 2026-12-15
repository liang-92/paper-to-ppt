## v1.4.0 / 提交包 v0.7.0（第一轮平台实测后补证）

包体：49 个文本文件；包内未压缩总字节 400681（与包外 05_四件套.json 一致）。

- 修复模板页残留：`deck_build.py` 建稿前删除模板自带幻灯片，`build_report.json` 记 `template_slides_removed`；计划 8 页、模板 11 页实测输出 8 页。
- 修复页数自报：`make_result.py` 从最终 PDF 读 `pdf_page_count`，`page_count` 与 `page_count_source` 按实际写；PDF 实际页数≠计划页数记 `PAGE_COUNT_MISMATCH`，`status=partial`。
- 修复渲染身份：真实 LibreOffice 跑通，`environment.selected=libreoffice`、`renderer_is_stub=false`；新增 `preview.png` 与 `preview_ok`，不再把 fake stub 当真实预览。
- 自测新增“计划 8 页、模板 11 页”和“PDF 11 页、计划 8 页”两段；新增 1 页 degraded 与 8/8 真 degraded 两个状态聚合用例，A 全量 24/0。
- 修正 `degraded_pages` 口径：只数 `pages[].status=degraded`；任意偏差另记 `deviation_pages`；`all_pages_degraded` 严格等于 `all(p.status=="degraded")`，`ALL_PAGES_DEGRADED` 只在 8/8 页 status 全 degraded 时出现。主用例因版面问题修回 `status=ok`。
- 新增逐页来源映射、数字逐字比对、图号回指三类检查器；`result.json` 增加 `page_sources`、`number_check`、`figure_refs`。
- 新增 `examples/source_trace.md`、`examples/result_evidence.json`、`examples/gain_compare.json`、`examples/selftest_output.txt`。
- 新增 `references/rubric-map.md` 五维覆盖矩阵；示例用例路径改为相对路径。
# 变更记录

## v1.3.0（第三轮复核）

- `page_plan.py` 新增压缩式引用：`split_clauses()` + `compress_quote()`，含数字/方向词/限定语的小句强制保留，被删小句进 `deleted_spans`，缺口以“…”标记；`build_quote_meta()` 把 `anchor_id/quote/original/deleted_spans/compressed` 写进 `evidence_map.pages[].quotes`。
- 新增要点级覆盖：`key_points()` 每章抽 2–3 个含数字/结论词的句子，`point_hit` 要求同章节页 + 数字共享，输出 `section_coverage_points.json/md` 与 `evidence.point_coverage`；低于 0.9 记 `POINT_COVERAGE_LOW`。短论文 12/12=1.0，长论文 17/18=0.944。
- 新增 `ensure_point_coverage()`：页数锁定后把漏掉的关键点补进对应章节页，优先追加、满 5 条再替换末条。
- 新增 `make_merge_map()`：输出“原页→新页”映射、`no_page_loss`、`order_monotonic`、`merged_groups`；长论文 10→8 页，3 页并入结果对照页，页序单调。
- 英文降级改内容保全：幻灯片用术语+数值骨架，中文原文进 speaker notes 与 `page.source_text`，断言 `notes_cjk == source_cjk`（实测 868=868），PDF 汉字 0；失败记 `NOTES_SOURCE_MISMATCH`。
- 负向样本补 `cover≈0.15` 的部分压图，四类样本（越界/全覆盖/部分覆盖/表格行高）全部抓到。
- 自测新增压缩引用 diff、要点覆盖、合并映射、英文降级保原文四项。

## v1.2.0（第二轮复核）

- `fonts.py` 候选链补 Noto Sans CJK SC / Source Han Sans SC / WenQuanYi Zen Hei，用 `getBestCmap()` 逐字验证；新增 `DECK_FONT_DIRS`。Linux 真机（无 YaHei）实跑选中 Noto，284 字全覆，PDF 825 汉字。
- 新增 `english_only()`：系统无任何中文字体时整份降级英文，`ENGLISH_ONLY_DECK` + `CJK_FONT_MISSING`，PDF 汉字 0，绝不输出方块。
- `page_plan.py` 加页数锁：`target_pages` > `template_pages` > 预算公式；合并页写 `page_merge_reason` 与 `merged_from` 原页号；合并页去重截断变体、标题去编号前缀。
- 新增 `table_check.py`：表格行高累计越过页脚判溢出；`pdf_overflow.py` 加文字压图检测（bbox 相交 ≥0.15）。
- `make_result.py`：`section_coverage` 改按论证链章节计算，输出 `section_coverage.md`；新增 `table_check` 失败码 `TABLE_OVERFLOW`、`typography.section_coverage_detail`。
- `paper_index.py` 修标题误判（"1:0.4 至 1:1.2"这类比值被当编号标题）。
- 自测扩到 16 项：新增页数锁定（三字体）、英文降级无豆腐、长文强制 8 页、论证链覆盖口径；负向样本扩到越界/压图/表格三类。
- SKILL.md 重写并压到 5,119 B，补齐三级页数、字体链、三重核对、两个覆盖口径。

## v1.1.0（第一轮复核）

- 新增 `fonts.py`：字体候选链探测 + `DECK_FONT_BLOCK` 屏蔽；选中字体与回退原因写入 `build_report.json` 与 `result.json` 的 `typography` 字段。
- 新增 `pdf_overflow.py`：导出 PDF 后取文本层 bbox 与安全区（18pt / 页脚 8pt）比对，输出 `real_overflow_pages` 并与估算对比；不一致以实测为准。
- 新增 `conflict_check.py`：摘要与结果/图表数值打架时标冲突，以数据为准，摘要页剔除冲突要点。
- 新增 `make_mapping.py`：输出"页标题 / 一句话主张 / 原文章节"三列映射表。
- `page_plan.py`：支持跨节合并（`deck.merge_evidence`）、多结果节各自成页（页数随内容变化）、冲突要点剔除、图注行不再当要点。
- `paper_index.py`：图注识别排除"图 N 给出了…"式正文引用；同编号图/表去重，保留信息量更大的一条。
- 自测扩到 12 项：新增冲突识别、字体回退、实测溢出、负向溢出、跨节合并、页数自适应。
- 新增 `selftest/make_long_paper.py`（3.03 倍长论文）与 `selftest/overflow_negative.py`（故意溢出的负向对照）。

## v1.0.0

- 五个工程件齐备：`contract_guard.py`、`selftest/`（3 主案例 ×3 次 + 4 破坏性案例）、`baseline_compare.py`、`compliance_check.py`、`innovation.md`。
- 流水线补齐 `run_pipeline.py`：解析→规划→建稿→导出→核对→result→守卫，一条命令跑完，解析失败也能给出合法 `result.json`。
- 图件裁剪按正文行定位，区分 `raster/vector/mixed/missing`；公式支持"编号行 + 公式行/位图"配对。
- 建稿只写占位符，图片保持宽高比，要点按两行截断，偏差分 info/warn 记账。
- 数字核对把页码、图注编号、章节编号从"数据"里剥离，只比对正文数据。
- 自测：三型论文各三次结构快照一致；加密 PDF、缺占位符、缺字体、页数上限均按预期降级。

## v0.9.0

- 引入 `evidence_map.json` 与页级覆盖率口径；要点全局去重，结果页要求 ≥2 条新要点。
- `fit_check.py` 增加 PDF 渲染核对（文字块越界、字体名、图片计数）。
- 修复：表页要点误取单元格、跨行拼接空格噪声。

## v0.8.0

- `paper_index.py` 首版：章节树、图注表注、页码锚点、`assets` 裁剪。
- 修复：行内编号被当作标题、图内坐标轴标签导致裁剪区域高度为负。

## v0.7.0

- 框架搭建：`common.py`（数字、切句、字宽度量、契约）、`deck_build.py` 骨架、`make_result.py`。
- 明确三条硬规则：先索引后写页、数字只搬不算、模板只读。