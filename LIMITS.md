# 限制与边界

## 解析侧

- **双栏按栏块排序**：`paper_index.py` 检测到双栏后，以全宽行切分栏带，带内先左栏自上而下再右栏自上而下，记录 `paper.layout_order=column_blocks` 与 `limits: TWO_COLUMN_COLUMN_BLOCK_ORDER`。不规则多栏、浮动图跨栏或表格跨栏仍可能需要人工目检，但不再按整页 `y→x` 交错读行。
- **图件是页面裁剪，不是重绘**：优先提取 PDF 嵌入原图 bytes 与真实 bbox，否则按 drawing 实际 bbox 裁剪；会连带图内坐标轴标签；不可重绘的数据不生成新曲线。图注在下一页、或图为整页扫描件时可能 `missing`。
- **表格只还原简单文本网格**：合并单元格/缺格、多层表头、跨页续表、纯图片表等无法可靠还原时，不再写 `TABLE_UNSUPPORTED`；若有页面渲染或嵌入图像，则把表区（多栏/跨栏时可为整栏或整页）裁为 `assets/table_<n>.png`，写 `kind="table"`、`table_mode="image_crop"`、`asset/asset_sha256/bbox/source_page/caption/crop_scope`，`limits` 记 `TABLE_CROP_AS_IMAGE`，页面规划插入该证据图并配原表题注、编号、来源页，不生成伪表格；若无渲染/图像不可用且文本不可靠还原，写 `table_mode="text_unavailable"`、limits `TABLE_TEXT_UNAVAILABLE`，保留题注锚点与来源页，不硬阻断。带 `tab:` 锚点的页面若既没有真实表格也没有有效 `image_crop`/题注证据，才记 `TABLE_MISSING` 阻断；正文引用 `tab:N` 但索引无对应表题记 `TABLE_REF_UNRESOLVED`，只作为辅助审计写入 `warnings`/`audit_failures` 与 `limits`；仅契约明确要求原生表且未满足时记 `NATIVE_TABLE_REQUIRED_UNMET`。
- **公式位图锚点**：位图公式按公式编号同一水平带裁剪原图，保存 `asset` 与 `equation_bbox`，生成 `eq:` 锚点并在证据页展示；公式文本不重排、不做 LaTeX 识别。裁剪区域为空时仅保留编号锚点并写明 note。
- **无渲染器复合表与 figure limit**：文本可用但无页面渲染时，无法从文本网格可靠还原的复合表（grid 为空、`parse_table_grid` 返回 None，或返回 truthy dict 但 rows/columns 为空/带网格细分原因）输出 `kind="table"`、`table_mode="text_unavailable"`、`asset_status="unavailable_no_renderer"`，保留题注/来源页/上下文，`unsupported_reasons` 精确为 `["COMPLEX_TABLE_GRID_UNRELIABLE"]`（细分原因写入诊断字段 `unsupported_reasons_detail`），limits 写非阻断 `TABLE_TEXT_UNAVAILABLE`（索引与结果均含），普通场景 `status=ok` 且无 `TABLE_MISSING`；无图识别时补 `FIGURES_UNAVAILABLE_NO_RENDERER`，不伪造图片；仅契约明确要求原生表未满足记 `NATIVE_TABLE_REQUIRED_UNMET`。有渲染器或嵌入图时仍优先 `image_crop`。
- **无页面渲染/图像裁剪工具**：PDF 后端链 `pymupdf/fitz → environment/resources.yaml` 声明命令 `→ pdftotext -layout/pdfinfo/pdftoppm/pdfimages → pypdf`（仅文本）；只有全部文本后端不可用、无文本层或加密无正确密码才 `failed`。文本可用但无渲染器时仍产出 `paper_index.json`：保留标题/章节/段落/图注表注锚点与页码，图写 `asset_status="unavailable_no_renderer"`、limits `FIGURES_UNAVAILABLE_NO_RENDERER`，不生成假图，有效 deck 仍保持 `status=ok`。
- **输入路径别名与歧义**：论文键兼容 `paper/material/material_pdf/paper_path/paper_pdf/pdf/source_pdf/input_pdf`，模板键兼容 `template/template_path/template_pptx/deck_template`，起始 deck 键兼容 `starting_deck/starting_pptx/source_deck`；相对路径按 `case.json` 目录与 `input/` 解析。缺省递归找唯一 PDF/非源模板，多个候选优先名称含 `paper/material/input`，仍多个时结构化失败 `PDF_INPUT_AMBIGUOUS` 并列候选，不猜选。未给 `--case` 时默认探测 `/input/case.json` 或 `/input/input/case.json`，`--work` 默认 `/app/work`，`--output` 默认 `/app/output`；显式参数优先。
- **中文 PDF 若字体无 ToUnicode**：抽取文本可能出现乱码或丢字符（例如下标 ₂ 丢失），此时数字核对会失败，流水线把 `NUMBER_UNTRACEABLE`/`SOURCE_TRACE_INCOMPLETE` 写入 `warnings`/`audit_failures` 并如实记录，不猜数，也不因此把有效成稿降 `partial`。

