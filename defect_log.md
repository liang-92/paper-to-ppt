# 缺陷与修复记录

编号规则：`D<版本序号>-<序号>`。级别：P0 阻断交付，P1 影响核心效果，P2 体验或一致性。

本文件只记录可复现的真实失败模式、包内修复位置与本地验证结果；不记录非产品侧来源数据、具体用例编号或未经验证的对比结论。

## 基线：输入解析与建稿（v0.7.0）

| 编号 | 级别 | 失败模式 | 定位方式 | 修复 | 本地验证 |
| --- | --- | --- | --- | --- | --- |
| D1-12 | P0 | 字体写死 Microsoft YaHei，无该字体的 Linux 环境导出后整体 fallback、版面失真 | 渲染字体名与版面 | 新增 `fonts.py` 候选链与 `DECK_FONT_BLOCK`；选中字体写 `typography`；`fit_check` 按实际字体文件度量 | 屏蔽 YaHei 后 chosen=SimHei，7 页，实测溢出 0 |
| D1-18 | P0 | 字体候选链全是 Windows 字体（YaHei/SimHei/SimSun），无中文字体的环境中文必成方块 | 无中文字体环境复现 | 补 Noto/Source Han/文泉驿，cmap 逐字验证；无中文字体时英文降级 | Linux 真机选 Noto，284 字 0 缺；隔离字体目录后 PDF 汉字 0、8 页 |
| D1-32 | P1 | 第 5 页表 1 只有文本锚点，`table_check.json` 为 `tables=0`、`rows=[]`，但 `source_trace` 仍写图/表绑定 3/3 | 核对 `deck.pptx` 第 5 页与 `table_check.json` | `paper_index.py` 新增 `parse_table_grid()` 还原 `columns/rows/grid_bbox`（不跨表注）；`deck_build.py` 用 `python-pptx` 插入 `T_table` 并记 `TABLE_INSERTED`；`table_check.py` 对 `tab:` 锚点页断言 `tables>=1`、`rows/cols>=2`、`nonempty_rows>=2`，缺表进 `missing_table_pages`、退出码 5；`make_result.py` 记 `TABLE_MISSING` 与 `pages[].table`；`source_trace.py` 要求 `table_rendered=true` 才计表绑定 | 主用例第 5 页 `T_table` 3 行 2 列（条件/降解率、5% N, 350 ℃ 96.4%、10% N, 350 ℃ 92.3%）；`table_check.json` `tables=1`、`tab_pages=[5]`、`missing_table_pages=[]`、`ok=true`；删除表格 shape 后退出码 5、`missing_table_pages=[4]`；自测 25/25、`determinism=true` |

## v0.7.3 状态语义回归

| 编号 | 级别 | 失败模式 | 定位方式 | 修复 | 本地验证 |
| --- | --- | --- | --- | --- | --- |
| D1-34 | P0 | 新增 `insufficient_evidence` 枚举与多类 partial 触发器后，短材料/缺表/页数偏差等可出稿场景被降级 | 状态聚合复核 | `make_result.py` 收敛失败判定；`status_enum` 与 `common.py`/`run_pipeline.py`/示例移除 `insufficient_evidence`；材料限制改 `material.coverage_status=limited`、`material_notes`、`MATERIAL_LIMITED` 入 failures/limits；可出稿场景保留 `status=ok` | 主用例 rc=0、`status=ok`、8 页/PDF 8 页、表 1 真实 3×2；短材料 rc=0、`status=ok`、2 页/PDF 2 页、`MATERIAL_LIMITED`；自测 25/25 |

## v0.7.4 页数来源与短材料夹具

