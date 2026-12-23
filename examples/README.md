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
# {"status": "ok", "pages": 8, "planned_pages": 8, "pdf_pages": 8, "page_count_source": "pptx", "slot_fill_rate": 1.0, "coverage_status": "sufficient", "pdf": true, "guard": true, "errors": []}
```

实测字段：

| 字段 | 值 |
|---|---|
| `status` | `ok` |
| `page_count` / `planned_page_count` / `pdf_page_count` | 8 / 8 / 8 |
| `page_count_source` | `pptx`（顶层 `page_count` 为最终成稿实际页数；计划页数单列 `planned_page_count`，PDF 页数单列 `pdf_page_count`） |
| `template_slides_removed` | 11 |
| `degraded_pages` / `deviation_pages` / `warn_pages` | 0 / 8 / 0 |
| `all_pages_degraded` | `false` |
| `preview_ok` | `true` |
| `material.paper_pages` / `text_chars` / `evidence_pages` | 10 / 1016 / 3 |
| `evidence.slot_fill_rate` / `content_coverage` / `evidence_page_coverage` | 1.0 / 1.0 / 1.0 |
| `narrative.clarity_pass` / `notes_audit.pass` / `page_anchor_summary.page_anchor_pass` | `true` / `true` / `true`（7/7 内容页） |
| `template_audit.deviations_total` / `figure_ref_audit.asset_refs_resolved` | 22 / 4/4，`numbering_ok=true` |

`deviation_pages=8` 是每页至少一条 info 级模板归一化（正文框重排、页脚文本框、表格插入 `TABLE_INSERTED`），`pages[].status` 仍为 `ok`，不是版面降级。

第 5 页表 1 在 `deck.pptx` 中是真实 `python-pptx` 表格（形状 `T_table`，3 行 2 列：条件/降解率、`5% N, 350 ℃`→`96.4%`、`10% N, 350 ℃`→`92.3%`）；`table_check.json` 为 `tables=1`、`tab_pages=[5]`、`missing_table_pages=[]`、`ok=true`，`result.json` 第 5 页 `table={tables:1, rows:3, cols:2}`，`source_trace` 该页 `table_rendered=true`。

## 短材料用例（3 页，材料有限但仍出稿）

```bash
python scripts/run_pipeline.py --case examples/_fixtures/cases/case_short_3p.json --work examples/_run/short
# {"status": "ok", "pages": 2, "planned_pages": 2, "pdf_pages": 2, "page_count_source": "pptx", "slot_fill_rate": 1.0, "coverage_status": "limited", "pdf": true, "guard": true, "errors": []}
```

实测字段：`status=ok`、`material.coverage_status=limited`、`page_count=2`、`planned_page_count=2`、`pdf_page_count=2`、`page_count_source=pptx`、`preview_ok=true`、`evidence.evidence_page_coverage=0.0`、`evidence.slot_fill_rate=1.0`、`evidence.content_coverage=1.0`、`coverage_semantics.consistent=true`、`material.evidence_pages=0`、`material.min_evidence_pages=3`、`material.text_chars=64`、`material.usable_sections=1`、`material.material_notes=["USABLE_SECTIONS_LT_2","TEXT_VOLUME_LT_800","EVIDENCE_PAGES_0_LT_MIN_3"]`；`failures` 含 `MATERIAL_LIMITED`，`limits` 含无图表提示与 `MATERIAL_LIMITED:USABLE_SECTIONS_LT_2,TEXT_VOLUME_LT_800,EVIDENCE_PAGES_0_LT_MIN_3`。

材料有限只作诊断记录：流水线仍出 2 页稿、导出 2 页 PDF、过契约守卫，主状态保持 `ok`，不因辅助检查阻断交付。

## 自测

```bash
python selftest/make_fixtures.py --out selftest/_fixtures
python selftest/run_selftest.py --fixtures selftest/_fixtures --out selftest/_run/selftest --section core --workers 4
# {"passed": 50, "failed": 0, "determinism": true}（含 v0713/v0714/v0715/v0716 回归）
python selftest/run_selftest.py --fixtures selftest/_fixtures --out selftest/_run/boundary --section boundary --workers 4
# {"passed": 8, "failed": 0, "determinism": true}（8 类边界各 3 次）
python selftest/independent_assertions.py --fixtures selftest/_fixtures --out selftest/_run/independent
# 读取 independent_assertions.json 的 passed/failed 与逐项 PASS/FAIL
```

自测覆盖三篇模拟论文各三次、四类破坏性案例、页数锁定、状态聚合、模板 11 页/计划 8 页、独立 3 页短材料夹具与 `short_3p` 示例对齐（输入 3 页、输出 2 页稿与 2 页 PDF，`page_count_source=pptx`，`status=ok`）；`--section boundary` 对 4:3、英文、双栏、合并/跨页/多层表、超长要点及三组表格负例各跑 3 次并输出 `boundary_report.json`，不依赖包外 evidence 目录；`independent_assertions.py` 不 import 生成器，独立核对 evidence_map 覆盖率、数字/图号一致与备注不抄正文。顶层 `page_count` 取最终成稿实际页数（PPTX 实际页数；仅 PDF 时取 PDF 页数；无输出为 0），`planned_page_count` 单列计划页数，`pdf_page_count` 单列 PDF 实际页数。