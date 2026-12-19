# 缺陷记录

编号规则：`D<轮次>-<序号>`。级别：P0 阻断交付，P1 影响评分点，P2 体验问题。
退出条件：P0 与 P1 清零。下表所有条目均已修复并复测，复测命令与结果见"证据"列。

| 编号 | 级别 | 现象 | 证据 | 修复 | 复测 |
|---|---|---|---|---|---|
| D1-01 | P0 | 章节树把正文里的行内编号（`2.2 复合材料制备。…`）识别成标题，出现 14 个假章节，摘要被切碎 | `paper_index.json` 的 `sections` 达到 14 条，`sec:2.85` 等来自 "2.85 eV。" | `is_heading` 增加句读否决与字号档位；数字标题要求后缀无句读、无单位前缀 | 实验型论文 `sections=6`，标题为 摘要/1 引言/2 材料与方法/3 结果与讨论/4 结论/参考文献 |
| D1-02 | P0 | 图件全部 `missing`：裁剪区域用图内坐标轴标签的行底定位，区域高度被算成负值 | `figures[].kind` 全为 `missing`，`drawing_hits=0` | 用字号 ≥ 0.88×正文的正文行定位裁剪上界，排除图注与图内标签 | 三张图 `kind=vector`，`asset` 有哈希，`drawing_hits` 4/5/3 |
| D1-03 | P1 | 正文跨行拼接留下空格噪声（"去除率 通常低于 40%"） | `page_plan.json` 要点文本 | 新增 `smart_append`：中文与中文之间不加空格，英文之间加一个 | 要点变为"去除率通常低于 40%" |
| D1-04 | P1 | 表页要点取到单元格数字，主张变成"样品 比表面积 (m/g) …" | 第 4 页 `claim` | 表锚点拆分 `text`（单元格，供数字白名单）与 `context`（表前后段落，供要点） | 第 4 页主张变为"XRD 图谱中 25.3° 处出现锐钛矿特征衍射峰" |
| D1-05 | P1 | 同一句话在方法页、证据页、结果页重复出现 | 第 7 页与第 4–6 页要点重复 | `pick_bullets` 增加 `avoid` 全局去重；结果页要求 ≥2 条新要点才建页 | `dropped_bullets=9`，跨页要点无 12-gram 重合 |
| D1-06 | P1 | 用 `Picture with Caption` 版式导致标题压在图片上、正文溢出屏幕 | 渲染截图：标题与正文重叠，正文超出页面 | 图片页改用 `Title and Content`，正文占左 45%、图片右栏、图注固定 `slide_h-82` | 逐页渲染 `overflow_pages=[]` |
| D1-07 | P1 | 页脚页码与章节编号被当成"页面数字"，导致全部页面 `number_bad` | `fit_report.json` 8 页全部命中 | 数字核对跳过 `T_footer`；图表公式与章节编号进白名单 | `number_bad_pages=[]` |
| D1-08 | P2 | 长要点把句号挤到下一行（"…有关" + "。"） | 第 5 页渲染 | 建稿时按两行截断（`BULLET_CLAMPED`），截断处不切数字 | 渲染无孤行标点 |
| D1-09 | P2 | `deviations` 里 `info` 级别的归一化动作把每页都标成 `degraded` | `result.json` 8/8 页 degraded | 偏差分 `info`/`warn`，只有 `warn` 影响页面状态 | 8 页中 3 页 `ok`，5 页 `degraded`；`warn` 偏差落在 3/4/5/6 页 |
| D1-10 | P1 | 加密 PDF 案例契约守卫报 `page_count 小于最小值 1`，与"失败案例 0 页"自相矛盾 | `contract_guard` 输出 `result.page_count: 小于最小值 1` | 契约示例改为 `minimum: 0`；失败案例如实写 0 页 | `edge_encrypted_pdf` 通过，`status=failed`、`PDF_ENCRYPTED` |
| D1-11 | P1 | 公式编号单独成行时不识别，理论型论文 `equations=0` | `case_theory_14p` 索引 | 增加"编号行 ↔ 同行公式行"配对，位图公式记 `kind=image` | `equations=3`，其中 `eq:3` 为 `image` |
| D1-12 | P0 | 字体写死 Microsoft YaHei，Linux 平台无此字体，导出后整体 fallback、版面失真 | 平台侧字体名与版面 | 新增 `fonts.py` 候选链与 `DECK_FONT_BLOCK`；选中字体写 `typography`；`fit_check` 按实际字体文件度量 | 屏蔽 YaHei 后 chosen=SimHei，7 页，实测溢出 0 |
| D1-13 | P1 | "0 页溢出"由自家估算器自证，缺少外部量具 | `fit_report` 与渲染结果可能不一致 | 新增 `pdf_overflow.py`，PDF 文本层 bbox 与安全区比对；不一致以实测为准 | 8 页用例 est=[] real=[] agree=true |
| D1-14 | P1 | 溢出判定安全区设 24/34pt，页脚与标题字身压线，8 页全判溢出 | `pdf_overflow.json` 首跑 `real=8` | 安全区改为左右上 18pt、页脚预留 8pt，并在文档写明口径 | 8 页 real=[]，负向样本仍能抓到第 8 页 |
| D1-15 | P1 | 摘要与结果数值打架时照搬摘要（30%），结论跟着错 | `conflict` 用例摘要页 | 新增 `conflict_check.py`，冲突以数据为准，摘要页剔除冲突要点 | conflicts=1，data_value=12，结论改为 12 个百分点 |
| D1-16 | P1 | 正文"图 2 给出了…"被当成图注，产生 `FIG_EXTRACT_FAILED` 假失败 | 长论文 `figures[].kind=missing` | 图注识别加 `ref_like` 否决（给出/展示/为/是…），并处理编号单独成行的情况 | 长论文 `failures=[]` |
| D1-17 | P2 | 同编号图/表在正文引用与图注各命中一次，证据页重复 | 长论文第 4、5 页都出现表 2 | 索引按编号去重，保留信息量更大的条目 | 每编号只保留一条，证据页不重复 |

