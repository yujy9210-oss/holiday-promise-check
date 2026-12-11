#!/usr/bin/env python3
"""Humidity ingestion and issue life cycle (contest task 3), against real Open-Meteo readings already
collected by tools/humidity_collect.py. Thresholds are varied to drive the issue through
create -> update (no duplicate) -> close -> create again. Needs SCO_PASSWORD. Exit 0 = all passed."""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import sco
LOC = "LOC-WARE-001"
failed = 0
def check(name, ok, detail=""):
    global failed
    if not ok: failed += 1
    print(("PASS" if ok else "FAIL"), name, ("" if ok else "-> " + str(detail)[:600]))
def sql(q):
    st, _, txt = sco.call("POST", "/api/atelier/v1/SC/action/query", {"query": q})
    d = json.loads(txt); assert not d["status"]["errors"], d["status"]["errors"]
    return d["result"]["content"]
def post(body, raw=None):
    st, _, txt = sco.call("POST", "/api/holiday/humidity/readings", raw if raw is not None else body)
    try: return st, json.loads(txt)
    except ValueError: return st, {"_raw": txt[:300]}
def issues(status=None):
    st, _, txt = sco.call("GET", "/api/SC/scdata/v1/issues?triggerObjectId=HumidityHigh&pageSize=1000")
    got = json.loads(txt)
    return [i for i in got if status is None or i.get("status") == status]

rows = sql(f"SELECT kind, COUNT(*) AS n, MIN(observedAt) AS mn, MAX(observedAt) AS mx, MIN(relativeHumidity) AS lo, MAX(relativeHumidity) AS hi FROM HolidayPromise_Data.HumidityReading WHERE locationId='{LOC}' GROUP BY kind")
print("stored readings:", rows)
check("readings from the external source are stored (1+ current, 24+ forecast)", any(r["kind"].lower() == "current" for r in rows) and any(r["kind"].lower() == "forecast" and int(r["n"]) >= 24 for r in rows))
src = sql(f"SELECT DISTINCT %EXACT(source) AS source FROM HolidayPromise_Data.HumidityReading WHERE locationId='{LOC}'")
check("source recorded as open-meteo", [r["source"] for r in src] == ["open-meteo"], src)

# re-evaluate with an empty readings list and different thresholds (no fake readings are written)
def evaluate(threshold):
    st, body = post({"locationId": LOC, "source": "open-meteo", "readings": [], "threshold": threshold})
    print(f"  threshold {threshold}: HTTP {st} {json.dumps(body.get('evaluation'))}")
    return st, body.get("evaluation", {})

st, ev = evaluate(80)
peak = ev.get("peakHumidity")
print(f"peak humidity in the next 24h: {peak}%")
# independent check of the peak from SQL
ref = sql(f"SELECT TOP 1 observedAt, relativeHumidity FROM HolidayPromise_Data.HumidityReading WHERE locationId='{LOC}' AND kind='current' ORDER BY observedAt DESC")[0]
fc = sql(f"SELECT MAX(relativeHumidity) AS hi FROM HolidayPromise_Data.HumidityReading WHERE locationId='{LOC}' AND kind='forecast' AND observedAt > '{ref['observedAt']}' AND observedAt <= DATEADD('hh',24,'{ref['observedAt']}')")[0]
exp_peak = max(float(ref["relativeHumidity"]), float(fc["hi"] or 0))
check("peak equals max(current, forecast within 24h) computed in SQL", peak == exp_peak, f"{peak} vs {exp_peak}")

st, ev = evaluate(peak)          # threshold exactly at the peak: high (>=)
check("threshold equal to the peak counts as high", ev.get("humidityHigh") is True and ev.get("issueAction") in ("created", "updated"), ev)
uid = ev.get("issueUid")
open_ = issues("open")
check("exactly one open humidity issue for the warehouse", len(open_) == 1 and open_[0]["uid"] == uid and open_[0]["impactedObjectId"] == LOC, open_)
if open_:
    i = open_[0]
    print("  issue:", json.dumps(i))
    check("issue fields: triggerType=externalEvent, impactedObjectType=Location, category Humidity, description <= 128 chars, issueData is JSON",
          i.get("triggerType") == "externalEvent" and i.get("impactedObjectType") == "Location" and i.get("issueCategory") == "Humidity"
          and len(i.get("description", "")) <= 128 and json.loads(i["issueData"]).get("peakHumidity") == peak, i)
st, ev = evaluate(peak)
check("re-evaluating while still high updates the same issue (no duplicate)", ev.get("issueAction") == "updated" and ev.get("issueUid") == uid and len(issues("open")) == 1, ev)
st, ev = evaluate(min(100, peak + 0.5))   # just above the peak: not high
check("threshold just above the peak: not high, the open issue is closed", ev.get("humidityHigh") is False and ev.get("issueAction") == "closed" and len(issues("open")) == 0, ev)
closed = [i for i in issues("closed") if i["uid"] == uid]
check("closed issue has resolutionType=noLongerValid and a closeTime", len(closed) == 1 and closed[0].get("resolutionType") == "noLongerValid" and closed[0].get("closeTime"), closed)
st, ev = evaluate(min(100, peak + 0.5))
check("still not high and nothing open: no action", ev.get("issueAction") == "none", ev)
st, ev = evaluate(80)
check("back to the default threshold 80: " + ("a new issue is created" if peak >= 80 else "no issue (peak below 80)"),
      (ev.get("issueAction") == "created" and ev.get("issueUid") != uid and len(issues("open")) == 1) if peak >= 80 else ev.get("issueAction") == "none", ev)

print("\n# errors")
st, body = post({"locationId": "NOPE", "source": "x", "readings": []}); check("unknown location: HTTP 404", st == 404 and "error" in body, (st, body))
st, body = post({"source": "x"}); check("missing fields: HTTP 400", st == 400 and "error" in body, (st, body))
st, body = post(None, raw=b"{not json"); check("invalid JSON body: HTTP 400", st == 400 and "error" in body, (st, body))
before = int(sql("SELECT COUNT(*) AS n FROM HolidayPromise_Data.HumidityReading")[0]["n"])
st, body = post({"locationId": LOC, "source": "open-meteo", "readings": [{"observedAt": "2026-12-11T08:30", "kind": "current", "relativeHumidity": 140}, {"observedAt": "garbage", "kind": "current", "relativeHumidity": 50}, {"observedAt": "2026-12-11T08:30", "kind": "sensor", "relativeHumidity": 50}]})
after = int(sql("SELECT COUNT(*) AS n FROM HolidayPromise_Data.HumidityReading")[0]["n"])
check("out-of-range humidity, bad timestamp and bad kind are rejected and nothing is stored", st == 200 and body.get("readings") == {"inserted": 0, "updated": 0, "rejected": 3} and before == after, (st, body, before, after))

print(f"\nRESULT: {'ok' if not failed else str(failed) + ' check(s) failed'}")
sys.exit(1 if failed else 0)
