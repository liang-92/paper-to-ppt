# 创新点

判据：每个创新点都要能被第三方按"证据位置"复跑出同样的结果，而不是设计说明。

## 1. 页级证据锚点：把"引用"变成可执行约束

- **基础做法**：把摘要按句切块贴进页面，图位放占位块；页面文字与论文之间没有可检验的对应关系。
- **我们的做法**：`paper_index.py` 为每个图、表、公式、章节生成锚点，锚点带 `text`（可引用的原文）与 `page`（论文页码）。
  页面上的每个数字必须能在其绑定锚点的 `text` 里逐字符找到（去千分位、统一负号，单位随数字比较，不做换算与取整）。
  找不到就 `numbers_traceable=false`，该页 `degraded`，`fit_report.json` 列出未匹配键。
- **证据位置**：`scripts/paper_index.py` 的 `collect_page`/锚点构建；`scripts/fit_check.py` 的 `content_checks`；
  `scripts/common.py` 的 `number_consistency`、`citation_numbers`。
  实跑证据：`selftest/_run/p1/fit_report.json` 中 `number_bad_pages: []`；基线对照 `gain_report.json` 中
  `数字可回溯率 baseline=0.0 → skill=1.0`。
- **边界**：锚点文本来自 PDF 抽取，扫描件或字体缺 ToUnicode 时会整体失败，此时如实降级不猜数。

## 2. 占位符继承 + 偏差账本：模板只读，但每次偏离都有账

- **基础做法**：新建空白页自己摆文本框，母版字体配色形同虚设；或者说"模板会兜底"而不做核对。
- **我们的做法**：先按版式名匹配模板版式，只写 `title/body/picture` 占位符；占位符缺失或几何不适用时，
  按同一套边距规则（边距 46pt、正文顶边 112pt、图注 `slide_h-82`）新排，并把每个动作记进 `deviations.json`，
  分 `info`（归一化动作）与 `warn`（真实降级，影响页面 `status`）。
  建稿后立即生成 `deck_snapshot.json`（页级文本、几何、图片哈希、备注、母版哈希），可逐页 diff。
- **证据位置**：`scripts/deck_build.py` 的 `build`/`snapshot_deck`/`master_hash`；`references/template-spec.md` 偏差码表。
  实跑证据：`selftest/_run/selftest/edge/edge_no_body_placeholder` 产出 `BODY_PLACEHOLDER_MISSING`，8 页中第 2–8 页共 7 页 `status=degraded`（封面仍用模板副标题），`degraded_pages=7`、`deviation_pages=8`、`all_pages_degraded=false`、顶层 `status=ok`、`failure_codes=[PAGE_DEGRADED]`（逐页降级只作记录，不阻断主状态），不误带 `ALL_PAGES_DEGRADED`；
  `edge_missing_font` 的 `pdf_report.json` 记录实际替换字体 `Calibri`，未崩版。
- **边界**：模板用图形组合伪造文本框时不识别，会走 `BODY_PLACEHOLDER_MISSING` 降级路径。

## 3. 预算先行的页序规划 + 备注与正文分离生成

- **基础做法**：按论文段落顺序搬运，页数不受控；备注直接复制页面文字。
- **我们的做法**：先算 `budget = max_pages - 固定页 - 收尾页`，再决定证据页数；不够时合并支撑页而不是压字号。
  要点按"含数字、含结论动词、长度适中"打分抽取，跨页 12-gram 去重（同一句话不会在两页出现）；
  示意图（图注含"示意/流程/路线/架构"）强制归方法页，不当实验证据。
  备注写成"过渡/强调/补充证据"三段，与页面文字做 12-gram 重合检查，重合即降级并记 `notes_ok=false`。
- **证据位置**：`scripts/page_plan.py` 的 `build_plan`/`pick_bullets`/`make_notes`；`references/outline-template.md`。
  实跑证据：`gain_report.json` 中 `备注有效率 baseline=0.0 → skill=1.0`、`平均每页字数 209.7 → 106.9`（n=3 均值；主用例 137.0 → 96.4），`baseline_raw.json` 保留基线/技能逐页原文与快照哈希；
  `page_plan.json` 中 `dropped_bullets` 记录被去重丢弃的句子数。
- **边界**：要点是抽取式而非生成式，遇到论文只给结论不给中间句时，页面会显得"原料不足"；
  这是刻意选择——宁少写，不编造。

## v0.7.11 更新

- 封面间距：`deck_build.py` 扩大封面标题占位符高度并下移副标题，平台 `p1-six` 副标题与主标题不再贴合；PPTX 间距 18.0pt、PDF 实测约 48.7pt。
- 标题尾标点：`page_plan.py` 清除标题/claim 尾部悬空软标点，保留 source_trace 可追溯原文前缀，不改变原文事实。
- 要点去重：`bullet_key()`/`dedup_bullets()` 以去空白小写键去重，短材料页 2 不再出现仅空格差异的重复句；仍保持 `point_coverage=null`、`evaluable=false`。
- 包内回归：`p2_regression` 运行期夹具（不新增包内文件）并入既有 core 检查与独立断言，覆盖标题尾逗号、短材料去重、封面间距；`gain_report.json` 保持 non-agent/real_agent_arm=false/measured_gain=0.0。

## v0.7.10 更新

- 状态与失败码一致：`POINT_COVERAGE_MIN=0.9` 阈值下 `NO_SECTION`、`POINT_COVERAGE_LOW`、`TABLE_MISSING`、`TABLE_UNSUPPORTED`、`TABLE_REF_UNRESOLVED` 等阻断码同步写入 `failures`/`limits` 并降 `partial`；三组表格负例（题注跨页、纯图片表格、不存在表号引用）均产生预期 `TABLE_*` 失败码，不静默 `ok`。
- 双栏栏块排序修复（左栏行 x0 判定，marker 顺序严格左栏先于右栏）；合并/跨页/多层表输出 `TABLE_UNSUPPORTED` 且不建伪表；超长要点只出现 `BULLET_SPLIT`，保留 0.63、12.450 等小数 token；补 4:3 模板与位图公式 `eq:` 锚点；英文模式 PDF 无汉字。
- 独立证据：`selftest/run_selftest.py --section boundary --workers 4` 对 8 类夹具各跑 3 次，结果写入当前 `--out` 的 `boundary_report.json`；`selftest/independent_assertions.py` 不 import 生成器，独立核对 evidence_map 覆盖率、数字/图号一致与备注不抄正文，结果写入当前 `--out` 的 `independent_assertions.json`；`examples/result_evidence.json` 记录当前版本证据索引与关键脚本 SHA256，不依赖包外 evidence 目录。
- `gain_report.json` 保持 `arm="non-agent"`、`real_agent_arm=false`、`measured_gain=0.0`，不把脚本基线写成 Agent 臂。

## v0.7.9 更新

- 双栏栏块排序（`paper_index.py` 将排序后的 per_page lines 传入 `collect_page`）、合并/缺格/多层/跨页表 `TABLE_UNSUPPORTED`、超长要点 `BULLET_SPLIT`、4:3 模板、公式位图锚点与 stub 渲染降级。
- 独立断言：`selftest/independent_assertions.py` 不 import 生成器独立核对 evidence_map/数字/图号/备注与当前运行目录；当前版本证据索引改由包内脚本与 `examples/result_evidence.json` 承载。
- `gain_report.json` 标 `arm="non-agent"`、`real_agent_arm=false`，不把脚本基线写成 Agent 臂。
