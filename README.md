# Holiday Promise Check

基于 InterSystems Supply Chain Orchestrator Community Edition **2026.1-1.7.3** 的私有工作仓。
当前内容:可复现探针,加上比赛三个任务的可运行实现和检查(T2 到期批次 REST、T1 供应商交付 KPI、T3 湿度摄入与 issue)。
没有提交参赛、没有 Apply、没有公开发布。

## 一键重建并跑全部检查

```bash
SCO_PASSWORD='<superuser 口令>' ./run_all.sh --reset   # 从干净实例开始,约 90 秒(镜像已在本地时)
SCO_PASSWORD='<superuser 口令>' ./run_all.sh           # 在现有实例上重跑
```

退出码 0 且最后一行 `EVERYTHING PASSED` 表示全部通过。最近一次完整输出在 `logs/run_all/run_all_reset.txt`。
口令只从环境变量读取,默认值见下文"运行"一节指向的官方入门页。
网络需要放行 `containers.intersystems.com` 和 `api.open-meteo.com`(云端会话用名为 `holiday-promise-check` 的环境)。

## 已实现的三个任务

### T2 下一个到期批次

`GET /api/holiday/lots/next?item=PART003[&asOf=YYYY-MM-DD][&minDays=21]`(Basic 认证)

- `asOf` 默认是数据快照日 `2026-12-11`;`minDays` 默认 21。
- 批次 = `SC_Data.ProductInventory` 的一行(数据集没有批次号,用行 `uid` 当批次 id)。
- 按日历日计天数(忽略时分):天数 < 0 为已过期;0 到 `minDays`(两端都含,即含当日和第 21 天)为"太快到期",跳过;大于 `minDays` 才合格。
- 可用量 = `quantity − quantityReserved`,不大于 0 的批次跳过。
- 返回最早到期的合格批次;没有合格批次时返回 200 且 `"lot": null` 并给出 `reason`;未知物料 404;参数错误 400。
- 成品礼篮(PROD*)在数据集里没有库存行,查询结果是 `lot: null`。
- 代码 `src/HolidayPromise/Lots.cls`、`src/HolidayPromise/API/REST.cls`;测试 `checks/t2_test.py`(15 项,期望值由独立的 Python 实现从 SCO Data API 原始数据算出)。

### T1 供应商交付 KPI

`kpi/*.json`,用 `tools/kpi_deploy.sh` 载入,基于预置的 `SupplyShipmentCube`:

| KPI | 口径 | 快照日取值 |
|---|---|---|
| `SupplierOnTimeDeliveryCommitted`(主口径) | 已到货发运中,实际到货不晚于承诺到货 8 小时的占比 | 994 / 1667 = 59.6% |
| `SupplierOnTimeDeliveryRequested`(对照) | 同上,对比请求到货时间 | 1381 / 1667 = 82.8% |
| `SupplierLateDeliveryCommitted` | 主口径的补集 | 673 / 1667 = 40.4% |
| `InboundShipmentExpectedLate`(`issueKpi: true`) | 在途且预计到货晚于承诺到货 8 小时以上 | 23 条,每条生成一个 issue |

- "准时"沿用 cube 自带的 ±8 小时分段:Early 和 OnTime 都算准时,Late 不算。
- 都可按 `supplier`、`carrier`、`shipMonth` 展开:`GET /api/SC/scbi/v1/kpi/values/<name>?expandDimension=supplier`。
- 百分比 KPI 的 `value` 是向上取整的整数,精确值用 `details.rawValue / details.baseValue`。
- `checks/t1_reconcile.py` 用独立 SQL 逐供应商对账分子分母;`checks/t1_issues.py` 触发并核对 issue。
- issue-enabled KPI 的 `description` 不能超过 128 字符,否则 SCO 静默地不生成 issue(见 `INTROSPECTION.md` 第 7 节)。

### T3 湿度摄入与告警

