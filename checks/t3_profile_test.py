#!/usr/bin/env python3
"""Embedded Python humidity profile (GET /api/holiday/humidity/profile) against an independent calculation
made here from the raw rows fetched by SQL. Needs SCO_PASSWORD. Exit 0 = all passed."""
import json, math, os, sys
from datetime import datetime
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
def profile(query):
    st, _, txt = sco.call("GET", "/api/holiday/humidity/profile" + query)
    return st, json.loads(txt)

rows = sql(f"SELECT observedAt, relativeHumidity FROM HolidayPromise_Data.HumidityReading WHERE locationId='{LOC}' AND kind='hourly'")
pts = sorted((datetime.strptime(r["observedAt"][:19], "%Y-%m-%d %H:%M:%S"), float(r["relativeHumidity"])) for r in rows)
vals = sorted(v for _, v in pts)
def pct(p):                      # linear interpolation between closest ranks, both ends included
    pos = (len(vals) - 1) * p / 100.0
    lo, hi = math.floor(pos), math.ceil(pos)
    return vals[lo] + (vals[hi] - vals[lo]) * (pos - lo)
def reference(threshold, min_hours):
    # hour index since the first reading; a run is a block of consecutive indexes at or above the threshold
    hit = {int((t - pts[0][0]).total_seconds() // 3600) for t, v in pts if v >= threshold}
    runs = []
    for h in sorted(hit):
        if h - 1 not in hit:
            n = 1
            while h + n in hit: n += 1
            runs.append(n)
    return {"threshold": float(threshold), "hoursAtOrAbove": len(hit), "longestRunHours": max(runs, default=0),
            "episodes": sum(1 for n in runs if n >= min_hours)}

st, p = profile(f"?locationId={LOC}")
check("profile answers 200 and is computed by Embedded Python", st == 200 and p.get("engine") == "embedded-python", (st, p))
check(f"hours in the profile = hourly rows in the table ({len(pts)})", p["hours"] == len(pts), p["hours"])
check("first and last hour", (p["from"], p["to"]) == (pts[0][0].strftime("%Y-%m-%d %H:%M:%S"), pts[-1][0].strftime("%Y-%m-%d %H:%M:%S")), (p["from"], p["to"]))
check("min, max, mean", (p["min"], p["max"]) == (vals[0], vals[-1]) and abs(p["mean"] - sum(vals) / len(vals)) < 0.006, (p["min"], p["max"], p["mean"]))
ref_pct = {f"p{k}": pct(k) for k in (50, 75, 90, 95)}
print("  percentiles, API:", p["percentiles"], "reference:", {k: round(v, 2) for k, v in ref_pct.items()})
check("percentiles p50/p75/p90/p95", all(abs(p["percentiles"][k] - v) < 0.006 for k, v in ref_pct.items()), p["percentiles"])
for t in p["thresholds"]:
    ref = reference(t["threshold"], 12)
    check(f"threshold {t['threshold']:g}%, 12 h: {t['hoursAtOrAbove']} hours, longest run {t['longestRunHours']} h, {t['episodes']} episodes", t == ref, (t, ref))
check("default thresholds are 75, 80, 85, 90", [t["threshold"] for t in p["thresholds"]] == [75, 80, 85, 90])

st, p2 = profile(f"?locationId={LOC}&thresholds=70,82.5&minHours=6")
refs = [reference(70, 6), reference(82.5, 6)]
check(f"other parameters (70 and 82.5 %, 6 h): episodes {[t['episodes'] for t in p2['thresholds']]}", st == 200 and p2["thresholds"] == refs and p2["minHours"] == 6, (p2["thresholds"], refs))
st, p3 = profile("?locationId=NO-SUCH-LOCATION")
check("location without readings: 200 with hours 0", st == 200 and p3["hours"] == 0 and p3["thresholds"] == [], (st, p3))
st, _ = profile("?thresholds=85")
check("missing locationId: 400", st == 400, st)
st, _ = profile(f"?locationId={LOC}&thresholds=abc")
check("bad thresholds: 400", st == 400, st)
st, _ = profile(f"?locationId={LOC}&minHours=0")
check("minHours 0: 400", st == 400, st)

print("RESULT:", "ALL PASSED" if not failed else f"{failed} FAILED")
sys.exit(1 if failed else 0)
