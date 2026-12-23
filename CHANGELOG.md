## v1.20.0 / 交付包 v0.7.16（truthy 空网格复合表统一记 COMPLEX_TABLE_GRID_UNRELIABLE）

包体：50 个文本文件；以包内 `compliance_check.py` 实测为准。

- 复合表网格判定统一：`scripts/paper_index.py` 对 `parse_table_grid` 返回空网格（`grid` 为 falsy 且区域有文本），以及返回 truthy dict 但 `rows`/`columns` 为空、无可用网格单元或带网格细分原因的不可靠网格（如双层表头、缺格、空单元格），统一设置 `special_reason="COMPLEX_TABLE_GRID_UNRELIABLE"`；无渲染器降级为 `table_mode="text_unavailable"` 时，`unsupported_reasons` 精确输出 `["COMPLEX_TABLE_GRID_UNRELIABLE"]`，既有细分网格原因改记独立诊断字段 `unsupported_reasons_detail`（仅非空时出现），不改变题注/来源页/上下文保留、limits 标记、无伪表与无 `TABLE_MISSING`/`BLOCKING:TABLE_MISSING` 行为。
- 正常表与裁图不回退：有可用 rows/columns 且无网格细分原因的简单表仍走 `kind="text_grid"`、`table_mode="native_text"`，不被误判为复杂表；有渲染器时同一复合表仍优先 `table_mode="image_crop"`，`unsupported_reasons` 保留细分原因并含 `COMPLEX_TABLE_GRID_UNRELIABLE`，`TABLE_CROP_AS_IMAGE` 与资产哈希不变。
- 回归：`selftest/run_selftest.py` 新增 `v0716_regressions_check` 3 项（truthy-but-empty grid 无渲染器完整字段与精确 token、断言细分诊断字段非空、limits/无 TABLE_MISSING；同一复合表有渲染器 image_crop 保留；简单表 native_text 不误判），各回归均运行期自造 PDF，不新增包内文件；全量自测 58/58（core 50 + boundary 8）、独立断言 19/19、既有 `v0713`/`v0714`/`v0715` 回归与三组外部案例不回退。
- 文档：`SKILL.md`/`README.md`/`SUBMISSION.md`/`USAGE.md`/`LIMITS.md`/`defect_log.md`/`innovation.md`/`references/rubric-map.md`/`examples/README.md`/`examples/result_evidence.json`/`gain_report.json` 同步 v0.7.16。

## v1.19.0 / 交付包 v0.7.15（显式 case 结构化失败与无渲染器复合表诚实降级）

包体：50 个文本文件；以包内 `compliance_check.py` 实测为准。

- 显式 case 入口统一校验：`scripts/common.py` 新增 `CaseLoadError` 与 `load_case_checked(path)`，集中校验路径不存在/不是普通文件/不可读/非 UTF-8/损坏 JSON/顶层非对象；不存在或不可读抛 `CASE_NOT_FOUND`，损坏 JSON 抛 `INPUT_INVALID`（detail 含 JSON 解析错误与 line/column）；`load_case` 保持兼容包装。
- 结构化失败：`run_pipeline.py` 新增 `case_load_failure_result`，捕获 `CaseLoadError` 后写完整 13 项非空 `result.json`（`case_id="unknown"`、`status="failed"`、`pptx_path/pdf_path="not_generated"`、页数字段 `0`、`page_count_source="none"`、`pages=[]`、`artifacts={}`、`failures=[{code,detail}]`、`limits=["PIPELINE_ABORTED","no_deck_generated:<CODE>"]`），退出码 2，stdout 仅一行简洁 JSON，输出目录同步 `result.json`；未给 `--case` 的缺省探测分支保持原有 `CASE_NOT_FOUND` 行为。`paper_index.py` 及 `contract_guard.py`/`page_plan.py`/`deck_build.py`/`make_result.py`/`starting_deck.py`/`baseline_compare.py` 等 `--case` 入口同步捕获并返回结构化失败，绝不抛裸 Traceback。
- 无渲染器复合表降级：`paper_index.py` 对 grid 为空但区域有文本、或 `parse_table_grid` 返回 None 的复合表（缺格/多层表头等）不再落成 `kind="text_region"`/`table_mode="native_text"` 空表，改为 `kind="table"`、`table_mode="text_unavailable"`、`asset_status="unavailable_no_renderer"`，保留 `caption`/`source_page`/`context` 与 `unsupported_reasons=["COMPLEX_TABLE_GRID_UNRELIABLE"]`，在索引与结果 limits 写非阻断 `TABLE_TEXT_UNAVAILABLE`（保留 `TABLE_TEXT_UNAVAILABLE:tab:N` 标签）；普通无原生表契约场景 `status=ok`，无 `TABLE_MISSING`/`BLOCKING:TABLE_MISSING`；仅契约显式要求原生表时记 `NATIVE_TABLE_REQUIRED_UNMET`。有渲染器或嵌入图时仍优先 `image_crop`；无渲染器且未识别到任何图时追加 `FIGURES_UNAVAILABLE_NO_RENDERER` 到 limits，不伪造图片。
- 回归：`selftest/run_selftest.py` 新增 `v0715_regressions_check` 5 项（显式缺失 case rc2+CASE_NOT_FOUND 结构化 result、显式坏 JSON rc2+INPUT_INVALID 无 Traceback、无渲染器复杂表 text_unavailable+TABLE_TEXT_UNAVAILABLE+FIGURES_UNAVAILABLE_NO_RENDERER 且 status=ok 无 TABLE_MISSING、有渲染器 image_crop 保留、文本可用无渲染器题注保留不伪表），全量自测 55/55（core 47 + boundary 8）、独立断言 19/19、既有 `v0713`/`v0714` 回归与三组外部案例不回退；不新增包内文件。
- 文档：`SKILL.md`/`README.md`/`SUBMISSION.md`/`USAGE.md`/`LIMITS.md`/`defect_log.md`/`innovation.md`/`references/rubric-map.md`/`examples/README.md`/`examples/result_evidence.json`/`gain_report.json` 同步 v0.7.15。