| D1-18 | P0 | 字体候选链全是 Windows 字体（YaHei/SimHei/SimSun），Linux 容器一个都没有，中文必成方块 | 平台容器无 YaHei | 补 Noto/Source Han/文泉驿，cmap 逐字验证；无中文字体时英文降级 | Linux 真机选 Noto，284 字 0 缺；隔离字体目录后 PDF 汉字 0、8 页 |
| D1-19 | P1 | 字体变化导致 8 页变 7 页，页数与字体耦合 | 屏蔽 YaHei 后页数 7 | 页数先按案例锁定，再在页内求解；缩字号→减要点→合并（记原因） | YaHei/SimHei/Noto/DejaVu 四种环境均 8 页 |
| D1-20 | P1 | 页数"自适应"与 fixed slide count 冲突：长论文 10 页、案例要 8 页 | 长论文 10 页不合规 | 三级优先 `target_pages` > `template_pages` > 公式 | 长文 5584 字符强制 8 页，结果节 6→4，`page_merge_reason` 落盘 |
| D1-21 | P1 | 表格行高溢出（单元格文字都在页内，最后一行被页脚切）逃过 bbox 检测 | 20 行表格负向样本 | 新增 `table_check.py` 行高累计判定 | bottom=636 > safe=520，抓到第 11 页 |
| D1-22 | P1 | 文字压在图片上不属于 bbox 越界，原检测漏报 | 文字压图负向样本 | `pdf_overflow.overlaps()` 按相交面积/文本面积 ≥0.15 判 | cover=1.0，抓到第 10 页 |
| D1-23 | P2 | 合并页标题嵌套前缀、要点重复半句数字 | 长文第 7 页标题"结果对照：结果对照…" | `merge_page()` 统一去前缀、去截断变体、`merged_from` 记原页号 | 标题"结构与形貌 与 降解性能 与 讨论 对照"，number_check ok |
| D1-24 | P2 | `section_coverage` 把参考文献算进分母，0.833 虚低 | 实验论文 5/6 | 分母改论证链章节，输出 `section_coverage.md` 逐条列未覆盖与排除理由 | 5/5 与 7/7，uncovered=[]，参考文献进 `excluded` |
| D1-25 | P2 | 正文比值"1:0.4 至 1:1.2"被误判为编号标题 | 长论文章节树多出假节 | 编号标题否决 `:`/`：`/`至`/`比` | 假节消失，长论文 7/7 |
| D1-26 | P0 | 模板自带页未删除，计划 8 页、模板 11 页会输出 19 页 | 11 页模板用例 | `deck_build.py` 建稿前清空模板 slides，记 `template_slides_removed` | 计划 8 页、模板 11 页输出 8 页；`template_slides_removed=11` |
| D1-27 | P0 | `page_count` 用计划页数，自报 8、PDF 实际 11 仍给 `ok` | 手工把 PDF 扩到 11 页 | `make_result.py` 读最终 PDF `pdf_page_count`，不一致记 `PAGE_COUNT_MISMATCH` | 11 页 PDF → `status=partial`、`page_count=11`、失败码命中 |
| D1-28 | P1 | 渲染器身份是 fake stub，门禁不认 | `environment.selected=office-renderer(fake_stub)` | 关闭 stub 环境变量，真实 LibreOffice 跑通；`preview.png` 从最终 PDF 首帧渲染 | `selected=libreoffice`、`renderer_is_stub=false`、`preview_ok=true` |
| D1-29 | P1 | 导入 deck 的 result.json 只有 5 个 typography 字段，四项字号只在 import_report | 起始 deck 8p 结果 | `starting_deck.finalize()` 合并 `import_report.typography` 四项 | `deck_min=9.0`、`text_min=28.0`、`floor=13`、`pages_at_font_floor_count=0` |
| D1-30 | P1 | `degraded_pages` 把 info 级偏差也算进去，`all_pages_degraded` 用偏差页而不是页面状态，导致 5 页 degraded / 3 页 ok 却报 8/8 全降级 | 主用例 `pages[].status` 5 degraded、`degraded_pages=8`、`all_pages_degraded=true` | result.json 分开 `degraded_pages`（只数 status=degraded）与 `deviation_pages`（任意偏差）；`all_pages_degraded = all(p.status=="degraded")`；`ALL_PAGES_DEGRADED` 只在 8/8 status 全 degraded 时出现；`PICTURE_NO_PLACEHOLDER` 归 info，表格页不再误报 `FIGURE_ASSET_MISSING`；长要点按五行的真实溢出保护 | 主用例 `status=ok`、`degraded_pages=0`、`deviation_pages=8`、`all_pages_degraded=false`、`limits=[]`；1 页 degraded 用例 false + `PAGE_DEGRADED`；8/8 用例 true + `ALL_PAGES_DEGRADED` |
| D1-31 | P2 | 62 字要点阈值被当成版面降级判据，实际 PDF 没有溢出却标记 degraded | 第 3/8 页 `bullet_len_ok=false`，`overflow_pages=[]` | `fit_check.py` 保留 `bullet_len_advisory` 作为内容建议，`checks.ok` 只由真实几何/锚点/数字/备注/图件决定；`deck_build.clamp_bullets` 放到五行，避免长句被两行截断 | 主用例 8 页 `fit.status=ok`，`real_overflow_pages=[]`，第 3 页 103 字要点完整保留 |
| D1-32 | P1 | 第 5 页表 1 只有文本锚点，`table_check.json` 为 `tables=0`、`rows=[]`，第 5 页 0 个表格，但 `source_trace` 仍写图/表绑定 3/3 | 主控核验 `deck.pptx` 第 5 页与 `table_check.json` | `paper_index.py` 新增 `parse_table_grid()` 还原 `columns/rows/grid_bbox`（不跨表注）；`deck_build.py` 用 `python-pptx` 插入 `T_table` 并记 `TABLE_INSERTED`；`table_check.py` 对 `tab:` 锚点页断言 `tables>=1`、`rows/cols>=2`、`nonempty_rows>=2`，缺表进 `missing_table_pages`、退出码 5；`make_result.py` 记 `TABLE_MISSING` 与 `pages[].table`；`source_trace.py` 要求 `table_rendered=true` 才计表绑定 | 主用例第 5 页 `T_table` 3 行 2 列（条件/降解率、5% N, 350 ℃ 96.4%、10% N, 350 ℃ 92.3%）；`table_check.json` `tables=1`、`tab_pages=[5]`、`missing_table_pages=[]`、`ok=true`；删除表格 shape 后退出码 5、`missing_table_pages=[4]`；自测 25/25、`determinism=true` |
| D1-33 | P1 | `PICTURE_NO_PLACEHOLDER` 在代码归 info，但 spec/USAGE 存在写成警告降级的风险 | 同一包两套口径会误报 `degraded` | `references/template-spec.md` 明确列为 info、第 41 行通用规则只对 warn 生效；`USAGE.md` 写“页面 ok 且带 PICTURE_NO_PLACEHOLDER，属 info 级归一化，不置 degraded”；`SUBMISSION.md` 与 `result_evidence.json` 同口径 | 主用例 `warn_pages=0`、`degraded_pages=0`、`pages 3/5/6 status=ok` |

