# 示例：从论文到可放映 PPT

示例输入全部由纯代码生成，包内不携带 PDF/PPTX。先在包根目录生成夹具：

```bash
python examples/make_demo.py --out examples/_fixtures
# {"out": ".../examples/_fixtures", "template": ".../template.pptx", "long_paper_pages": 10, "short_paper_pages": 3, "short_case": ".../cases/case_short_3p.json"}
```

`examples/_fixtures` 与 `examples/_run` 是运行产物，打包时排除；`compliance_check.py` 只统计源码与文档。

## 长文主用例（10 页自建论文，目标 8 页）

`examples/case_experimental.json` 指向 `long10.pdf`（10 页、9 个章节、2 图 1 表）和 11 页模板。

```bash
python scripts/run_pipeline.py --case examples/case_experimental.json --work examples/_run/long
# {"status": "ok", "pages": 8, "coverage": 1.0, "pdf": true, "guard": true, "errors": []}
```

实测字段：

| 字段 | 值 |
|---|---|
| `status` | `ok` |
| `page_count` / `pdf_page_count` | 8 / 8 |
| `template_slides_removed` | 11 |
| `degraded_pages` / `deviation_pages` / `warn_pages` | 0 / 8 / 0 |
| `all_pages_degraded` | `false` |
| `preview_ok` | `true` |
| `material.paper_pages` / `text_chars` / `evidence_pages` | 10 / 1057 / 3 |
| `evidence.coverage` / `evidence_page_coverage` | 1.0 / 1.0 |

`deviation_pages=8` 是每页至少一条 info 级模板归一化（正文框重排、页脚文本框、表格插入 `TABLE_INSERTED`），`pages[].status` 仍为 `ok`，不是版面降级。

第 5 页表 1 在 `deck.pptx` 中是真实 `python-pptx` 表格（形状 `T_table`，3 行 2 列：条件/降解率、`5% N, 350 ℃`→`96.4%`、`10% N, 350 ℃`→`92.3%`）；`table_check.json` 为 `tables=1`、`tab_pages=[5]`、`missing_table_pages=[]`、`ok=true`，`result.json` 第 5 页 `table={tables:1, rows:3, cols:2}`，`source_trace` 该页 `table_rendered=true`。

## 短材料用例（3 页，材料不足）

```bash
python scripts/run_pipeline.py --case examples/_fixtures/cases/case_short_3p.json --work examples/_run/short
# {"status": "insufficient_evidence", "pages": 2, "coverage": 1.0, "pdf": true, "guard": true, "errors": []}
```

实测字段：`status=insufficient_evidence`、`coverage_status=insufficient_evidence`、`page_count=2`、`pdf_page_count=2`、`evidence.evidence_page_coverage=0.0`、`material.evidence_pages=0`、`material.min_evidence_pages=3`、`material.text_chars=64`、`material.usable_sections=1`；`failures` 含 `INSUFFICIENT_EVIDENCE`，`limits` 含 `INSUFFICIENT_EVIDENCE` 与 `INSUFFICIENT_EVIDENCE_REASONS:USABLE_SECTIONS_LT_2,TEXT_VOLUME_LT_800,EVIDENCE_PAGES_0_LT_MIN_3`。

这是“材料不足”的明确状态，不是实现失败：流水线仍出稿、仍导出 PDF、仍过契约守卫，但不冒充 `ok`。

## 自测

```bash
python selftest/run_selftest.py --fixtures examples/_fixtures/base --out examples/_run/selftest
# {"passed": 25, "failed": 0, "determinism": true}
```

自测覆盖三篇模拟论文各三次、四类破坏性案例、页数锁定、状态聚合、模板 11 页/计划 8 页、以及 3 页短材料的 `insufficient_evidence` 分支。