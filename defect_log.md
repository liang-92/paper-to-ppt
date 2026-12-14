# 缺陷记录

编号规则：`D<轮次>-<序号>`。级别：P0 阻断交付，P1 影响评分点，P2 体验问题。
退出条件：P0 与 P1 清零。下表所有条目均已修复并复测，复测命令与结果见"证据"列。

| 编号 | 级别 | 现象 | 证据 | 修复 | 复测 |
|---|---|---|---|---|---|
| D1-01 | P0 | 章节树把正文里的行内编号（`2.2 复合材料制备。…`）识别成标题，出现 14 个假章节，摘要被切碎 | `paper_index.json` 的 `sections` 达到 14 条，`sec:2.85` 等来自 "2.85 eV。" | `is_heading` 增加句读否决与字号档位；数字标题要求后缀无句读、无单位前缀 | 实验型论文 `sections=6`，标题为 摘要/1 引言/2 材料与方法/3 结果与讨论/4 结论/参考文献 |
| D1-02 | P0 | 图件全部 `missing`：裁剪区域用图内坐标轴标签的行底定位，区域高度被算成负值 | `figures[].kind` 全为 `missing`，`drawing_hits=0` | 用字号 ≥ 0.88×正文的正文行定位裁剪上界，排除图注与图内标签 | 三张图 `kind=vector`，`asset` 有哈希，`drawing_hits` 4/5/3 |
| D1-03 | P1 | 正文跨行拼接留下空格噪声（"去除率 通常低于 40%"） | `page_plan.json` 要点文本 | 新增 `smart_append`：中文与中文之间不加空格，英文之间加一个 | 要点变为"去除率通常低于 40%" |
| D1-04 | P1 | 表页要点取到单元格数字，主张变成"样品 比表面积 (m/g) …" | 第 4 页 `claim` | 表锚点拆分 `text`（单元格，供数字白名单）与 `context`（表前后段落，供要点） | 第 4 页主张变为"XRD 图谱中 25.3° 处出现锐钛矿特征衍射峰" |
| D1-05 | P1 | 同一句话在方法页、证据页、结果页重复出现 | 第 7 页与第 4–6 页要点重复 | `pick_bullets` 增加 `avoid` 全局去重；结果页要求 ≥2 条新要点才建页 | `dropped_bullets=9`，跨页要点无 12-gram 重合 |
| D1-06 | P1 | 用 `Picture with Caption` 版式导致标题压在图片上、正文溢出屏幕 | 渲染截图：标题与正文重叠，正文超出页面 | 图片页改用 `Title and Content`，正文占左 45%、图片右栏、图注固定 `slide_h-82` | 逐页渲染 `overflow_pages=[]` |
| D1-07 | P1 | 页脚页码与章节编号被当成"页面数字"，导致全部页面 `number_bad` | `fit_report.json` 8 页全部命中 | 数字核对跳过 `T_footer`；图表公式与章节编号进白名单 | `number_bad_pages=[]` |
| D1-08 | P2 | 长要点把句号挤到下一行（"…有关" + "。"） | 第 5 页渲染 | 建稿时按两行截断（`BULLET_CLAMPED`），截断处不切数字 | 渲染无孤行标点 |
| D1-09 | P2 | `deviations` 里 `info` 级别的归一化动作把每页都标成 `degraded` | `result.json` 8/8 页 degraded | 偏差分 `info`/`warn`，只有 `warn` 影响页面状态 | 8 页中 4 页 `ok`，4 页仅因 `PICTURE_NO_PLACEHOLDER` 降级 |
| D1-10 | P1 | 加密 PDF 案例契约守卫报 `page_count 小于最小值 1`，与"失败案例 0 页"自相矛盾 | `contract_guard` 输出 `result.page_count: 小于最小值 1` | 契约示例改为 `minimum: 0`；失败案例如实写 0 页 | `edge_encrypted_pdf` 通过，`status=failed`、`PDF_ENCRYPTED` |
| D1-11 | P1 | 公式编号单独成行时不识别，理论型论文 `equations=0` | `case_theory_14p` 索引 | 增加"编号行 ↔ 同行公式行"配对，位图公式记 `kind=image` | `equations=3`，其中 `eq:3` 为 `image` |
| D1-12 | P0 | 字体写死 Microsoft YaHei，Linux 平台无此字体，导出后整体 fallback、版面失真 | 平台侧字体名与版面 | 新增 `fonts.py` 候选链与 `DECK_FONT_BLOCK`；选中字体写 `typography`；`fit_check` 按实际字体文件度量 | 屏蔽 YaHei 后 chosen=SimHei，7 页，实测溢出 0 |
| D1-13 | P1 | "0 页溢出"由自家估算器自证，缺少外部量具 | `fit_report` 与渲染结果可能不一致 | 新增 `pdf_overflow.py`，PDF 文本层 bbox 与安全区比对；不一致以实测为准 | 8 页用例 est=[] real=[] agree=true |
| D1-14 | P1 | 溢出判定安全区设 24/34pt，页脚与标题字身压线，8 页全判溢出 | `pdf_overflow.json` 首跑 `real=8` | 安全区改为左右上 18pt、页脚预留 8pt，并在文档写明口径 | 8 页 real=[]，负向样本仍能抓到第 8 页 |
| D1-15 | P1 | 摘要与结果数值打架时照搬摘要（30%），结论跟着错 | `conflict` 用例摘要页 | 新增 `conflict_check.py`，冲突以数据为准，摘要页剔除冲突要点 | conflicts=1，data_value=12，结论改为 12 个百分点 |
| D1-16 | P1 | 正文"图 2 给出了…"被当成图注，产生 `FIG_EXTRACT_FAILED` 假失败 | 长论文 `figures[].kind=missing` | 图注识别加 `ref_like` 否决（给出/展示/为/是…），并处理编号单独成行的情况 | 长论文 `failures=[]` |
| D1-17 | P2 | 同编号图/表在正文引用与图注各命中一次，证据页重复 | 长论文第 4、5 页都出现表 2 | 索引按编号去重，保留信息量更大的条目 | 每编号只保留一条，证据页不重复 |