| 编号 | 级别 | 失败模式 | 定位方式 | 修复 | 本地验证 |
| --- | --- | --- | --- | --- | --- |
| D1-37 | P1 | `result.page_count_source` 在存在 PDF 时写 `"pdf"`，但 `page_count` 实际取计划页数，字段名与来源不一致 | 字段语义核对 | `make_result.py` 与 `starting_deck.py` 固定来源为 `"plan"`，`page_count=planned_page_count=len(pages)`；`pdf_page_count` 单列实际 PDF 页数；契约新增 `page_count_source_enum=["plan","pdf"]` 与 `page_count_semantics` 守卫 | `contract_guard.py` rc=0；主用例 `8/8/8/plan`、短材料 `2/2/2/plan` |
| D1-38 | P1 | 自测短材料夹具产出 1 页，与 `short_3p` 示例实测 2 页、`status=ok` 不一致 | 夹具结构对照 | 自测改为独立 `short_3p_fixture`（3 页输入、4 章节，对齐示例文本结构），断言 `fixture_pdf_pages_3`、`page_count=planned_page_count=pdf_page_count=2`、`page_count_source=plan`、`output_pdf_pages_2`、`status=ok` | `selftest/run_selftest.py` 25/25、`determinism=true`；短材料 3 页输入 → 2 页稿与 2 页 PDF |

## v0.7.5 页数语义与证据结构

| 编号 | 级别 | 失败模式 | 定位方式 | 修复 | 本地验证 |
| --- | --- | --- | --- | --- | --- |
| D1-39 | P0 | 顶层 `page_count` 仅报计划页数，与“最终成稿页数”语义不一致；`page_count_source` 仅在 `plan/pdf` 间取值 | 契约字段核对 | `common.py` 增 `pptx_page_count()` 与 `["pptx","pdf","none"]`；`make_result.py`/`starting_deck.py`/`run_pipeline.py` 顶层 `page_count` 取最终 PPTX 实际页数；`planned_page_count` 独立；`contract_guard.py` 重写页数守卫 | 主/短用例 `page_count=planned=pdf`，来源均为 `pptx`；计划 8 页/deck 7 页合成守卫 rc=0 |
| D1-40 | P1 | 主线/角色、备注去重、模板偏差、页码锚点、图表引用编号缺结构化审计 | 审计字段审查 | `deck_build.py` 页脚加 `T_role_tag`；`make_result.py` 新增 `narrative`/`notes_audit`/`template_audit`/`page_anchor_summary`/`figure_ref_audit`；`source_trace.py` 扩展图/表引用解析、编号一致与论文页码锚点；非通过项只写 limits 不改主状态 | 主用例 `clarity_pass=true`、`notes_audit.pass=true`、`deviations_total=22`、`page_anchor_pass=true` 7/7、`figure_ref_audit` 4/4 |
| D1-41 | P1 | `coverage=1.0` 与 `coverage_status=limited` 同名字段易语义冲突 | 覆盖字段审查 | `result.json` 删除 numeric `coverage` 别名，改为 `slot_fill_rate` 与 `content_coverage`，新增 `coverage_semantics`；`run_pipeline.py` 摘要同步 | 短材料 `coverage_status=limited`、`slot_fill_rate=1.0`、`coverage_semantics.consistent=true`，`status=ok` |
| D1-42 | P1 | naive 基线未清模板自带页导致基线页数虚高，缺原始输出保存 | 基线复核 | `baseline_compare.py` 先 `clear_template_slides`，优先摘要章节否则最长章节，写 `baseline_raw.json` 保存基线/技能逐页原文与快照哈希；根 `gain_report.json` 重生成 | 主用例基线 1 页、技能 8 页；覆盖 0→1、数字可回溯 0→1、备注 0→1 |

## v0.7.6 图表锚点与整段搬运

| 编号 | 级别 | 失败模式 | 定位方式 | 修复 | 本地验证 |
| --- | --- | --- | --- | --- | --- |
| D1-45 | P1 | 表锚点页 tables=0、table_refs_resolved 不足；图锚点漏图 | 逐页锚点审计 | `paper_index.py` 解析 Markdown/对齐/短/不齐列网格；`deck_build.py` 插入原生 GraphicFrame table 与 picture；`source_trace.py` 逐页绑定图/表引用 | 表/图 refs resolved==total；主用例 8 页原生表/图在位 |
| D1-47 | P1 | 目标 3 页只出 1 页仍 ok；无文字 PDF 仍 ok 生成泛化封面；缺表/追溯不完整仍 ok | 边界用例复跑 | `make_result.py` 由阻断项驱动状态（PAGE_COUNT_TARGET_MISMATCH、TABLE_MISSING、FIGURE_MISSING、SOURCE_TRACE_INCOMPLETE、EVIDENCE_PAGES_LT_MIN、NO_TEXT_LAYER、INDEX_FAILED 等）；`paper_index.py` 无文字层直接失败不建稿 | 目标页数失配、缺表、无文字层等边界均返回预期状态或无 deck |

