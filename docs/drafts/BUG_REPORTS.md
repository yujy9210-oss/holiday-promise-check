# Bug report drafts (not filed)

Status: **drafts only, nothing has been filed anywhere.** Product: InterSystems Supply Chain Orchestrator Community Edition, image `supplychainorchestrator-community:2026.1-1.7.3` (`GET /api/SC/scdata/v1/backend-version` reports 1.7.3), namespace `SC`, contest dataset loaded. Each report was reproduced on a freshly built instance; the measurements are recorded in `docs/notes-zh/INTROSPECTION.md` sections 7 and 8 and in `logs/t1/issuekpi_description_length.txt`.

Before filing: re-run the steps on a clean instance, attach the raw request and response, and check that the same report does not already exist.

---

## 1. A KPI description longer than 128 characters makes an issue KPI create no issues, without any error

**Steps**

1. `POST /api/SC/scbi/v1/kpi/definitions` with an issue KPI (`"issueKpi": true`, `"defaultIssueSeverity": 2`) on `SupplyShipmentCube`, base object `SupplyShipment`, whose `description` is 129 characters long.
2. `POST /api/SC/scbi/v1/kpiissues` with `{"kpi": "<name>"}`.

**Observed**

HTTP 201 with `"totalImpactedRecords": 23, "newIssue": 0, "existIssue": 0`. No row is added to `SC_Data.Issue`. Nothing in the response says that anything failed.

With the same definition and a description of exactly 128 characters the call returns `"newIssue": 23` and the 23 issues exist. The boundary was found by bisection: 128 works, 129 does not.

**Expected**

Either the definition is rejected when the description is too long, or the description is shortened when it is copied into the issue, or the `kpiissues` call reports the failure. A 201 with `newIssue: 0` for 23 impacted records looks like success.

**Likely cause**

The KPI description is copied into `Issue.description`, whose maximum length is 128; the save of each issue fails validation and the status is not passed on.

---

## 2. A KPI issue that was closed is never raised again for the same KPI and object

**Steps**

1. Issue KPI on a cube whose source is `SC.Data.Location`, base object `Location`, with a condition that is true for one location.
2. `POST /api/SC/scbi/v1/kpiissues {"kpi": "<name>"}` → 201, `newIssue: 1`. The issue has `triggerType: KPI`, `impactedObjectId: LOC-WARE-001`, `status: open`.
3. Change the data so that the condition is false, rebuild the cube, call `kpiissues` again → 201, `closedIssue: 1`. The issue is `closed`, `resolutionType: noLongerValid`.
4. Change the data so that the condition is true again, rebuild the cube, call `kpiissues` again.

**Observed**

201 with `newIssue: 0, existIssue: 1`. No new issue is created and the closed one stays closed. `SC.Core.Util.KpiIssueUtil.checkKpiIssueExist(kpi, uid)` returns 1 for the closed issue.

**Expected**

A condition that comes back should produce an open issue again (a new one, or the old one reopened). As it is, a recurring condition (a late shipment that slips again, a warehouse reading that crosses a limit a second time) is reported once in the lifetime of the KPI.

**Workaround used**

The application creates, updates and closes its own issue (`triggerType: externalEvent`) for the recurring humidity condition and keeps the KPIs for monitoring only.

---

## 3. `kpi/listings` answers 500 for a KPI whose base object is `Location`

**Steps**

1. KPI on a cube whose source is `SC.Data.Location`, `"baseObject": "Location"`. `GET /api/SC/scbi/v1/kpi/values/<name>` works.
2. `GET /api/SC/scbi/v1/kpi/listings/<name>`.

**Observed**

HTTP 500, `<METHOD DOES NOT EXIST> GetRecordsWithIdSelect, SC.Core.API.Data.LocationApiImpl`.

The same call for a KPI on `SupplyShipmentCube` (base object `SupplyShipment`) returns the records.

**Expected**

The listing of the impacted locations, or a 4xx that says listings are not supported for this object.

**Related observation (not a separate report unless confirmed as unintended)**

When `baseObject` names something that is not an `SC_Data` object, the definition is accepted (200) and values work, but `kpi/listings` answers 500 `<CLASS DOES NOT EXIST> SC.Core.API.Data.<name>ApiImpl` and `kpiissues` answers 500 `Table 'SC_DATA.<NAME>' not found`. Rejecting the definition, or a 4xx on the two calls, would make the limit visible.