| D1-18 | P0 | 字体候选链全是 Windows 字体（YaHei/SimHei/SimSun），Linux 容器一个都没有，中文必成方块 | 平台容器无 YaHei | 补 Noto/Source Han/文泉驿，cmap 逐字验证；无中文字体时英文降级 | Linux 真机选 Noto，284 字 0 缺；隔离字体目录后 PDF 汉字 0、8 页 |
| D1-19 | P1 | 字体变化导致 8 页变 7 页，页数与字体耦合 | 屏蔽 YaHei 后页数 7 | 页数先按案例锁定，再在页内求解；缩字号→减要点→合并（记原因） | YaHei/SimHei/Noto/DejaVu 四种环境均 8 页 |
| D1-20 | P1 | 页数"自适应"与 fixed slide count 冲突：长论文 10 页、案例要 8 页 | 长论文 10 页不合规 | 三级优先 `target_pages` > `template_pages` > 公式 | 长文 5584 字符强制 8 页，结果节 6→4，`page_merge_reason` 落盘 |
| D1-21 | P1 | 表格行高溢出（单元格文字都在页内，最后一行被页脚切）逃过 bbox 检测 | 20 行表格负向样本 | 新增 `table_check.py` 行高累计判定 | bottom=636 > safe=520，抓到第 11 页 |
| D1-22 | P1 | 文字压在图片上不属于 bbox 越界，原检测漏报 | 文字压图负向样本 | `pdf_overflow.overlaps()` 按相交面积/文本面积 ≥0.15 判 | cover=1.0，抓到第 10 页 |
| D1-23 | P2 | 合并页标题嵌套前缀、要点重复半句数字 | 长文第 7 页标题"结果对照：结果对照…" | `merge_page()` 统一去前缀、去截断变体、`merged_from` 记原页号 | 标题"结构与形貌 与 降解性能 与 讨论 对照"，number_check ok |
| D1-24 | P2 | `section_coverage` 把参考文献算进分母，0.833 虚低 | 实验论文 5/6 | 分母改论证链章节，输出 `section_coverage.md` 逐条列未覆盖与排除理由 | 5/5 与 7/7，uncovered=[]，参考文献进 `excluded` |
| D1-25 | P2 | 正文比值"1:0.4 至 1:1.2"被误判为编号标题 | 长论文章节树多出假节 | 编号标题否决 `:`/`：`/`至`/`比` | 假节消失，长论文 7/7 |

复测汇总：`python selftest/run_selftest.py` → `{"passed": 16, "failed": 0, "determinism": true}`。
当前 P0 = 0，P1 = 0，P2 = 0。