# 主办方公告原文核对

> 核对记录(2026-12-11 16:54–16:56)。文中"目前缺…/还没做"是核对当时的状态;这些缺口之后都已补上(production 文件入站、湿度 cube 和 Business KPI、一屏看板),现状以仓库根目录的英文 `README.md` 为准。

核对时间:2026-12-11 16:54–16:56 CST。只读了主办方页面和主办方在评论区的答复,没有打开任何参赛作品。

来源:
- 公告:<https://community.intersystems.com/post/intersystems-programming-contest-holiday-rush-supply-chain>(16:54 重新抓取,与 15:27 的副本逐行一致,评论仍为 20 条)
- 技术加分:<https://community.intersystems.com/post/technology-bonuses-intersystems-programming-contest-holiday-rush-supply-chain>
- 评审要点:<https://community.intersystems.com/post/what-experts-look-contest-entries>
- 比赛页:<https://openexchange.intersystems.com/contest/50>
- 起步仓库里的 `CONTEST_DESCRIPTION.md`(`isc-chlangle/sc-developer-contest-setup` @ `90f15b9`)

## 1. SCO 特性是不是硬性要求

公告对每个任务的写法是两行:`SCO features to use: …` 和 `What to build: …`。

| 任务 | SCO features to use(原文) |
|---|---|
| 1 Supplier Performance KPI | Analytics Cube, Business KPI |
| 2 Next-Expiring Lot API | SCO inventory data, IRIS REST API |
| 3 Humidity Alerts | Data Integration, Business KPI, Issue Management |
| 4 Warehouse Dashboard | Analytics Cube, Business KPI, Dashboard |

- 原文没有 must / required / mandatory 之类的措辞修饰这些特性,也没有说不用就不合格。它们以"要使用的特性"的形式列出,**不是可选建议的口吻,但也没有写成淘汰条件**。
- 明确写成硬性要求的只有 "General Requirements" 一节(见第 3 节),其中与 SCO 相关的只有一条:必须使用指定镜像。技术加分页另有一句 "Your application must use InterSystems Supply Chain Orchestrator (SCO)."
- 评审要点页:"Address the contest task thoroughly … Make it easy for reviewers to connect the contest objectives with specific features in your application." 该页自称是建议而非评分细则。
- **结论:特性清单不是书面的淘汰条件,但评审会按它对照。** (核对当时:任务 3 缺 Data Integration 和 Business KPI,任务 4 的 Dashboard 还没做;三项之后均已实现)这两处是对照时会被看到的缺口。

## 2. 是否指定"原生"实现

- 公告、加分页、评审要点页里都**没有** native、built-in、"must be built in SCO" 之类的要求。
- 任务 4 写的是 "Dashboard",没有指定 IRIS BI dashboard、SCO Workbench dashboard 还是自建页面。
- 主办方答复(Irène Mykhailova,Dec 1)确认可以用 SCO Workbench 建 KPI、cube、dashboard,"as long as the result is exported as code in the repo" 这一问得到的回答是 "Yes"。这说明原生路径被认可,但没有说它是唯一路径。
- Business Intelligence Visualization 加分只认 Power BI 和 Tableau(Irène,Dec 7:Superset、Metabase 不算)。自建看板不拿这项加分,也不因此违规。
- **结论:没有指定原生。** 自建一屏看板不违反任何书面要求;风险只在于"Dashboard"这个特性名在评审眼里是否等同于 SCO/IRIS BI 的 dashboard,公告没有回答。

## 3. 书面的硬性要求

来自公告 "General Requirements" 和 "README requirements":

1. 应用或库必须 fully functional;不能是已有库的导入或直接接口;不能是复制粘贴。
2. 开源,发布在 GitHub 或 GitLab。
3. 使用镜像 `intersystems/supplychainorchestrator-community` / `2026.1-1.7.3`。
4. 每个开发者或团队最多 3 个提交。
5. README 用英文,有清晰的逐步安装运行说明,按说明必须能跑起来。
6. Open Exchange 页面和 GitHub 仓库的 README 顶部都要有 TL;DR,两处内容一致。
7. 文档必须包含视频演示或应用工作方式的说明。
8. 申报技术加分必须在 README 里放 Bonus Table。