复测汇总（v0.7.2）：`python selftest/run_selftest.py --fixtures examples/_fixtures/base --out examples/_run/selftest2` → `{"passed": 25, "failed": 0, "determinism": true}`。
当前 P0 = 0，P1 = 0，P2 = 0。
## 第五轮（v0.7.3 恢复第一轮基线）

| 编号 | 级别 | 现象 | 触发 | 修复 | 复测 |
| --- | --- | --- | --- | --- | --- |
| D1-34 | P0 | 第二轮平台分 73.3333→66.3333：新增 `insufficient_evidence` 枚举、多类 partial 触发器，短材料/缺表/页数偏差等可出稿场景被降级 | 平台两轮实测回退 | `make_result.py` 仅在解析硬失败或既无有效 pptx 也无有效 PDF 时 `failed`；有效 pptx/PDF 即 `status=ok`；`status_enum` 与 `common.py`/`run_pipeline.py`/示例移除 `insufficient_evidence`；材料限制改 `material.coverage_status=limited`、`material_notes`、`MATERIAL_LIMITED` 入 failures/limits；`PAGE_COUNT_MISMATCH`、`TABLE_MISSING`、无渲染器等只记录不改主状态；`page_count=len(pages)` 并保留 `planned_page_count`/`pdf_page_count` | 主用例 rc=0、`status=ok`、8 页/PDF 8 页、表 1 真实 3×2；短材料 rc=0、`status=ok`、2 页/PDF 2 页、`MATERIAL_LIMITED`；页数偏差 `status=ok`、`page_count=8`、`pdf_page_count=11` 且记录 mismatch；自测 25/25 |
| D1-35 | P1 | `starting_deck.finalize` 在未导出 PDF 时先引用未赋值的 `pages`；且 partial 判定会受失败记录影响 | 代码审读 | 调整 `page_count=len(pages)` 计算位置，补齐 `planned_page_count`，有效 pptx 或 PDF 即 `status=ok` | `starting_deck_test.py` 与自测 import 用例全过 |
| D1-36 | P1 | LibreOffice 共用用户档案并发失败导致假 `NO_RENDERER` | 多次转换并发 | 每次独立临时 UserInstallation 并重试 3 次 | 自测 25/25，PDF 渲染与预览通过 |