## v1.18.0 / 交付包 v0.7.14（解析致命失败退出码与 PDF 后端全缺失分类）

包体：50 个文本文件；以包内 `compliance_check.py` 实测为准。

- 致命失败退出码统一：`scripts/run_pipeline.py` 新增 `exit_code_for(result, guard)`，所有分支（`paper_index.py` 失败、`PLAN_FAILED`、正常收口、起始稿路径）对 `status=failed` 返回 rc=2，成功成稿或诚实降级且 `status∈{ok,partial}` 返回 rc=0；`abort_result` 写 `failure_code`/`failure_codes` 并保留索引失败 detail；`paper_index.py` 补 `import json` 修复结构化失败 stdout 为空导致的分类丢失；`__main__` 以 `sys.exit(main())` 传播退出码。USAGE 返回码表与实现一致。
- PDF 后端预检与分类：`scripts/common.py` `_CliDoc.__init__` 在调用任何外部 PDF 工具前用 `shutil.which`/`os.access` 逐项探测 `pdfinfo`/`pdftotext`/`pdftoppm`/`pdfimages` 及声明命令、`pypdf` 可用性，文本链不完整时结构化抛 `PDF_LIB_MISSING`，detail 列出已尝试工具与可用性；`_run` 捕获 `FileNotFoundError`/`PermissionError`/`OSError` 返回受控失败结果，所有 pdfinfo/pdfimages 调用使用探测到的绝对路径；文本工具可用仅缺渲染器仍 `status=ok` 并记 `NO_PAGE_RENDERER`。
- 回归：`selftest/run_selftest.py` 内合并 `v0714_regressions_check`（4 项：无文本层 rc2+`NO_TEXT_LAYER`、加密无密码 rc2+`PDF_ENCRYPTED`、全部文本后端缺失 rc2+`PDF_LIB_MISSING` 且 detail 含工具可用性、缺 case 继续 rc2+`CASE_NOT_FOUND`），全量自测 50/50；不新增包内文件。
- 文档：`SKILL.md`/`README.md`/`SUBMISSION.md`/`USAGE.md`/`defect_log.md`/`innovation.md`/`references/rubric-map.md`/`examples/result_evidence.json`/`gain_report.json` 同步 v0.7.14。

## v1.17.0 / 交付包 v0.7.13（输入入口、PDF 后端链、复杂表证据裁图与回归）

包体：50 个文本文件；以包内 `compliance_check.py` 实测为准。

- 输入与默认入口：`common.py` 统一解析论文/模板/起始 deck 路径别名，相对路径按 `case.json` 目录及 `input/`、父级 `input/` 解析；缺省在 case 目录与 `/input` 递归找唯一 PDF（排除模板/起始 deck），多解优先名称含 paper/material/input，仍多解结构化 `PDF_INPUT_AMBIGUOUS` 并列候选；模板缺省找唯一非源 `.pptx`。`run_pipeline.py` 未给 `--case` 探测 `/input/case.json`、`/input/input/case.json`，`--work` 默认 `/app/work`，`--output` 默认 `/app/output`，无 case 写 `CASE_NOT_FOUND` 退出 2，不抛裸异常。
- PDF 后端链：`pymupdf/fitz → environment/resources.yaml` 声明的 `pdf-text-tool`/`pdf-render-tool` `→ pdftotext -layout + pdfinfo + pdftoppm + pdfimages → pypdf`（仅文本）；修复 `Rect` tuple/list 解包；CLI 后端补齐基于 pdftoppm 渲染像素的 `get_drawings()` 图形带检测；`pdftotext` 同行紧邻单元格合并后恢复表网格。文本可用但无渲染/图像工具时仍产索引：图 `kind="unavailable"`、`asset_status="unavailable_no_renderer"`、保留题注与页码、limits `FIGURES_UNAVAILABLE_NO_RENDERER`，不造假图，有效 deck 不因此降级；只有全部文本后端不可用、无文本层或加密无正确密码才 failed（结构化错误码）。
- 复杂表证据裁图：合并单元格/缺格/多层表头/跨页续表/纯图片表不再写 `TABLE_UNSUPPORTED` 或降 `partial`；有渲染或嵌入图像时裁表区/整页/整栏为 `assets/table_<n>.png`，记 `kind="table"`、`table_mode="image_crop"`、`asset/asset_sha256/bbox/source_page/caption/crop_scope`、limits `TABLE_CROP_AS_IMAGE`；`page_plan.py`/`deck_build.py` 插入证据图并配原表题注/编号/来源页，`table_check.py` 按资产哈希核对页面图片，不生成伪表。无渲染/图像不可用时写 `table_mode="text_unavailable"`、limits `TABLE_TEXT_UNAVAILABLE`，保留题注锚点与来源页，不硬阻断；仅契约明确要求原生表未满足记 `NATIVE_TABLE_REQUIRED_UNMET`；`make_result.py` 阻断集合同步移除 `TABLE_UNSUPPORTED`，保留真实缺图/缺表、真实溢出、缺章、页数失配等阻断。
- 回归：现有 selftest 内合并 `v0713_regressions_check`（6 项：嵌套别名/默认入口/缺 case 结构化失败/禁用 pymupdf 的 CLI 链/仅文本无渲染器/复杂表 `image_crop` 且 `status=ok`），不新增包内文件；既有 core/boundary/独立断言与三组外部案例不回退。
- 文档：`SKILL.md`/`README.md`/`SUBMISSION.md`/`LIMITS.md`/`USAGE.md`/`defect_log.md`/`innovation.md`/`references/`/`gain_report.json`/`examples/result_evidence.json` 同步 v0.7.13 与中性本地验证说明。

