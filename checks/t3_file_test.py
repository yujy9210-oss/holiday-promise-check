#!/usr/bin/env python3
"""Humidity file inbound through the interoperability production (contest task 3, Data Integration):
collector (host, real Open-Meteo) -> JSON file in external/humidity/in -> "Humidity File Service"
(EnsLib.File.InboundAdapter) -> "Humidity Ingest Process" -> readings table + SC.Data.Issue.
Also drops a malformed file and a file for an unknown location. Needs SCO_PASSWORD. Exit 0 = all passed."""
import json, os, subprocess, sys, time
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "tools"))
import sco
BASE = os.path.join(ROOT, "sco-community-setup-example", "external", "humidity")
IN, ARCH = os.path.join(BASE, "in"), os.path.join(BASE, "archive")
failed = 0
def check(name, ok, detail=""):
    global failed
    if not ok: failed += 1
    print(("PASS" if ok else "FAIL"), name, ("" if ok else "-> " + str(detail)[:600]))
def sql(q):
    st, _, txt = sco.call("POST", "/api/atelier/v1/SC/action/query", {"query": q})
    d = json.loads(txt); assert not d["status"]["errors"], d["status"]["errors"]
    return d["result"]["content"]
def max_id(table):
    return int(sql(f"SELECT COALESCE(MAX(ID),0) AS m FROM {table}")[0]["m"])
def wait_response(after, timeout=60):
    t0 = time.time()
    while time.time() - t0 < timeout:
        r = sql(f"SELECT ID, HttpStatus, Inserted, Updated, Rejected, IssueAction, IssueUid, Result FROM HolidayPromise_Interop.HumidityResponse WHERE ID > {after} ORDER BY ID")
        if r: return r[0], round(time.time() - t0, 1)
        time.sleep(1)
    return None, timeout
def drop(name, text):
    tmp = os.path.join(IN, name + ".part")
    with open(tmp, "w") as f: f.write(text)
    os.chmod(tmp, 0o666); os.rename(tmp, os.path.join(IN, name))

items = sql("SELECT Name, ClassName, Enabled FROM Ens_Config.Item WHERE Name %STARTSWITH 'Humidity' ORDER BY Name")
print("production items:", items)
check("production has the enabled file service and ingest process",
      [(i["Name"], i["ClassName"], str(i["Enabled"]).lower() in ("1", "true")) for i in items] ==
      [("Humidity File Service", "HolidayPromise.Interop.HumidityFileService", True),
       ("Humidity Ingest Process", "HolidayPromise.Interop.HumidityIngestProcess", True)], items)
adapter = sql("SELECT parent FROM %Dictionary.CompiledParameter WHERE Name='ADAPTER' AND parent='HolidayPromise.Interop.HumidityFileService' AND _Default='EnsLib.File.InboundAdapter'")
check("the service uses the standard EnsLib.File.InboundAdapter", len(adapter) == 1, adapter)

# 1) real file from the collector
r0, h0 = max_id("HolidayPromise_Interop.HumidityResponse"), max_id("Ens.MessageHeader")
p = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "humidity_collect.py"), "--via", "file", "--past-days", "31"], capture_output=True, text=True)
print(p.stdout.strip()); print(p.stderr.strip()[-400:]) if p.returncode else None
if "GENERATED FIXTURE" in p.stdout: print("NOTE: the weather source was not reachable; this run uses a GENERATED FIXTURE, not real weather")
check("collector dropped a readings file (Open-Meteo, or the generated fixture if the source is unreachable)", p.returncode == 0 and "dropped " in p.stdout, p.stderr)
fname = p.stdout.split("dropped ")[1].split(" ")[0] if "dropped " in p.stdout else "?"
resp, waited = wait_response(r0)
print(f"response after {waited}s:", {k: v for k, v in (resp or {}).items() if k != "Result"})
check("the production processed the file (response 200 OK)", bool(resp) and resp["HttpStatus"] == "200 OK", resp)
if resp:
    n = int(resp["Inserted"] or 0) + int(resp["Updated"] or 0)
    check("1 current + 30 days of hourly history + 24 or more forecast readings were stored, none rejected", n >= 1 + 720 + 24 and int(resp["Rejected"] or 0) == 0, resp)
    body = resp["Result"] if isinstance(resp["Result"], dict) else json.loads(resp["Result"]); ev = body.get("evaluation", {})
    print("  evaluation:", json.dumps(ev))
    check("the process evaluated the humidity rule", "humidityHigh" in ev and ev.get("currentHumidity") is not None, ev)
    if ev.get("humidityHigh"):
        st, _, txt = sco.call("GET", f"/api/SC/scdata/v1/issues/{ev.get('issueUid')}")
        check("high humidity -> the open SCO issue is readable through the SCO Data API", st == 200 and json.loads(txt).get("status") == "open", txt)
    else:
        st, _, txt = sco.call("GET", "/api/SC/scdata/v1/issues?triggerObjectId=HumidityHigh&status=open")
        check("humidity not high -> no open humidity issue", st == 200 and json.loads(txt) == [], txt)