## v0.7.8 失败出口契约

| 编号 | 级别 | 失败模式 | 定位方式 | 修复 | 本地验证 |
| --- | --- | --- | --- | --- | --- |
| D1-49 | P0 | 加密与无文字层的失败出口中 `pptx_path`、`pdf_path`、`pdf_page_count` 三键存在但值为 null，契约检查报 `MISSING_REQUIRED` | 失败出口契约检查 | `run_pipeline.py` 的 `abort_result` 写 `not_generated` 哨兵、`pdf_page_count=0`、`page_count=0`、`planned_page_count=0`、`page_count_source="none"`、`pages=[]`、`limits` 含 `PIPELINE_ABORTED` 与 `no_deck_generated:<CODE>`；`make_result.py` 同步非 null 取值 | 加密/无文字层各 3 次：13/13 必填非 null、契约 0 违规、输出无 pptx/pdf |
| D1-50 | P1 | `artifacts.paper_index` 固定指向未生成文件，失败出口属悬空引用 | 产物清单检查 | 新增 `existing_artifacts()` 只收真实文件；无产物时 `artifacts={}` 并记 `NO_ARTIFACTS_GENERATED`，部分产物记 `ARTIFACTS_PARTIAL:<keys>` | 失败出口 artifacts 只含真实 `paper_index.json`，守卫 0 违规 |

## v0.7.9 状态一致性与边界显式化

| 编号 | 级别 | 失败模式 | 定位方式 | 修复 | 本地验证 |
| --- | --- | --- | --- | --- | --- |
| D1-52 | P0 | 短材料 `status=ok` 但含 `NO_SECTION`、`POINT_COVERAGE_LOW=0.0`；五页主用例含 `POINT_COVERAGE_LOW=0.727` | 状态与失败码一致性检查 | `make_result.py` 定义 `POINT_COVERAGE_MIN=0.9`；可评要点为 0 记 `null/evaluable=false`，不误报低覆盖 | 短材料 0 可评要点不回退；审计计数写入结果 |

## v0.7.10 边界夹具与独立断言

| 编号 | 级别 | 失败模式 | 定位方式 | 修复 | 本地验证 |
| --- | --- | --- | --- | --- | --- |
| D1-53 | P1 | 4:3 模板、英文论文、双栏栏块顺序、复杂表、超长要点与表格负例缺少逐页可复跑证据 | 边界夹具审查 | `selftest/run_selftest.py --section boundary` 对 8 类各跑 3 次，逐页记录 coverage/图片比例/溢出/PDF 页数；独立断言不 import 生成器核对 evidence_map、数字/图号与备注 | 边界 `passed=8, failed=0, determinism=true`；独立断言全过 |

## v0.7.11 封面、标题标点与去重

| 编号 | 级别 | 失败模式 | 定位方式 | 修复 | 本地验证 |
| --- | --- | --- | --- | --- | --- |
| D1-54 | P2 | 封面副标题与主标题间距偏紧；主标题末尾保留源句逗号；短材料页 2 出现仅空格差异的重复句 | 渲染与内容复核 | `deck_build.py` 扩大标题占位符并下移副标题；`page_plan.py` 清理悬空尾部标点并保留可追溯原文前缀；`bullet_key()`/`dedup_bullets()` 去空白小写去重；运行期 `p2_regression` 夹具回归 | 封面 PPTX 间距 18.0pt、PDF 约 48.7pt；标题尾标点可追溯；短材料页 2 去重后 1 条 |