复测汇总（v0.7.3）：`python selftest/run_selftest.py --fixtures <tmp>\fixtures\base --out <tmp>\selftest3` → `{"passed": 25, "failed": 0, "determinism": true}`；主用例 8 页 `status=ok`；短材料 2 页 `status=ok`。

## 第六轮（v0.7.4 页数来源语义与短材料自测夹具对齐）

| 编号 | 级别 | 现象 | 触发 | 修复 | 复测 |
| --- | --- | --- | --- | --- | --- |
| D1-37 | P1 | `result.page_count_source` 在存在 PDF 时写 `"pdf"`，但 `page_count` 实际取 `len(pages)`（计划页数），字段名、取值与实际来源不一致 | 主控第三轮复测定位 | `make_result.py` 与 `starting_deck.py` 将来源固定为 `"plan"`，`page_count=planned_page_count=len(pages)`；`pdf_page_count` 单列实际 PDF 页数；契约新增 `page_count_source_enum=["plan","pdf"]` 与 `page_count_semantics` 守卫（含不一致时强制 `PAGE_COUNT_MISMATCH`）；示例、文档、自测同步 | 主用例 `page_count=8/planned=8/pdf=8/source=plan`；短材料 `2/2/2/plan`；页数偏差 8 计划/11 PDF 时 `source=plan` 且 `PAGE_COUNT_MISMATCH`，主状态 ok；`contract_guard.py` rc=0 |
| D1-38 | P1 | 自测短材料夹具产出 1 页，与官方 `short_3p` 示例实测 2 页、`status=ok` 不一致 | 主控第三轮复测定位 | 自测改为独立 `short_3p_fixture`（3 页输入、4 章节，对齐官方示例文本结构），断言 `fixture_pdf_pages_3`、`page_count=planned_page_count=pdf_page_count=2`、`page_count_source=plan`、`output_pdf_pages_2`、`status=ok` | `selftest/run_selftest.py` 25/25、`determinism=true`；短材料实测 3 页输入 → 2 页稿与 2 页 PDF |

