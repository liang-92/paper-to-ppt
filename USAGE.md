# 使用说明

## 1. 环境

| 依赖 | 用途 | 缺失时行为 |
|---|---|---|
| Python 3.10+ | 全部脚本 | 无法运行 |
| `pymupdf` | PDF 解析、图件裁剪、导出件核对 | `PDF_LIB_MISSING`，不进入建稿 |
| `python-pptx` | 建稿、结构快照 | 无法运行 |
| `Pillow` | 字宽度量、图片宽高比 | 退化到字符类别估算（±1 行），仍可运行 |
| PowerPoint（Windows COM）或 LibreOffice | 导出 PDF | `NO_RENDERER`，`pdf_path="not_generated"`、`pdf_page_count=0` |

## 2. 命令与参数

### run_pipeline.py

```
python scripts/run_pipeline.py --case case.json --work work [--skip-pdf]
```
依次调用全部阶段；解析阶段致命失败时直接写 `failed` 的 `result.json` 并跑契约守卫。
返回码：0 = `result.json` 合法且 `status ∈ {ok, partial}`（正常出稿为 `ok`）；2 = 致命失败或契约不通过。材料量有限（章节/字数/证据页任一不达标）只写 `material.coverage_status=limited`、`material.material_notes` 与 `MATERIAL_LIMITED` 到 failures/limits，流水线仍出稿、导出 PDF 并保持 `status=ok`，不因辅助检查阻断交付。
`--skip-pdf` 用于无 Office 的机器（`skills` 沙箱），此时 `pdf_path="not_generated"`、`pdf_page_count=0` 并记 `NO_RENDERER`。

### paper_index.py

```
python scripts/paper_index.py --case case.json --work work [--dpi 200]
```
产出 `work/paper_index.json`、`work/assets/*.png`。返回码 2 = 加密/无 PDF 库，索引仍写出。

### page_plan.py

```
python scripts/page_plan.py --case case.json --work work --index work/paper_index.json
```
产出 `page_plan.json`、`evidence_map.json`、`notes.md`。返回码 0。

### deck_build.py

```
python scripts/deck_build.py --case case.json --work work --out work/deck.pptx
```
产出 `deck.pptx`、`deck_snapshot.json`、`deviations.json`、`build_report.json`。`tab:` 锚点会用 `paper_index.json` 的 `columns/rows` 生成真实 `python-pptx` 表格（形状 `T_table`，记 info `TABLE_INSERTED`）；索引无可还原网格时记 warn `TABLE_DATA_MISSING`，不伪造表格。

### pdf_export.py

```
python scripts/pdf_export.py --pptx work/deck.pptx --pdf work/deck.pdf --report work/pdf_report.json
```
返回码 0 = 导出成功；3 = 无渲染器（`report.ok=false`，附 `reason`）。

### fit_check.py

```
python scripts/fit_check.py --work work [--pdf work/pdf_report.json] [--strict]
```
产出 `fit_report.json`。`--strict` 下存在溢出页返回 3。

### table_check.py

```
python scripts/table_check.py --work work --pptx work/deck.pptx
```
产出 `table_check.json`。逐页统计真实表格的 `rows/cols/nonempty_rows` 与行高累计；从 `work/page_plan.json` 读取带 `figure.kind=="tab"` 或 `tab:` 锚点的页面，要求每页至少 1 个表且满足 `rows>=2`、`cols>=2`、`nonempty_rows>=2`，不满足记入 `missing_table_pages`，`make_result.py` 据此记 `TABLE_MISSING` 到 failures/limits，并在有效稿存在时把主状态降为 `partial`（阻断项）。退出码：0 = 无溢出且无缺表；4 = 表格行高越过安全底边（`TABLE_OVERFLOW`）；5 = 带 `tab:` 锚点的页面没有合格真实表格。

### make_result.py / contract_guard.py

```
python scripts/make_result.py --case case.json --work work [--out work/result.json]
python scripts/contract_guard.py --case case.json --result work/result.json [--index work/paper_index.json]
```
`contract_guard` 返回 0/1，平台可直接用退出码判定，不必读日志。

### baseline_compare.py / compliance_check.py

```
python scripts/baseline_compare.py --case case.json --work work
python scripts/compliance_check.py --root . [--exclude selftest/_run]
```
前者产出 `baseline.pptx`、`baseline_raw.json`（基线/技能逐页原始文本与快照哈希）和 `work/gain_report.json`；基线先 `clear_template_slides` 清空模板自带页，优先摘要章节、否则最长章节，根目录 `gain_report.json` 为同输入基线 vs 技能对照；后者返回 0/1。

## 3. case.json 字段