时间:代码截止 2026-12-20 23:59 ET;投票 12-21 至 12-27,期间只能补不需要改代码的加分材料(文章、视频)。

## 4. 主办方在评论区的答复

| 问题 | 答复(Irène Mykhailova,除非另注) |
|---|---|
| 是否可以不做完全部任务 | "Yes, the idea is to resolve all three original problems."(Dec 1) |
| 是否把 2026-12-11 当作"今天" | "Yes"(Dec 1) |
| 天气源有无偏好;能否用录制或模拟数据 | "No preference, but it should be an external data source to IRIS. If you want to create a container that spoofs it, that's fine."(Dec 1) |
| 扩展数据集算不算 Build Your Own Dataset | 新建或扩展现有数据集都可以(Dec 1) |
| 评审从哪里开始 | "Submissions should be ready to run from a clean clone in a fresh container." 数据集下载和载入要放进 setup 脚本,CSV 不要放进自己的仓库(Dec 1) |
| 脚本从哪里取数据集 | 从 `sc-developer-contest-setup` 仓库的固定 commit 下载可以(Dec 2) |
| 需要 sudo | 在 README 的安装步骤里标明(Dec 1) |
| 评审操作系统 | 可能因人而异,README 里写明平台要求(Dec 1) |
| 能否在应用里用 LLM | 可以,并建议看 SCO AI Assistant(Dec 1) |
| Online Demo | 提供部署平台和 20 credits(Elena E,Dec 3) |

## 5. 没有得到答复的问题(截至 16:54)

- **任务 3 的 "Data Integration" 具体指什么**(Dec 4 有人问:用互操作业务服务拉天气,再经 Data Integration 管道从文件或 SQL 表载入,还是要求外部 HTTP 源直接接在 Data Integration 里)。无答复。
- **21 天边界**(Dec 5 有人问:快照日 12-11,某批次 2027-01-01 到期,正好第 21 天,算不算太快到期)。无答复。本仓库 T2 的实现把第 21 天算作太快到期(跳过),这是我们自己的口径。

## 6. 文档之间的不一致

- 公告 "Your Mission":"addresses **all** the problems above";起步仓库 `CONTEST_DESCRIPTION.md`:"deals with **one or more** of the problems above"。主办方答复以前者为准。
- 公告的评论里有人指出 Open Exchange 页列了 13 项加分,`CONTEST_DESCRIPTION.md` 只列 4 项;正式口径是技术加分页的 12 类、最多 29 分。

## 7. 技术加分(12 类,最多 29 分)

| 加分项 | 分值 | 要点 |
|---|---|---|
| Build Your Own Dataset | 3 | 自建数据集作为应用输入 |
| Business Intelligence Visualization | 3 | 只认 Power BI 或 Tableau |
| Embedded Python | 3 | 在 IRIS 里用 Embedded Python 完成一项任务 |
| Docker Container Usage | 2 | 提供 Docker 配置和启动命令 |
| IPM Package Deployment | 2 | 发布 IPM 包 |
| Online Demo | 2 | 可访问的在线演示 |
| Implement an InterSystems Community Idea | 4 | 实现 Ideas Portal 上标为 Community Opportunity 的想法 |
| Find a Bug in Supply Chain Orchestrator | 最多 3 | 向 `intersystems-community/sco-bug-reports` 报可复现 bug,第一个 2 分,第二个 1 分 |
| Complete the Survey | 1 | 填问卷 |
| First Article | 2 | 发一篇 SCO 或 Workbench 相关文章 |
| Second Article | 1 | 第二篇或翻译 |
| Video | 3 | 不超过 5 分钟,演示 Sam 周一早上怎么用 |

本仓库实测到的两个可复现问题(issue-enabled KPI 描述超过 128 字符时静默不建 issue;官方 KPI 示例的 `valueType: "percent"` 和不带命名空间的 URL 都不可用)符合 bug 加分的形式。**报告 bug 是公开动作,没有做。**
