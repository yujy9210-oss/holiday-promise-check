# 公开与送审清单(备齐,未执行)

状态:**以下动作一项都没有做。** 用户已同意 MIT LICENSE 以及闸门通过后的公开、送审、Apply、bug/文章/视频发布、问卷代填;执行时点等本机三方确认。

最终代码 SHA:`ea92ead`(改写前为 `50e4016`)(三次干净连跑各 176 PASS,见 `logs/final/`)。其后的提交只加证据、视频、LICENSE 和文档。

## 公开前要定的事

1. **提交信息里的会话链接。** 已处理:历史已改写,只删 `Claude-Session` 行,保留 Claude 作者与 `Co-Authored-By`;新旧 SHA 对照见 `docs/SHA_MAP.md`。GitHub 上旧提交在垃圾回收前仍可凭旧 SHA 访问,见该文件末尾。
2. **LICENSE 署名。** 已定:JY Yu。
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

## 公开前必须先处理:旧提交在 GitHub 上仍可取到

2026-12-11 强制推送改写后的历史之后实测:`git fetch origin 4aaeb816cb986f56cff02fef724b03934b0fa423`(改写前的旧 HEAD)**仍然成功**。GitHub 不会立刻回收被强推掉的提交,知道旧 SHA 的人在仓库公开后仍能读到带 `Claude-Session` 行的旧提交信息(旧 SHA 写在 `docs/SHA_MAP.md` 和 `logs/` 里)。

两条路,任选其一,都要在本机做:

1. **新建仓库(推荐)。** 删除现有私仓后用同名重建(或另建新仓),把本地改写后的 `main` 推上去。新仓库里从未有过旧对象。
2. 联系 GitHub Support 请求对该仓库做垃圾回收,确认旧 SHA 返回 404 后再公开。

验证方法:公开前在任意克隆里执行上面的 `git fetch origin 4aaeb816…`,应当失败。