## v0.7.13 输入入口、PDF 后端链与复杂表裁剪

| 编号 | 级别 | 失败模式 | 定位方式 | 修复 | 本地验证 |
| --- | --- | --- | --- | --- | --- |
| D1-57 | P0 | `case.json` 用 `paper_path`/`material_path` 等别名或带嵌套 `input/` 相对路径时 KeyError 或找不到 PDF；无参数运行未探测标准目录 | 别名案例与默认入口演练 | `common.py` 统一路径解析：论文键兼容 `paper/material/material_pdf/paper_path/paper_pdf/pdf/source_pdf/input_pdf`，模板键兼容 `template/template_path/template_pptx/deck_template`，起始 deck 兼容 `starting_deck/starting_pptx/source_deck`；相对路径按 case 目录及 `input/`、父级 `input/` 解析；缺省递归找唯一 PDF/非源 `.pptx`，多解优先名含 paper/material/input，仍多解结构化 `PDF_INPUT_AMBIGUOUS`；`run_pipeline.py` 未给 `--case` 探测 `/input/case.json`、`/input/input/case.json`，`--work=/app/work`，输出默认 `/app/output`，无 case 写 `CASE_NOT_FOUND` 退出 2 | 嵌套相对路径案例与默认入口演练 `status=ok`；空输入目录结构化失败无 traceback |
| D1-58 | P0 | `pymupdf/fitz` 缺失即 `PDF_LIB_MISSING`；仅有 `pdftotext/pdfinfo` 无渲染器时整单无法出索引 | 模拟禁用 pymupdf 与仅文本工具链 | `paper_index.py` 采用后端链 `pymupdf/fitz → environment/resources.yaml` 声明的 `pdf-text-tool`/`pdf-render-tool` `→ pdftotext -layout/pdfinfo/pdftoppm/pdfimages → pypdf`（仅文本）；命令行后端 `_CliPage.get_drawings()` 用 pdftoppm 渲染像素扣除文本行框检测图形带；`Rect` 修复 tuple/list 解包；`pdftotext` 同行紧邻单元格合并后再聚类恢复表网格。文本可用但无渲染器时图写 `kind="unavailable"`、`asset_status="unavailable_no_renderer"`、limits `FIGURES_UNAVAILABLE_NO_RENDERER`，不造假图；全部文本后端缺失/无文字层/加密无密码才 failed | 禁用 pymupdf 时 `backend=cli`、3 图与表恢复、有效 deck `status=ok`、PDF 字段诚实；仅 `pdftotext/pdfinfo` shim 时索引与有效 deck 仍 `status=ok` 且无假图 |
| D1-59 | P1 | 合并单元格/缺格/多层表头/跨页续表/纯图片表写 `TABLE_UNSUPPORTED` 并把有效稿降 `partial` | 边界表夹具与合并表案例 | 复杂表改为 `kind="table"`、`table_mode="image_crop"`：裁表区/整页/整栏为 `assets/table_<n>.png`，写 `asset/asset_sha256/bbox/source_page/caption/crop_scope`、limits `TABLE_CROP_AS_IMAGE`；`page_plan.py` 插证据页配题注/编号/来源页，`deck_build.py` 插图，`table_check.py` 按资产哈希核对页面图片；无渲染/图像写 `table_mode="text_unavailable"`、limits `TABLE_TEXT_UNAVAILABLE` 不阻断；仅契约要求原生表未满足记 `NATIVE_TABLE_REQUIRED_UNMET`；`make_result.py` 不再将 `TABLE_UNSUPPORTED` 列硬阻断 | 边界 3 表均 `image_crop`、资产与页面图片 sha256 一致、`status=ok` 且无阻断码；无渲染器表 `text_unavailable` 仍有效出稿；真实缺必需表/溢出仍 partial |
| D1-60 | P2 | 文档仍引用旧版本号与旧表格阻断语义 | 全包文本检索 | `SKILL.md`/`README.md`/`SUBMISSION.md`/`LIMITS.md`/`USAGE.md`/`CHANGELOG.md`/`defect_log.md`/`innovation.md`/`references/`/`gain_report.json`/`examples/result_evidence.json` 更新到 v0.7.13 并改为中性本地验证说明 | 关键词与版本检索通过，合规扫描通过 |