## v1.16.0 / 交付包 v0.7.12（状态语义拆分与文档净化）

包体：50 个文本文件；以包内 `compliance_check.py` 实测为准。

- 交付状态与审计/验证状态拆分：`scripts/make_result.py` 新增 `status_detail`（`delivery_status`/`audit_status`/`verification_status`）、`warnings`、`audit_failures`、`verification_limited`、`export_unverified`、`pdf_required`；仅有效 `deck.pptx` 缺失/损坏、必需图/表缺失、`TABLE_UNSUPPORTED`、`NO_SECTION`、真实溢出、明确目标或计划页数失配、`NOTES_SOURCE_MISMATCH`、契约要求 PDF 且转换器可用但导出失败等交付硬缺陷才阻断；`TABLE_REF_UNRESOLVED`、`NUMBER_UNTRACEABLE`、`SOURCE_TRACE_INCOMPLETE`、`POINT_COVERAGE_LOW`、PDF 实际页数偏差、材料有限等辅助审计只写告警，不自动降 `partial`。
- 无渲染器与桩渲染：有效成稿保持 `status=ok`，PDF 路径/页数诚实记 `not_generated`/`0`、`export_unverified=true`、`verification_limited`；契约守卫同步允许“有效成稿 + 审计/验证受限”的 `ok`。
- 回归扩展：`selftest/run_selftest.py` 增加辅助 trace 告警仍 `ok`、无渲染器 `ok` 且 PDF 字段诚实、缺必需表 `partial`、真实溢出 `partial`、目标页数失配 `partial`、损坏 deck `failed` 六类断言，不新增包内文件、不减少既有 32 项 core 与 8 类 boundary。
- 文档净化：清理包内非产品侧来源标识、具体用例编号、历史评价数据与未经验证的跨实现对比话术，统一为中性产品与本地验证说明；`SKILL.md`/`README.md`/`SUBMISSION.md`/`LIMITS.md`/`innovation.md`/`defect_log.md`/`gain_report.json`/`references/`/`examples/README.md` 同步；`gain_report.json` 保持 `arm="script_baseline"`、`measured_gain=0.0`。

## v1.15.0 / 交付包 v0.7.11（P2 收尾：封面间距、标题尾标点与要点去重）

包体：50 个文本文件；以包内 `compliance_check.py` 实测为准。

- 封面间距：`deck_build.py` 为封面标题占位符预留至少 `title_need+14pt` 高度，副标题起始位置改为 `min(max(150pt, title_bottom+18pt), slide_h-140pt)`；自建 6 页主案例与短材料封面标题/副标题间距不再贴合，6 页稿与 PDF 页数保持一致。
- 标题尾标点：`page_plan.py` 对页面标题/claim 清理尾部悬空软标点（`，,；;：:、`），保留可追溯原文前缀，`source_trace` 数字/引文映射不回退。
- 要点去重：新增空白归一化键 `bullet_key()`/`dedup_bullets()`，短材料等页面不再出现仅空格差异的重复句；短材料仍保持 `point_coverage=null`、`evaluable=false`。
- 回归与证据：`make_fixtures.py` 增加运行期 `p2_regression` 夹具（不增加包内文件）；`run_selftest.py` 与 `independent_assertions.py` 在既有检查内追加标题尾逗号、短材料去重、封面间距（PPTX≥8pt、PDF≥12pt）断言；`examples/result_evidence.json` 升级为 v0.7.11 当前证据索引与关键文件 SHA256；`gain_report.json` 保持 `arm="script_baseline"`、`measured_gain=0.0`。

## v1.14.0 / 交付包 v0.7.10（边界 8 类×3、状态与失败码一致、独立断言与当前证据索引）

包体：50 个文本文件；以包内 `compliance_check.py` 实测为准。

