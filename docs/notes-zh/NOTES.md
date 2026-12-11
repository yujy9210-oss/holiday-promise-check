# 官方文档调研笔记(只读)

> 历史记录:2026-12-11 动手实现之前的官方文档调研笔记。其中"打算怎么做 / 还没做"的段落是当时的计划,不代表现状;实际做法以仓库根目录的英文 `README.md` 为准(例如湿度 issue 最终没有用 issueKpi,原因见 `INTROSPECTION.md` 第 8 节)。

调研时间:2026-12-11 15:34–15:39 CST。范围:SCO 2026.1 官方文档 + 对本地探针实例的只读 GET / 只读 SQL。
没有创建 KPI、dashboard、issue、production,也没有手动构建 cube。

- 文档根:<https://docs.intersystems.com/supplychain20261/csp/docbook/DocBook.UI.Page.cls?KEY=SCINTRO>
- 下文 `DOC:KEY` 指 `https://docs.intersystems.com/supplychain20261/csp/docbook/DocBook.UI.Page.cls?KEY=<KEY>`
- 文档正文的文本副本在 `reference/docs/`(本地,不入仓)(每个 KEY 一个 `.txt`)
- 标 **[实测]** 的是在本地实例上看到的,标 **[文档]** 的只来自文档、没有验证

## 1. 比赛四个任务与对应 SCO 能力

来源:比赛公告 <https://community.intersystems.com/post/intersystems-programming-contest-holiday-rush-supply-chain>

| 任务 | 公告要求的 SCO 特性 | 要做的东西 |
|---|---|---|
| 1 供应商绩效 KPI | Analytics Cube, Business KPI | 按供应商的准时交付 KPI,用采购订单和供货发运 |
| 2 下一个到期批次 API | SCO inventory data, IRIS REST API | 输入物料,返回在库且最先到期的批次;跳过已过期和 3 周内到期的 |
| 3 湿度告警 | Data Integration, Business KPI, Issue Management | 从天气源接入仓库所在地湿度,湿度高时创建 issue |
| 4 仓库看板 | Analytics Cube, Business KPI, Dashboard | 一屏看板:到期库存占比、迟交销售订单数、按产品收入等 |

数据快照日是 2026-12-11,覆盖 2026-11-20 至 2027-01-31。

## 2. REST 路径

### 2.1 库存的正确路径是 `productinventories`

