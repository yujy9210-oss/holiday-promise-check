#!/usr/bin/env python3
"""Reproduces the three SCO observations written up in docs/drafts/BUG_REPORTS.md and prints every request
and response. Run on a freshly built instance after ./probe.sh --reset and tools/deploy.sh (the second and third need the
LocationHumidityCube of this repository). Creates KPIs named BugRepro* and removes them and their issues again.
Needs SCO_PASSWORD. Exit 0 = all three reproduced, 1 = at least one did not reproduce."""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import sco
LOC = "LOC-WARE-001"
KPI = "/api/SC/scbi/v1"
not_reproduced = []

def call(method, path, body=None, show=1200):
    st, _, txt = sco.call(method, path, body)
    print(f"> {method} {path}" + ("" if body is None else "\n> " + json.dumps(body)[:700]))
    print(f"< HTTP {st}\n< {txt.strip()[:show]}\n")
    try: return st, json.loads(txt)
    except Exception: return st, txt
def sql(q):
    st, _, txt = sco.call("POST", "/api/atelier/v1/SC/action/query", {"query": q})
    d = json.loads(txt); print(f"> SQL {q}\n< {json.dumps(d['result']['content'])[:500]}\n"); return d["result"]["content"]
def verdict(n, ok, text):
    print(f"### {n}: {'REPRODUCED' if ok else 'NOT REPRODUCED'} - {text}\n")
    if not ok: not_reproduced.append(n)
def cleanup(name):
    sco.call("POST", "/api/atelier/v1/SC/action/query", {"query": f"DELETE FROM SC_Data.Issue WHERE triggerObjectId='{name}'"})
    sco.call("DELETE", f"{KPI}/kpi/definitions/{name}")

import subprocess, time
for _ in range(60):                      # the built-in cube is synchronised by a scheduled task after the data load
    c = sco.mdx("SELECT FROM [SupplyShipmentCube]")[2]; n = c[0].get("ValueLogical") if c else None
    if n == 1777: break
    time.sleep(10)
print(f"SupplyShipmentCube facts: {n}\n")
subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools", "humidity_collect.py"), "--via", "rest"], stdout=subprocess.DEVNULL)

# ---------------------------------------------------------------------------------------------------------
print("=" * 100 + "\n# 1. issue KPI with a description of 128 and of 129 characters\n")
base = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "kpi", "InboundShipmentExpectedLate.json")))
res = {}
for n in (128, 129):
    name = f"BugReproDescription{n}"; cleanup(name)
    d = dict(base, name=name, label=name, description=("In-transit supply shipment expected late. " * 5)[:n])
    assert len(d["description"]) == n
    print(f"## description length {n}\n")
    call("POST", f"{KPI}/kpi/definitions", d, show=200)
    st, r = call("POST", f"{KPI}/kpiissues", {"kpi": name})
    rows = int(sql(f"SELECT COUNT(*) AS n FROM SC_Data.Issue WHERE triggerObjectId='{name}'")[0]["n"])
    res[n] = (st, r, rows); cleanup(name)
ok = (res[128][0] == 201 and res[128][1]["newIssue"] > 0 and res[128][2] == res[128][1]["newIssue"]
      and res[129][0] == 201 and res[129][1]["totalImpactedRecords"] > 0 and res[129][1]["newIssue"] == 0 and res[129][2] == 0)
verdict(1, ok, f"128 characters: HTTP {res[128][0]}, newIssue {res[128][1].get('newIssue')}, {res[128][2]} issue rows; "
               f"129 characters: HTTP {res[129][0]}, totalImpactedRecords {res[129][1].get('totalImpactedRecords')}, newIssue {res[129][1].get('newIssue')}, {res[129][2]} issue rows")

# ---------------------------------------------------------------------------------------------------------
print("=" * 100 + "\n# 2. an issue of an issue KPI is closed and the condition comes back\n")
name = "BugReproLocationIssue"; cleanup(name)
d = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "kpi", "WarehouseSustainedHighHumidity.json")))
d.update(name=name, label=name, description="Locations in state High (reproduction).", issueKpi=True, defaultIssueSeverity=2)
call("POST", f"{KPI}/kpi/definitions", d, show=200)
def state(high):
    """Make the cube member of the location High or Normal through a one-off rule override (not stored)."""
    body = {"locationId": LOC, "source": "evaluation-only", "readings": []}
    body.update({"threshold": 1, "minHours": 1} if high else {"threshold": 100, "minHours": 168})
    st, _, txt = sco.call("POST", "/api/holiday/humidity/readings", body)
    ev = json.loads(txt)["evaluation"]; print(f"(condition set: humidityHigh = {ev['humidityHigh']})\n"); return ev["humidityHigh"]
def value(): return call("GET", f"{KPI}/kpi/values/{name}", show=300)[1]
def issues(): return sql(f"SELECT uid, status, resolutionType FROM SC_Data.Issue WHERE triggerObjectId='{name}'")
steps = []
print("## step 1: condition true\n");  state(True);  value(); steps.append(call("POST", f"{KPI}/kpiissues", {"kpi": name})[1]); i1 = issues()
print("## step 2: condition false\n"); state(False); value(); steps.append(call("POST", f"{KPI}/kpiissues", {"kpi": name})[1]); i2 = issues()
print("## step 3: condition true again\n"); state(True); value(); steps.append(call("POST", f"{KPI}/kpiissues", {"kpi": name})[1]); i3 = issues()
ok = (steps[0].get("newIssue") == 1 and steps[1].get("closedIssue") == 1 and steps[2].get("totalImpactedRecords") == 1
      and steps[2].get("newIssue") == 0 and len(i3) == 1 and i3[0]["status"] == "closed")
verdict(2, ok, f"step 1 {steps[0]}; step 2 {steps[1]}; step 3 {steps[2]}; issues after step 3: {i3}")

# ---------------------------------------------------------------------------------------------------------
print("=" * 100 + "\n# 3. kpi/listings for a KPI whose base object is Location\n")
st_v, _ = call("GET", f"{KPI}/kpi/values/{name}", show=300)
st_l, r = call("GET", f"{KPI}/kpi/listings/{name}")
verdict(3, st_v == 200 and st_l == 500 and "GetRecordsWithIdSelect" in json.dumps(r), f"values HTTP {st_v}, listings HTTP {st_l}")

cleanup(name); state(False)
sco.call("POST", "/api/holiday/humidity/readings", {"locationId": LOC, "source": "evaluation-only", "readings": []})
print("RESULT:", "ALL THREE REPRODUCED" if not not_reproduced else f"NOT REPRODUCED: {not_reproduced}")
sys.exit(1 if not_reproduced else 0)