- 状态一致：`POINT_COVERAGE_MIN=0.9` 阈值下 `NO_SECTION`、`POINT_COVERAGE_LOW`、`TABLE_MISSING`、`TABLE_UNSUPPORTED`、`TABLE_REF_UNRESOLVED` 等阻断码同步写入 `failures`/`limits` 并降 `partial`；`LIMITS.md` 与 `SKILL.md` 对 `TABLE_MISSING` 统一为阻断，不再静默 `ok`。
- 边界夹具各 3 次：4:3 论文→deck、英文论文、双栏栏块顺序（左栏在右栏前）、合并/跨页/多层表 `TABLE_UNSUPPORTED` 且原生表格 0、超长要点只出现 `BULLET_SPLIT` 并保留 `0.63`/`12.450` 等小数 token；三组表格负例（表注跨页、纯图片表格、不存在表号引用）分别产生预期 `TABLE_UNSUPPORTED`/`TABLE_UNSUPPORTED`/`TABLE_REF_UNRESOLVED` 失败码。
- 自测与独立断言：`run_selftest.py --section core`（32 项）与 `--section boundary`（8 类×3 次）分段运行并写 `test_report.json`/`boundary_report.json`；新增不 import 生成器的 `selftest/independent_assertions.py`（evidence_map 覆盖率、数字/图号一致、备注不抄正文），输出逐项 PASS/FAIL 与 `independent_assertions.json`。
- 文件数保持 50：删除旧 `examples/selftest_output.txt` 抵消新增 `selftest/independent_assertions.py`；`examples/result_evidence.json` 升级为 v0.7.10 当前证据索引与关键脚本 SHA256；清理 `evidence/v079_v078` 等包外路径引用。
- 增益口径：`gain_report.json` 保持 `arm="script_baseline"`、`measured_gain=0.0`，其它运行方式对照未验证，不虚构。

## v1.13.0 / 交付包 v0.7.9（状态一致性与边界显式化；独立断言与 脚本基线增益声明）

包体：50 个文本文件；包内未压缩总字节以包根 `compliance_check.py` 实测为准。

- 状态语义统一：`make_result.py` 定义 `POINT_COVERAGE_MIN=0.9`；`NO_SECTION`、`POINT_COVERAGE_LOW`、`TABLE_MISSING`、`TABLE_UNSUPPORTED` 与 `RENDERER_STUB_UNVERIFIED` 进入阻断项，有效稿存在时 `status=partial` 且 `failures`/`limits` 同步记录；可评要点为 0 时 `point_coverage=null`、`evaluable=false`，不误报低覆盖；`LIMITS.md` 与 `SKILL.md` 对 `TABLE_MISSING` 是否降级口径统一为阻断（partial）。
- 解析边界：双栏按栏块排序（`layout_order=column_blocks`、`TWO_COLUMN_COLUMN_BLOCK_ORDER`）；合并单元格/缺格、空单元格、多层表头与跨页续表标 `TABLE_UNSUPPORTED`（`kind=table_unsupported`，不伪造表格）；公式位图按编号同带裁剪并绑定 `eq:` 锚点与 asset 哈希。
- 排版边界：超长要点按分句拆条（`BULLET_SPLIT`）并重选字号，不再用 `BULLET_CLAMPED` 截断丢字；按模板实际宽高识别 4:3/16:9，4:3 模板已用独立夹具实跑；公式无 caption 时生成“式 (N)”锚点。
- 渲染器边界：`fake_office_renderer` 桩渲染不冒充真实证明，`renderer_is_stub=true`、`RENDERER_STUB_UNVERIFIED`、`limits` 记 `NO_REAL_RENDERER`，有效稿降 `partial` 且 PDF 路径走 `not_generated`。
- 证据与增益：新增不 import 生成器的独立断言集（核对 evidence_map、数字、图号与备注、当前运行目录）；`gain_report.json` 显式标 `arm="script_baseline"`，说明增益 0 因未做其它运行方式对照；公开项目结构对照结论记录在交付报告（未额外增加文件以免突破 50 文件上限）。
- 版本与文档：`SKILL.md` 压至 6042 B（≤7500 B），README/SUBMISSION/USAGE/LIMITS/references/examples 同步 v0.7.9；包外冻结包与旧证据未改动。

## v1.12.0 / 交付包 v0.7.8（失败出口契约修复：非 null 占位、artifacts 去悬空、守卫查 null）

包体：50 个文本文件；包内未压缩总字节以包根 `compliance_check.py` 实测为准。

- 失败出口必填字段非 null：`run_pipeline.py` 的 `abort_result` 把 `pptx_path`/`pdf_path` 改写为 `not_generated` 哨兵，`pdf_page_count`/`page_count`/`planned_page_count` 写 `0`，`page_count_source="none"`、`pages=[]`；`make_result.py` 在无有效产物时同样输出哨兵与 0，不再写 null。契约把 null 视为缺失，这一版 13 项必填全部非 null 且类型正确。
- `artifacts` 去悬空：新增 `existing_artifacts()`，只收录真实存在且非空的中间产物；解析期终止时按实际文件写 `ARTIFACTS_PARTIAL:<keys>`，一个都没有则 `artifacts={}` 并记 `NO_ARTIFACTS_GENERATED`，不再固定引用未生成的 `paper_index.json`。
- 契约守卫加严：`contract_guard.py` 新增 `required_fields_non_null`（存在且非 null）、`FIELD_TYPES` 类型断言（整数拒绝布尔）、`not_generated` 哨兵语义（不参与路径存在性、`source=none` 时必须为哨兵、`pdf_page_count` 必须为 0）、`artifacts` 禁止哨兵且必须存在；失败出口另校验 `limits` 含 `no_deck_generated:<CODE>`。`PLAN_FAILED` 分支也补跑守卫并按守卫结果返回退出码。
- 自测扩展：加密 PDF 边界增加契约断言（13 项非 null、哨兵取值、无 deck 产物、artifacts 无悬空、`no_deck_generated` 存在）。
- 文档同步：`SKILL.md`、`USAGE.md`、`references/evidence-spec.md` 写明失败出口取值表与 `not_generated` 使用边界。
- 主用例行为不变：三个模拟论文用例仍 `status=ok`、页数/表格/图/证据页与 native shape 不回退；短材料 2 页 `status=ok`。

