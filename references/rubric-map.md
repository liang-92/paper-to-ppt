# RUBRIC 五维覆盖矩阵（A：论文转 PPT）

权重是题目固定的五维权重，不是自评分。每一行只写包内可复核的证据和当前实际输出。

| 维度 | 权重 | 本题落点 | 包内证据 | 复核命令 | 当前输出 | 边界 |
| --- | --- | --- | --- | --- | --- | --- |
| 实际效果 | 40 | 8 页，标题/要点/图表可回到论文锚点；数值与单位逐字保真；图号可回指 | `examples/source_trace.md`、`examples/result_evidence.json` | `python scripts/source_trace.py --work selftest/_run/point_a` | 要点 24/25（另 1 条封面受众上下文）、数字 45/45、图表 4/4、图注回指 4/4 | 示例论文正文没有“如图 N 所示”，句内正样本由 `selftest/figure_ref_test.py` 注入 3.3 节后测得 1/1，不冒充原论文已有 |
| 使用增益 | 25 | 同论文、同模板、同页数上限下，加载 Skill 与 naive 基线的差异 | `examples/gain_compare.json` | 对照文件由 `baseline_compare.py` 产出，指标口径见文件内 `method` | 页数 2→8；页级证据覆盖 0→1；数字可回溯 0→1；备注有效 0→1；平均每页字数 213→126.2 | 基线是确定性的“原文段落堆叠”，不是同一 LLM 提示词的 A/B；本机没有模型接口，不能伪造同提示词输出 |
| 创新增益 | 15 | 逐页来源映射、数字逐字比对、图号回指三类检查器 | `scripts/source_trace.py`、`examples/source_trace.md`、`selftest/figure_ref_test.py` | `python scripts/source_trace.py --work selftest/_run/point_a`；`python selftest/figure_ref_test.py --work selftest/_run/point_a` | `source_trace` 输出 `pass=true`；句内“如图 3 所示”解析到第 6 页 `fig:3` | 图注回指与句内引用分开计数，不把 4 条图注说成 4 条句内引用 |
| 可靠体验 | 10 | 缺来源、数字不保真、图号回指失败时拒绝冻结 | `scripts/make_result.py`、`examples/selftest_output.txt` | `python scripts/make_result.py --case selftest/_fixtures/cases/case_exp_8p.json --work selftest/_run/point_a` | `status=ok`、8 页、`SOURCE_TRACE_INCOMPLETE` 未触发 | 失败码只有在 `page_sources/number_check/figure_refs` 任一不通过时触发；当前主用例全通过，故未产生失败样例 |
| 生态贡献 | 10 | 可复用的检查器、样例与使用说明 | `SKILL.md`、`USAGE.md`、`references/evidence-spec.md`、`examples/` | 冷启动读 `SKILL.md` 后按 USAGE 执行 | 根目录平铺，`GITHUB_URL.txt` 两行，示例为相对路径 | 公开仓库只做了结构级参考；本轮未复制任何外部代码或文字 |