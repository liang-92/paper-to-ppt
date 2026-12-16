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
| D1-09 | P2 | `deviations` 里 `info` 级别的归一化动作把每页都标成 `degraded` | `result.json` 8/8 页 degraded | 偏差分 `info`/`warn`，只有 `warn` 影响页面状态 | 8 页中 3 页 `ok`，5 页 `degraded`；`warn` 偏差落在 3/4/5/6 页 |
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
| D1-26 | P0 | 模板自带页未删除，计划 8 页、模板 11 页会输出 19 页 | 11 页模板用例 | `deck_build.py` 建稿前清空模板 slides，记 `template_slides_removed` | 计划 8 页、模板 11 页输出 8 页；`template_slides_removed=11` |
| D1-27 | P0 | `page_count` 用计划页数，自报 8、PDF 实际 11 仍给 `ok` | 手工把 PDF 扩到 11 页 | `make_result.py` 读最终 PDF `pdf_page_count`，不一致记 `PAGE_COUNT_MISMATCH` | 11 页 PDF → `status=partial`、`page_count=11`、失败码命中 |
| D1-28 | P1 | 渲染器身份是 fake stub，门禁不认 | `environment.selected=office-renderer(fake_stub)` | 关闭 stub 环境变量，真实 LibreOffice 跑通；`preview.png` 从最终 PDF 首帧渲染 | `selected=libreoffice`、`renderer_is_stub=false`、`preview_ok=true` |
| D1-29 | P1 | 导入 deck 的 result.json 只有 5 个 typography 字段，四项字号只在 import_report | 起始 deck 8p 结果 | `starting_deck.finalize()` 合并 `import_report.typography` 四项 | `deck_min=9.0`、`text_min=28.0`、`floor=13`、`pages_at_font_floor_count=0` |
| D1-30 | P1 | `degraded_pages` 把 info 级偏差也算进去，`all_pages_degraded` 用偏差页而不是页面状态，导致 5 页 degraded / 3 页 ok 却报 8/8 全降级 | 主用例 `pages[].status` 5 degraded、`degraded_pages=8`、`all_pages_degraded=true` | result.json 分开 `degraded_pages`（只数 status=degraded）与 `deviation_pages`（任意偏差）；`all_pages_degraded = all(p.status=="degraded")`；`ALL_PAGES_DEGRADED` 只在 8/8 status 全 degraded 时出现；`PICTURE_NO_PLACEHOLDER` 归 info，表格页不再误报 `FIGURE_ASSET_MISSING`；长要点按五行的真实溢出保护 | 主用例 `status=ok`、`degraded_pages=0`、`deviation_pages=8`、`all_pages_degraded=false`、`limits=[]`；1 页 degraded 用例 false + `PAGE_DEGRADED`；8/8 用例 true + `ALL_PAGES_DEGRADED` |
| D1-31 | P2 | 62 字要点阈值被当成版面降级判据，实际 PDF 没有溢出却标记 degraded | 第 3/8 页 `bullet_len_ok=false`，`overflow_pages=[]` | `fit_check.py` 保留 `bullet_len_advisory` 作为内容建议，`checks.ok` 只由真实几何/锚点/数字/备注/图件决定；`deck_build.clamp_bullets` 放到五行，避免长句被两行截断 | 主用例 8 页 `fit.status=ok`，`real_overflow_pages=[]`，第 3 页 103 字要点完整保留 |
| D1-32 | P1 | 第 5 页表 1 只有文本锚点，`table_check.json` 为 `tables=0`、`rows=[]`，第 5 页 0 个表格，但 `source_trace` 仍写图/表绑定 3/3 | 主控核验 `deck.pptx` 第 5 页与 `table_check.json` | `paper_index.py` 新增 `parse_table_grid()` 还原 `columns/rows/grid_bbox`（不跨表注）；`deck_build.py` 用 `python-pptx` 插入 `T_table` 并记 `TABLE_INSERTED`；`table_check.py` 对 `tab:` 锚点页断言 `tables>=1`、`rows/cols>=2`、`nonempty_rows>=2`，缺表进 `missing_table_pages`、退出码 5；`make_result.py` 记 `TABLE_MISSING` 与 `pages[].table`；`source_trace.py` 要求 `table_rendered=true` 才计表绑定 | 主用例第 5 页 `T_table` 3 行 2 列（条件/降解率、5% N, 350 ℃ 96.4%、10% N, 350 ℃ 92.3%）；`table_check.json` `tables=1`、`tab_pages=[5]`、`missing_table_pages=[]`、`ok=true`；删除表格 shape 后退出码 5、`missing_table_pages=[4]`；自测 25/25、`determinism=true` |
| D1-33 | P1 | `PICTURE_NO_PLACEHOLDER` 在代码归 info，但 spec/USAGE 存在写成警告降级的风险 | 同一包两套口径会误报 `degraded` | `references/template-spec.md` 明确列为 info、第 41 行通用规则只对 warn 生效；`USAGE.md` 写“页面 ok 且带 PICTURE_NO_PLACEHOLDER，属 info 级归一化，不置 degraded”；`SUBMISSION.md` 与 `result_evidence.json` 同口径 | 主用例 `warn_pages=0`、`degraded_pages=0`、`pages 3/5/6 status=ok` |

复测汇总（v0.7.2）：`python selftest/run_selftest.py --fixtures examples/_fixtures/base --out examples/_run/selftest2` → `{"passed": 25, "failed": 0, "determinism": true}`。
当前 P0 = 0，P1 = 0，P2 = 0。