## v0.7.12 状态语义拆分与文档净化

| 编号 | 级别 | 失败模式 | 定位方式 | 修复 | 本地验证 |
| --- | --- | --- | --- | --- | --- |
| D1-55 | P2 | 辅助审计（来源追踪、数字/图号审计、要点覆盖、PDF 页数偏差、材料有限）与无真实渲染器被当作顶层 `partial` 阻断项，有效成稿被降级 | 状态聚合源码审查 | `make_result.py` 拆分交付状态与审计/验证状态：仅有效 deck 缺失/损坏、必需图表缺失、`TABLE_UNSUPPORTED`、`NO_SECTION`、真实溢出、明确页数失配、`NOTES_SOURCE_MISMATCH`、契约 PDF 导出失败等硬缺陷阻断；辅助审计写 `warnings`/`audit_failures`，无渲染器/桩渲染写 `verification_limited`/`export_unverified`，`status_detail` 分列三类状态 | 辅助 trace 告警仍 `ok`；无渲染器 `ok` 且 PDF 字段诚实；缺必需表/真实溢出/目标页数失配 `partial`；损坏 deck `failed`；既有自测与边界不回退 |
| D1-56 | P2 | 包内文档残留非产品侧来源标识、具体用例编号、历史评价数据与未经验证的跨实现对比话术 | 全包文本检索 | `SKILL.md`/`README.md`/`SUBMISSION.md`/`LIMITS.md`/`CHANGELOG.md`/`innovation.md`/`defect_log.md`/`gain_report.json`/`references/`/`examples/README.md` 改为中性产品与本地验证说明，保留真实失败模式、输入限制与边界；`gain_report.json` 保持 script_baseline 与实测增益 0.0 | 关键词扫描无非产品侧来源数据/用例编号/跨实现对比残留；合规扫描通过 |
## v0.7.14 解析致命失败退出码与后端预检

| 编号 | 级别 | 失败模式 | 定位方式 | 修复 | 本地验证 |
| --- | --- | --- | --- | --- | --- |
| D1-61 | P1 | 解析阶段致命失败（无文本层/加密/全部后端缺失）写出 `status=failed` 但进程 rc=0，与 USAGE 返回码表不符 | 复现三组输入并读 rc | `run_pipeline.py` 抽出 `exit_code_for`，`status=failed` 所有分支返回 2；`abort_result` 写 `failure_code`/`failure_codes`；`paper_index.py` 补 `json` 导入 | 无文本层/加密/全后端缺失/缺 case 均 rc=2 且结构化失败；正常与仅缺渲染器 rc=0 |
| D1-62 | P1 | 全部文本后端不可用时先裸调 `pdfinfo`，报 `No such file or directory` 并被归类 `INDEX_FAILED` | PATH 清空且屏蔽 pymupdf/pypdf | `_CliDoc` 初始化先探测 `pdfinfo`/`pdftotext`/`pdftoppm`/`pdfimages`/声明命令/`pypdf`，文本链不完整抛 `PDF_LIB_MISSING` 并列出工具可用性；`_run` 受控捕获执行异常；全部调用用探测路径 | `PDF_LIB_MISSING` 写入 index/result，detail 含工具状态；文本可用仅缺渲染器仍 rc0/`status=ok`/`NO_PAGE_RENDERER` |


## v0.7.15 显式入口结构化失败与无渲染器复合表

