# 交付说明

交付包版本：v0.7.16

包体：50 个文本文件；包内未压缩总字节以包根 `compliance_check.py` 实测为准。根目录 `gain_report.json` 为 naive 摘要贴页基线 vs 技能路径的本地脚本对照，`measured_gain=0.0`，不把脚本基线写成其它运行方式的对照。

## 好任务

论文转 PPT 是研究生每周都在做、每次都在错的事：错在三处——把连续叙述按段落切成页，页与页之间没有主线；
页面上的数字靠手抄，抄错、取整、换单位；模板给了不用，交付的稿子在别人机器上字体一换就塌。
"能生成几页幻灯片"不是难点，"每页都能回指论文、打开就能放映、别人能复跑出同一版式"才是。

## 好作品

`paper-to-ppt` 把这件事拆成可检验的四段：证据索引 → 页序规划 → 模板建稿 → 导出核对。

- 每个图、表、公式、章节都是带页码的锚点，页面主张必须绑定锚点，绑定不上不允许上台。
- 页面数字必须逐字符出现在锚点原文里（单位随数字比较），找不到就降级并在 `fit_report.json` 列出未匹配键。
- 模板只读：只写占位符，缺占位符时按同一套边距新排，每次偏离记进 `deviations.json`（info/warn 分级）。
- 建稿后立刻生成结构快照，可逐页 diff；三次运行快照哈希一致。
- 交付 `result.json` 由 `contract_guard.py` 用退出码把关，不靠人看日志。

## 好效果

三例确定性对照（同一篇材料、同一模板、同一页数上限；基线是“摘要贴页/最长章节原文直接堆页”的 naive 路径，先清空模板自带页，原始逐页文本与快照哈希见工作目录 `baseline_raw.json`；仅作本地脚本基线对照）：

| 指标（n=3 均值） | 不加载技能 | 加载技能 |
|---|---|---|
| 页级证据覆盖率 | 0.0 | 1.0 |
| 数字可回溯率 | 0.0 | 1.0 |
| 备注有效率 | 0.0 | 1.0 |
| 平均每页字数 | 209.7 | 106.9 |
| 文本框溢出率 | 0.0 | 0.0 |
| 基线/技能页数 | 1.0 | 7.7 |

根目录 `gain_report.json` 记录本轮三例实测均值、逐例基线/技能 pptx 与 summary 哈希；每次 `baseline_compare.py` 在工作目录生成 `baseline.pptx`、`baseline_raw.json`（基线与技能逐页原文、快照哈希、meta），不再引用旧模板页导致的虚高基线页数。

A 主用例为自建 10 页长文（不是公开文献）：论文 10 页、9 章、2 图 1 表；输出 8 页，`status=ok`，`page_count=8`、`planned_page_count=8`、`pdf_page_count=8`、`page_count_source="pptx"`、`template_slides_removed=11`、`preview_ok=true`、`degraded_pages=0`、`deviation_pages=8`、`warn_pages=0`、`all_pages_degraded=false`、`limits=[]`。叙事与审计字段：`narrative.clarity_pass=true`、`notes_audit.pass=true`、`template_audit.deviations_total=22`、`page_anchor_summary.page_anchor_pass=true`（7/7 内容页）、`figure_ref_audit` 4/4（图 2、表 2，`numbering_ok=true`）。`pages[].status` 均为 `ok`。模板版式仍在：`template_layout_pages=8`、`template_placeholder_pages=8`、`template_textbox_only_pages=0`。第 5 页表 1 为真实 `python-pptx` 表格（形状 `T_table`，3 行 2 列：条件/降解率，`5% N, 350 ℃ → 96.4%`，`10% N, 350 ℃ → 92.3%`）；`table_check.json` 记 `tables=1`、`rows=3`、`cols=2`、`nonempty_rows=3`、`tab_pages=[5]`、`missing_table_pages=[]`、`ok=true`，`result.json` 第 5 页 `table={tables:1, rows:3, cols:2}`。

短材料为自建 3 页材料：`status=ok`、`material.coverage_status=limited`、`page_count=2`、`planned_page_count=2`、`pdf_page_count=2`、`page_count_source="pptx"`、`preview_ok=true`、`evidence.evidence_page_coverage=0.0`、`material.evidence_pages=0`、`material.min_evidence_pages=3`、`material.text_chars=64`、`material.usable_sections=1`、`material.material_notes=["USABLE_SECTIONS_LT_2","TEXT_VOLUME_LT_800","EVIDENCE_PAGES_0_LT_MIN_3"]`；`failures` 含 `MATERIAL_LIMITED`，`limits` 含无图表提示与 `MATERIAL_LIMITED:USABLE_SECTIONS_LT_2,TEXT_VOLUME_LT_800,EVIDENCE_PAGES_0_LT_MIN_3`；`coverage_semantics` 显示 `slot_fill_rate=1.0` 与 `coverage_status=limited` 分名分义且一致。2 页稿与 PDF 照常交付，材料限制只作诊断记录，不改主状态。