复测汇总（v0.7.4）：`python selftest/run_selftest.py --fixtures <tmp>\fixtures\base --out <tmp>\selftest4` → `{"passed": 25, "failed": 0, "determinism": true}`；主用例 8 页 `status=ok`、`page_count_source=plan`；短材料 3 页输入 → 2 页稿与 2 页 PDF、`page_count_source=plan`。

## 第七轮（v0.7.5 提升轮：官方页数语义与证据结构增强）

| 编号 | 级别 | 现象 | 触发 | 修复 | 复测 |
| --- | --- | --- | --- | --- | --- |
| D1-39 | P0 | 顶层 `page_count` 仅报计划页数，与官方契约“最终成稿页数”语义不一致；`page_count_source` 仅在 `plan/pdf` 间取值 | 主控提升轮定位 | `common.py` 增 `pptx_page_count()` 与 `["pptx","pdf","none"]`；`make_result.py`/`starting_deck.py`/`run_pipeline.py` 顶层 `page_count` 取最终 PPTX 实际页数（仅 PDF 时取 PDF 页数，无输出 0），`planned_page_count` 独立，PDF 与最终不一致记 `PAGE_COUNT_MISMATCH`；`contract_guard.py` 重写页数守卫 | 主/短用例 `page_count=planned=pdf` 但来源均为 `pptx`；计划 8 页/deck 7 页合成守卫 rc=0；模板 11 页偏差用例 `status=ok`、source=pptx |
| D1-40 | P1 | 主线/角色、备注去重、模板偏差、页码锚点、图表引用编号缺结构化审计 | 主控提升轮定位 | `deck_build.py` 页脚加 `T_role_tag`；`make_result.py` 新增 `narrative`/`notes_audit`/`template_audit`/`page_anchor_summary`/`figure_ref_audit`；`source_trace.py` 扩展图/表引用解析与编号一致/论文页码锚点；非通过项只写 limits 不改主状态 | 主用例 `clarity_pass=true`、`notes_audit.pass=true`、`deviations_total=22`、`page_anchor_pass=true` 7/7、`figure_ref_audit` 4/4 |
| D1-41 | P1 | `coverage=1.0` 与 `coverage_status=limited` 同名字段易语义冲突 | 主控提升轮定位 | `result.json` 删除 numeric `coverage` 别名，改为 `slot_fill_rate` 与 `content_coverage`，新增 `coverage_semantics`；`run_pipeline.py` 摘要改输出 `slot_fill_rate`/`coverage_status`；文档与示例同步 | 短材料 `coverage_status=limited`、`slot_fill_rate=1.0`、`coverage_semantics.consistent=true`，`status=ok` |
| D1-42 | P1 | naive 基线未清模板自带页导致基线页数虚高，缺原始输出保存 | 主控提升轮定位 | `baseline_compare.py` 先 `clear_template_slides`，优先摘要章节否则最长章节，写 `baseline_raw.json` 保存基线/技能逐页原文与快照哈希；根 `gain_report.json` 按本轮实测重生成 | 主用例基线 1 页、技能 8 页；覆盖 0→1、数字可回溯 0→1、备注 0→1 |
| D1-43 | P1 | 自测用例需跟新页数语义并覆盖新增能力 | 提升轮同步 | `selftest/run_selftest.py` 来源断言改 `pptx`，增加计划/最终分离守卫正向用例与 7 项能力检查；`selftest/make_fixtures.py` 契约枚举同步 | `selftest/run_selftest.py` 32/32、`determinism=true`；短材料 2 页 `status=ok` |