## v1.10.0 / 交付包 v0.7.6（最终复核修复：图片等比、原生表与整段改写、状态边界与契约）

包体：50 个文本文件；包内未压缩总字节以包根 `compliance_check.py` 实测为准。

- 图片拉伸修复：`paper_index.py` 优先提取 PDF 内嵌原图 bytes + 真实 figure bbox，`deck_build.py` 按源图/bbox 宽高比 contain 等比缩放并留白，禁止拉伸 picture shape；无内嵌图时按紧裁剪 bbox。
- 原生表与图锚点：`paper_index.py` 支持 Markdown/对齐/短/不齐列表格解析，误识别纯题注（无表格区域）不再作为表锚点；`deck_build.py` 同页可插入多图表载体；`source_trace.py` 逐页核对 figure_refs/table_refs 与页码锚点；缺真实表/图/无源数据写 `TABLE_MISSING`/`FIGURE_MISSING` 并进入阻断。
- 整段搬运修复：`page_plan.py` 压缩式摘要改写与安全截断，`ensure_point_coverage` 恢复关键点覆盖；模拟用例复核 copy_ratio<0.5 且无连续 4 句原文搬运。
- 状态与失败边界：`paper_index.py` 缺文件/打不开返回 `INDEX_FAILED`，无文字层（text_chars<20）返回 `NO_TEXT_LAYER`，不生成假成功 deck；`make_result.py` 由阻断项驱动 ok/partial/failed，失败出口按 output_contract 填全必填字段与占位类型。
- 短材料/英文降级/长文回归：短材料 `short_3p` 2 页、status=ok；无中文字体时英文降级音轨字幕/图表题注全部英文、PDF 汉字数 0；长论文强制 8 页保留 merge_reasons、points 覆盖 0.944。
- 自测 32/32、determinism=true；复核 5 项关键错误清零（见 `fix_report.md` 与独立审计证据）。

## v1.9.0 / 交付包 v0.7.5（页数语义、叙事/备注/锚点/图表引用审计与 naive 基线对照）

- 页数语义对齐契约：顶层 `page_count` 改为最终成稿实际页数（PPTX 实际页数；仅 PDF 时取 PDF 页数；无输出为 0），`page_count_source` 枚举改为 `["pptx","pdf","none"]`；`planned_page_count` 单列计划页数，`pdf_page_count` 单列 PDF 实际页数。`common.py` 增加 `pptx_page_count()`，`make_result.py`/`starting_deck.py`/`run_pipeline.py` 同步；`contract_guard.py` 重写 `page_count_semantics`，校验来源与真实产物一致、`planned` 允许与最终不同、最终与 PDF 不一致强制 `PAGE_COUNT_MISMATCH`。
- 叙事与模板审计：`deck_build.py` 每页页脚加角色标签 `T_role_tag`（`fit_check` 跳过），`make_result.py` 新增 `narrative`（主线角色链、清晰度、主张唯一性）、`notes_audit`（备注与正文 12-gram 重合）、`template_audit`（占位符偏差按 code 汇总）；`source_trace.py` 支持图/表引用、编号唯一/图注编号一致与逐页论文页码锚点，输出 `page_anchor_summary`、`figure_ref_audit`。
- 覆盖口径统一：`result.json` 删除含糊 numeric `coverage` 别名，改为 `slot_fill_rate`、`content_coverage` 与 `material.coverage_status`/`material_status`，新增 `coverage_semantics` 说明 `limited` 与 1.0 槽位填充不冲突。
- naive 基线修正：`baseline_compare.py` 先 `clear_template_slides` 清空模板自带页，优先摘要章节、否则最长章节，输出 `baseline_raw.json`（基线与技能逐页原始文本、快照哈希）与 `gain_report.json`；根 `gain_report.json` 同步本次实测。
- 自测扩展至 32 项：来源断言改 `pptx`，新增“计划 8 页、实际 deck 7 页、source=pptx”守卫正向用例、叙事/备注/模板偏差/页码锚点/图表引用/覆盖语义/naive 基线能力检查；短材料仍为 3 页输入出 2 页稿 2 页 PDF（`status=ok`、`coverage_status=limited`）。

## v1.8.0 / 交付包 v0.7.4（`page_count_source` 语义修正与短材料自测夹具对齐）

包体：50 个文本文件；包内未压缩总字节 470,123（以包根 `compliance_check.py` 实测为准）。

