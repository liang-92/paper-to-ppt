# 提交说明

提交包版号：v0.7.2

包体：50 个文本文件；包内未压缩总字节 450,952（以包根 `compliance_check.py` 实测为准）。

## 好任务

论文转 PPT 是研究生每周都在做、每次都在错的事：错在三处——把连续叙述按段落切成页，页与页之间没有主线；
页面上的数字靠手抄，抄错、取整、换单位；模板给了不用，交付的稿子在别人机器上字体一换就塌。
"能生成几页幻灯片"不是难点，"每页都能回指论文、打开就能放映、别人能复跑出同一版式"才是。

## 好作品

`paper-to-ppt` 把这件事拆成可检验的四段：证据索引 → 页序规划 → 模板建稿 → 导出核对。

- 每个图、表、公式、章节都是带页码的锚点，页面主张必须绑定锚点，绑定不上不允许上台。
- 页面数字必须逐字符出现在锚点原文里（单位随数字比较），找不到就降级并在 `fit_report.json` 列出未匹配键。
- 模板只读：只写占位符，缺占位符时按同一套边距新排，每次偏离记进 `deviations.json`（info/warn 分级）。
- 建稿后立刻生成结构快照，可逐页 diff；三次运行快照哈希一致。
- 交付 `result.json` 由 `contract_guard.py` 用退出码把关，不靠人看日志。

## 好效果

三例确定性对照（同一篇材料、同一模板、同一页数上限；基线是“按章节把原文句子直接堆页”的 naive 路径，不是同一 LLM 提示词开关，见根目录 `gain_report.json` 的 `caveat`）：

| 指标（n=3 均值） | 不加载技能 | 加载技能 |
|---|---|---|
| 页级证据覆盖率 | 0.0 | 1.0 |
| 数字可回溯率 | 0.0 | 1.0 |
| 备注有效率 | 0.0 | 1.0 |
| 平均每页字数 | 121.3 | 104.2 |
| 文本框溢出率 | 0.0 | 0.0 |

根目录 `gain_report.json` 另记录本机实测算力/耗时（n=3，`time.perf_counter` 墙钟）：每个 case 2 条命令（1 条 `run_pipeline.py` + 1 条 `baseline_compare.py`）、6 条命令全部 rc=0、0 次重试；主路径平均 11.694 s，基线对照平均 0.408 s，单 case 平均合计 12.102 s（三例 20.799 / 7.764 / 7.742 s）。这是确定性脚本的实测耗时，不是 LLM token 或人工轮次估算。

A 主用例为自建 10 页长文（不是公开文献）：论文 10 页、9 章、2 图 1 表；输出 8 页，`status=ok`，`page_count=8`、`pdf_page_count=8`、`template_slides_removed=11`、`preview_ok=true`、`degraded_pages=0`、`deviation_pages=8`、`warn_pages=0`、`all_pages_degraded=false`、`limits=[]`。`deviation_pages=8` 是每页至少一条 info 级模板归一化记录（`BODY_BOX_RESIZED`、`FOOTER_TEXTBOX`、`TABLE_INSERTED`），`pages[].status` 仍为 `ok`。模板版式仍在：`template_layout_pages=8`、`template_placeholder_pages=8`、`template_textbox_only_pages=0`。第 5 页表 1 为真实 `python-pptx` 表格（形状 `T_table`，3 行 2 列：条件/降解率，`5% N, 350 ℃ → 96.4%`，`10% N, 350 ℃ → 92.3%`）；`table_check.json` 记 `tables=1`、`rows=3`、`cols=2`、`nonempty_rows=3`、`tab_pages=[5]`、`missing_table_pages=[]`、`ok=true`，`result.json` 第 5 页 `table={tables:1, rows:3, cols:2}`，`source_trace` 的 `table_rendered=true` 才计表绑定。

短材料为自建 3 页材料：`status=insufficient_evidence`、`coverage_status=insufficient_evidence`、`page_count=2`、`pdf_page_count=2`、`evidence.evidence_page_coverage=0.0`、`material.evidence_pages=0`、`material.min_evidence_pages=3`；`failures` 含 `INSUFFICIENT_EVIDENCE`，`limits` 含 `INSUFFICIENT_EVIDENCE_REASONS:...`。材料不足与实现失败分开，不冒充 `ok`。

稳健性（v0.7.2 真实运行，`selftest/run_selftest.py` 输出 `passed=25, failed=0, determinism=true`）：

- 实验型/综述型/理论型论文各跑三次，页数 8/7/7，结构快照一致。
- 加密 PDF：`status=failed`、`PDF_ENCRYPTED`，0 页，不产出假 PPT。
- 模板无正文占位符：8 页照常交付，第 2–8 页共 7 页走文本替代并记 `BODY_PLACEHOLDER_MISSING`，第 1 页封面仍用模板副标题。
- 模板字体不存在：导出件记录实际替换字体，未崩版。
- 页数上限 4：`page_count=4`，未超限。
- 3 页短材料：明确 `insufficient_evidence`，不崩、不写 `ok`。
- 表格正/负向：模板 11 页用例第 4 页生成 5 行 4 列真实表格；把该表格 shape 删除后重跑 `table_check.py`，退出码 5、`tables=0`、`missing_table_pages=[4]`（负向与正向断言都在自测第 9 项 `page_count:template_11p` 内，不新增文件、不新增 check 项）。

未验证的部分也写清楚：双栏论文的阅读顺序只做近似、扫描件图注可能提不出图、4:3 模板未实机验证。
这些都在 `LIMITS.md` 里，不用"应该能讲清"来凑。