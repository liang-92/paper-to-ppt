# RUBRIC 五维覆盖矩阵（A：论文转 PPT）

权重是题目固定的五维权重，不是自评分。每一行只写包内可复核的证据和当前实际输出。

| 维度 | 权重 | 本题落点 | 包内证据 | 复核命令 | 当前输出 | 边界 |
| --- | --- | --- | --- | --- | --- | --- |
| 实际效果 | 40 | 8 页，标题/要点/图表可回到论文锚点；数值与单位逐字保真；图号可回指 | `examples/source_trace.md`、`examples/result_evidence.json` | `python scripts/run_pipeline.py --case examples/case_experimental.json --work examples/_run/long` | 要点 21/22（另 1 条封面受众上下文）、数字 41/41、图/表绑定 3/3（第 5 页为真实 3×2 表格，`table_check tables=1`、`missing_table_pages=[]`）、图号回指 3/3；8 页 `status=ok` | 主用例是自建 10 页长文，不是公开文献；图注回指与句内引用分开计数 |
| 使用增益 | 25 | 同论文、同模板、同页数上限下，加载 Skill 与 naive 基线的差异（n=3） | 根 `gain_report.json` | 对照文件由 `baseline_compare.py` 产出并汇总到根 `gain_report.json`，指标口径见文件内 `method` 与 `efficiency.measurement` | 页级证据覆盖 0→1；数字可回溯 0→1；备注有效 0→1；平均每页字数 121.3→104.2；溢出率 0→0；命令级 2 条/case、0 重试，平均合计 12.102 s（主路径 11.694 s + 基线 0.408 s） | 基线是确定性的“原文段落堆叠”，不是同一 LLM 提示词的 A/B；本机没有模型接口，不能伪造同提示词输出 |
| 创新增益 | 15 | 逐页来源映射、数字逐字比对、图号回指与表格真实渲染核对 | `scripts/source_trace.py`、`scripts/table_check.py`、`examples/source_trace.md`、`selftest/figure_ref_test.py` | `python scripts/source_trace.py --work examples/_run/long`；`python selftest/figure_ref_test.py --work examples/_run/long` | `source_trace` 输出 `pass=true`；图号回指 3/3；`table_check` 正向 `tables=1`/`missing_table_pages=[]`，自测删表后退出码 5 且 `missing_table_pages=[4]` | 图注回指与句内引用分开计数，不把 3 条图表注说成 3 条句内引用 |
| 可靠体验 | 10 | 材料不足、页数不符、数字不保真时不得写 ok | `scripts/make_result.py`、`examples/selftest_output.txt` | `python scripts/run_pipeline.py --case examples/_fixtures/cases/case_short_3p.json --work examples/_run/short` | 短材料 `status=insufficient_evidence`、`coverage_status=insufficient_evidence`、`evidence_page_coverage=0.0`，2 页仍出稿；主用例 8 页 `degraded_pages=0` | 短材料不是实现失败；平台契约仅三态时降级 `partial` 并保留 `coverage_status` |
| 生态贡献 | 10 | 可复用的检查器、样例与使用说明 | `SKILL.md`、`USAGE.md`、`references/evidence-spec.md`、`examples/` | 冷启动读 `SKILL.md` 后按 USAGE 执行 | 根目录平铺，`GITHUB_URL.txt` 两行，示例为相对路径 | 公开仓库只做了结构级参考；本轮未复制任何外部代码或文字 |