#!/usr/bin/env python3
"""Humidity cubes and the SCO Business KPIs defined on them, reconciled with SQL.
  HumidityCube          (source HolidayPromise_Data.HumidityReading)  -> KPI HighHumidityHoursShare
  LocationHumidityCube  (source SC_Data.Location + latest evaluation) -> KPI WarehouseSustainedHighHumidity
Needs SCO_PASSWORD. Exit 0 = all passed."""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import sco
LOC = "LOC-WARE-001"
failed = 0
def check(name, ok, detail=""):
    global failed
    if not ok: failed += 1
    print(("PASS" if ok else "FAIL"), name, ("" if ok else "-> " + str(detail)[:700]))
def sql(q):
    st, _, txt = sco.call("POST", "/api/atelier/v1/SC/action/query", {"query": q})
    d = json.loads(txt); assert not d["status"]["errors"], d["status"]["errors"]
    return d["result"]["content"]
def get(path):
    st, _, txt = sco.call("GET", path); return st, json.loads(txt)
def mdx(q):
    st, _, txt = sco.call("POST", "/api/deepsee/v3/SC/Data/MDXExecute", {"MDX": q})
    return json.loads(txt)["Result"]
def evaluate(**override):
    st, _, txt = sco.call("POST", "/api/holiday/humidity/readings", dict({"locationId": LOC, "source": "evaluation-only", "readings": []}, **override))
    return json.loads(txt)["evaluation"]

st, cubes = get("/api/deepsee/v3/SC/Info/Cubes")
names = [c["name"] for c in cubes["Result"]["Cubes"]]
check("both humidity cubes are registered in IRIS BI", "HumidityCube" in names and "LocationHumidityCube" in names, names)

# cube vs SQL
r = mdx("SELECT FROM [HumidityCube]"); total = r["CellData"][0]["ValueLogical"] if "CellData" in r else None
n_sql = int(sql("SELECT COUNT(*) AS n FROM HolidayPromise_Data.HumidityReading")[0]["n"])
check(f"HumidityCube fact count = table rows ({n_sql})", total == n_sql, (total, n_sql))
band = {r_["band"]: int(r_["n"]) for r_ in sql("SELECT CASE WHEN relativeHumidity<70 THEN 'Below70' WHEN relativeHumidity<85 THEN 'From70To85' ELSE 'AtOrAbove85' END AS band, COUNT(*) AS n FROM HolidayPromise_Data.HumidityReading WHERE kind='hourly' GROUP BY CASE WHEN relativeHumidity<70 THEN 'Below70' WHEN relativeHumidity<85 THEN 'From70To85' ELSE 'AtOrAbove85' END")}
r = mdx("SELECT [humidityBand].[H1].[band].Members ON 0 FROM [HumidityCube] %FILTER [kind].[H1].[kind].&[hourly]")
cube_band = {t["MemberInfo"][0]["text"]: c["ValueLogical"] for t, c in zip(r["Axes"][0]["Tuples"], r["CellData"])}
print("  hourly readings per band, cube:", cube_band, "sql:", band)
check("HumidityCube bands (hourly readings) = SQL", cube_band == band, (cube_band, band))

# KPI 1: share of hours at or above 85%
st, d = get("/api/SC/scbi/v1/kpi/definitions/HighHumidityHoursShare")
check("KPI HighHumidityHoursShare is an SCO Business KPI definition on HumidityCube", st == 200 and d.get("deepseeKpiSpec", {}).get("cube") == "HumidityCube" and d.get("type") == "DeepSee", d)
st, v = get("/api/SC/scbi/v1/kpi/values/HighHumidityHoursShare"); val = v["values"][0]
hours = sum(band.values())
print(f"  KPI value {val}  | SQL {band.get('AtOrAbove85', 0)} / {hours}")
check("KPI HighHumidityHoursShare raw/base = SQL", val["details"]["rawValue"] == band.get("AtOrAbove85", 0) and val["details"]["baseValue"] == hours, val)
st, v = get("/api/SC/scbi/v1/kpi/values/HighHumidityHoursShare?expandDimension=month")
kpi_month = {x["label"]: (x["details"]["rawValue"], x["details"]["baseValue"]) for x in v["values"]}
sql_month = {}
for r_ in sql("SELECT YEAR(observedAt) AS y, MONTH(observedAt) AS m, SUM(CASE WHEN relativeHumidity>=85 THEN 1 ELSE 0 END) AS hi, COUNT(*) AS n FROM HolidayPromise_Data.HumidityReading WHERE kind='hourly' GROUP BY YEAR(observedAt), MONTH(observedAt)"):
    sql_month[f"{['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][int(r_['m']) - 1]}-{r_['y']}"] = (int(r_["hi"]), int(r_["n"]))
print("  by month, KPI:", kpi_month, "sql:", sql_month)
check("KPI HighHumidityHoursShare by month = SQL", kpi_month == sql_month, (kpi_month, sql_month))

# KPI 2: locations with sustained high humidity; the cube is rebuilt by every evaluation
st, d = get("/api/SC/scbi/v1/kpi/definitions/WarehouseSustainedHighHumidity")
check("KPI WarehouseSustainedHighHumidity is an SCO Business KPI definition on LocationHumidityCube (base object Location)", st == 200 and d.get("deepseeKpiSpec", {}).get("cube") == "LocationHumidityCube" and d.get("baseObject") == "Location", d)
n_loc = int(sql("SELECT COUNT(*) AS n FROM SC_Data.Location")[0]["n"])
r = mdx("SELECT FROM [LocationHumidityCube]")
check(f"LocationHumidityCube has one fact per SCO location ({n_loc})", r["CellData"][0]["ValueLogical"] == n_loc, r.get("CellData"))
def kpi2():
    st, v = get("/api/SC/scbi/v1/kpi/values/WarehouseSustainedHighHumidity")
    st, e = get("/api/SC/scbi/v1/kpi/values/WarehouseSustainedHighHumidity?expandDimension=location")
    return v["values"][0]["value"], {x["label"]: x["value"] for x in e["values"] if x["value"]}
ev = evaluate(threshold=0, minHours=1)           # any humidity counts: state High
total, by_loc = kpi2(); n_high = int(sql("SELECT COUNT(*) AS n FROM HolidayPromise_Data.HumidityStatus WHERE state='High'")[0]["n"])
print(f"  forced High: evaluation humidityHigh={ev.get('humidityHigh')}, KPI {total} {by_loc}, status table High rows {n_high}")
check("state High -> KPI = 1 for the warehouse, at once (no wait for the scheduled cube task)", ev.get("humidityHigh") is True and total == 1 == n_high and by_loc == {LOC: 1}, (ev, total, by_loc))
ev = evaluate(threshold=100.5, minHours=1)       # nothing can reach it: state Normal
total, by_loc = kpi2()
check("state Normal -> KPI = 0", ev.get("humidityHigh") is False and total == 0 and by_loc == {}, (ev, total, by_loc))
ev = evaluate()                                   # leave the instance on the configured rule
total, by_loc = kpi2(); n_high = int(sql("SELECT COUNT(*) AS n FROM HolidayPromise_Data.HumidityStatus WHERE state='High'")[0]["n"])
print(f"  configured rule ({ev.get('threshold')}% for {ev.get('minHours')}h): humidityHigh={ev.get('humidityHigh')}, KPI {total}")
check("configured rule: KPI = number of locations in state High in the status table", total == n_high == (1 if ev.get("humidityHigh") else 0), (total, n_high, ev))
print(f"RESULT: {'ALL PASSED' if not failed else str(failed) + ' FAILED'}")
sys.exit(1 if failed else 0)
