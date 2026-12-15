# paper-to-ppt

把学术论文 PDF 转成**可放映、可编辑、可回溯**的学术汇报稿。输入一篇论文和一个模板，
输出 pptx + PDF + 页级证据映射 + 结构快照，每页都能回指论文的图、表、章节与页码。

包体：49 个文本文件；包内未压缩总字节 400681（与包外 05_四件套.json 一致）。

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
  make_result.py         按 output_contract 组装 result.json
  contract_guard.py      契约守卫（缺字段非零退出）
  baseline_compare.py    naive 基线 vs 技能路径，输出 gain_report.json
  compliance_check.py    文件数/体积/二进制/符号链接/凭证/frontmatter 六项扫描
  common.py              文本、数字、字体度量、契约公共函数
references/              模板要求、页级大纲模板、证据与数据结构规范
examples/                示例配置与真实运行记录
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

## 验证过的结果

- 三个模拟论文（实验型/综述型/理论型）各跑三次，结构快照哈希一致（`determinism: true`）。
- 加密 PDF 明确失败（`PDF_ENCRYPTED`），不产出假 PPT。
- 缺正文占位符、模板字体缺失、页数上限 4、公式为位图均不崩版。
- 基线对照：页级证据覆盖率 0 → 1.0，数字可回溯率 0 → 1.0，备注有效率 0 → 1.0。