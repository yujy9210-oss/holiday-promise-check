# 公开与送审清单(备齐,未执行)

状态:**以下动作一项都没有做。** 用户已同意 MIT LICENSE 以及闸门通过后的公开、送审、Apply、bug/文章/视频发布、问卷代填;执行时点等本机三方确认。

最终代码 SHA:`50e4016`(三次干净连跑各 176 PASS,见 `logs/final/`)。其后的提交只加证据、视频、LICENSE 和文档。

## 公开前要定的事

1. **提交信息里的会话链接。** 每条提交末尾有 `Claude-Session: https://claude.ai/code/session_…` 和 `Co-Authored-By`。公开后任何人可见(链接本身需登录才能打开)。保留,或改写历史后强推,二选一;改写会改变所有 SHA,证据段里的 SHA 要同步改。
2. **LICENSE 署名。** 现在写的是 GitHub 账号名 `yujy9210-oss`,要换成真实姓名或团队名请指定。
3. **仓库内 22.8 MB 视频。** 公开后可留可删(上传到视频平台后只留链接)。
4. **中文笔记 `docs/notes-zh/`。** 是探针阶段的过程记录,公开无敏感内容(已扫描),但评审看英文;保留即可。

## 执行顺序(每步都是对外动作)

| 步 | 动作 | 材料 | 做完后要回填 |
|---|---|---|---|
| 1 | GitHub 仓库改为 public | 本仓库 | 用未登录浏览器确认可克隆 |
| 2 | 从公开地址全新克隆再跑一次 `./run_all.sh --reset` | README | 结果记入 `logs/` |
| 3 | 上传视频(YouTube 等) | `docs/video/holiday-promise-check.mp4`、`.srt` | README 加分表 Video 行填链接并标 `+` |
| 4 | 在 `intersystems-community/sco-bug-reports` 提 issue | `docs/drafts/BUG_REPORTS.md`(3 条,提交前在干净实例上各复现一次并附原始请求/响应) | 加分表 Bug 行填 issue 链接并标 `+` |
| 5 | Developer Community 发两篇文章 | `docs/drafts/ARTICLE_1.md`、`ARTICLE_2.md`(第 2 篇里标了 at the time of writing 的数字发前刷新) | 加分表两行填链接并标 `+` |
| 6 | Open Exchange 建应用并送审 | `docs/drafts/OPEN_EXCHANGE_LISTING.md` | — |
| 7 | 审核通过后在比赛页 Apply | <https://openexchange.intersystems.com/contest/50> | — |
| 8 | 填问卷 | 需要问卷链接和用户本人的看法(使用体验、建议) | 加分表 Survey 行标 `+` |

## 云端执行者做不了或需要账号的部分

- 步骤 3–8 都需要用户本人的账号登录(视频平台、GitHub issue 可由已装的 GitHub App 代提,其余 InterSystems SSO)。云端容器没有这些登录态。
- 问卷内容是用户意见,代填需要用户给出要点。

## 没有声称的加分

Build Your Own Dataset、Business Intelligence Visualization(看板是自建页面,不是 IRIS BI dashboard)、IPM、Online Demo、Community Idea:都没有做,加分表留空。