- 修正 `result.page_count_source` 语义：`page_count` 与 `planned_page_count` 均来自计划页数（`len(pages)`），来源固定写 `"plan"`；`pdf_page_count` 单列最终 PDF 实际页数（未渲染为 `null`），不再在存在 PDF 时把 `page_count` 的来源误标为 `"pdf"`。`make_result.py` 与 `starting_deck.py` 同步；`PAGE_COUNT_MISMATCH` 仍只记 failures/limits，不改主状态。
- 契约与守卫同步：`common.py` 默认契约、`examples/case_experimental.json`、`examples/make_demo.py`、`selftest/make_fixtures.py` 的 required_fields 增加 `planned_page_count`/`pdf_page_count`/`page_count_source` 并声明 `page_count_source_enum=["plan","pdf"]`；`contract_guard.py` 新增 `page_count_semantics` 检查：`planned_page_count==page_count==len(pages)`、来源枚举合法、`plan` 对应计划页数、`pdf` 必须等于实际 PDF 页数、计划与 PDF 不一致时必须有 `PAGE_COUNT_MISMATCH`。
- 自测短材料夹具独立并与 `short_3p` 示例对齐：输入自建 3 页短材料（4 个章节、相同文本结构），断言输出 `status=ok`、`page_count=2`、`planned_page_count=2`、`pdf_page_count=2`、`page_count_source="plan"`、实际 PDF 2 页，消除自测与示例的页数错配。
- 新增回归：页数偏差用例断言 `page_count_source="plan"`；普通 8 页用例与契约守卫均检查来源字段；`examples/result_evidence.json`、示例输出、README/SKILL/SUBMISSION/USAGE/evidence-spec/rubric-map/defect_log 同步新语义与 v0.7.4。
- 自测 25/25、`determinism=true`；短材料 3 页输入 → 2 页稿与 2 页 PDF；主用例 8 页 status=ok、表 1 真实 3×2。

## v1.7.0 / 交付包 v0.7.3（恢复基线状态语义）

包体：50 个文本文件；包内未压缩总字节 459,886（以包根 `compliance_check.py` 实测为准）。

- 恢复主状态语义：`make_result.py` 仅在解析硬失败（`PDF_ENCRYPTED`/`PDF_LIB_MISSING`）或既无有效 pptx 也无有效 PDF 时写 `failed`；只要有效 pptx/PDF 已写出，主状态为 `ok`。`status_enum` 与 `common.py`、`run_pipeline.py`、示例 case 移除 `insufficient_evidence`，恢复三态。
- 材料覆盖改为纯诊断：`material.coverage_status` 用 `limited`/`sufficient`，原 `insufficient_reasons` 改名 `material_notes`，`MATERIAL_LIMITED` 写入 `failures`/`limits`；短材料仍出稿、导出 PDF、过契约守卫，`status=ok`。
- `page_count` 对齐 `pages` 数组长度，新增 `planned_page_count`，PDF 实际页数保留在 `pdf_page_count`；`PAGE_COUNT_MISMATCH` 只记 `failures`/`limits`，不再把有效稿降为 `partial`；`TABLE_MISSING`、无渲染器、逐页 degraded 同样只作记录，不阻断交付。
- `starting_deck.finalize` 修复未导出 PDF 时的 `pages` 引用顺序并改为有效 pptx 或有效 PDF 即 `status=ok`，补齐 `planned_page_count`。
- LibreOffice 导出改用每次独立临时用户档案并重试 3 次，避免共享档案锁造成假 `NO_RENDERER`。
- 自测 25/25、`determinism=true`：短材料期望 `status=ok`、`coverage_status=limited`、`MATERIAL_LIMITED`；页数偏差期望 `status=ok`、`page_count=8`、`planned_page_count=8`、`pdf_page_count=11` 且记录 `PAGE_COUNT_MISMATCH`；逐页 degraded 聚合保留页面降级与 failure codes，顶层 `status=ok`。
- 同步 `README.md`、`SKILL.md`、`SUBMISSION.md`、`USAGE.md`、`LIMITS.md`、`innovation.md`、`references/evidence-spec.md`、`references/rubric-map.md`、`examples/README.md`、`examples/result_evidence.json`、`examples/selftest_output.txt` 与 `examples/make_demo.py` 的新语义；根 `gain_report.json` 保留实测口径。
- `selftest/time_test.py` 改为从既有夹具自动生成 10 分钟与 target/time 冲突案例，修复干净解压运行缺少 `case_time_10p.json` 的 `FileNotFoundError`；自测脚本补跑 7/7 检查全过。

## v1.6.0 / 交付包 v0.7.2（根增益报告与路径/版本同步）

包体：50 个文本文件；包内未压缩总字节 450,952（以包根 `compliance_check.py` 实测为准）。

- 将原示例目录下的增益对比汇总迁移为根目录 `gain_report.json`（文件数保持 50，未新增文件）：保留 n=3 真实基线 vs 技能指标，并新增 `efficiency` 分项，记录本机 `time.perf_counter` 实测墙钟耗时与命令级尝试次数——每个 case 2 条命令（`run_pipeline.py` + `baseline_compare.py`）、6 条命令全部 rc=0、0 重试；主路径平均 11.694 s、基线 0.408 s、单 case 合计平均 12.102 s，逐例为 20.799 / 7.764 / 7.742 s。
- 同步 `README.md`、`SUBMISSION.md`、`references/rubric-map.md`、`USAGE.md` 的路径引用到根 `gain_report.json`；版本升至 v0.7.2，更新包体文件数与总字节；`examples/result_evidence.json` 与 `examples/selftest_output.txt` 版本标识同步为 v0.7.2。
- 功能代码不改，主路径与表格/短材料行为保持 v0.7.1 冻结态；自测 25/25、`determinism=true`。

