# 页面来源与逐字保真（自建 10 页长文，输出 8 页）

| 页 | 标题来源 | 要点逐字 | 数字逐字（非引用） | 图/表 | 图号回指 |
| --- | --- | --- | --- | --- | --- |
| 1 | sec:1 / derived_from_anchor（论文第 2 页） | 0/1 | 0/0 | — | — |
| 2 | sec:1 / derived_from_anchor（论文第 2 页） | 3/3 | 2/2 | — | — |
| 3 | sec:2 / derived_from_anchor（论文第 3 页） | 3/3 | 4/4 | 图1：图 1 制备流程示意 | 1/1 |
| 4 | fig:2 / verbatim（论文第 5 页） | 3/3 | 3/3 | 图2：图 2 降解率随反应时间变化 | 1/1 |
| 5 | tab:1 / verbatim（论文第 7 页） | 3/3 | 10/10 | 表1：表 1 不同条件下降解率 | 1/1 |
| 6 | sec:3.3 / derived_from_anchor（论文第 8 页） | 3/3 | 4/4 | — | — |
| 7 | sec:4 / derived_from_anchor（论文第 9 页） | 3/3 | 8/8 | — | — |
| 8 | sec:2.1 / derived_from_anchor（论文第 4 页） | 3/3 | 10/10 | — | — |

汇总：要点 21/22（另 1 条为封面受众上下文），数字 41/41，图/表绑定 3/3，图号回指 3/3，pass=true。

第 5 页 `tab:1`（表 1 不同条件下降解率）在 `deck.pptx` 中为真实表格：`table_check.json` 记录第 5 页 `tables=1`、`rows=3`、`cols=2`、`nonempty_rows=3`、`missing_table_pages=[]`；`source_trace` 的该页 `figure.table_rendered=true`，表绑定以真实表格渲染为准。
