# paper-to-ppt

把学术论文 PDF 转成**可放映、可编辑、可回溯**的学术汇报稿。输入一篇论文和一个模板，
输出 pptx + PDF + 页级证据映射 + 结构快照，每页都能回指论文的图、表、章节与页码。

包体：v0.7.2，50 个文本文件；包内未压缩总字节 450,952（以包根 `compliance_check.py` 实测为准）。根目录 `gain_report.json` 为三例真实基线 vs 技能汇总（含实测耗时/命令轮次）。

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
gain_report.json         根目录增益报告：三例基线 vs 技能指标、耗时分项与命令轮次（n=3 实测）
selftest/                三个模拟论文 + 四个破坏性案例 + 自测脚本
```

## 快速开始

```bash
python scripts/run_pipeline.py --case examples/case_experimental.json --work work
python scripts/contract_guard.py --case examples/case_experimental.json --result work/result.json --index work/paper_index.json
```

依赖：Python 3.10+、`pymupdf`、`python-pptx`、`Pillow`；导出 PDF 需要 PowerPoint（Windows COM）或 LibreOffice。
没有渲染器时流水线仍产出 pptx 与合法 `result.json`，只是 `pdf_path=null`、`limits` 记 `NO_RENDERER`。

## 三条硬规则

1. 先建证据索引再写页：页面主张必须绑定锚点，绑定不上不允许上台。
2. 数字只搬不算：页面数字必须出现在锚点原文里，单位随数字一起比对。
3. 模板只读：只写占位符，占位符不足时按同一套边距规则新排并记录偏差，绝不改母版。

## 验证过的结果（v0.7.2）

- 自建 10 页长文（9 章、2 图 1 表）→ 8 页 `status=ok`，PDF 实际 8 页，11 页模板全部删除，`preview_ok=true`；第 5 页表 1 为真实 `python-pptx` 表格（3 行 2 列），`table_check.json` 记 `tables=1`、`missing_table_pages=[]`、`ok=true`。
- 表格负向：删掉 deck 里的表格 shape 后 `table_check.py` 返回 5 并报 `missing_table_pages=[4]`（模板 11 页用例）；`source_trace` 对 `tab:` 锚点要求 `table_rendered=true`，无表不算绑定。
- 自测 `selftest/run_selftest.py` 输出 `{"passed": 25, "failed": 0, "determinism": true}`。
- 自建 3 页短材料 → `status=insufficient_evidence`，`coverage_status=insufficient_evidence`，2 页仍出稿，不写 `ok`。
- 三个模拟论文（实验型/综述型/理论型）各跑三次，结构快照哈希一致（`determinism: true`）。
- 加密 PDF 明确失败（`PDF_ENCRYPTED`），不产出假 PPT。
- 缺正文占位符、模板字体缺失、页数上限 4、公式为位图均不崩版。
- 三例确定性对照：页级证据覆盖率 0 → 1.0，数字可回溯率 0 → 1.0，备注有效率 0 → 1.0。
- 根 `gain_report.json`：n=3 实测，每个 case 2 条命令、0 重试；主路径平均 11.694 s、基线对照 0.408 s、合计 12.102 s（JSON 可解析，分项见 `efficiency.per_case`）。