## v1.5.0 / 交付包 v0.7.1（输入材料与短材料状态）

包体：50 个文本文件；包内未压缩总字节 446,046（以包根 `compliance_check.py` 实测为准）。

- 新增 `examples/make_demo.py`：纯代码生成 10 页自建长文、3 页短材料、11 页模板与短材料 case；包内不携带 PDF/PPTX，`examples/_fixtures` 与 `examples/_run` 打包排除。
- `examples/case_experimental.json` 改为 10 页长文 + 11 页模板，`target_pages=8`；真实跑出 `status=ok`、8 页、PDF 8 页、`template_slides_removed=11`、`preview_ok=true`。
- `output_contract.status_enum` 与 `common.py` 默认契约加入 `insufficient_evidence`；`make_result.py` 新增 `material`、`coverage_status`、`evidence_page_coverage` 与材料充分性判定，短材料不再一律判失败。
- 3 页短材料实测 `status=insufficient_evidence`、`coverage_status=insufficient_evidence`、2 页仍出稿；`failures/limits` 均点名 `INSUFFICIENT_EVIDENCE` 与具体原因。
- `selftest/run_selftest.py` 新增 3 页短材料分支，自测 25/0（原 24/0）；主用例仍为 `degraded_pages=0`、`all_pages_degraded=false`。
- `gain_report.json` 改为三例真实运行聚合（long10、exp8p、review10p），保留“仅本地脚本同输入基线对照”的说明；v0.7.2 起该文件位于包根。
- 表 1 从文本锚点改为真实表格：`paper_index.py` 用 `parse_table_grid()` 从文本层还原 `columns/rows/grid_bbox`（`kind=text_grid`，不跨表注）；`deck_build.py` 用 `python-pptx` 插入 `T_table` 并记 info `TABLE_INSERTED`，无网格记 warn `TABLE_DATA_MISSING`；`table_check.py` 对带 `tab:` 锚点的页断言 `tables>=1`、`rows/cols>=2`、`nonempty_rows>=2`，缺表进 `missing_table_pages` 且退出码 5；`make_result.py` 记 `TABLE_MISSING` 与 `pages[].table`；`source_trace.py` 对 `tab:` 锚点要求 `table_rendered=true`，删表后不再判绑定通过。
- 主用例重跑：第 5 页 `T_table` 为 3 行 2 列（条件/降解率、`5% N, 350 ℃`→`96.4%`、`10% N, 350 ℃`→`92.3%`），`table_check.json` 为 `tables=1`、`missing_table_pages=[]`；`source_trace` 要点 21/22、数字 41/41、图/表绑定 3/3、`pass=true`。自测 25/25、`determinism=true`，review 用例恢复 `status=ok`。

## v1.4.0 / 交付包 v0.7.0（实测补证）

包体：49 个文本文件；包内未压缩总字节 400681（以包根 `compliance_check.py` 实测为准）。

- 修复模板页残留：`deck_build.py` 建稿前删除模板自带幻灯片，`build_report.json` 记 `template_slides_removed`；计划 8 页、模板 11 页实测输出 8 页。
- 修复页数自报：`make_result.py` 从最终 PDF 读 `pdf_page_count`，`page_count` 与 `page_count_source` 按实际写；PDF 实际页数≠计划页数记 `PAGE_COUNT_MISMATCH`，`status=partial`。
- 修复渲染身份：真实 LibreOffice 跑通，`environment.selected=libreoffice`、`renderer_is_stub=false`；新增 `preview.png` 与 `preview_ok`，不再把 fake stub 当真实预览。
- 自测新增“计划 8 页、模板 11 页”和“PDF 11 页、计划 8 页”两段；新增 1 页 degraded 与 8/8 真 degraded 两个状态聚合用例，A 全量 24/0。
- 修正 `degraded_pages` 口径：只数 `pages[].status=degraded`；任意偏差另记 `deviation_pages`；`all_pages_degraded` 严格等于 `all(p.status=="degraded")`，`ALL_PAGES_DEGRADED` 只在 8/8 页 status 全 degraded 时出现。主用例因版面问题修回 `status=ok`。
- 新增逐页来源映射、数字逐字比对、图号回指三类检查器；`result.json` 增加 `page_sources`、`number_check`、`figure_refs`。
- 新增 `examples/source_trace.md`、`examples/result_evidence.json`、源目录增益汇总（v0.7.2 起移至根 `gain_report.json`）、`examples/selftest_output.txt`。
- 新增 `references/rubric-map.md` 五维覆盖矩阵；示例用例路径改为相对路径。
# 变更记录

## v1.3.0（复核修订）

