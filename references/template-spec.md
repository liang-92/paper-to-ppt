# 模板要求与占位符映射

## 最低要求

- `.pptx` 文件，16:9 或 4:3（按实际 slide 宽高换算边距，`result.json` 记 `deck_ratio` 与 `slide_size`；4:3 已用独立夹具验证）。
- 至少有一个版式含**标题占位符**（`title` 或 `ctrTitle`），一个版式含**正文占位符**（`body` 或 `obj`）。
- 母版/版式里定义的字体、配色、页脚规则保持不变；本技能不改母版 XML。

## 版式匹配顺序

| 页面角色 | 优先版式名（不区分大小写） | 退化路径 |
|---|---|---|
| 题目页 | `Title Slide`、`标题幻灯片`、`标题页` | 取第一个有标题占位符的版式 |
| 正文页 | `Title and Content`、`标题和内容`、`内容和标题`、`正文` | 取 `slide_layouts[5]`，仍无则取最后一个版式 |

图片不单独占用版式：正文版式里若有 `PICTURE` 占位符就写占位符（记录 `PICTURE_PLACEHOLDER_FILLED`），
没有就在右栏按原始宽高比新建图片（记录 `PICTURE_NO_PLACEHOLDER`）。**不使用 `Picture with Caption` 版式**，
因为它的标题在图片下方，正文空间会被压到不足 2 行。

## 几何规则

- 页边距 46 pt；标题顶边 46 pt，正文顶边 112 pt。
- 有图页：正文占左 45%，图片占右侧余宽，垂直居中；图注固定在 `slide_h - 82 pt`，页脚 `slide_h - 30 pt`。
- 有表页：表格写入右侧视觉区，用 `python-pptx` 真实表格（形状名 `T_table`，表头加粗），表注与图片共用 `T_caption` 固定位置；无图页：正文通栏，底边预留 58 pt 给页脚；有图/表页正文底边预留 96 pt。
- 字号阶梯：标题 40/28/26/24/22/20（按可用宽高自动降档），正文 28→12 逐档试排，取第一档不溢出的字号。

## 偏差码

| 码 | 级别 | 含义 |
|---|---|---|
| `BODY_BOX_RESIZED` | info | 为让位图片或统一边距，调整了幻灯片占位符几何（未动母版） |
| `FOOTER_TEXTBOX` | info | 模板无页脚占位符，用文本框写标题与页码 |
| `CAPTION_TEXTBOX` | info | 图注用文本框写在固定位置 |
| `PICTURE_PLACEHOLDER_FILLED` | info | 图片写入模板图片占位符 |
| `TITLE_PLACEHOLDER_MISSING` | warn | 无标题占位符，新建标题框 |
| `BODY_PLACEHOLDER_MISSING` | warn | 无正文占位符，新建正文框 |
| `PICTURE_NO_PLACEHOLDER` | info | 无图片占位符，按规则在预留区新建图片框 |
| `FIGURE_ASSET_MISSING` | warn | 计划里绑定了图，但图件文件不存在，页面上不生成替代曲线 |
| `BULLET_SPLIT` | info | 超长要点按分句拆成多条独立要点并重选字号，保留全部原文，不截断 |
| `TABLE_INSERTED` | info | 把 `tab:` 锚点的文本网格插成真实 `python-pptx` 表格 |
| `TABLE_DATA_MISSING` | warn | 计划含 `tab:` 锚点但 `paper_index` 没有可还原的表格网格，页面不生成假表，由 `table_check.py` 记 `missing_table_pages`、`make_result.py` 记 `TABLE_MISSING` |

`info` 只进 `deviations.json`；`warn` 会把该页 `status` 置为 `degraded`，并计入 `uncertainties`。`PICTURE_NO_PLACEHOLDER` 属 info 级归一化，不置 degraded（`USAGE.md` 第 5 节同口径）。