check("the file left the drop directory", fname not in os.listdir(IN), os.listdir(IN))
check("the file was archived", any(a.startswith(fname) for a in os.listdir(ARCH)), os.listdir(ARCH)[-5:])
hdr = sql(f"SELECT ID, SessionId, SourceConfigName, TargetConfigName, MessageBodyClassName, Status, IsError FROM Ens.MessageHeader WHERE ID > {h0} ORDER BY ID")
print("message headers:", hdr)
check("message trace: Humidity File Service -> Humidity Ingest Process carrying HumidityRequest",
      any(h["SourceConfigName"] == "Humidity File Service" and h["TargetConfigName"] == "Humidity Ingest Process"
          and h["MessageBodyClassName"] == "HolidayPromise.Interop.HumidityRequest" and str(h["IsError"]).lower() in ("0", "false") for h in hdr), hdr)

# 2) malformed file
open_before = sql("SELECT COUNT(*) AS n FROM SC_Data.Issue WHERE triggerObjectId='HumidityHigh' AND status='open'")[0]["n"]
rows_before = sql("SELECT COUNT(*) AS n FROM HolidayPromise_Data.HumidityReading")[0]["n"]
r0 = max_id("HolidayPromise_Interop.HumidityResponse"); name = f"bad_{int(time.time())}.json"
drop(name, "{ this is not json")
resp, waited = wait_response(r0)
print(f"malformed file response after {waited}s:", resp)
check("malformed file -> 400, nothing stored", bool(resp) and resp["HttpStatus"].startswith("400"), resp)
log = sql(f"SELECT TOP 1 Type, Text FROM Ens_Util.Log WHERE ConfigName='Humidity Ingest Process' AND Text [ '{name}' ORDER BY ID DESC")
check("malformed file -> error entry in the production event log", len(log) == 1 and str(log[0]["Type"]) in ("2", "Error"), log)

# 3) well-formed file for an unknown location
r0 = max_id("HolidayPromise_Interop.HumidityResponse"); name = f"unknown_{int(time.time())}.json"
drop(name, json.dumps({"locationId": "LOC-NOPE", "source": "test", "readings": [{"observedAt": "2026-12-11T00:00:00Z", "kind": "current", "relativeHumidity": 99}]}))
resp, waited = wait_response(r0)
print(f"unknown location response after {waited}s:", {k: v for k, v in (resp or {}).items()})
check("unknown location -> rejected (not 200)", bool(resp) and not resp["HttpStatus"].startswith("200"), resp)
check("bad files changed neither the readings nor the open issue",
      sql("SELECT COUNT(*) AS n FROM HolidayPromise_Data.HumidityReading")[0]["n"] == rows_before and
      sql("SELECT COUNT(*) AS n FROM SC_Data.Issue WHERE triggerObjectId='HumidityHigh' AND status='open'")[0]["n"] == open_before)
check("drop directory is empty again", [f for f in os.listdir(IN)] == [], os.listdir(IN))
print(f"RESULT: {'ALL PASSED' if not failed else str(failed) + ' FAILED'}")
sys.exit(1 if failed else 0)