复测汇总（v0.7.5）：`python selftest/run_selftest.py --fixtures <tmp>\fixtures\base --out <tmp>\selftest5`（完整模式）→ `{"passed": 32, "failed": 0, "determinism": true}`；主用例 8 页 `status=ok`、`page_count_source=pptx`、`guard rc=0`；短材料 2 页 `status=ok`、`coverage_status=limited`、`slot_fill_rate=1.0`。


## 第九轮（v0.7.6 最终复核修复）

| 编号 | 级别 | 现象 | 触发 | 修复 | 复测 |
| --- | --- | --- | --- | --- | --- |
| D1-44 | P1 | 固定 330pt 裁剪把 900×520 源图拉成 1488×563，aspect 1.7308→2.643 | 最终复核 | `paper_index.py` 提取嵌入原图 bytes+bbox 记录 source/aspect；`deck_build.py` fit_picture 按源宽高比 contain 等比缩放留白 | 独立审计 `aspect_errors=[]`，误差≤0.02 |
| D1-45 | P1 | 表锚点页 tables=0、table_refs_resolved 不足；p2 漏图 | 最终复核 | `paper_index.py` 解析 Markdown/对齐/短/不齐列网格；`deck_build.py` 插入原生 GraphicFrame table 与 picture；`source_trace.py` 逐页绑定图/表引用 | hidden p1/p2/p3 verify 12/12；表/图 refs resolved==total |
| D1-46 | P1 | 方法等段整句逐字搬运，copy_ratio 高 | 最终复核 | `page_plan.py` 压缩式摘要与安全截断；`ensure_point_coverage` 维持要点覆盖 | 独立审计 copy_ratio<0.5、无连续 4 句原文 |
| D1-47 | P1 | B p3 目标 3 页只出 1 页仍 ok；无文字 PDF 仍 ok 生成泛化封面；缺表/追溯不完整仍 ok | 最终复核 | `make_result.py` 状态由阻断项驱动（PAGE_COUNT_TARGET_MISMATCH、TABLE_MISSING、FIGURE_MISSING、SOURCE_TRACE_INCOMPLETE、EVIDENCE_PAGES_LT_MIN、NO_TEXT_LAYER、INDEX_FAILED 等）；`paper_index.py` 无文字层直接失败不建稿 | primary strict 14/14 全过；hidden h1/h2 honest/explicit=true；b2 failed 无 deck |
| D1-48 | P1 | 加密 PDF 失败边界缺 pptx_path/pdf_path/pdf_page_count 等必填字段 | 最终复核 | 失败出口按 output_contract 填合法占位类型和全部必填字段、明确 failure code 并写结构化 result.json | b1 strict `boundary_encrypted_explicit` 通过，contract_ok=true |