| 字段 | 必填 | 说明 |
|---|---|---|
| `case_id` | 是 | 写入 `result.json`，必须与输入一致 |
| `paper` | 是 | 论文 PDF 路径（绝对或相对 case 文件） |
| `template` | 是 | 模板 pptx 路径 |
| `deck.max_pages` | 是 | 页数上限，硬约束 |
| `deck.min_evidence_pages` | 否 | 期望证据页数下限，默认 2；不够时用结果章节补 |
| `deck.lang` / `deck.audience` / `deck.ratio` | 否 | 写入 `page_plan.deck`，供后续人工判断 |
| `paper_password` | 否 | 加密 PDF 的打开密码 |
| `output_contract` | 否 | 缺省用内置契约；提供时覆盖 `required_fields`、状态枚举、页面必填键、`result_schema` |

## 4. result.json 校验口径

1. `required_fields` 全部存在；`status`、`pages[].status` 在枚举内。
2. 顶层 `page_count` = 最终成稿实际页数（PPTX 实际页数；仅 PDF 时取 PDF 页数；无输出为 0），`page_count_source ∈ {"pptx","pdf","none"}`；`planned_page_count` 单列计划页数，允许与最终页数不同；`pdf_page_count` 为最终 PDF 实际页数，未导出 PDF 写 `0`；与 `page_count` 不一致时必须记录 `PAGE_COUNT_MISMATCH`；`index` 从 1 连续。
3. `pptx_path` / `pdf_path` 必须为真实文件路径或 `not_generated` 哨兵（`status=failed` 且无产物时用哨兵，不得写 null）；`pdf_path` 为 `not_generated` 时 `limits` 必须含 `NO_RENDERER` 或 `PIPELINE_ABORTED`，失败出口另需 `no_deck_generated:<CODE>`。
4. `artifacts` 里每个路径都存在；`pages[].anchors` 必须都在 `paper_index.anchors` 里。
5. `result_schema`（JSON Schema 子集：type/required/properties/items/enum/minimum）校验通过。

## 5. 常见问题

| 现象 | 原因 | 处理 |
|---|---|---|
| `PDF_ENCRYPTED` | PDF 有密码 | 传 `paper_password`，否则按失败交付 |
| 图件为 `missing` | 图注上方区域空白或图在下一页 | 该图不进证据页，用表与章节补；`failures` 有记录 |
| 页面 `ok` 且带 `PICTURE_NO_PLACEHOLDER` | 模板无图片占位符 | 属 info 级归一化，不置 degraded；已在 `deviations.json` 记录 |
| `TABLE_MISSING` / `table_check.py` 退出码 5 | 计划含 `tab:` 锚点，但该页没有真实表格（索引没有可还原的文本网格，或表格被删） | 看 `paper_index.json` 的 `tables[].kind`（`text_grid` 才可建表）与 `table_check.json.missing_table_pages`；不伪造表格，记录 `TABLE_MISSING` 并降为 `partial` |
| `number_bad_pages` 非空 | 页面数字未出现在锚点原文 | 检查是否手写了论文里没有的数字；禁止补数 |
| `NO_RENDERER` | 机器无 PowerPoint/LibreOffice | 仍需交付 pptx，`pdf_path="not_generated"`；PDF 由有 Office 的机器补导出 |
| `RENDERER_STUB_UNVERIFIED` | 仅检测到 fake_office_renderer 桩 | 不记为真实渲染证明；`status=partial`，`limits` 记 `NO_REAL_RENDERER` |
| `TABLE_UNSUPPORTED` / `TABLE_REF_UNRESOLVED` | 合并/缺格、多层表头、跨页题注、纯图片表格无法还原；正文引用了索引中不存在的表号 | 不生成伪表；`paper_index.json` 的 `kind=table_unsupported` 或 `unresolved_table_refs` 记录原因，`make_result.py` 写入 `failures`/`limits` 并降 `partial` |

## 6. 自测与独立断言

```text
python selftest/make_fixtures.py --out selftest/_fixtures
python selftest/run_selftest.py --fixtures selftest/_fixtures --out selftest/_run/selftest --section core --workers 4
python selftest/run_selftest.py --fixtures selftest/_fixtures --out selftest/_run/boundary --section boundary --workers 4
python selftest/independent_assertions.py --fixtures selftest/_fixtures --out selftest/_run/independent
```

`--section core` 覆盖三篇主论文（各 3 次）、四类破坏性案例、页数/状态/字体与能力检查；`--section boundary` 对 4:3、英文、双栏、合并/跨页/多层表、超长要点与三组表格负例各跑 3 次，逐页记录 coverage/图片比例/溢出/PDF 页数并写 `boundary_report.json`；`independent_assertions.py` 不 import `scripts/` 生成器，独立核对 evidence_map 覆盖率、数字/图号一致与备注不抄正文，逐项输出 PASS/FAIL 与 `independent_assertions.json`。所有产物位于 `--out` 指定目录，不引用包外 evidence。