稳健性（v0.7.15 本地运行：核心 `selftest/run_selftest.py --section core --workers 4` 输出 `passed=47, failed=0, determinism=true`；边界 `--section boundary --workers 4` 输出 `passed=8, failed=0, determinism=true`，8 类夹具各 3 次；独立断言 `selftest/independent_assertions.py` 不 import 生成器，输出逐项 PASS/FAIL 与 `independent_assertions.json`，实测耗时见证据日志）：

## 五、v0.7.16 新增回归

- 显式入口容错：`run_pipeline.py`/`paper_index.py` 等 `--case` 入口统一经 `common.load_case_checked` 校验；路径不存在/不可读/目录返回 rc=2 与完整 13 项非空 `result.json`（`CASE_NOT_FOUND`），损坏 JSON 返回 rc=2 结构化失败（`INPUT_INVALID`，detail 含解析错误），stdout 仅简洁 JSON、stderr 无裸 Traceback；缺省未给 `--case` 的原有行为保持。
- 无渲染器复合表：文本可用但网格不可还原（缺格/多层表头等）时降级为 `kind="table"`、`table_mode="text_unavailable"`、`asset_status="unavailable_no_renderer"`，保留题注/来源页/上下文与 `unsupported_reasons`，limits 写 `TABLE_TEXT_UNAVAILABLE`（非阻断），无图识别时写 `FIGURES_UNAVAILABLE_NO_RENDERER`；普通场景 `status=ok`、无 `TABLE_MISSING`/`BLOCKING:TABLE_MISSING`；有渲染器仍优先 `image_crop`，不伪造图片。
- 回归：`v0716_regressions_check` 新增 3 项（truthy-but-empty grid 无渲染器输出 `kind=table`/`table_mode=text_unavailable`/`asset_status=unavailable_no_renderer`、rows/columns 为空、题注/来源页/上下文保留、`unsupported_reasons=["COMPLEX_TABLE_GRID_UNRELIABLE"]` 且诊断字段含三项细分网格原因、limits 含 `TABLE_TEXT_UNAVAILABLE`/`TABLE_TEXT_UNAVAILABLE:tab:1`/`FIGURES_UNAVAILABLE_NO_RENDERER`、无 `TABLE_MISSING`；同一复合表有渲染器仍 `image_crop` 且资产存在；简单表保持 `native_text` 不被误判）；全量自测 58/58（core 50 + boundary 8，8 类边界各 3 次）、独立断言 19/19、既有 `v0713`/`v0714`/`v0715`（显式缺失/坏 JSON、无渲染器复合表、可裁剪 image_crop、纯文本不伪表）回归与三组案例不回退。

