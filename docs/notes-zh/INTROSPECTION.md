# 内省结论(2026-12-11 16:32–16:34 CST,实例 SCO CE 2026.1-1.7.3)

> 实测记录(2026-12-11,SCO Community Edition 2026.1-1.7.3)。第 1–7 节写于只有 4 个 KPI 的阶段,现在共有 6 个 KPI(新增两个湿度 KPI,见第 8 节);各节的实测结论本身仍然有效。

全部为本地实例实测,原始输出在 `logs/introspect/`。探针 KPI 和探针 issue 已删除,实例回到零 KPI、零 issue。

## 1. cube 维度成员

`SupplyShipmentCube`(1777 行;度量只有 `%COUNT`):

| 维度层级 | 成员(计数) |
|---|---|
| `[supplier].[H1].[name]` | Cocoa Ridge Chocolatiers 296、Golden Oven Bakery 313、Harvest Hollow Nut Co. 282、North Pole Confections 317、Prairie Crunch Snacks 285、Ribbon & Box Packaging 284 |
| `[status].[H1].[status]` | Delivered 1667、Shipped 110 |
| `[actualTimeOfArrival].[H1].[value]` | `&[Delivered]` 1667、`&[<null>]`(显示为 InTransit)110 |
| `[actualVsCommittedDelivery].[H1].[status]` | Early 841、OnTime 241、Late 695 |
| `[actualVsRequestedDelivery].[H1].[status]` | Early 1198、OnTime 270、Late 309 |
| `[estimatedVsCommittedDelivery].[H1].[status]` | Early 737、OnTime 319、Late 721 |
| `[estimatedVsRequestedDelivery].[H1].[status]` | Early 1021、OnTime 204、Late 552 |
| `[predictedVs*Delivery]` | 全部 Unknown(数据集没有 predictedTimeOfArrival) |
| `[transportMode].[H1].[mode]` | Unknown 1722、Rail 25、Truck 30 |
| `[carrier].[H1].[name]` | DHL 527、FedEx 590、UPS 660 |

口径(来自 cube 定义 `SC.Core.Analytics.Cube.SupplyShipmentCube`):
- 状态 = 迟到小时数分段:`(,-8)` Early、`[-8,8]` OnTime、`(8,)` Late。**OnTime 是 ±8 小时窗口。**
- `actualVs*` 用 `getHoursLateWithDefaultActual`:**没有实际到货时间的在途货用"当前时间"代替**。
  所以 `actualVs*` 三个成员加起来是 1777 而不是 1667,在途的 110 条也被归了类,而且结果随系统时钟变化。
  做供应商准时率必须加 `[actualTimeOfArrival].[H1].[value].&[Delivered]` 条件。

`ProductInventoryCube`(120 行):

| 维度层级 | 成员(计数) |
|---|---|
| `[expirationStatus].[H1].[status]` | Expired 8、Expiring 17、Good 95 |
| `[inventoryStatus]`、`[inventoryType]` | 全部 `<null>` |
| `[expirationDateHierarchy].[H1].[month]` | 2026-11:4、2026-12:55、2027-01:53、2028 年 8 个月各 1 |
| `[siteLocationHierarchy].[H1].[siteLocationId]` | LOC-WARE-001 120 |

口径:`getDaysBefore(expirationDate)` 相对**当前系统时间**分段,`(,0]` Expired、`(0,7]` Expiring、`(7,)` Good。
cube 的 "Expiring" 是 7 天,不是比赛要求的 21 天,且依赖系统时钟;T2 的 21 天规则必须自己实现。

## 2. KPI POST:`percent` 还是 `percentage`

| 请求 | 结果 |
|---|---|
| `valueType: "percent"`(官方示例页写法) | `HTTP 400 {"Status":"Error","Message":"Invalid JSON input"}` |
| `valueType: "percentage"` | `HTTP 200`,值 `{"value":41,"details":{"rawValue":673,"baseValue":1667}}` |
| `valueType: "raw"` | `HTTP 200`,值 `673` |
| `valueType: "bogus"` | `HTTP 400 Invalid JSON input` |

**必须写 `percentage`。** 百分比的 `value` 是整数(673/1667 = 40.37% 返回 41),精确值要用 `details.rawValue / details.baseValue` 自己算。
百分比的分子 = `kpiConditions` AND `baseConditions`。

## 3. namespace

`POST /api/scbi/v1/kpi/definitions`(官方示例页写法)→ `HTTP 404 Not Found`。
`POST /api/SC/scbi/v1/kpi/definitions` → 200。**URL 必须带命名空间**;定义体里的 `"namespace": "SC"` 照常写。

## 4. KPI 其他特性

- 集合条件可用:`%OR({[..].&[Early],[..].&[OnTime]})` 作为一个 `kpiConditions` 元素,200,值 994/1667。
- `?expandDimension=supplier`:按供应商返回 `value` 加 `details.rawValue/baseValue`。
- `?kpiFilter=(supplier,Golden%20Oven%20Bakery)`:200,127/292。
- `kpi/listings/{name}`:返回 SupplyShipment 完整记录,含 `lineItems`。

## 5. issueKpi

