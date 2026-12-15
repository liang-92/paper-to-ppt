# 示例：从论文到可放映 PPT 的完整命令

示例配置见 `examples/case_experimental.json`（路径为平台约定的 `/input/...`，本地跑时改成实际路径）。
下面的输出均为真实运行结果，不是示意。

## 一键运行

```bash
python scripts/run_pipeline.py --case examples/case_experimental.json --work /app/work
# {"status": "ok", "pages": 8, "coverage": 1.0, "pdf": true, "guard": true, "errors": []}
```

## 分步运行

```bash
python scripts/paper_index.py  --case case.json --work work
# {"ok": true, "sections": 6, "figures": 3, "tables": 1, "equations": 0, "layout": "single_column", ...}

python scripts/page_plan.py    --case case.json --work work --index work/paper_index.json
# {"pages": 8, "budget": 12, "evidence_pages": 4, "coverage": 1.0, "unbound_pages": 0, "dropped_bullets": 9}

python scripts/deck_build.py   --case case.json --work work --out work/deck.pptx
# {"slides": 8, "deviations": 22, "deviation_pages": 8, "degraded_pages": 0, "warn_pages": 0, "snapshot_sha": "..."}

python scripts/pdf_export.py   --pptx work/deck.pptx --pdf work/deck.pdf --report work/pdf_report.json
# {"ok": true, "method": "libreoffice", "pages": 8, "fonts": ["...MicrosoftYaHei..."], "image_pages": 3}

python scripts/fit_check.py    --work work --pdf work/pdf_report.json
# {"pages": 8, "overflow_pages": [], "number_bad": [], "notes_bad": [], "pdf_checked": true, "status": "ok"}

python scripts/make_result.py  --case case.json --work work
python scripts/contract_guard.py --case case.json --result work/result.json --index work/paper_index.json
# {"ok": true, "errors": [], "checks": [...]}
```

## 生成的页面（示例论文：纳米 TiO₂/生物炭光催化）

| 页 | 角色 | 主张 | 证据 |
|---|---|---|---|
| 1 | cover | 论文主线 | 摘要 |
| 2 | problem | 抗生素残留与粉末 TiO₂ 的缺陷 | `sec:1` |
| 3 | method | 溶胶-凝胶制备 + 表征与降解实验 | `sec:2` + `fig:1`（示意图，挂方法页） |
| 4 | evidence | XRD/比表面积/带隙表征结果 | `tab:1` |
| 5 | evidence | 投加量 0.5 g/L 时降解率 98.6% | `fig:2` |
| 6 | evidence | 超氧自由基主导、三次循环 91.3% | `fig:3` |
| 7 | conclusion | 98.6% 降解率、31.2 个百分点提升 | `sec:4` |

页数 7–8（随案例 `max_pages` 与论文图表数变化），`coverage=1.0`，全部页面数字可回溯。

## 自测

```bash
python selftest/make_fixtures.py --out selftest/_fixtures
python selftest/run_selftest.py  --fixtures selftest/_fixtures --out selftest/_run/selftest
# {"passed": 24, "failed": 0, "determinism": true}
```