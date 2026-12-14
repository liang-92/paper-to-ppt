# 页级大纲模板

## 页数预算

```
budget      = case.deck.max_pages
fixed       = 题目页 1 + 问题页 1 + 方法页 1
tail        = 结论页 1 (+ 局限页 1，仅当 budget ≥ 9 且论文有“局限/展望/讨论”章节)
evidence_slots = max(0, budget - fixed - tail)
想要证据页数   = clamp(deck.min_evidence_pages, 0, evidence_slots)
实际证据页数   = min(数据型图表数, evidence_slots)
```

页面不够时**合并支撑页**，不压字号、不合并主张。论文页数少时允许 reserve > 0，`deck.reserve` 如实记录。

## 角色与叙事顺序

| 顺序 | 角色 | 一页一个主张 | 绑定锚点 | 版式 |
|---|---|---|---|---|
| 1 | `cover` | 论文主线（标题） | 摘要或第 1 节 | `title_slide` |
| 2 | `problem` | 研究问题与动机 | 引言（无引言时用摘要） | `title_content` |
| 3 | `method` | 方法主线 | 材料与方法；可挂 1 张示意图 | `title_content` |
| 4..n | `evidence` | 一条可核对的结论 | 单个图/表锚点 | 有图 `picture_content`，无图 `title_content` |
| n+1 | `evidence`（可选） | 结果章节剩余要点（≥2 条新要点才建页） | 结果章节 | `title_content` |
| n+2 | `conclusion` | 结论与贡献 | 结论章节 | `title_content` |
| n+3 | `limitation` | 局限与展望 | 局限/展望章节 | `title_content` |

## 要点约束

- 单页 ≤ 5 条，每条 ≤ 56 字（渲染时若超两行再截断），不在数字中间截断。
- 要点从绑定锚点的原文句子抽取，按“含数字、含结论动词、长度适中”打分；与已用要点 12-gram 重合 > 6 的丢弃。
- 示意图（图注含“示意/流程/路线/架构/框架/方案”）只进方法页，不作为实验证据。
- 表格页要点取表的上下文段落，不取单元格数字；单元格只作为数字白名单。

## 备注三段式

```
过渡：从上一页角色切到本页角色，说明换页理由（不与页面文字重复）
强调：本页只有一条主张，证据落在论文第 N 页
补充证据：锚点原文里未被页面使用的句子；没有则给“回到第 N 页核对原始数据”
```

三段都与页面文字做 12-gram 重合检查，重合即降级为纯结构提示并记 `notes_ok=false`。