- 数据流:`tools/humidity_collect.py`(宿主机)从 SCO 读仓库坐标 → 请求 Open-Meteo(免密钥)的当前和逐小时预报相对湿度 → 把 JSON 文件写进 `sco-community-setup-example/external/humidity/in/` → production 里的 **Humidity File Service**(标准 `EnsLib.File.InboundAdapter`)拾取并归档 → **Humidity Ingest Process** 存读数、维护 issue。消息轨迹在 `Ens.MessageHeader`,处理结果在 `HolidayPromise_Interop.HumidityResponse` 和 production 事件日志。
- 同一逻辑也可同步调用:`humidity_collect.py --via rest` → `POST /api/holiday/humidity/readings`。
- 注意:`HolidayPromise.Setup` 把这两个业务主机加进了 SCO 自带的 `SC.Core.BP.SCDefaultProduction`(只加配置项,不改 SC.Core 的代码)。官方文档建议不要改 `SC.Core.*` 类;这里改的是它的 production 配置,升级 SCO 后需要重跑 `tools/deploy.sh`。
- 读数存入自建表 `HolidayPromise_Data.HumidityReading`(不改 `SC_Data`)。
- 规则(持续高湿):相对湿度连续 `minHours` 小时不低于 `threshold` 才算高湿;连续小时 = 已发生的逐小时读数 + 未来 `lookAheadHours` 小时内的预报,且这段高湿现在仍在持续或即将发生。默认 **85% / 12 小时 / 预报 24 小时**。
- 校准:`tools/humidity_calibrate.py` 用库里约 30 天逐小时读数统计各阈值×时长会触发多少次,结果在 `docs/HUMIDITY_CALIBRATION.md`(85%/12h:30 天 4 次;"瞬时 ≥80%"会触发 27 次)。
- 可配置:`GET/PUT /api/holiday/humidity/config`(按库位或 `*` 默认),改完立即重新评估;状态 `GET /api/holiday/humidity/status`。
- **演示假设**:读数是仓库坐标处的**室外**湿度(Open-Meteo 天气模型),只是仓内储存条件的代理,数据集里没有仓内传感器;阈值是一个月数据的校准值,不是产品质量限值。
- 高湿时在 `SC_Data.Issue` 建一个 open issue(`triggerType: externalEvent`、`impactedObjectType: Location`);持续高湿只更新同一个 issue;回落后关闭(`resolutionType: noLongerValid`)。
- 测试 `checks/t3_test.py`(19 项):规则结果与独立 Python 参考实现在 40 组(阈值,时长)上逐一比对;用一次性规则覆盖驱动 建 → 更新 → 关闭 → 重建;配置接口。
- 按当前真实读数和默认规则,仓库状态是 Normal(≥85% 只连续了 4 小时),没有打开的湿度 issue;这是规则的真实结果,不是故障。
- 采集(访问外网)在宿主机上跑:SCO 容器内没有 DNS,也走不了会话代理;进入 IRIS 的那一段走 production 文件入站。
- cube 与 Business KPI:`HumidityCube`(每条读数一个事实)上的 KPI `HighHumidityHoursShare`(逐小时读数中 ≥85% 的占比,137 / 754 = 18.2%),`LocationHumidityCube`(每个 SCO 库位一个事实,带最新湿度状态)上的 KPI `WarehouseSustainedHighHumidity`(处于持续高湿的库位数)。两个都是通过 SCO KPI API 定义和取值的 Business KPI,`issueKpi: false`:实测 SCO 1.7.3 的 KPI issue 关闭后同一对象不会再次生成(见 `INTROSPECTION.md` 第 8 节),所以湿度 issue 仍由本项目代码维护。每次评估后 cube 立即同步。测试 `checks/t3_kpi_test.py`(11 项,cube、KPI 与 SQL 对账)。
- 文件入站测试 `checks/t3_file_test.py`(14 项,含 31 天历史回填):真实采集文件、损坏文件、未知库位文件。

### T4 一屏看板

```bash
SCO_PASSWORD='<superuser 口令>' tools/dashboard_server.py     # 然后打开 http://localhost:8090/
```

- 页面 `dashboard/index.html`(单文件,无外部依赖);`tools/dashboard_server.py` 只监听本机,把页面的 `/api/...` 请求转发给 SCO 并从环境变量加认证(SCO 的接口 401 时不带 `WWW-Authenticate`,浏览器不会弹登录框),口令不进浏览器也不进文件;只转发 GET 和只读的 MDX 查询。
- 八张卡,每张卡底部标了数据来源:迟到销售单(SQL)、Closed 收入(SQL)、供应商准时率(SCO Business KPI)、供应商 Committed/Requested 并列的 Early/OnTime/Late 分段(IRIS BI MDX + KPI)、库存三段到期(SQL)、下一批次查询(T2 接口)、湿度状态(状态接口 + KPI)、湿度曲线(读数表 + KPI)。
- 口径:**迟到单 213** = 未 Closed 且承诺发货日早于快照日的销售单(FullShip 120、PartialShip 82、Open 11;其中还没发完的 93);**Early 算准时**(提前 8 小时以上);到期三段 = 已过期 / 0–21 天 / 21 天以上;Closed 收入 = Closed 销售单 `orderValue` 之和(与订单行之和相等)。
- 对账:`checks/dashboard_reconcile.py` 用无头浏览器渲染页面读出 39 个数字,逐个与"经 SCO Data API 下载原始行后用 Python 重算"的结果比较,结果表在 `docs/DASHBOARD_RECONCILIATION.md`,截图在 `docs/screenshots/dashboard.png`。

## 其他文件

| 路径 | 用途 |
|---|---|
| `run_all.sh` | 一键重建并跑全部检查 |
| `tools/deploy.sh` | 把 `src/` 编译进运行中的容器,创建 web 应用 `/api/holiday`,给 production 加湿度文件服务 |
| `tools/sco.py` | 本地 SCO 的 REST / MDX / 只读 SQL 小客户端 |
| `checks/data_chain.sh` | BOM、计量单位、供应商链的只读核对(12 项应为 0 的检查全为 0) |
| `INTROSPECTION.md` | cube 成员与口径、KPI 接口行为、issueKpi、IRIS BI 数据源等实测结论 |
| `NOTES.md` | 官方文档调研 |
| `PROBE_REPORT.md` | 首次探针记录 |

---

# 探针部分(原 README)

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
