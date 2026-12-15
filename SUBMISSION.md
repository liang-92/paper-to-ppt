# 提交说明

提交包版号：v0.7.0

包体：49 个文本文件；包内未压缩总字节 400681（含本文件，与包外 05_四件套.json 一致）。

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

同一篇论文、同一模板、同一页数上限（真实运行，命令见 `examples/README.md`）：

| 指标 | naive 基线 | 本技能 |
|---|---|---|
| 页级证据覆盖率 | 0.0 | 1.0 |
| 数字可回溯率 | 0.0 | 1.0 |
| 备注有效率 | 0.0 | 1.0 |
| 平均每页字数 | 213.0 | 114.5 |
| 文本框溢出率 | 0.0（仅 2 页，牺牲页数） | 0.0（8 页满规模） |

A 主用例 8 页 `status=ok`：`degraded_pages=0`（`pages[].status` 全部为 `ok`），`deviation_pages=8`（每页至少一条 info 级模板归一化记录：`BODY_BOX_RESIZED`、`FOOTER_TEXTBOX`，图片页另有 `PICTURE_NO_PLACEHOLDER` 或 `CAPTION_TEXTBOX`），`warn_pages=0`，`all_pages_degraded=false`，`limits=[]`。模板版式仍在：`template_layout_pages=8`、`template_placeholder_pages=8`、`template_textbox_only_pages=0`。

稳健性（v0.7.0 真实运行，`selftest/run_selftest.py` 输出 `passed=24, failed=0, determinism=true`）：

- 实验型/综述型/理论型论文各跑三次，页数 8/7/7，结构快照一致。
- 加密 PDF：`status=failed`、`PDF_ENCRYPTED`，0 页，不产出假 PPT。
- 模板无正文占位符：8 页照常交付，第 2–8 页共 7 页走文本替代并记 `BODY_PLACEHOLDER_MISSING`，第 1 页封面仍用模板副标题。
- 模板字体不存在：导出件记录实际替换字体，未崩版。
- 页数上限 4：`page_count=4`，未超限。

未验证的部分也写清楚：双栏论文的阅读顺序只做近似、扫描件图注可能提不出图、4:3 模板未实机验证。
这些都在 `LIMITS.md` 里，不用"应该能讲清"来凑。