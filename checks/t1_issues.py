#!/usr/bin/env python3
"""Generate issues from the issue-enabled KPI InboundShipmentExpectedLate and verify them against SQL.
Needs SCO_PASSWORD. Exit code 0 = issues match the SQL set and a second run creates no duplicates."""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import sco
KPI = "InboundShipmentExpectedLate"
failed = 0
def check(name, ok, detail=""):
    global failed
    if not ok: failed += 1
    print(("PASS" if ok else "FAIL"), name, ("" if ok else "-> " + str(detail)[:500]))
def post():
    st, _, txt = sco.call("POST", "/api/SC/scbi/v1/kpiissues", {"kpi": KPI})
    print(f"POST /api/SC/scbi/v1/kpiissues -> HTTP {st} {txt.strip()}")
    return st, json.loads(txt)
def issues():
    st, _, txt = sco.call("GET", f"/api/SC/scdata/v1/issues?triggerObjectId={KPI}&pageSize=1000")
    assert st == 200, (st, txt[:200])
    return json.loads(txt)

st, _, txt = sco.call("POST", "/api/atelier/v1/SC/action/query", {"query":
    "SELECT uid FROM SC_Data.SupplyShipment WHERE actualTimeOfArrival IS NULL AND DATEDIFF('mi', committedTimeOfArrival, estimatedTimeOfArrival)/60.0 > 8"})
expected = {r["uid"] for r in json.loads(txt)["result"]["content"]}
print(f"SQL: {len(expected)} shipments in transit with ETA more than 8h after the committed arrival")

st, first = post()
check("first run: HTTP 201 and totalImpactedRecords equals SQL count", st == 201 and first.get("totalImpactedRecords") == len(expected), first)
got = issues()
open_ = [i for i in got if i.get("status") == "open"]
check("one open issue per impacted shipment, same shipment ids as SQL", {i["impactedObjectId"] for i in open_} == expected and len(open_) == len(expected),
      f"{len(open_)} open issues")
check("issue fields: triggerType=KPI, impactedObjectType=SupplyShipment, severity=2",
      all(i.get("triggerType") == "KPI" and i.get("impactedObjectType") == "SupplyShipment" and i.get("severity") == 2 for i in open_))
print("sample issue:", json.dumps(open_[0]) if open_ else None)
st, second = post()
check("second run creates no duplicates", st == 201 and second.get("newIssue") == 0 and second.get("existIssue") == len(expected), second)
check("still exactly one open issue per shipment", len([i for i in issues() if i.get("status") == "open"]) == len(expected))
print(f"\nRESULT: {'ok' if not failed else str(failed) + ' check(s) failed'}")
sys.exit(1 if failed else 0)
