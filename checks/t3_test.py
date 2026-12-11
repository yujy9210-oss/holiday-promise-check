#!/usr/bin/env python3
"""Humidity ingestion and issue life cycle (contest task 3), against real Open-Meteo readings already
collected by tools/humidity_collect.py --past-days 31. The sustained-high rule is compared with an independent
Python reference; one-off rule overrides drive the issue through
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

rows = sql(f"SELECT %EXACT(kind) AS kind, COUNT(*) AS n, MIN(observedAt) AS mn, MAX(observedAt) AS mx, MIN(relativeHumidity) AS lo, MAX(relativeHumidity) AS hi FROM HolidayPromise_Data.HumidityReading WHERE locationId='{LOC}' GROUP BY %EXACT(kind)")
print("stored readings:", rows)
n = {r["kind"]: int(r["n"]) for r in rows}
check("readings from the external source are stored (current, 30 days hourly, 24+ forecast)", n.get("current", 0) >= 1 and n.get("hourly", 0) >= 720 and n.get("forecast", 0) >= 24, n)
src = sql(f"SELECT DISTINCT %EXACT(source) AS source FROM HolidayPromise_Data.HumidityReading WHERE locationId='{LOC}'")
SRC = [r["source"] for r in src]
print("  reading source:", SRC, "(generated-fixture = the weather source was not reachable, see tools/humidity_collect.py)")
check("every reading carries a source name: open-meteo, or generated-fixture when the weather source was unreachable", len(SRC) >= 1 and set(SRC) <= {"open-meteo", "generated-fixture"}, src)
SRC = SRC[0] if SRC else "open-meteo"

# ---- independent reference of the sustained-high rule, from the raw rows ----
import datetime
P = lambda t: datetime.datetime.strptime(t[:19].replace("T", " "), "%Y-%m-%d %H:%M:%S")
raw = sql(f"SELECT observedAt, %EXACT(kind) AS kind, relativeHumidity FROM HolidayPromise_Data.HumidityReading WHERE locationId='{LOC}'")
cur_t, cur_v = max((P(r["observedAt"]), float(r["relativeHumidity"])) for r in raw if r["kind"] == "current")
ref_h = cur_t.replace(minute=0, second=0)
H1 = datetime.timedelta(hours=1)
def reference(threshold, min_hours, look_ahead=24, history=168):
    val = {}
    for r in raw:
        t = P(r["observedAt"])
        if r["kind"] == "hourly": val[t] = float(r["relativeHumidity"])
    for r in raw:
        t = P(r["observedAt"])
        if r["kind"] == "forecast" and t > ref_h and t not in val: val[t] = float(r["relativeHumidity"])
    val.setdefault(ref_h, cur_v)
    t, end = ref_h - history * H1, ref_h + look_ahead * H1
    runs, start = [], None
    while t <= end + H1:
        hit = t <= end and t in val and val[t] >= threshold
        if hit and start is None: start = t
        if not hit and start is not None: runs.append((start, t - H1)); start = None
        t += H1
    current_run = next((int((ref_h - a) / H1) + 1 for a, b in runs if a <= ref_h <= b), 0)
    q = next(((a, b) for a, b in runs if b >= ref_h and int((b - a) / H1) + 1 >= min_hours), None)
    if not q: return {"high": False, "currentRunHours": current_run}
    a, b = q; hours = int((b - a) / H1) + 1; obs = 0 if a > ref_h else int((ref_h - a) / H1) + 1
    return {"high": True, "currentRunHours": current_run, "hours": hours, "observedHours": obs, "start": a.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "end": b.strftime("%Y-%m-%dT%H:%M:%SZ"), "peak": max(val[a + i * H1] for i in range(hours)),
            "phase": "ongoing" if obs >= min_hours else ("developing" if obs > 0 else "forecast")}

# re-evaluate with an empty readings list and one-off rule overrides (no fake readings are written)
def evaluate(threshold=None, min_hours=None, quiet=False):
    body = {"locationId": LOC, "source": SRC, "readings": []}
    if threshold is not None: body["threshold"] = threshold
    if min_hours is not None: body["minHours"] = min_hours
    st, body = post(body)
    if not quiet: print(f"  threshold {threshold} minHours {min_hours}: HTTP {st} {json.dumps(body.get('evaluation'))}")
    return st, body.get("evaluation", {})
def same(ev, ref):
    if ev.get("humidityHigh") != ref["high"] or ev.get("currentRunHours") != ref["currentRunHours"]: return False
    if not ref["high"]: return "sustained" not in ev
    s = ev.get("sustained", {})
    return (s.get("hours"), s.get("observedHours"), s.get("start"), s.get("end"), s.get("peakHumidity"), s.get("phase")) == \
           (ref["hours"], ref["observedHours"], ref["start"], ref["end"], ref["peak"], ref["phase"])

cfg = json.loads(sco.call("GET", f"/api/holiday/humidity/config?locationId={LOC}")[2])
print("rule in force:", cfg)
check("rule settings are served by GET /humidity/config", cfg.get("threshold") is not None and cfg.get("minHours", 0) >= 1 and cfg.get("lookAheadHours") is not None, cfg)
grid = [(t, h) for t in (60, 70, 75, 80, 85, 88, 90, 95) for h in (1, 3, 6, 12, 24)]
bad, highs = [], 0
for t, h in grid:
    st, ev = evaluate(t, h, quiet=True); ref = reference(t, h, cfg["lookAheadHours"])
    highs += ref["high"]
    if not same(ev, ref): bad.append((t, h, ev, ref))
print(f"  grid of {len(grid)} (threshold, minHours) rules: {highs} high, {len(grid) - highs} not high by the reference")
check("sustained-high rule equals the independent reference on 40 (threshold, minHours) combinations", not bad and 0 < highs < len(grid), bad[:2])
t_lo = cur_v                       # threshold at the current reading with minHours 1: high now
st, ev = evaluate(t_lo, 1)
check("threshold equal to the current reading counts as high (>=), minHours 1", ev.get("humidityHigh") is True and ev.get("issueAction") in ("created", "updated"), ev)
uid = ev.get("issueUid")
long_h = ev.get("sustained", {}).get("hours", 0) + 1
open_ = issues("open")
check("exactly one open humidity issue for the warehouse", len(open_) == 1 and open_[0]["uid"] == uid and open_[0]["impactedObjectId"] == LOC, open_)
if open_:
    i = open_[0]
    print("  issue:", json.dumps(i))
    d = json.loads(i["issueData"])
    check("issue fields: triggerType=externalEvent, impactedObjectType=Location, category Humidity, description <= 128 chars, issueData JSON names the rule and the proxy assumption",
          i.get("triggerType") == "externalEvent" and i.get("impactedObjectType") == "Location" and i.get("issueCategory") == "Humidity"
          and len(i.get("description", "")) <= 128 and d.get("rule") == "sustained" and d.get("hours") == ev["sustained"]["hours"] and "proxy" in d.get("assumption", ""), i)
st, ev = evaluate(t_lo, 1)
check("re-evaluating while still high updates the same issue (no duplicate)", ev.get("issueAction") == "updated" and ev.get("issueUid") == uid and len(issues("open")) == 1, ev)
status = json.loads(sco.call("GET", f"/api/holiday/humidity/status?locationId={LOC}")[2])
check("GET /humidity/status shows High with the issue uid", len(status) == 1 and status[0]["state"] == "High" and status[0]["issueUid"] == uid, status)
st, ev = evaluate(t_lo, long_h)    # same threshold, but one hour longer than the run: not sustained
check("same threshold but minHours longer than the run: not high, the open issue is closed", ev.get("humidityHigh") is False and ev.get("issueAction") == "closed" and len(issues("open")) == 0, ev)
closed = [i for i in issues("closed") if i["uid"] == uid]
check("closed issue has resolutionType=noLongerValid and a closeTime", len(closed) == 1 and closed[0].get("resolutionType") == "noLongerValid" and closed[0].get("closeTime"), closed)
st, ev = evaluate(t_lo, long_h)
check("still not high and nothing open: no action", ev.get("issueAction") == "none", ev)
status = json.loads(sco.call("GET", f"/api/holiday/humidity/status?locationId={LOC}")[2])
check("GET /humidity/status shows Normal", len(status) == 1 and status[0]["state"] == "Normal" and status[0]["issueUid"] == "", status)

print("\n# configuration")
st, _, txt = sco.call("PUT", "/api/holiday/humidity/config", {"locationId": LOC, "threshold": t_lo, "minHours": 1, "note": "test"})
r = json.loads(txt); ev = (r.get("evaluations") or [{}])[0]
check("PUT /humidity/config for the location takes effect at once (issue created, configFrom = location)", st == 200 and ev.get("configFrom") == LOC and ev.get("issueAction") == "created" and ev.get("issueUid") != uid, r)
st, _, txt = sco.call("PUT", "/api/holiday/humidity/config", {"locationId": LOC, "threshold": 250}); check("invalid settings: HTTP 400", st == 400, (st, txt))
sql_del = sco.call("POST", "/api/atelier/v1/SC/action/query", {"query": f"DELETE FROM HolidayPromise_Data.HumidityConfig WHERE locationId='{LOC}'"})
st, ev = evaluate()
ref = reference(ev.get("threshold"), ev.get("minHours"), cfg["lookAheadHours"])
check(f"location override removed: back to the rule in force ({ev.get('threshold')}% for {ev.get('minHours')}h, from {ev.get('configFrom')}), result equals the reference: " + ("high" if ref["high"] else "not high, issue closed"),
      ev.get("configFrom") != LOC and same(ev, ref) and ev.get("issueAction") == ("updated" if ref["high"] else "closed") and len(issues("open")) == (1 if ref["high"] else 0), (ev, ref))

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