- 实验型/综述型/理论型论文各跑三次，页数 8/7/7，结构快照一致。
- 加密 PDF：`status=failed`、`PDF_ENCRYPTED`，0 页，不产出假 PPT。
- 模板无正文占位符：8 页照常交付，第 2–8 页共 7 页走文本替代并记 `BODY_PLACEHOLDER_MISSING`，第 1 页封面仍用模板副标题。
- 模板字体不存在：导出件记录实际替换字体，未崩版。
- 页数上限 4：`page_count=4`，未超限。
- 3 页短材料：`MATERIAL_LIMITED` 写入 failures/limits，2 页稿照常交付、`status=ok`；自测独立短材料夹具对齐既有 `short_3p` 示例结构，3 页输入产出 2 页稿与 2 页 PDF，`page_count_source="pptx"`，不出现自测与示例页数错配。
- 页数语义：顶层 `page_count` = 最终成稿实际页数（PPTX 实际页数；仅 PDF 时取 PDF 页数；无输出为 0），`page_count_source ∈ {"pptx","pdf","none"}`；`planned_page_count` 单列计划页数，`pdf_page_count` 单列 PDF 实际页数。目标页数或实际成稿与计划不符记 `PAGE_COUNT_TARGET_MISMATCH`/`PAGE_COUNT_PLAN_VARIANCE`（交付阻断），最终成稿与 PDF 实际页数不一致记 `PAGE_COUNT_MISMATCH`（导出验证告警）；自测包含“计划 8 页、实际 deck 7 页、source=pptx”的契约正向用例。
- 状态语义（v0.7.13）：`status_detail` 分列 `delivery_status`/`audit_status`/`verification_status`。有效 `deck.pptx` 存在且无真实交付硬缺陷时 `status=ok`；`TABLE_REF_UNRESOLVED`、`SOURCE_TRACE_INCOMPLETE`、`NUMBER_UNTRACEABLE`、`POINT_COVERAGE_LOW`、PDF 实际页数偏差、材料有限等辅助审计写入 `warnings`/`audit_failures`，不自动降级。解析致命失败（`CASE_NOT_FOUND`/`NO_TEXT_LAYER`/`PDF_ENCRYPTED`/`PDF_LIB_MISSING`/`INDEX_FAILED`/`PLAN_FAILED`）统一进程退出码 2 且 `result.status=failed`；外部 PDF 工具先探测再调用，全部文本后端缺失记 `PDF_LIB_MISSING` 不伪装 `INDEX_FAILED`。复杂表已转为 `image_crop` 证据页或 `text_unavailable` 题注，不再作为阻断；仅真实缺少必需图表（`TABLE_MISSING`/`FIGURE_MISSING`）、真实溢出、`NO_SECTION`、页数不符合明确目标或计划、`NOTES_SOURCE_MISMATCH`、契约要求原生表未满足（`NATIVE_TABLE_REQUIRED_UNMET`）或契约要求 PDF 且转换器可用但失败为阻断项，有效稿降 `partial`；无有效产物或硬输入失败为 `failed`。无真实渲染器/桩渲染时保持 `status=ok`，`pdf_path="not_generated"`、`pdf_page_count=0`、`export_unverified=true`、`verification_limited` 如实记录。
- 表格正/负向：模板 11 页用例第 4 页生成 5 行 4 列真实表格；把该表格 shape 删除后重跑 `table_check.py`，退出码 5、`tables=0`、`missing_table_pages=[4]`（负向与正向断言都在自测第 9 项 `page_count:template_11p` 内，不新增文件、不新增 check 项）。
- 封面与短材料收尾：自建 6 页主案例封面标题去除末尾悬空逗号且可回溯，封面主标题/副标题 PPTX 间距 18.0pt、PDF 间距约 48.7pt；短材料页 2 重复句归一化去重；`p2_regression` 运行期夹具纳入 core/独立断言检查且不增加包内文件。
- 状态回归：仅辅助 trace/数字审计失败时有效 deck 为 `status=ok` + `warnings`/`audit_failures`；无真实渲染器时 `status=ok` 且 PDF 字段诚实（`not_generated`/`0`/`export_unverified=true`）；缺必需表、真实溢出、目标页数失配为 `partial`；损坏或缺失 deck 为 `failed`。
- 边界 8 类各 3 次（每次在独立 `--out` 目录，逐页记录 coverage/图片比例/溢出/PDF 页数到 `boundary_report.json`）：4:3 论文→deck（`slide_size=[720,540]`、6/6 页、含 `fig:1`/`tab:1`/`eq:1` 锚点、无溢出）、英文论文（6/6 页、PDF 汉字 0）、双栏栏块顺序（3/3 页、marker 严格 `LEFTCOL_START < LEFTCOL_END < RIGHTCOL_START < RIGHTCOL_END`）、合并/跨页/多层表（`status=ok`、3 表均 `table_mode=image_crop`、`assets/table_<n>.png` 存在且 sha256 与页面图片一致、`limits TABLE_CROP_AS_IMAGE`、原生表格数 0 无伪表）、超长要点（`BULLET_SPLIT`，保留 `0.63`/`12.450` 等小数 token，无 `BULLET_CLAMPED` 截断）；三组表格负例（表注跨页、纯图片表格、正文引用不存在表号）中前两组按 `image_crop` 裁图并记 `TABLE_CROP_AS_IMAGE`，不存在表号引用记 `TABLE_REF_UNRESOLVED` 辅助告警，不静默丢弃。
- 独立断言 `selftest/independent_assertions.py` 覆盖 evidence_map 覆盖率、数字/图号一致性、备注不抄正文，并校验 4:3、英文、长要点边界契约；只读当前运行目录产物与 pptx/pdf，不 import `scripts/` 任何生成器模块，原始输出写入 `--out` 目录 `independent_assertions.json`；当前版本证据索引与关键文件 SHA256 记录在 `examples/result_evidence.json`。

未验证的部分也写清楚：不规则多栏/跨栏浮动图仍需人工目检、扫描件图注可能提不出图、位图公式不做 LaTeX 识别。双栏按栏块排序、4:3 模板、合并/跨页/多层表 `image_crop` 裁剪、超长要点 `BULLET_SPLIT` 与公式位图锚点均已由包内 `run_selftest.py --section boundary` 在当前运行目录各跑 3 次验证；PDF 无渲染器路径与输入别名/默认入口/CLI 后端回归亦在包内 selftest 覆盖。
这些都在 `LIMITS.md` 里，不用"应该能讲清"来凑。