- `page_plan.py` 新增压缩式引用：`split_clauses()` + `compress_quote()`，含数字/方向词/限定语的小句强制保留，被删小句进 `deleted_spans`，缺口以“…”标记；`build_quote_meta()` 把 `anchor_id/quote/original/deleted_spans/compressed` 写进 `evidence_map.pages[].quotes`。
- 新增要点级覆盖：`key_points()` 每章抽 2–3 个含数字/结论词的句子，`point_hit` 要求同章节页 + 数字共享，输出 `section_coverage_points.json/md` 与 `evidence.point_coverage`；低于 0.9 记 `POINT_COVERAGE_LOW`。短论文 12/12=1.0，长论文 17/18=0.944。
- 新增 `ensure_point_coverage()`：页数锁定后把漏掉的关键点补进对应章节页，优先追加、满 5 条再替换末条。
- 新增 `make_merge_map()`：输出“原页→新页”映射、`no_page_loss`、`order_monotonic`、`merged_groups`；长论文 10→8 页，3 页并入结果对照页，页序单调。
- 英文降级改内容保全：幻灯片用术语+数值骨架，中文原文进 speaker notes 与 `page.source_text`，断言 `notes_cjk == source_cjk`（实测 868=868），PDF 汉字 0；失败记 `NOTES_SOURCE_MISMATCH`。
- 负向样本补 `cover≈0.15` 的部分压图，四类样本（越界/全覆盖/部分覆盖/表格行高）全部抓到。
- 自测新增压缩引用 diff、要点覆盖、合并映射、英文降级保原文四项。

## v1.2.0（复核修订）

- `fonts.py` 候选链补 Noto Sans CJK SC / Source Han Sans SC / WenQuanYi Zen Hei，用 `getBestCmap()` 逐字验证；新增 `DECK_FONT_DIRS`。Linux 真机（无 YaHei）实跑选中 Noto，284 字全覆，PDF 825 汉字。
- 新增 `english_only()`：系统无任何中文字体时整份降级英文，`ENGLISH_ONLY_DECK` + `CJK_FONT_MISSING`，PDF 汉字 0，绝不输出方块。
- `page_plan.py` 加页数锁：`target_pages` > `template_pages` > 预算公式；合并页写 `page_merge_reason` 与 `merged_from` 原页号；合并页去重截断变体、标题去编号前缀。
- 新增 `table_check.py`：表格行高累计越过页脚判溢出；`pdf_overflow.py` 加文字压图检测（bbox 相交 ≥0.15）。
- `make_result.py`：`section_coverage` 改按论证链章节计算，输出 `section_coverage.md`；新增 `table_check` 失败码 `TABLE_OVERFLOW`、`typography.section_coverage_detail`。
- `paper_index.py` 修标题误判（"1:0.4 至 1:1.2"这类比值被当编号标题）。
- 自测扩到 16 项：新增页数锁定（三字体）、英文降级无豆腐、长文强制 8 页、论证链覆盖口径；负向样本扩到越界/压图/表格三类。
- SKILL.md 重写并压到 5,119 B，补齐三级页数、字体链、三重核对、两个覆盖口径。

## v1.1.0（复核修订）

- 新增 `fonts.py`：字体候选链探测 + `DECK_FONT_BLOCK` 屏蔽；选中字体与回退原因写入 `build_report.json` 与 `result.json` 的 `typography` 字段。
- 新增 `pdf_overflow.py`：导出 PDF 后取文本层 bbox 与安全区（18pt / 页脚 8pt）比对，输出 `real_overflow_pages` 并与估算对比；不一致以实测为准。
- 新增 `conflict_check.py`：摘要与结果/图表数值打架时标冲突，以数据为准，摘要页剔除冲突要点。
- 新增 `make_mapping.py`：输出"页标题 / 一句话主张 / 原文章节"三列映射表。
- `page_plan.py`：支持跨节合并（`deck.merge_evidence`）、多结果节各自成页（页数随内容变化）、冲突要点剔除、图注行不再当要点。
- `paper_index.py`：图注识别排除"图 N 给出了…"式正文引用；同编号图/表去重，保留信息量更大的一条。
- 自测扩到 12 项：新增冲突识别、字体回退、实测溢出、负向溢出、跨节合并、页数自适应。
- 新增 `selftest/make_long_paper.py`（3.03 倍长论文）与 `selftest/overflow_negative.py`（故意溢出的负向对照）。

## v1.0.0

- 五个工程件齐备：`contract_guard.py`、`selftest/`（3 主案例 ×3 次 + 4 破坏性案例）、`baseline_compare.py`、`compliance_check.py`、`innovation.md`。
- 流水线补齐 `run_pipeline.py`：解析→规划→建稿→导出→核对→result→守卫，一条命令跑完，解析失败也能给出合法 `result.json`。
- 图件裁剪按正文行定位，区分 `raster/vector/mixed/missing`；公式支持"编号行 + 公式行/位图"配对。
- 建稿只写占位符，图片保持宽高比，要点按两行截断，偏差分 info/warn 记账。
- 数字核对把页码、图注编号、章节编号从"数据"里剥离，只比对正文数据。
- 自测：三型论文各三次结构快照一致；加密 PDF、缺占位符、缺字体、页数上限均按预期降级。

## v0.9.0

- 引入 `evidence_map.json` 与页级覆盖率口径；要点全局去重，结果页要求 ≥2 条新要点。
- `fit_check.py` 增加 PDF 渲染核对（文字块越界、字体名、图片计数）。
- 修复：表页要点误取单元格、跨行拼接空格噪声。

## v0.8.0

- `paper_index.py` 首版：章节树、图注表注、页码锚点、`assets` 裁剪。
- 修复：行内编号被当作标题、图内坐标轴标签导致裁剪区域高度为负。

## v0.7.0

- 框架搭建：`common.py`（数字、切句、字宽度量、契约）、`deck_build.py` 骨架、`make_result.py`。
- 明确三条硬规则：先索引后写页、数字只搬不算、模板只读。