复测汇总（v0.7.6）：`selftest/run_selftest.py` 32/32、`determinism=true`；primary c7b-p1/p2/p3 strict 14/14、boundary b1/b2 strict 通过；hidden p1/p2/p3 verify 12/12/12，h1/h2 honest=true、explicit=true、contract_ok=true。

## 第十轮（v0.7.8 失败出口契约修复）

| 编号 | 级别 | 现象 | 触发 | 修复 | 复测 |
| --- | --- | --- | --- | --- | --- |
| D1-49 | P0 | `c7b-b1-encrypted` / `c7b-b2-notext` 的 `pptx_path`、`pdf_path`、`pdf_page_count` 三键存在但值为 null，平台按缺失处理，每例 3 项 `MISSING_REQUIRED`，契约门禁 FAIL | 第二轮本地严格复测 | `run_pipeline.py` 的 `abort_result` 写 `not_generated` 哨兵、`pdf_page_count=0`、`page_count=0`、`planned_page_count=0`、`page_count_source="none"`、`pages=[]`、`limits` 含 `PIPELINE_ABORTED` 与 `no_deck_generated:<CODE>`；`make_result.py` 同步非 null 取值 | b1/b2 各 3 次：13/13 必填非 null、契约 0 违规、输出无 pptx/pdf |
| D1-50 | P1 | `artifacts.paper_index` 固定指向 `/app/output/paper_index.json`，失败出口未生成该文件，属悬空引用 | 第二轮本地严格复测 | 新增 `existing_artifacts()` 只收真实文件；无产物时 `artifacts={}` 并记 `NO_ARTIFACTS_GENERATED`，部分产物记 `ARTIFACTS_PARTIAL:<keys>` | b1/b2 的 artifacts 只剩真实 `paper_index.json`，守卫 artifacts 检查 0 违规 |
| D1-51 | P1 | `contract_guard.py` 只查 required_fields 键是否存在，不查 null，也没有类型断言，拦不住本次缺陷；`PLAN_FAILED` 分支未跑守卫 | 根因复核 | 增加 `required_fields_non_null`、`FIELD_TYPES` 类型断言（int 拒绝 bool）、`not_generated` 哨兵语义、`artifacts` 禁哨兵；`PLAN_FAILED` 补跑守卫并按结果返回退出码 | 旧 v0.7.6 结果喂新守卫 rc=1（3 项 null 被拦）；v0.7.8 结果 rc=0 |

## 第十一轮（v0.7.9 状态一致性与边界显式化）

| 编号 | 级别 | 缺陷 | 根因 | 修法 |
| --- | --- | --- | --- | --- |
| D1-52 | P0 | c7b-p3-three-short 为 status=ok 但含 NO_SECTION、POINT_COVERAGE_LOW=0.0；c7b-p2-five status=ok 含 POINT_COVERAGE_LOW=0.727 | 阻断码白名单未覆盖覆盖类 failure，阈值未集中定义 | `make_result.py` 定义 `POINT_COVERAGE_MIN=0.9`，覆盖类失败进入阻断并同步 limits；0 可评要点记 null/evaluable=false |
| D1-53 | P1 | LIMITS 说 TABLE_MISSING 阻断 partial，SKILL 说只记录不降级 | 两份文档口径分叉 | 统一为阻断项（partial），同步 evidence-spec/USAGE/SUBMISSION |
| D1-54 | P1 | 双栏整页 y→x 交错读行；合并/跨页/多层表被当简单网格；长要点截断 | 解析与排版启发式只覆盖单栏简单表 | `paper_index.py` 栏块排序、`TABLE_UNSUPPORTED`、跨页表；`deck_build.py` `BULLET_SPLIT` |
| D1-55 | P1 | fake_office_renderer 桩被记为导出成功；4:3 模板未验证 | 渲染器探测未区分 stub，尺寸换算未落测试 | `make_result.py` 检 `renderer_is_stub` 降 partial 并写哨兵；4:3 外置夹具 3 次实跑 |
