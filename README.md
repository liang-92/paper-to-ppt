# paper-to-ppt

把学术论文 PDF 转成**可放映、可编辑、可回溯**的学术汇报稿。输入一篇论文和一个模板，
输出 pptx + PDF + 页级证据映射 + 结构快照，每页都能回指论文的图、表、章节与页码。

包体：v0.7.16，50 个文本文件；包内未压缩总字节以包根 `compliance_check.py` 实测为准。根目录 `gain_report.json` 为 naive 摘要贴页基线 vs 技能路径的本地实测对照（含原始逐页文本/快照与指标），仅记录脚本基线差异。

## 目录结构

```
SKILL.md                 技能入口（适用场景/输入/步骤/输出/降级/自查）
scripts/
  run_pipeline.py        一键流水线（命令行入口）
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

依赖：Python 3.10+、`python-pptx`、`Pillow`；PDF 解析后端链为 `pymupdf/fitz → environment/resources.yaml` 声明命令 `→ pdftotext -layout/pdfinfo/pdftoppm/pdfimages → pypdf`（仅文本），`pymupdf` 不再是硬依赖；无图像裁剪工具时仍产出索引并把图记为 `unavailable_no_renderer`，不造假图。导出 PDF 需要 PowerPoint（Windows COM）或 LibreOffice。
没有渲染器时流水线仍产出 pptx 与合法 `result.json`，`status=ok`、`pdf_path="not_generated"`、`pdf_page_count=0`、`export_unverified=true`、`verification_limited` 含 `NO_RENDERER`/`EXPORT_UNVERIFIED`；桩渲染（fake_office_renderer）记 `RENDERER_STUB_UNVERIFIED`、`verification_limited`，不把桩 PDF 当交付 PDF，也不把有效稿降为 `partial`。只有契约明确要求 PDF 且转换器可用但导出失败/损坏才阻断。

## 三条硬规则

1. 先建证据索引再写页：页面主张必须绑定锚点，绑定不上不允许上台。
2. 数字只搬不算：页面数字必须出现在锚点原文里，单位随数字一起比对。
3. 模板只读：只写占位符，占位符不足时按同一套边距规则新排并记录偏差，绝不改母版。

## 验证过的结果（v0.7.16）

- 自建 10 页长文（9 章、2 图 1 表）→ 8 页 `status=ok`，PDF 实际 8 页，11 页模板全部删除，`preview_ok=true`；第 5 页表 1 为真实 `python-pptx` 表格（3 行 2 列），`table_check.json` 记 `tables=1`、`missing_table_pages=[]`、`ok=true`。
- 表格负向：删掉 deck 里的表格 shape 后 `table_check.py` 返回 5 并报 `missing_table_pages=[4]`（模板 11 页用例）；`source_trace` 对 `tab:` 锚点要求 `table_rendered=true`，无表不算绑定。
- 自测分段：`selftest/run_selftest.py --section core --workers 4` 输出 `{"passed": 50, "failed": 0, "determinism": true}`；`--section boundary --workers 4` 对 8 类边界/负例各跑 3 次输出 `{"passed": 8, "failed": 0, "determinism": true}`，逐页覆盖/图片比例/溢出/PDF 页数与三组表格 `TABLE_*` 失败码写入当前 `--out` 目录的 `boundary_report.json`；`selftest/independent_assertions.py` 不 import 生成器，19/19 通过（实测 27.91 秒），输出逐项 PASS/FAIL 与 `independent_assertions.json`。不引用包外 evidence。
- 封面与短材料收尾：自建 6 页主案例封面主标题去除尾部悬空逗号且 `source_trace` 可追溯，副标题与主标题 PPTX 间距 18.0pt、PDF 实测约 48.7pt；短材料页 2 的仅空格差异重复句归一化去重后仅保留 1 条；`p2_regression` 运行期夹具覆盖标题尾逗号、短材料去重与封面间距（PPTX≥8pt、PDF≥12pt）。
- 自建 3 页短材料 → `status=ok`、`material.coverage_status=limited`、`failures` 含 `MATERIAL_LIMITED`，2 页稿与 2 页 PDF 照常交付；材料有限只作诊断记录；`NO_SECTION` 等真实必需章节缺失、`POINT_COVERAGE_LOW` 辅助审计告警只在 `warnings`/`audit_failures` 记录，不自动降 `partial`。
- 状态拆分（v0.7.13）：`status_detail` 分列 `delivery_status`/`audit_status`/`verification_status`；仅辅助审计触发时有效 deck 仍 `status=ok` 且告警留档；无真实渲染器时 `status=ok`、`pdf_path="not_generated"`、`pdf_page_count=0`、`export_unverified=true`；复杂表以 `image_crop` 证据页承载、无渲染器时图记 `unavailable_no_renderer`，均不因辅助审计降 `partial`；真实缺必需表/图、真实溢出、必需章节缺失、目标页数失配降 `partial`，损坏 deck 或缺失有效产物为 `failed`。
- 页数语义（对齐契约）：顶层 `page_count` = 最终成稿实际页数（PPTX 实际页数；仅 PDF 时取 PDF 页数；无输出为 0），`page_count_source ∈ {pptx,pdf,none}`；`planned_page_count` 单列计划页数，`pdf_page_count` 单列 PDF 实际页数；目标页数或实际成稿页数与计划不符记阻断 `PAGE_COUNT_TARGET_MISMATCH`/`PAGE_COUNT_PLAN_VARIANCE`，成稿与 PDF 实际页数不一致记辅助告警 `PAGE_COUNT_MISMATCH`。
- 叙事与证据：`narrative` 输出主线/角色链/清晰度，`notes_audit` 校验备注与正文 12-gram 不重复，`template_audit` 汇总占位符偏差，`source_trace` 与 `figure_ref_audit` 校验图表编号/引用/论文页码锚点，`coverage_semantics` 区分材料充分性与槽位/要点覆盖。
- 三个模拟论文（实验型/综述型/理论型）各跑三次，结构快照哈希一致（`determinism: true`）。
- 加密 PDF 明确失败（`PDF_ENCRYPTED`），不产出假 PPT。
- 缺正文占位符、模板字体缺失、页数上限 4、公式为位图均不崩版。
- naive 摘要贴页基线 vs 技能同输入：页级证据覆盖率 0 → 1.0，数字可回溯率 0 → 1.0，备注有效率 0 → 1.0；基线先用 `clear_template_slides` 清空模板自带页，优先摘要章节、否则最长章节，原始逐页文本与快照哈希保存在工作目录 `baseline_raw.json`。
- v0.7.16 新增：truthy 但 rows/columns 为空的复合表网格与 falsy 空网格统一判定为不可靠；无渲染器降级 `table_mode="text_unavailable"` 时 `unsupported_reasons` 精确为 `["COMPLEX_TABLE_GRID_UNRELIABLE"]`，原细分网格原因移入诊断字段 `unsupported_reasons_detail`，题注/来源页/上下文与 limits 标记不变；有渲染器仍走 `image_crop` 且含 `COMPLEX_TABLE_GRID_UNRELIABLE`，正常 `native_text` 简单表不被误判；`v0716_regressions` 新增 3 项回归，全量自测 58/58（core 50 + boundary 8），独立断言 19/19。
- v0.7.15 更新：显式 `--case` 路径不存在/不可读/为目录统一返回 rc=2 与完整 13 项非空结构化 `result.json`（`CASE_NOT_FOUND`），损坏 JSON 返回 rc=2 结构化失败（`INPUT_INVALID`，detail 含解析错误），stdout 仅简洁 JSON 摘要、无裸 Traceback；`paper_index.py` 等 `--case` 入口同步结构化失败。无渲染器且无法从网格还原的复合表不再落成 `native_text` 空表，输出 `kind=table`、`table_mode=text_unavailable`、`asset_status=unavailable_no_renderer`、保留题注/来源页/上下文与 `unsupported_reasons`，limits 写非阻断 `TABLE_TEXT_UNAVAILABLE`，无图时补 `FIGURES_UNAVAILABLE_NO_RENDERER`，普通场景 `status=ok` 且无 `TABLE_MISSING`；有渲染器仍优先 `image_crop`。`v0715_regressions` 新增 5 项回归，全量自测 55/55（core 47 + boundary 8）。
- v0.7.14 新增：解析阶段致命失败（无文本层、加密无密码、全部文本后端缺失、索引失败等）统一返回进程退出码 2 并写 `failure_code`；调用 `pdfinfo` 等外部工具前先探测可执行性，全部文本后端缺失时结构化记 `PDF_LIB_MISSING` 且 detail 列出已尝试工具，不再误记 `INDEX_FAILED` 或泄漏裸异常；无渲染器但文本可用仍 `status=ok` 且退出码 0；回归并入现有 selftest（`v0714_regressions_check` 4 项）。
- v0.7.13 新增：输入路径别名与嵌套相对路径、默认 `/input` 与 `/app/output` 探测、PDF 后端链（无 `pymupdf` 可用 `pdftotext/pdfinfo/pdftoppm/pdfimages`，文本可用无渲染器仍产有效索引）；复杂表改裁 `assets/table_<n>.png`（`kind=table`、`table_mode=image_crop`、`asset_sha256/bbox/source_page/caption/crop_scope`、`limits TABLE_CROP_AS_IMAGE`）并作为证据页配题注/编号/来源页；文本与图像均不可用时记 `table_mode=text_unavailable` 不硬阻断。