[文档] [DOC:SCAPI_data](https://docs.intersystems.com/supplychain20261/csp/docbook/DocBook.UI.Page.cls?KEY=SCAPI_data) 的 "Default Sorting" 表给出每个对象的 URL path:

| 对象 | URL path | 对象 | URL path |
|---|---|---|---|
| Carrier | `carriers` | DemandPlan | `demandplans` |
| Customer | `customers` | SalesOrder | `salesorders` |
| Supplier | `suppliers` | SalesOrderLine | `salesorderlines` |
| Product | `products` | SalesShipment | `salesshipments` |
| Location | `locations` | SalesShipmentLine | `salesshipmentlines` |
| BillOfMaterial | `billofmaterials` | PurchaseOrder | `purchaseorders` |
| InventoryThreshold | `inventorythresholds` | PurchaseOrderLine | `purchaseorderlines` |
| Milestone | `milestones` | SupplyShipment | `supplyshipments` |
| **ProductInventory** | **`productinventories`** | SupplyShipmentLine | `supplyshipmentlines` |
| ProductSupplier | `productsuppliers` | ManufacturingOrder | `manufacturingorders` |
| SupplyPlan | `supplyplans` | | |

基址是 `/api/{NAMESPACE}/scdata/v1/`,本实例即 `http://localhost:52773/api/SC/scdata/v1/`。

[实测] `GET /api/SC/scdata/v1/productinventories?productId=PART001&expirationDate=2027-01-01..&sortBy=expirationDate&pageSize=1`
返回 `HTTP/1.1 200 OK`,响应头 `PAGEINDEX: 0 / PAGESIZE: 1 / RETURNCOUNT: 1`,正文字段:
`uid, siteLocationId, productId, quantity, quantityUom, expirationDate, recordCreatedTime, lastUpdatedTime`。
之前猜的 `productinventory`(单数)返回 404。

### 2.2 查询语法(任务 2 可直接用)

[文档] DOC:SCAPI_data:

- 多个参数是 AND;字符串匹配不区分大小写。
- 列表:`brand=Lenovo,Dell`。范围(日期和数值,两端含):`price=100..200`、`price=..200`、`price=100..`。
- 空值:`attr=NULL` / `attr=NOTNULL`。
- 排序:`sortBy=a,-b`(`-` 为降序)。
- 分页:`pageSize` 默认 100、最大 1000;`pageIndex` 从 0 开始;响应头带 `pageSize / pageIndex / returnCount`。
- 日期用 ISO 8601;无时区按 UTC。
- 批量载入:`POST /api/{NS}/scdata/v1/bulkupload`(异步),状态 `GET .../bulkupload/{uploadId}`。探针没有用它。

### 2.3 数据集里没有批次号

[实测] `SC_Data.ProductInventory` 有 `lotNumber` 列,但官方 `productInventory.csv` 只有
`id, LocationId, ProductId, Quantity, UoM, ExpirationDate`;载入后 `lotNumber` 非空行数为 0。
任务 2 的"批次"只能用每行的 `uid` 加 `expirationDate` 表示,除非自己扩展数据。

### 2.4 其他 API 基址

[文档] [DOC:SCAPI_reference](https://docs.intersystems.com/supplychain20261/csp/docbook/DocBook.UI.Page.cls?KEY=SCAPI_reference)、[DOC:SCAPI_datamodel](https://docs.intersystems.com/supplychain20261/csp/docbook/DocBook.UI.Page.cls?KEY=SCAPI_datamodel)

| API | 基址 | 实测 |
|---|---|---|
| Data API | `/api/{NS}/scdata/v1` | `products`、`suppliers`、`issues`、`productinventories`、`locations/{uid}`、`backend-version` 均 200 |
| Data Model API | `/api/{NS}/scmodel/v1` | `objects`、`objects/Issue` 200 |
| Analytics(KPI / issue 管理) | `/api/{NS}/scbi/v1` | `kpi/definitions` 200,返回 `{"Status":"Success","Message":"No KPI definition found"}` |
| IRIS BI REST | `/api/deepsee/v3/{NS}` | `Info/Cubes`、`Info/Filters/{cube}`、`Info/Measures/{cube}` 200 |

`POST /api/{NS}/scmodel/v1/attributes/{ObjectName}` 可给对象加自定义属性;文档提醒没有修改或删除自定义属性的 API。

## 3. Cube

[文档] [DOC:SCINTRO_cubes](https://docs.intersystems.com/supplychain20261/csp/docbook/DocBook.UI.Page.cls?KEY=SCINTRO_cubes):
数据载入 supply chain 表、且自动系统任务构建完 cube 之后即可用;用 Analyzer 浏览;自定义属性或新对象需要复制 cube 或新建 cube。
文档列出 7 个 cube:SalesOrder、SalesOrderLine、SalesShipment、PurchaseOrder、PurchaseOrderLine、SupplyShipment、Inventory。

[实测] 本镜像里实际有 8 个 cube,与文档列表不一致:

```
ConsolidatedInventoryCube, IssueCube, PredictedInventoryCube, ProductInventoryCube,
SalesOrderCube, SalesOrderLineCube, SalesShipmentCube, SupplyShipmentCube
```

**没有 PurchaseOrder / PurchaseOrderLine cube。** 任务 1 的供应商准时率只能基于 `SupplyShipmentCube`,或自己建 cube。

[实测] `SupplyShipmentCube`:度量只有 `%COUNT`;维度层级:

```
[carrier].[H1].[name]; [supplier].[H1].[country]; [supplier].[H1].[name]; [status].[H1].[status];
[transportMode].[H1].[mode]; [actualShipDate].[H1].[year|quarter|month]; [actualTimeOfArrival].[H1].[value];
[shipFromLocation].[H1].[country|state]; [shipToLocation].[H1].[country|state];
[actualVsCommittedDelivery].[H1].[status]; [actualVsRequestedDelivery].[H1].[status];
[estimatedVsCommittedDelivery].[H1].[status]; [estimatedVsRequestedDelivery].[H1].[status];
[predictedVsCommittedDelivery].[H1].[status]; [predictedVsRequestedDelivery].[H1].[status]
```

`[supplier].[H1].[name]` 加 `[actualVsCommittedDelivery]` / `[actualVsRequestedDelivery]` 正好对应"按供应商的准时交付"。

[实测] `ProductInventoryCube`:度量 `%COUNT, availableQuantity, reservedQuantity, totalQuantity, totalValue`;维度层级:

```
[productCategory].[H1].[Category|productId]; [productFamily].[H1].[Family|productId]; [productBrand].[H1].[brand|productId];
[productClass].[H1].[class|productId]; [expirationDateHierarchy].[H1].[year|month]; [inventoryType].[H1].[inventoryType];
[siteLocationHierarchy].[H1].[country|siteLocationId]; [inventoryStatus].[H1].[status]; [expirationStatus].[H1].[status]
```

`[expirationStatus].[H1].[status]` 可用于任务 4 的"到期库存占比"。各 status 维度的成员取值没有查。

### Cube 何时有数据

[文档] [DOC:SCINTRO_taskref](https://docs.intersystems.com/supplychain20261/csp/docbook/DocBook.UI.Page.cls?KEY=SCINTRO_taskref):
`SC.Core.Tasks.BuildCubes` 全量重建;`SC.Core.Tasks.SynchCube` 增量同步(不含 Consolidated/PredictedInventory 和 IssueCube);
`SC.Core.Tasks.SynchIssueCube` 同步 issue cube。文档说这些任务需要自己加到 Task Manager。

[实测] CE 镜像已预置三个任务:`SC_MasterTask`(`SC.Tasks.MasterTask`)、`SC_SCDailyTask`(`SC.Tasks.DailyTask`)、`SC_LogPurgeTask`,均未挂起。
没有手动构建的情况下 cube 会自己填充,但有延迟且不同步:
- 第一次载入后约 3 分钟:`ProductInventoryCube`=120、`SupplyShipmentCube`=1777(与表行数一致)。
- 重置后载入约 1 分钟:`SalesOrderCube`=3620,另两个仍为 0。

推断是 `SC_MasterTask` 周期性同步,周期和它具体调用哪些 `SC.Core.Tasks.*` 没有查。演示脚本里要么等待,要么显式跑构建。

## 4. Business KPI

[文档] [DOC:SCINTRO_kpiconfig](https://docs.intersystems.com/supplychain20261/csp/docbook/DocBook.UI.Page.cls?KEY=SCINTRO_kpiconfig)、
[DOC:SCINTRO_kpiconfigex](https://docs.intersystems.com/supplychain20261/csp/docbook/DocBook.UI.Page.cls?KEY=SCINTRO_kpiconfigex)、
[DOC:SCAPI_kpi](https://docs.intersystems.com/supplychain20261/csp/docbook/DocBook.UI.Page.cls?KEY=SCAPI_kpi)

KPI 是一个 JSON 定义,基于 cube 的 MDX 表达式,用 REST 载入;不需要写类。

```json
{
  "name": "ExpectedEarlyDeliverySupplyShipment",
  "label": "...", "description": "...",
  "baseObject": "SupplyShipment",
  "status": "Active",
  "watchingThreshold": 5, "warningThreshold": 10,
  "issueKpi": true, "defaultIssueSeverity": 2, "analysisService": "Early Arrival Process",
  "type": "DeepSee",
  "deepseeKpiSpec": {
    "namespace": "SC",
    "cube": "SupplyShipmentCube",
    "kpiMeasure": "%COUNT",
    "valueType": "percent",
    "kpiConditions": ["[actualTimeOfArrival].[H1].[value].&[<null>]", "[estimatedVsRequestedDelivery].[H1].[status].&[Early]"],
    "baseConditions": ["[actualTimeOfArrival].[H1].[value].&[<null>]"],
    "kpiDimensions": [{"name": "supplier", "label": "Supplier", "cubeDimension": "[supplier].[H1].[name]"}]
  }
}
```

- `kpiConditions` 是 MDX 成员表达式列表,自动 AND;`valueType` 为百分比时 `baseConditions` 定义分母,分子是两组条件合并。
- `kpiDimensions` 是 MDX 层级表达式,给出可下钻维度;表达式用 Analyzer 的 Display Query 取得。
- 两个阈值:`watchingThreshold`(绿→黄)、`warningThreshold`(黄→红)。
- 文档内部不一致,用之前要实测:`valueType` 在示例里写 `"percent"`,在 API 属性表里写 `raw/percentage`;
  部署示例写 `POST /api/scbi/v1/kpi/definitions`(无命名空间),API 页写 `/api/{NAMESPACE}/scbi/v1/kpi/definitions`。
  [实测] 带命名空间的 `GET /api/SC/scbi/v1/kpi/definitions` 返回 200。

端点(均在 `/api/{NS}/scbi/v1` 下):

| 用途 | 调用 |
|---|---|
| 列出 / 新建 | `GET` / `POST kpi/definitions` |
| 读 / 改 / 删 | `GET` / `PUT` / `DELETE kpi/definitions/{KPI_NAME}` |
| 取值 | `GET kpi/values/{KPI_NAME}` → `{"kpiName":..., "values":[{"label":"kpi","value":...}]}` |
| 按维度展开 | `GET kpi/values/{KPI_NAME}?expandDimension={dimName}` |
| 明细记录 | `GET kpi/listings/{KPI_NAME}`(支持分页和排序) |
| 过滤 | `?kpiFilter=(dim1,value1),(dim2,value2)`;同一维度不能同时用于 `expandDimension` |

[实测] 新实例里没有任何预置 KPI 定义。

## 5. Issue Management

[文档] [DOC:SCINTRO_issuemgmt](https://docs.intersystems.com/supplychain20261/csp/docbook/DocBook.UI.Page.cls?KEY=SCINTRO_issuemgmt)、
[DOC:SCAPI_issue](https://docs.intersystems.com/supplychain20261/csp/docbook/DocBook.UI.Page.cls?KEY=SCAPI_issue)

产生 issue 的途径:
1. **KPI**:定义里 `"issueKpi": true`,任务 `SC.Core.Tasks.UpdateKPIssue` 为每条命中记录建 issue;记录不再命中时自动关闭(`resolutionType = noLongerValid`)。
2. **BPL/DTL**:任何数据集成或业务流程都可以建 issue。
3. **Data API**:`POST /api/{NS}/scdata/v1/issues`;查询 `GET .../issues?status=open`。
4. 自定义逻辑定期扫表后调 Data API。

管理端点(`/api/{NS}/scbi/v1`):`POST kpiissues`(body `{"kpi": "<name>"}`,强制刷新某 KPI 的 issue)、
`POST runissueanalysis/{ISSUE-ID}`(body `{"processName": "..."}`)、`POST completeissueworkflow/{ISSUE-ID}`、`POST closeissue/{ISSUE-ID}`。

Issue 状态:`open → workflow → workflow action triggered/success/error → closed`。
分析由 BPL 业务流程完成,见 [DOC:SCINTRO_bpl](https://docs.intersystems.com/supplychain20261/csp/docbook/DocBook.UI.Page.cls?KEY=SCINTRO_bpl)(没有细读)。

[实测] `GET /api/SC/scmodel/v1/objects/Issue` 给出的属性(`!` 为必填):

```
uid!, description, issueCategory, issueRegion, triggerType, triggerObjectId, impactedObjectType, impactedObjectId,
issueData, processName, source, severity(Integer), urgency(Integer), status, closeTime,
resolutionUser, resolutionType, resolutionNote, recordCreatedTime, lastUpdatedTime
```

[实测] 新实例 `GET /api/SC/scdata/v1/issues` 返回 `[]`。

## 6. 湿度 Data Integration

SCO 文档里没有"湿度"或天气的专门章节;"Data Integration"指 IRIS 互操作 production。能确认的只有通用机制:

[文档] [DOC:SCINTRO_solution](https://docs.intersystems.com/supplychain20261/csp/docbook/DocBook.UI.Page.cls?KEY=SCINTRO_solution):
- 数据可以通过产品 API 载入,也可以在 supply chain 命名空间的 production 里载入。
- production 必须在 supply chain 命名空间,应包含 `SC.Core.BP.Service.SingleIssueBS`,每类 issue 分析一个业务流程。
- 安装时自动加入的 host:`SC.Core.BP.Service.QueueUploads`、`QueueIssueAnalysis`、`QueueScenarioAnalysis`、`ScenarioAnalysisCallAction`,以及 `SC.Core.BP.Process.ProcessJob`、`RunIssueAnalysisJob`、`RunScenarioAnalysisJob`。两个 Queue 服务的 Pool Size 必须保持 1。
- 安全定制规则:可以改 `SC.Data.*`(不要手改 Storage);不要改 `SC.Core.*`;不要往框架自带的包里加类;自己的类放别的包。

[实测] 启动日志显示实例已自动运行 production `SC.Core.BP.SCDefaultProduction`(命名空间 SC)。

由此推出的做法(**我的推断,未实现未验证**):
1. 在自己的包里写一个出站 REST 业务操作(或定时业务服务)去拉天气源的湿度,加进 production。
   通用 REST 适配器文档:[DOC:EREST_operation](https://docs.intersystems.com/supplychain20261/csp/docbook/DocBook.UI.Page.cls?KEY=EREST_operation)、[DOC:EREST_business_service](https://docs.intersystems.com/supplychain20261/csp/docbook/DocBook.UI.Page.cls?KEY=EREST_business_service)(只确认了链接存在,没有读)。
2. 湿度读数存到自定义表,或用 Data Model API 给 `Location` 加自定义属性。
3. 超阈值时建 issue:直接 `POST scdata/v1/issues`,或建一个湿度 cube + `issueKpi` KPI 让 `UpdateKPIssue` 自动建。公告把 Business KPI 列为任务 3 的特性,所以后一种更贴题。

[实测] 仓库位置已知:`locations.csv` 里 `LOC-WARE-001` = CrunchCo Distribution Center,Harrisburg PA,坐标 `40.264070, -76.795410`。

**阻塞点**:本云端会话的网络白名单里没有任何天气 API 主机;要做任务 3 必须先选定天气源并申请放行该主机,若需密钥则另走凭据流程。

## 7. Dashboard

SCO 文档没有自己的 dashboard 章节,用的是 IRIS BI 的通用功能。

[文档] [DOC:D2DASH_ch_dashboard](https://docs.intersystems.com/supplychain20261/csp/docbook/DocBook.UI.Page.cls?KEY=D2DASH_ch_dashboard):
在目标命名空间登录 User Portal → Menu > New Dashboard → Add Widget,为每个 widget 选数据源(pivot table 或 KPI)。

[文档] [DOC:D2IMP_ch_moving](https://docs.intersystems.com/supplychain20261/csp/docbook/DocBook.UI.Page.cls?KEY=D2IMP_ch_moving):
dashboard 和 pivot table 是"folder item",不是类。要随代码交付,用 `%DeepSee.UserLibrary.Utils.%ExportContainer()` 导出成 container class;
目标系统编译该类时会创建或覆盖其中的 folder item。导出后要检查 XML 里的本机信息(例如 widget 上的本地覆盖)。
该页对"导出 dashboard 是否自动带上它用到的 pivot table"前后说法不一致,打包后要在干净实例上验证。

[文档] [DOC:SCAPI_reference](https://docs.intersystems.com/supplychain20261/csp/docbook/DocBook.UI.Page.cls?KEY=SCAPI_reference) 另外指向 BI REST API([DOC:D2CLIENT_rest_api](https://docs.intersystems.com/supplychain20261/csp/docbook/DocBook.UI.Page.cls?KEY=D2CLIENT_rest_api))和 DeepSee.js,可用于自建前端。

没有查清的一点:SCO 的 Business KPI(第 4 节的 JSON 定义)能否直接作为 IRIS BI dashboard widget 的数据源。
文档只说 KPI 通过 `scbi/v1/kpi/values` 取值;IRIS BI widget 的 "KPI" 数据源指的是 `%DeepSee.KPI` 类。两者是否打通需要实测,否则看板要走 pivot table 或自建前端。

## 8. 官方 SCO Workbench

<https://github.com/intersystems-community/sco-workbench>(commit `2e003fb`,只读了源码和 `.env.example`,没有运行)。
它是官方开源 UI,功能包括数据模型浏览、数据集成向导、cube、KPI 草稿、dashboard、issue、样例数据加载;AI 助手可选,需要自备 Claude 提供方凭据。
它的 CSV 加载器按"文件名 = 表名、表头 = 列名"匹配,所以比赛 CSV 的表头要先改名才能被它接受;公告页评论区也有参赛者提到这一点。

## 9. 没有做 / 没有查的

- 没有创建任何 KPI、issue、dashboard、production 组件;没有手动构建 cube。
- 各 cube 的 status 维度成员取值、`SC_MasterTask` 的周期、BPL 教程细节、批量上传 API 的文件格式都没有查。
- 比赛公告下方的 Technology Bonus 细则和评审标准没有整理。
- Open Exchange 上其他参赛作品只在比赛页列表里看到了标题和一句话简介,没有打开任何作品。
