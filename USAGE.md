# 使用说明

## 1. 环境

| 依赖 | 用途 | 缺失时行为 |
|---|---|---|
| Python 3.10+ | 全部脚本 | 无法运行 |
| `pymupdf` | PDF 解析、图件裁剪、导出件核对 | `PDF_LIB_MISSING`，不进入建稿 |
| `python-pptx` | 建稿、结构快照 | 无法运行 |
| `Pillow` | 字宽度量、图片宽高比 | 退化到字符类别估算（±1 行），仍可运行 |
| PowerPoint（Windows COM）或 LibreOffice | 导出 PDF | `NO_RENDERER`，`pdf_path=null` |

## 2. 命令与参数

### run_pipeline.py

```
python scripts/run_pipeline.py --case case.json --work work [--skip-pdf]
```
依次调用全部阶段；解析阶段致命失败时直接写 `failed` 的 `result.json` 并跑契约守卫。
返回码：0 = `result.json` 合法且 `status ∈ {ok, partial}`；2 = 致命失败或契约不通过。
`--skip-pdf` 用于无 Office 的机器（`skills` 沙箱），此时 `pdf_path=null`。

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
产出 `deck.pptx`、`deck_snapshot.json`、`deviations.json`、`build_report.json`。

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
前者产出 `baseline.pptx` + `gain_report.json`（两组原始输出并存）；后者返回 0/1。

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
2. `page_count == len(pages)`，`index` 从 1 连续。
3. `pptx_path` 存在（`status=failed` 可为 null）；`pdf_path` 为空时 `limits` 必须含 `NO_RENDERER` 或 `PIPELINE_ABORTED`。
4. `artifacts` 里每个路径都存在；`pages[].anchors` 必须都在 `paper_index.anchors` 里。
5. `result_schema`（JSON Schema 子集：type/required/properties/items/enum/minimum）校验通过。

## 5. 常见问题

| 现象 | 原因 | 处理 |
|---|---|---|
| `PDF_ENCRYPTED` | PDF 有密码 | 传 `paper_password`，否则按失败交付 |
| 图件为 `missing` | 图注上方区域空白或图在下一页 | 该图不进证据页，用表与章节补；`failures` 有记录 |
| 页面 `ok` 且带 `PICTURE_NO_PLACEHOLDER` | 模板无图片占位符 | 属 info 级归一化，不置 degraded；已在 `deviations.json` 记录 |
| `number_bad_pages` 非空 | 页面数字未出现在锚点原文 | 检查是否手写了论文里没有的数字；禁止补数 |
| `NO_RENDERER` | 机器无 PowerPoint/LibreOffice | 仍需交付 pptx；PDF 由有 Office 的机器补导出 |