# paper-to-ppt

把学术论文 PDF 转成**可放映、可编辑、可回溯**的学术汇报稿。输入一篇论文和一个模板，
输出 pptx + PDF + 页级证据映射 + 结构快照，每页都能回指论文的图、表、章节与页码。

包体：v0.7.11，50 个文本文件；包内未压缩总字节以包根 `compliance_check.py` 实测为准。根目录 `gain_report.json` 为 naive 摘要贴页基线 vs 技能路径的对照（含原始逐页文本/快照与指标），显式标 `arm=non-agent`、`real_agent_arm=false`。

## 目录结构

```
SKILL.md                 技能入口（适用场景/输入/步骤/输出/降级/自查）
scripts/
  run_pipeline.py        一键流水线（平台入口）
  paper_index.py         解析论文，建证据索引（章节树、图表注、公式号、页码锚点、图件）
  page_plan.py           页数预算 + 页序规划 + 证据映射 + 备注三段式
  deck_build.py          套模板建稿、结构快照、偏差记录
  pdf_export.py          导出 PDF 并核对页数/字体/图片计数
  fit_check.py           溢出、数字可回溯、备注去重、图注在位
  table_check.py         真实表格行高溢出、带 tab: 锚点页缺表断言（rows/cols/nonempty_rows）
  make_result.py         按 output_contract 组装 result.json
  contract_guard.py      契约守卫（缺字段非零退出）
  baseline_compare.py    naive 基线 vs 技能路径，输出 gain_report.json
  compliance_check.py    文件数/体积/二进制/符号链接/凭证/frontmatter 六项扫描
  common.py              文本、数字、字体度量、契约公共函数
references/              模板要求、页级大纲模板、证据与数据结构规范
examples/                示例配置与真实运行记录
gain_report.json         根目录增益报告：naive 贴页基线 vs 技能同输入对照（含基线原始逐页文本与指标）
selftest/                三个模拟论文 + 四个破坏性案例 + 自测脚本
```

## 快速开始

```bash
python scripts/run_pipeline.py --case examples/case_experimental.json --work work
python scripts/contract_guard.py --case examples/case_experimental.json --result work/result.json --index work/paper_index.json
```

依赖：Python 3.10+、`pymupdf`、`python-pptx`、`Pillow`；导出 PDF 需要 PowerPoint（Windows COM）或 LibreOffice。
没有渲染器时流水线仍产出 pptx 与合法 `result.json`，`pdf_path="not_generated"`、`pdf_page_count=0`、`limits` 记 `NO_RENDERER`；桩渲染（fake_office_renderer）记 `RENDERER_STUB_UNVERIFIED` 并降为 `partial`。

## 三条硬规则

1. 先建证据索引再写页：页面主张必须绑定锚点，绑定不上不允许上台。
2. 数字只搬不算：页面数字必须出现在锚点原文里，单位随数字一起比对。
3. 模板只读：只写占位符，占位符不足时按同一套边距规则新排并记录偏差，绝不改母版。

## 验证过的结果（v0.7.11）

- 自建 10 页长文（9 章、2 图 1 表）→ 8 页 `status=ok`，PDF 实际 8 页，11 页模板全部删除，`preview_ok=true`；第 5 页表 1 为真实 `python-pptx` 表格（3 行 2 列），`table_check.json` 记 `tables=1`、`missing_table_pages=[]`、`ok=true`。
- 表格负向：删掉 deck 里的表格 shape 后 `table_check.py` 返回 5 并报 `missing_table_pages=[4]`（模板 11 页用例）；`source_trace` 对 `tab:` 锚点要求 `table_rendered=true`，无表不算绑定。
- 自测分段：`selftest/run_selftest.py --section core --workers 4` 输出 `{"passed": 32, "failed": 0, "determinism": true}`（实测 227 秒）；`--section boundary --workers 4` 对 8 类边界/负例各跑 3 次输出 `{"passed": 8, "failed": 0, "determinism": true}`（实测 130 秒），逐页覆盖/图片比例/溢出/PDF 页数与三组表格 `TABLE_*` 失败码写入当前 `--out` 目录的 `boundary_report.json`；`selftest/independent_assertions.py` 不 import 生成器，19/19 通过（实测 27.91 秒），输出逐项 PASS/FAIL 与 `independent_assertions.json`。不引用包外 evidence。
- P2 收尾（v0.7.11）：平台 `p1-six` 封面主标题去除尾部悬空逗号且 `source_trace` 可追溯，副标题与主标题间距实测约 48.7pt；短材料页 2 的仅空格差异重复句归一化去重后仅保留 1 条；`p2_regression` 运行期夹具覆盖标题尾逗号、短材料去重与封面间距（PPTX≥8pt、PDF≥12pt）。
- 自建 3 页短材料 → `status=ok`、`material.coverage_status=limited`、`failures` 含 `MATERIAL_LIMITED`，2 页稿与 2 页 PDF 照常交付；材料有限只作诊断记录，`NO_SECTION`/`POINT_COVERAGE_LOW`（阈值 0.9）等论证覆盖阻断才降 `partial`。
- 页数语义（对齐官方契约）：顶层 `page_count` = 最终成稿实际页数（PPTX 实际页数；仅 PDF 时取 PDF 页数；无输出为 0），`page_count_source ∈ {pptx,pdf,none}`；`planned_page_count` 单列计划页数，`pdf_page_count` 单列 PDF 实际页数；计划与最终不一致记 `PAGE_COUNT_PLAN_VARIANCE`，最终成稿与 PDF 不一致记 `PAGE_COUNT_MISMATCH`。
- 叙事与证据：`narrative` 输出主线/角色链/清晰度，`notes_audit` 校验备注与正文 12-gram 不重复，`template_audit` 汇总占位符偏差，`source_trace` 与 `figure_ref_audit` 校验图表编号/引用/论文页码锚点，`coverage_semantics` 区分材料充分性与槽位/要点覆盖。
- 三个模拟论文（实验型/综述型/理论型）各跑三次，结构快照哈希一致（`determinism: true`）。
- 加密 PDF 明确失败（`PDF_ENCRYPTED`），不产出假 PPT。
- 缺正文占位符、模板字体缺失、页数上限 4、公式为位图均不崩版。
- naive 摘要贴页基线 vs 技能同输入：页级证据覆盖率 0 → 1.0，数字可回溯率 0 → 1.0，备注有效率 0 → 1.0；基线先用 `clear_template_slides` 清空模板自带页，优先摘要章节、否则最长章节，原始逐页文本与快照哈希保存在工作目录 `baseline_raw.json`。