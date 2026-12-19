# 限制与边界

## 解析侧

- **双栏按栏块排序**：`paper_index.py` 检测到双栏后，以全宽行切分栏带，带内先左栏自上而下再右栏自上而下，记录 `paper.layout_order=column_blocks` 与 `limits: TWO_COLUMN_COLUMN_BLOCK_ORDER`。不规则多栏、浮动图跨栏或表格跨栏仍可能需要人工目检，但不再按整页 `y→x` 交错读行。
- **图件是页面裁剪，不是重绘**：优先提取 PDF 嵌入原图 bytes 与真实 bbox，否则按 drawing 实际 bbox 裁剪；会连带图内坐标轴标签；不可重绘的数据不生成新曲线。图注在下一页、或图为整页扫描件时可能 `missing`。
- **表格只还原简单文本网格**：合并单元格/缺格、空单元格、多层表头、跨页续表均无法可靠还原；此时 `paper_index.py` 保留题注并标记 `kind=table_unsupported`，`make_result.py` 输出 `TABLE_UNSUPPORTED`（阻断，`status=partial`，`limits` 同步记录），不生成伪表。表格题注跨页或纯图片表格同样记 `TABLE_UNSUPPORTED`；正文引用 `tab:N` 但当前索引不存在对应表题记 `TABLE_REF_UNRESOLVED`（伴随 `SOURCE_TRACE_INCOMPLETE`），均为阻断项。带 `tab:` 锚点却没有真实表格的页面记 `TABLE_MISSING`，同样是阻断项而非 `status=ok`。
- **公式位图锚点**：位图公式按公式编号同一水平带裁剪原图，保存 `asset` 与 `equation_bbox`，生成 `eq:` 锚点并在证据页展示；公式文本不重排、不做 LaTeX 识别。裁剪区域为空时仅保留编号锚点并写明 note。
- **中文 PDF 若字体无 ToUnicode**：抽取文本可能出现乱码或丢字符（例如下标 ₂ 丢失），此时数字核对会失败，流水线按“数字不可回溯”降级，不会猜数。

## 排版侧

- 支持 pptx 模板的标题/正文/图片占位符；模板用图形组合伪装成正文框时不识别，会走新建文本框的降级路径。
- 字号阶梯 28→12pt；超长要点按分句拆条（`BULLET_SPLIT`）并重选字号，禁止用 `BULLET_CLAMPED` 截断丢字。拆条保留全部原文，不切断数字/单位 token。
- 页脚、图注用文本框写在固定位置，模板若已有页脚占位符也不复用（记录 `FOOTER_TEXTBOX`）。
- 16:9 与 4:3 模板均按实际 slide 宽高换算边距与双栏正文区，`result.json` 记 `deck_ratio` 与 `slide_size`；4:3 模板已用独立夹具实跑验证，不靠“相对边距换算”口头保证。

## 导出侧

- PDF 依赖 PowerPoint COM 或 LibreOffice；两者都没有时 `pdf_path="not_generated"`、`pdf_page_count=0`，只有 pptx 可交付，`limits` 记 `NO_RENDERER`。`renderer_is_stub=true` 的 fake_office_renderer 桩不算真实渲染证明：记 `RENDERER_STUB_UNVERIFIED` 与 `NO_REAL_RENDERER`，有效稿降为 `partial`，不把桩 PDF 记为交付 PDF。
- PowerPoint 导出会做字体替换（模板字体不存在时）；`pdf_report.json` 记录实际字体名，但不自动回写模板。
- 字体链已在真实 Linux（Debian，无 Microsoft YaHei，有 Noto/文泉驿）上跑通：选中 Noto Sans CJK SC，PDF 8 页、实测溢出 0。把字体目录隔离到只剩 DejaVu 后整份英文降级，PDF 汉字 0、仍 8 页；不用 `DECK_FONT_BLOCK` 模拟代替真机。
- `section_coverage` 是章节级覆盖率（被引用的论证链章节 / 论证链章节总数）；内容是否完整看要点级 `point_coverage`（阈值 0.9，阻断）。可评要点为 0 时 `point_coverage=null`、`evaluable=false`，不误报低覆盖。
- 实测溢出的安全区按 18pt（左右上）/ 8pt（页脚）计算；换模板边距时这个阈值要跟着调，否则会出现“页脚压线判溢出”的假阳性。
- 不做动画、切换、母版改色；这些属于人工后期。

## 规模与预算

- 单案例建议 ≤ 20 次模型请求、≤ 5 分钟脚本时间；论文超过 60 页时先截取正文再跑（图件数量影响裁剪耗时）。
- 图件按 200 dpi 裁剪，单张约 100–400 KB；`result.json` 只存相对路径与哈希，不内嵌二进制。

## 未覆盖

- 英文论文已由 `boundary_english` 夹具各 3 次验证（6 页、PDF 汉字 0、无溢出）；更长的英文段落拆条阈值未单独调参（英文走字符宽度测量）。
- 参考文献页不进 PPT；致谢、作者简介不生成页面。
- 不支持从 docx/LaTeX 源文件解析，只吃 PDF。