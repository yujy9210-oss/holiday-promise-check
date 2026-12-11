# InterSystems SCO Community Edition 探针报告

> 历史记录:2026-12-11 15:25–15:33 首次探针的逐步记录,当时的工作目录是临时目录,还没有仓库,也没有任何应用代码。之后的全部变化以仓库根目录的英文 `README.md` 为准。

- 开始时间(`date` 原样):`Fri Dec 11 07:25:42 UTC 2026` / `Fri Dec 11 15:25:42 CST 2026`
- 判负时限:2026-12-11 19:25 CST(4 小时)
- 验收完成时间:`Fri Dec 11 15:33:10 CST 2026`(用时约 8 分钟)
- 结论:**五项验收全部通过**。未参赛、未提交、未 Apply、未建仓库、未付费、未写入任何密钥。

## 1. 锁定的验收细节(15:25–15:28)

| 项 | 锁定值 | 来源 |
|---|---|---|
| SCO 镜像 | `containers.intersystems.com/intersystems/supplychainorchestrator-community:2026.1-1.7.3` | 官方仓库 `intersystems-community/sco-community-setup-example` 的 `docker-compose.yml`(commit `6e01194`);比赛公告页同样指定该镜像 |
| 网关镜像 | `containers.intersystems.com/intersystems/webgateway:2026.1` | 同上 |
| 两容器 | `sco`(1972)、`webgateway`(52773→80) | 官方入门页表格 |
| 数据集 | `isc-chlangle/sc-developer-contest-setup` 的 `dataset/`,17 个 CSV(commit `90f15b9`) | 比赛公告页 → Open Exchange 包 `sc-developer-contest-setup` |
| SC 登录 | 命名空间 `SC`;用户 `superuser`,官方文档默认口令,首次登录强制改密 | 官方入门页 |
| ObjectScript 类 | 自写 `Probe.Util`、`Probe.Loader`(`src/Probe/`) | 本探针 |
| REST 路径 | `GET /api/SC/scdata/v1/backend-version` → `1.7.3`;`GET /api/SC/scdata/v1/products/{uid}` → `uid,name,type,productBrand,productCategory,productFamily` | 官方 `sco-workbench` 源码注释 + 实测 |

## 2. 环境与阻塞

- 15:25 四个 InterSystems 主机被会话网络策略拒绝(`CONNECT tunnel failed, response 403`)。
  经用户审批,在 Default 环境白名单加入 `community.intersystems.com`、`openexchange.intersystems.com`、
  `containers.intersystems.com`、`docs.intersystems.com`。**探针结束后如不再需要,可在环境设置中移除。**
- 15:28 `docker compose pull` 完成(SCO 镜像磁盘占用 5.74GB)。
- 15:28:54 首次 `docker compose up -d`:`sco` 容器 `Exited (1)`,日志:
  `Error while moving data directories ERROR #5001: Cannot create target: /external/dur/`
  原因:宿主 `./external` 属 root,容器内 IRIS 以 `irisowner`(uid 51773)运行。
  修复:`chown -R 51773:51773 external`,再 `docker compose up -d`。

## 3. 验收结果

### 3.1 两容器 healthy — 通过(15:31:13 / 复核 15:33:02)

```
NAMES                               IMAGE                                                                                     STATUS
sco-community-setup-example-sco-1   containers.intersystems.com/intersystems/supplychainorchestrator-community:2026.1-1.7.3   Up About a minute (healthy)
webgateway                          containers.intersystems.com/intersystems/webgateway:2026.1                                Up 4 minutes (healthy)
```

### 3.2 SC 命名空间登录 — 通过(15:31:17–15:31:27)

终端 `docker exec -i <sco> iris session IRIS -U SC`:

```
NS=SC USER=irisowner ROLES=%All
IRIS for UNIX (Ubuntu Server LTS for x86-64 Containers) 2026.1 (Build 234U) Fri Mar 27 2026 14:07:14 EDT
```

Web/REST 以 `superuser` 登录:首次返回 `HTTP/1.1 401 Unauthorized`(账户带"首次登录须改密"标志,无法经 Basic 认证完成改密)。
处理:在 `%SYS` 执行 `Security.Users.Modify("SuperUser")` 把 `ChangePassword` 置 0(返回 `modify=1`),口令保持官方默认值未改。
之后 `backend-version` 返回 `HTTP/1.1 200 OK`,正文 `1.7.3`;管理门户 SC 主页返回 200。

### 3.3 核心表载入,行数 = CSV 行数 − 1 — 通过(载入 15:32:41–15:32:44,复核 15:33:10)

官方 CSV 表头与 SC_Data 列名不一致,需自行映射(映射写在 `Probe.Loader.LoadAll`)。
17 表全部 `errors=0`。两个 CSV 列在对应表中没有同义列,未载入:`products.csv` 的 `ImageUrl`(实际值为 `USD`)、`salesOrders.csv` 的 `Type`。