| 编号 | 级别 | 失败模式 | 定位方式 | 修复 | 本地验证 |
| --- | --- | --- | --- | --- | --- |
| D1-63 | P0 | 显式 `--case` 指向缺失/不可读/目录或损坏 JSON 时 `common.load_case`/`common.read_json` 抛 `FileNotFoundError`/`JSONDecodeError`，rc=1、裸 Traceback、无结构化 `result.json` | 显式缺 case 与坏 JSON 子进程复现 | `common.py` 新增 `CaseLoadError` 与 `load_case_checked(path)`：缺失/不是普通文件/不可读/非 UTF-8 抛 `CASE_NOT_FOUND`，损坏 JSON/顶层非对象抛 `INPUT_INVALID`（detail 含解析位置与原因）；`run_pipeline.py` 捕获后写 13 项非空失败 `result.json`、stdout 一行简洁 JSON、rc=2；`paper_index.py` 等 `--case` 入口统一捕获并结构化输出 | 显式缺 case：rc=2、`failure_code=CASE_NOT_FOUND`、13 项非空、stderr 空；坏 JSON：rc=2、`failure_code=INPUT_INVALID`、detail 含解析错误、无 Traceback；既有 `v0713`/`v0714` 缺 case 与解析失败回归 55/55 全过 |
| D1-64 | P1 | 文本可提取但无页面渲染器时，复合表（grid 为空或 `parse_table_grid` 返回 None）落成 `kind="text_region"`/`table_mode="native_text"` 空表，limits 记 `TABLE_MISSING`/`BLOCKING:TABLE_MISSING`，`status=partial`，且无图时缺 `FIGURES_UNAVAILABLE_NO_RENDERER` | 仅 `pdfinfo/pdftotext` 的 PATH shim + 禁用 `pymupdf`/`pypdf` 复跑复合表夹具 | `paper_index.py` 为无可靠网格但区域有文本的复合表设置 `special_reason=COMPLEX_TABLE_GRID_UNRELIABLE` 并走既有降级分支：`kind="table"`、`table_mode="text_unavailable"`、`asset_status="unavailable_no_renderer"`、保留题注/来源页/上下文与 `unsupported_reasons`，索引与结果 limits 追加非阻断 `TABLE_TEXT_UNAVAILABLE`；无渲染器且无图时追加 `FIGURES_UNAVAILABLE_NO_RENDERER`；`make_result.py` 继承索引 limits，`table_check.py` 不把 `text_unavailable` 当缺表；有渲染器仍优先 `image_crop`，不伪造图片 | 无渲染器默认探针与合成夹具：rc=0、`status=ok`、`blocking_codes=[]`、表 `text_unavailable`、limits 含 `TABLE_TEXT_UNAVAILABLE`/`FIGURES_UNAVAILABLE_NO_RENDERER`、无 `TABLE_MISSING`；有渲染器边界夹具 3 表仍 `image_crop` |
## v0.7.16 truthy 空网格复合表 exact token 收口

| 编号 | 级别 | 失败模式 | 定位方式 | 修复 | 本地验证 |
| --- | --- | --- | --- | --- | --- |
| D1-65 | P1 | 无渲染器复合表在 `parse_table_grid` 返回 truthy dict 但 rows/columns 为空（双层表头+缺格+空单元格）时已降级 `text_unavailable`，但 `unsupported_reasons` 仅含三个细分原因，缺少承诺的 `COMPLEX_TABLE_GRID_UNRELIABLE` | 只读独立探针输入 + PATH 仅保留 `pdfinfo/pdftotext`、`PYTHONPATH` 阻断 `pymupdf/pypdf`、`--skip-pdf` 复跑，对照 truthy grid 分支 | `paper_index.py` 将 `grid` falsy 与 truthy-but-empty/带网格细分原因统一归入 `grid_unreliable`，`special_reason=COMPLEX_TABLE_GRID_UNRELIABLE`；无渲染器 `text_unavailable` 分支主列表精确写 `["COMPLEX_TABLE_GRID_UNRELIABLE"]`，细分原因与跨页原因写入仅非空时出现的 `unsupported_reasons_detail`；`image_crop` 分支保留细分原因并追加该 token；正常 `native_text` 不触发 | 新增 `v0716_regressions_check` 3 项：truthy 空网格无渲染器完整字段与精确 token（旧代码此断言失败，修复后通过）、有渲染器 `image_crop` 保留、简单表 `native_text` 不误判；全量自测 58/58、独立断言 19/19 |
