# 中文工作笔记

这里是开发过程中的中文记录,按时间写成,**不是使用说明**。使用说明、功能和口径以仓库根目录的英文 `README.md` 为准;两边不一致时以英文 README 和 `checks/` 里的检查为准。

| 文件 | 内容 | 写于 |
|---|---|---|
| `PROBE_REPORT.md` | 首次把 SCO 社区版跑起来并载入数据集的逐步记录 | 实现之前 |
| `NOTES.md` | 官方文档调研:cube、Business KPI、dashboard、数据集成、REST 路径 | 实现之前 |
| `ANNOUNCEMENT_CHECK.md` | 主办方公告、加分页、评论区答复的原文核对 | 湿度补强和看板之前 |
| `INTROSPECTION.md` | 对运行中实例的实测:cube 成员与口径、KPI 接口行为、issueKpi 的限制 | 随实现推进 |

与早期笔记不同、以现状为准的几点:

- 湿度告警规则是"持续高湿"(默认 85% 连续 12 小时),不是早期的"峰值 ≥ 80%"。
- 湿度读数经 production 的文件入站进入 IRIS;早期只有 REST 推送。
- 湿度 issue 由本项目代码维护(`triggerType: externalEvent`),不是 issueKpi;原因见 `INTROSPECTION.md` 第 8 节。
- Business KPI 共 6 个(4 个供应商/发运,2 个湿度)。
- 看板是自建单页,不是 IRIS BI dashboard;原因见英文 README 的 "Design choices"。

- `PUBLISH_CHECKLIST.md`:公开与送审清单(备齐,未执行)。