```
file | wc -l | wc-1 | table | SQL COUNT | verdict
BOM.csv | 40 | 39 | SC_Data.BOM | 39 | MATCH
carriers.csv | 4 | 3 | SC_Data.Carrier | 3 | MATCH
customers.csv | 11 | 10 | SC_Data.Customer | 10 | MATCH
demandPlan.csv | 39 | 38 | SC_Data.DemandPlan | 38 | MATCH
inventoryThresholds.csv | 25 | 24 | SC_Data.InventoryThreshold | 24 | MATCH
locations.csv | 18 | 17 | SC_Data.Location | 17 | MATCH
productInventory.csv | 121 | 120 | SC_Data.ProductInventory | 120 | MATCH
products.csv | 25 | 24 | SC_Data.Product | 24 | MATCH
purchaseOrderLines.csv | 2975 | 2974 | SC_Data.PurchaseOrderLine | 2974 | MATCH
purchaseOrders.csv | 1511 | 1510 | SC_Data.PurchaseOrder | 1510 | MATCH
salesOrderLines.csv | 7162 | 7161 | SC_Data.SalesOrderLine | 7161 | MATCH
salesOrders.csv | 3621 | 3620 | SC_Data.SalesOrder | 3620 | MATCH
salesShipmentLines.csv | 6626 | 6625 | SC_Data.SalesShipmentLine | 6625 | MATCH
salesShipments.csv | 4205 | 4204 | SC_Data.SalesShipment | 4204 | MATCH
suppliers.csv | 7 | 6 | SC_Data.Supplier | 6 | MATCH
supplyShipmentLines.csv | 2787 | 2786 | SC_Data.SupplyShipmentLine | 2786 | MATCH
supplyShipments.csv | 1778 | 1777 | SC_Data.SupplyShipment | 1777 | MATCH
```

合计 30,938 行。CSV 为 CRLF、无 BOM、末行有换行、无跨行字段,所以 `wc -l − 1` 等于数据记录数。

### 3.4 ObjectScript 编译无错 — 通过(15:31:52、15:32:41)

```
Loading file /tmp/probe/src/Probe/Util.cls as udl
Compiling class Probe.Util
Compiling routine Probe.Util.1
Load finished successfully.

Loading file /tmp/probe/src/Probe/Loader.cls as udl
Compiling class Probe.Loader
Compiling routine Probe.Loader.1
Load finished successfully.
```

### 3.5 REST 返回 200 + 已知字段 — 通过(15:32:50,复核 15:33:02)

`curl -u superuser:<默认口令> http://localhost:52773/api/SC/scdata/v1/products/PROD001`

```
{"recordCreatedTime":"2026-12-11T07:32:41.806Z","lastUpdatedTime":"2026-12-11T07:32:41.806Z","uid":"PROD001","productCategory":"Gift Basket","productBrand":"CrunchCo","productFamily":"Cookies","name":"Classic Holiday Cookie Basket","type":"Product"}
HTTP 200
```

与 `products.csv` 第 2 行一致:`PROD001,Classic Holiday Cookie Basket,Product,CrunchCo,Gift Basket,Cookies,USD`。
同批探测:`scdata/v1/products` 200、`scdata/v1/suppliers` 200、`scmodel/v1/objects` 200、`scdata/v1/issues` 200(`[]`)、`scdata/v1/productinventory` 404。

## 4. 后续要注意

- **库存 REST 路径**:首次探针时猜的 `scdata/v1/productinventory` 返回 404;后经官方文档确认正确路径是 `scdata/v1/productinventories`,实测 200(见 `NOTES.md`)。
- **`superuser` 仍是默认口令**,仅适合这个一次性容器。
- **数据落在 `sco-community-setup-example/external/`**(容器重启保留);dockerd 是手动启动的后台进程,会话容器回收后全部消失。
- **未使用 SCO Workbench 官方加载器**(需构建其镜像),改用自写 ObjectScript 加载类;没有手动构建 cube,也没有定义 KPI。
- **可复现脚本**:`probe.sh`(见 `README.md`),15:37 从干净状态重跑,五项全部通过。

## 5. 工作目录

```
/home/user/sco-probe/
  PROBE_REPORT.md
  pages/                          官方页面原始 HTML 与文本
  sco-community-setup-example/    官方 compose(未改动;external/ 属主改为 51773)
  sc-developer-contest-setup/     官方数据集
  sco-workbench/                  官方 Workbench 源码(仅阅读,未运行)
  src/Probe/{Util,Loader}.cls  自写探针类
  logs/                           脚本运行输出(rowcheck.txt 等)
```