`"issueKpi": true, "defaultIssueSeverity": 2` 的 KPI 创建成功;`POST /api/SC/scbi/v1/kpiissues {"kpi":"ProbeIssueKpi"}` 返回
`HTTP 201 {"kpi":"ProbeIssueKpi","totalImpactedRecords":3,"newIssue":3,"existIssue":0,"closedIssue":0}`。
生成的 issue:`triggerType: "KPI"`、`triggerObjectId: <KPI 名>`、`impactedObjectType: "SupplyShipment"`、`impactedObjectId: <shipment uid>`、`severity: 2`、`status: "open"`。
issue 可以 `DELETE /api/SC/scdata/v1/issues/{uid}`,KPI 可以 `DELETE .../kpi/definitions/{name}`。

## 6. IRIS BI 的 KPI 数据源

创建了 4 个 SCO KPI 之后,`GET /api/deepsee/v3/SC/Info/KPIs` 仍只列出 `Ens/DeepSee/ActivityVolumeAndDurationKPI`。
**SCO 的 Business KPI 不会出现在 IRIS BI 的 KPI 数据源里**,不能直接拖进 User Portal 的 dashboard widget。
实例里也没有任何预置 pivot table;预置 dashboard 只有 Ens 的活动量看板。
看板要么用基于 cube 的 pivot table,要么写一个 `%DeepSee.KPI` 包装类,要么自建前端调 `scbi/v1/kpi/values`。

## 7. T1 阶段新增发现(16:37–16:39 CST)

- **KPI 描述超过 128 字符时,issueKpi 静默失效。** `Issue.description` 的 `maxLength` 是 128,生成 issue 时会把 KPI 的 `description` 拷进去。
  描述 129 字符起,`POST /api/SC/scbi/v1/kpiissues` 仍返回 `HTTP 201`、`totalImpactedRecords: 23`,但 `newIssue: 0`、issue 表里一条都没有,没有任何报错。
  二分实测:128 字符成功,129 字符失败(`logs/t1/issuekpi_description_length.txt`)。所有 issue-enabled KPI 的描述必须 ≤128 字符。
- **百分比 KPI 的 `value` 是向上取整的整数**:55.6→56、56.5→57、60.2→61、67.0→68(`logs/t1/t1_reconcile.txt`)。展示时用 `details.rawValue / baseValue` 自己算。
- **`kpiissues` 是幂等的**:第二次调用 `newIssue: 0, existIssue: 23`。
- **Committed 与 Requested 两个口径差别很大**:按 committed 六家供应商都在 56%–67%,几乎分不出好坏;按 requested 有四家在 90% 以上,
  Golden Oven Bakery(63.7%)和 Prairie Crunch Snacks(59.6%)明显落后。
- **发运的 requestedTimeOfArrival 与采购订单的 requestedDeliveryDate 逐单同日**(1777/1777);150 张 OPEN 采购订单还没有任何发运。

## 8. 自建 cube 上的 SCO Business KPI(2026-12-11 实测)

对象:`HumidityCube`(源 `HolidayPromise_Data.HumidityReading`)、`LocationHumidityCube`(源 `SC_Data.Location`,状态用 sourceExpression 取自 `HolidayPromise_Data.HumidityStatus`)。

| 试验 | 结果 |
|---|---|
| `POST /api/SC/scbi/v1/kpi/definitions`,`cube` 指向自建 cube,`baseObject` 写任意名字(`HumidityReading`) | 200,定义保存成功 |
| `GET kpi/values/<kpi>`、`?expandDimension=` | 200,取值与 SQL 一致(137 / 754;按月 73/504、64/250) |
| `GET kpi/listings/<kpi>`,`baseObject` 不是 SC 数据对象 | 500 `<CLASS DOES NOT EXIST> SC.Core.API.Data.HumidityStatusApiImpl` |
| `POST kpiissues`,`baseObject` 不是 SC 数据对象 | 500 `Table 'SC_DATA.HUMIDITYSTATUS' not found` |
| cube 源改成 `SC.Data.Location`、`baseObject: "Location"`,再 `POST kpiissues` | 201 `newIssue:1`,issue `triggerType: KPI`、`impactedObjectType: Location`、`impactedObjectId: LOC-WARE-001` |
| 同上,`GET kpi/listings/<kpi>` | 500 `<METHOD DOES NOT EXIST> GetRecordsWithIdSelect, SC.Core.API.Data.LocationApiImpl`(Location 对象不支持 KPI listing) |
| 状态回到 Normal 后再 `POST kpiissues` | 201 `closedIssue:1`,issue 变 `closed`、`resolutionType: noLongerValid`、`resolutionUser: SYSTEM` |
| 状态再次变 High 后 `POST kpiissues` | 201 `newIssue:0, existIssue:1`,**没有新 issue,也没有重新打开**;`SC.Core.Util.KpiIssueUtil.checkKpiIssueExist(kpi, uid)` 对已关闭的 issue 仍返回 1 |

结论:

- 自建 cube 可以承载真正的 SCO Business KPI(定义、取值、按维度展开都走 SCO 的 KPI API)。
- issueKpi 只对 `SC_Data` 里的对象可用;同一 KPI + 同一对象的 issue 关闭后,条件再次成立不会再生成 issue。对"会反复出现"的告警(湿度)不能用 issueKpi,所以湿度 issue 由 `HolidayPromise.Humidity` 自己建/更新/关闭(`triggerType: externalEvent`),两个湿度 KPI 设为 `issueKpi: false` 只做监控。
- 上面两条 500 和"关闭后不再生成"可以作为产品问题反馈(比赛有 bug 反馈加分,仓库 `intersystems-community/sco-bug-reports`);反馈是公开动作,**没有提交**。

