# SCO Community Edition 探针(可复现)

对 InterSystems Supply Chain Orchestrator Community Edition **2026.1-1.7.3** 的一次性技术探针:
启动官方两个容器,把官方比赛数据集载入 `SC_Data`,并跑五项验收。
这不是参赛作品:没有提交、没有 Apply、没有仓库、没有付费内容。

## 运行

```bash
cd /home/user/holiday-promise-check
SCO_PASSWORD='<superuser 口令>' ./probe.sh           # 运行;可重复执行
SCO_PASSWORD='<superuser 口令>' ./probe.sh --reset   # 先删除实例数据,再从零开始
./probe.sh --down                                    # 停掉两个容器
```

`SCO_PASSWORD` 是 `superuser` 的口令。默认值见官方入门页
(<https://community.intersystems.com/post/getting-started-supply-chain-orchestrator-community-edition>,"Using the Community Edition"一节)。
脚本只从环境变量读取它,不写入任何文件;不设置时终端登录、编译、载入、行数核对照常进行,REST 两项检查记为 FAIL。

退出码 0 表示五项全部通过。实测从 `--reset` 到全部通过约 26 秒(镜像已在本地时)。

## 前提

- 以 root 运行,已安装 docker(含 compose 插件)、git、curl。脚本不安装任何软件。
- 网络能访问 `containers.intersystems.com`(镜像)和 `github.com`(两个官方仓库)。
  在 Claude 云端会话里,前者需要在环境的网络白名单中放行。
- 磁盘:SCO 镜像约 5.7GB。

## 脚本做了什么

| 步骤 | 内容 | 验收项 |
|---|---|---|
| 0 | `docker info` 不通时后台启动 `dockerd`(日志 `logs/dockerd.log`) | |
| 1 | 克隆两个官方仓库并固定到已验证的 commit;`--reset` 时 `compose down` 并删除 `external/` | |
| 2 | 拉镜像;把 `external/` 属主改成镜像内 IRIS 用户的 uid(否则首次启动报 `ERROR #5001: Cannot create target: /external/dur/`) | |
| 3 | `docker compose up -d`,等待两个容器 healthy | 1 |
| 4 | `iris session IRIS -U SC` 终端登录;清除 `SuperUser` 的"首次登录须改密"标志(不改口令);REST `backend-version` 应返回 `1.7.3` | 2 |
| 5 | 把 `src/Probe/*.cls` 拷进容器并编译 | 4 |
| 6 | `Probe.Loader.LoadAll` 载入 17 个 CSV;逐表比较 `SELECT COUNT(*)` 与 `wc -l − 1` | 3 |
| 7 | `GET /api/SC/scdata/v1/products/PROD001` 返回 200 且字段与 CSV 一致;`GET .../productinventories` 返回 200 | 5 |

重复运行时,已有数据的表会被跳过(`SKIPPED, table already has N rows`),不会重复插入。

## 固定的官方来源

| 内容 | 来源 | 版本 |
|---|---|---|
| compose + 网关配置 | <https://github.com/intersystems-community/sco-community-setup-example> | `6e01194` |
| 数据集(17 CSV) | <https://github.com/isc-chlangle/sc-developer-contest-setup> | `90f15b9` |
| SCO 镜像 | `containers.intersystems.com/intersystems/supplychainorchestrator-community` | `2026.1-1.7.3` |
| 网关镜像 | `containers.intersystems.com/intersystems/webgateway` | `2026.1` |

## 已知限制

- CSV 表头与 `SC_Data` 列名不一致,列映射是探针自己写的(见 `Probe.Loader.LoadAll`),不是官方映射。
  两列没有对应目标列,未载入:`products.csv` 的 `ImageUrl`、`salesOrders.csv` 的 `Type`。
- `superuser` 保持官方默认口令,只适合本地一次性容器。
- 实例数据在 `sco-community-setup-example/external/`,容器重启后保留;会话容器被回收后全部消失,重跑脚本即可恢复。
- 官方仓库里的 `webgateway/CSP.ini` 自带一行网关连接口令,这是官方文件原样内容,探针没有改动。

## 文件

见 `PROBE_REPORT.md`(首次探针的逐步记录,当时目录为 /home/user/sco-probe)和 `NOTES.md`(官方文档调研:cube / KPI / dashboard / 数据集成 / REST 路径)。