## 排版侧

- 支持 pptx 模板的标题/正文/图片占位符；模板用图形组合伪装成正文框时不识别，会走新建文本框的降级路径。
- 字号阶梯 28→12pt；超长要点按分句拆条（`BULLET_SPLIT`）并重选字号，禁止用 `BULLET_CLAMPED` 截断丢字。拆条保留全部原文，不切断数字/单位 token。
- 页脚、图注用文本框写在固定位置，模板若已有页脚占位符也不复用（记录 `FOOTER_TEXTBOX`）。
- 16:9 与 4:3 模板均按实际 slide 宽高换算边距与双栏正文区，`result.json` 记 `deck_ratio` 与 `slide_size`；4:3 模板已用独立夹具实跑验证，不靠“相对边距换算”口头保证。

## 导出侧

- PDF 依赖 PowerPoint COM 或 LibreOffice；两者都没有时 `pdf_path="not_generated"`、`pdf_page_count=0`，有效 `deck.pptx` 仍为 `status=ok`，`export_unverified=true`、`verification_limited` 与 `limits` 记 `NO_RENDERER` 和 `EXPORT_UNVERIFIED`。`renderer_is_stub=true` 的 fake_office_renderer 桩不算真实渲染证明：记 `RENDERER_STUB_UNVERIFIED`、`NO_REAL_RENDERER` 与 `verification_status=stub_unverified`，PDF 路径同样走 `not_generated`。仅当契约明确要求 PDF 且转换器实际可用但导出失败/损坏时记 `PDF_EXPORT_FAILED` 并阻断为 `partial`。
- PowerPoint 导出会做字体替换（模板字体不存在时）；`pdf_report.json` 记录实际字体名，但不自动回写模板。
- 字体链已在真实 Linux（Debian，无 Microsoft YaHei，有 Noto/文泉驿）上跑通：选中 Noto Sans CJK SC，PDF 8 页、实测溢出 0。把字体目录隔离到只剩 DejaVu 后整份英文降级，PDF 汉字 0、仍 8 页；不用 `DECK_FONT_BLOCK` 模拟代替真机。
- `section_coverage` 是章节级覆盖率（被引用的论证链章节 / 论证链章节总数）；内容是否完整看要点级 `point_coverage`（阈值 0.9，低于阈值记 `POINT_COVERAGE_LOW` 辅助审计告警，不自动阻断）。可评要点为 0 时 `point_coverage=null`、`evaluable=false`，不误报低覆盖。来源追踪、数字可追溯、图号引用、PDF 实际页数偏差等辅助审计同样只进入 `warnings`/`audit_failures`，有效成稿仍保持 `status=ok`；真正必需图表缺失、真实溢出、必需章节缺失、页数不符合明确目标或计划、deck 损坏才 `partial`/`failed`。
- 实测溢出的安全区按 18pt（左右上）/ 8pt（页脚）计算；换模板边距时这个阈值要跟着调，否则会出现“页脚压线判溢出”的假阳性。
- 不做动画、切换、母版改色；这些属于人工后期。

## 规模与预算

- 单案例建议 ≤ 20 次生成请求、≤ 5 分钟脚本时间；论文超过 60 页时先截取正文再跑（图件数量影响裁剪耗时）。
- 图件按 200 dpi 裁剪，单张约 100–400 KB；`result.json` 只存相对路径与哈希，不内嵌二进制。

## 未覆盖

- 英文论文已由 `boundary_english` 夹具各 3 次验证（6 页、PDF 汉字 0、无溢出）；更长的英文段落拆条阈值未单独调参（英文走字符宽度测量）。
- 参考文献页不进 PPT；致谢、作者简介不生成页面。
- 不支持从 docx/LaTeX 源文件解析，只吃 PDF。