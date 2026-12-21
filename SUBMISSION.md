# 提交说明

提交包版号：v0.7.11

包体：50 个文本文件；包内未压缩总字节以包根 `compliance_check.py` 实测为准。根目录 `gain_report.json` 为 naive 摘要贴页基线 vs 技能路径的对照，显式标 `arm=non-agent`、`real_agent_arm=false`、`measured_gain=0.0`，不把脚本基线写成 Agent 臂。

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

三例确定性对照（同一篇材料、同一模板、同一页数上限；基线是“摘要贴页/最长章节原文直接堆页”的 naive 路径，先清空模板自带页，原始逐页文本与快照哈希见工作目录 `baseline_raw.json`；不是同一 LLM 提示词开关）：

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

稳健性（v0.7.11 真实运行：核心 `selftest/run_selftest.py --section core --workers 4` 输出 `passed=32, failed=0, determinism=true`，实测 227 秒；边界 `--section boundary --workers 4` 输出 `passed=8, failed=0, determinism=true`，8 类夹具各 3 次，实测 130 秒；独立断言 `selftest/independent_assertions.py` 不 import 生成器，输出 19/19 项 PASS/FAIL 与 `independent_assertions.json`，实测 27.91 秒）：

- 实验型/综述型/理论型论文各跑三次，页数 8/7/7，结构快照一致。
- 加密 PDF：`status=failed`、`PDF_ENCRYPTED`，0 页，不产出假 PPT。
- 模板无正文占位符：8 页照常交付，第 2–8 页共 7 页走文本替代并记 `BODY_PLACEHOLDER_MISSING`，第 1 页封面仍用模板副标题。
- 模板字体不存在：导出件记录实际替换字体，未崩版。
- 页数上限 4：`page_count=4`，未超限。
- 3 页短材料：`MATERIAL_LIMITED` 写入 failures/limits，2 页稿照常交付、`status=ok`；自测独立短材料夹具对齐官方 `short_3p`，3 页输入产出 2 页稿与 2 页 PDF，`page_count_source="pptx"`，不再出现自测 1 页与官方 2 页的错配。
- 页数语义：顶层 `page_count` = 最终成稿实际页数（PPTX 实际页数；仅 PDF 时取 PDF 页数；无输出为 0），`page_count_source ∈ {"pptx","pdf","none"}`；`planned_page_count` 单列计划页数，`pdf_page_count` 单列 PDF 实际页数。计划与最终不一致记 `PAGE_COUNT_PLAN_VARIANCE`，最终成稿与 PDF 不一致记 `PAGE_COUNT_MISMATCH`；自测包含“计划 8 页、实际 deck 7 页、source=pptx”的契约正向用例。
- 状态阈值：`POINT_COVERAGE_MIN=0.9`；`NO_SECTION`、`POINT_COVERAGE_LOW`、`TABLE_MISSING`、`TABLE_UNSUPPORTED`、`RENDERER_STUB_UNVERIFIED` 为阻断项，有效稿存在时降为 `partial` 并同步 failures/limits；页数偏差（`PAGE_COUNT_MISMATCH`/`PAGE_COUNT_PLAN_VARIANCE`）与材料有限（`MATERIAL_LIMITED`）仍只记录不降级。
- 表格正/负向：模板 11 页用例第 4 页生成 5 行 4 列真实表格；把该表格 shape 删除后重跑 `table_check.py`，退出码 5、`tables=0`、`missing_table_pages=[4]`（负向与正向断言都在自测第 9 项 `page_count:template_11p` 内，不新增文件、不新增 check 项）。
- P2 收尾：`p1-six` 封面标题去除末尾悬空逗号且可回溯，封面主标题/副标题 PPTX 间距 18.0pt、PDF 间距约 48.7pt；短材料页 2 重复句归一化去重；`p2_regression` 运行期夹具纳入 core/独立断言检查且不增加包内文件。
- 边界 8 类各 3 次（每次在独立 `--out` 目录，逐页记录 coverage/图片比例/溢出/PDF 页数到 `boundary_report.json`）：4:3 论文→deck（`slide_size=[720,540]`、6/6 页、含 `fig:1`/`tab:1`/`eq:1` 锚点、无溢出）、英文论文（6/6 页、PDF 汉字 0）、双栏栏块顺序（3/3 页、marker 严格 `LEFTCOL_START < LEFTCOL_END < RIGHTCOL_START < RIGHTCOL_END`）、合并/跨页/多层表（`status=partial`、恰 3 个 `TABLE_UNSUPPORTED`、原生表格数 0 无伪表）、超长要点（`BULLET_SPLIT`，保留 `0.63`/`12.450` 等小数 token，无 `BULLET_CLAMPED` 截断）；三组表格负例（表注跨页、纯图片表格、正文引用不存在表号）分别产生 `TABLE_UNSUPPORTED`、`TABLE_UNSUPPORTED`、`TABLE_REF_UNRESOLVED` 与预期失败码，不静默 `ok`。
- 独立断言 `selftest/independent_assertions.py` 覆盖 evidence_map 覆盖率、数字/图号一致性、备注不抄正文，并校验 4:3、英文、长要点边界契约；只读当前运行目录产物与 pptx/pdf，不 import `scripts/` 任何生成器模块，19/19 通过（27.91 秒），原始输出写入 `--out` 目录 `independent_assertions.json`；当前版本证据索引与关键文件 SHA256 记录在 `examples/result_evidence.json`，不依赖包外旧 evidence 目录。

未验证的部分也写清楚：不规则多栏/跨栏浮动图仍需人工目检、扫描件图注可能提不出图、位图公式不做 LaTeX 识别。双栏按栏块排序、4:3 模板、合并/跨页/多层表 `TABLE_UNSUPPORTED`、超长要点 `BULLET_SPLIT` 与公式位图锚点均已由包内 `run_selftest.py --section boundary` 在当前运行目录各跑 3 次验证；真实同模型同权限双 Agent 增益臂仍未验证。
这些都在 `LIMITS.md` 里，不用"应该能讲清"来凑。