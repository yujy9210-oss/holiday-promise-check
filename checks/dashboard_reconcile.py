#!/usr/bin/env python3
"""Reconcile every figure shown on the dashboard with an independent calculation.

The page is rendered in headless Chromium (tools/dashboard_shot.js) and the figures are read from the DOM.
The independent side downloads the raw rows through the SCO Data API (sales orders, order lines, supply
shipments, suppliers, inventory) and recomputes each figure in Python; humidity figures are recomputed
from the readings table. Writes docs/DASHBOARD_RECONCILIATION.md and docs/screenshots/dashboard.png.
Needs SCO_PASSWORD and node with playwright. Exit 0 = every figure matches."""
import datetime, json, os, subprocess, sys, time
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "tools"))
import sco
ASOF = datetime.date(2026, 12, 11); MIN_DAYS = 21; PORT = 8097
rows_out, failed = [], 0
def rec(card, figure, shown, independent, how):
    global failed
    ok = str(shown) == str(independent)
    if not ok: failed += 1
    rows_out.append((card, figure, shown, independent, "match" if ok else "MISMATCH", how))
    print(("PASS" if ok else "FAIL"), f"{card} / {figure}: page {shown!r} vs independent {independent!r}")
def fetch_all(obj):
    out, page = [], 0          # pageIndex is zero-based
    while True:
        st, _, txt = sco.call("GET", f"/api/SC/scdata/v1/{obj}?pageSize=1000&pageIndex={page}")
        assert st == 200, (obj, st, txt[:200])
        got = json.loads(txt); out += got
        if len(got) < 1000: return out
        page += 1
def sql(q):
    st, _, txt = sco.call("POST", "/api/atelier/v1/SC/action/query", {"query": q})
    d = json.loads(txt); assert not d["status"]["errors"], d["status"]["errors"]
    return d["result"]["content"]
T = lambda s: datetime.datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S")
n = lambda v: f"{v:,}"
pct = lambda a, b: f"{100 * a / b:.1f}%"

# ---- render the page
srv = subprocess.Popen([sys.executable, os.path.join(ROOT, "tools", "dashboard_server.py"), "--port", str(PORT)], stdout=subprocess.DEVNULL)
try:
    time.sleep(1.5)
    os.makedirs(os.path.join(ROOT, "docs", "screenshots"), exist_ok=True)
    shot = os.path.join(ROOT, "docs", "screenshots", "dashboard.png")
    env = dict(os.environ, NODE_PATH=os.environ.get("NODE_PATH", subprocess.run(["npm", "root", "-g"], capture_output=True, text=True).stdout.strip()))
    for attempt in (1, 2, 3):          # the page gets 120 s to load (tools/dashboard_shot.js); a slow render is retried
        p = subprocess.run(["node", os.path.join(ROOT, "tools", "dashboard_shot.js"), shot, "2", f"http://localhost:{PORT}/"], capture_output=True, text=True, env=env)
        if p.returncode == 0: break
        print(f"render attempt {attempt} failed: {p.stderr.strip().splitlines()[-1] if p.stderr.strip() else p.returncode}")
    if p.returncode: sys.exit("could not render the dashboard after 3 attempts: " + p.stderr[-600:])
    page = json.loads(p.stdout); V = page["vals"]
finally:
    srv.terminate()
print(f"rendered: page height {page['height']} px at 1440 wide, console errors: {page['errs']}")
rec("Page", "console errors", len(page["errs"]), 0, "headless Chromium")

# ---- raw rows
orders, lines, ships, sups, inv = (fetch_all(o) for o in ("salesorders", "salesorderlines", "supplyshipments", "suppliers", "productinventories"))
print(f"raw rows from the Data API: {len(orders)} sales orders, {len(lines)} order lines, {len(ships)} supply shipments, {len(sups)} suppliers, {len(inv)} inventory rows")

# late orders
late = [o for o in orders if o["orderStatus"].lower() != "closed" and o.get("committedShipDate") and T(o["committedShipDate"]).date() < ASOF]
how = "Data API salesorders: orderStatus != Closed and committedShipDate < 2026-12-11"
rec("Late sales orders", "total", V["late.total"], n(len(late)), how)
for st_ in sorted({o["orderStatus"] for o in late}):
    rec("Late sales orders", st_, V.get(f"late.{st_}"), n(sum(o["orderStatus"] == st_ for o in late)), how)
rec("Late sales orders", "not yet shipped in full", V["late.notShippedInFull"], n(sum(o["orderStatus"].lower() != "fullship" for o in late)), how + ", status != FullShip")
# revenue
closed = [o for o in orders if o["orderStatus"].lower() == "closed"]; ids = {o["uid"] for o in closed}
rec("Closed revenue", "value", V["rev.value"], f"${sum(round(o['orderValue'] * 100) for o in closed) / 100:,.2f}", "Data API salesorders: sum(orderValue) where Closed")
rec("Closed revenue", "orders", V["rev.orders"], n(len(closed)), "Data API salesorders: count where Closed")
rec("Closed revenue", "sum of order lines", V["rev.lineValue"], f"{sum(round(l['value'] * 100) for l in lines if l['salesOrderId'] in ids) / 100:,.2f}", "Data API salesorderlines of closed orders: sum(value)")
# supplier on-time
name = {s["uid"]: s["name"] for s in sups}
deliv = [s for s in ships if s.get("actualTimeOfArrival")]
def on_time(s, ref): return (T(s["actualTimeOfArrival"]) - T(s[ref])).total_seconds() / 3600 <= 8
for key, ref in (("committed", "committedTimeOfArrival"), ("requested", "requestedTimeOfArrival")):
    ok = [s for s in deliv if on_time(s, ref)]
    how = f"Data API supplyshipments: delivered, actualTimeOfArrival - {ref} <= 8 h"
    rec("Supplier on-time delivery", key, V[f"otd.{key}"], pct(len(ok), len(deliv)), how)
    rec("Supplier on-time delivery", key + " count", V[f"otd.{key}.raw"], n(len(ok)), how)
    for sid in sorted(name, key=lambda k: name[k]):
        d = [s for s in deliv if s["supplierId"] == sid]
        rec("Suppliers", f"{name[sid]} {key}", V.get(f"sup.{name[sid]}.{key}"), pct(sum(on_time(s, ref) for s in d), len(d)), how)
rec("Supplier on-time delivery", "delivered shipments", V["otd.base"], n(len(deliv)), "Data API supplyshipments with actualTimeOfArrival")
# expiry bands
def band(r):
    d = (T(r["expirationDate"]).date() - ASOF).days
    return "expired" if d < 0 else ("expiringSoon" if d <= MIN_DAYS else "good")
for b in ("expired", "expiringSoon", "good"):
    rs = [r for r in inv if band(r) == b]
    rec("Inventory lots by expiry", f"{b} lots", V[f"exp.{b}.lots"], n(len(rs)), f"Data API productinventories: calendar days to expirationDate from 2026-12-11, soon = 0..{MIN_DAYS}")
    rec("Inventory lots by expiry", f"{b} units available", V[f"exp.{b}.available"], n(sum(max(0, r.get("quantity", 0) - r.get("quantityReserved", 0)) for r in rs)), "same rows: sum of max(0, quantity - quantityReserved)")
# lot lookup (first item in the list)
first = sorted({r["productId"] for r in inv})[0]
elig = sorted((r for r in inv if r["productId"] == first and (T(r["expirationDate"]).date() - ASOF).days > MIN_DAYS and r.get("quantity", 0) - r.get("quantityReserved", 0) > 0), key=lambda r: r["expirationDate"])
rec("Next lot to use", f"lot for {first}", V["lot.id"], elig[0]["uid"] if elig else "No eligible lot", "Data API productinventories: earliest expiry among lots with more than 21 days left and stock available")
# promise check (the full reconciliation is checks/promise_test.py; here: the figures shown on the card)
bom = {}
for b in fetch_all("billofmaterials"): bom.setdefault(b["productId"], []).append((b["itemId"], b["quantity"]))
lots = {}
for r in inv:
    a = r.get("quantity", 0) - r.get("quantityReserved", 0)
    if a > 0: lots.setdefault(r["productId"], []).append([T(r["expirationDate"]).date(), r["uid"], a])
for v in lots.values(): v.sort()
n_ok = v_ok = 0; short_by_part = {}
queue = sorted((o for o in orders if o["orderStatus"].lower() == "open"), key=lambda o: (o["committedShipDate"], o["orderPlacedDate"], o["uid"]))
for o in queue:
    limit = max(T(o["committedShipDate"]).date(), ASOF) + datetime.timedelta(days=MIN_DAYS); need = {}
    for l in o["lineItems"]:
        for part, q in bom[l["productId"]]: need[part] = need.get(part, 0) + l["quantity"] * q
    miss = [p for p in need if sum(l[2] for l in lots.get(p, []) if l[0] > limit) < need[p]]
    for p in miss: short_by_part[p] = short_by_part.get(p, 0) + 1
    if miss: continue
    n_ok += 1; v_ok += round(o["orderValue"] * 100)
    for p, k in need.items():
        for l in lots[p]:
            if k and l[0] > limit and l[2] > 0: t = min(k, l[2]); l[2] -= t; k -= t
how = "Data API salesorders (Open) + billofmaterials + productinventories: allocation by committed ship date, lots with more than 21 days left on the ship date"
rec("Promise check", "open orders", V["pr.open"], n(len(queue)), how)
rec("Promise check", "promisable orders", V["pr.promisable"], n(n_ok), how)
rec("Promise check", "short orders", V["pr.short"], n(len(queue) - n_ok), how)
rec("Promise check", "order value covered", V["pr.value"], f"${v_ok / 100:,.2f}", how)
for p, c in sorted(short_by_part.items(), key=lambda x: -x[1])[:3]:
    rec("Promise check", f"orders short on {p}", V.get(f"pr.part.{p}"), str(c), how)
# humidity
h = sql("SELECT SUM(CASE WHEN relativeHumidity>=85 THEN 1 ELSE 0 END) AS hi, COUNT(*) AS n FROM HolidayPromise_Data.HumidityReading WHERE kind='hourly'")[0]
rec("Humidity chart", "hours at or above 85%", V["hum.share.raw"], n(int(h["hi"])), "SQL on HolidayPromise_Data.HumidityReading, kind hourly")
rec("Humidity chart", "hours in the history", V["hum.share.base"], n(int(h["n"])), "SQL on HolidayPromise_Data.HumidityReading, kind hourly")
cur = sql("SELECT TOP 1 observedAt, relativeHumidity FROM HolidayPromise_Data.HumidityReading WHERE kind='current' ORDER BY observedAt DESC")[0]
rec("Warehouse humidity", "current reading", V["hum.current"], f"{float(cur['relativeHumidity']):g}", "SQL: latest reading of kind current")
cfg = json.loads(sco.call("GET", "/api/holiday/humidity/config?locationId=LOC-WARE-001")[2])
hourly = {r["observedAt"][:13]: float(r["relativeHumidity"]) for r in sql("SELECT observedAt, relativeHumidity FROM HolidayPromise_Data.HumidityReading WHERE kind='hourly' AND locationId='LOC-WARE-001'")}
t = datetime.datetime.strptime(cur["observedAt"][:13], "%Y-%m-%d %H"); run = 0
while hourly.get(t.strftime("%Y-%m-%d %H"), float(cur["relativeHumidity"]) if run == 0 else -1) >= cfg["threshold"]: run += 1; t -= datetime.timedelta(hours=1)
rec("Warehouse humidity", "hours in a row at or above the threshold", V["hum.run"], str(run), f"readings table: consecutive hourly values >= {cfg['threshold']}% back from the current hour")
high = int(sql("SELECT COUNT(*) AS n FROM HolidayPromise_Data.HumidityStatus WHERE state='High'")[0]["n"])
open_issues = int(sql("SELECT COUNT(*) AS n FROM SC_Data.Issue WHERE triggerObjectId='HumidityHigh' AND status='open'")[0]["n"])
src_now = sql("SELECT TOP 1 %EXACT(source) AS s FROM HolidayPromise_Data.HumidityReading WHERE kind='current' ORDER BY observedAt DESC")[0]["s"]
rec("Warehouse humidity", "source of the readings", V["hum.source"], "GENERATED FIXTURE, not real weather" if src_now == "generated-fixture" else src_now, "SQL: source of the latest reading of kind current")
rec("Warehouse humidity", "state", V["hum.state"], "Sustained high humidity" if open_issues else "Normal", "SQL on SC_Data.Issue: an open HumidityHigh issue exists or not")
rec("Warehouse humidity", "locations in state High (KPI)", V["hum.kpi"], str(high), "SQL on HolidayPromise_Data.HumidityStatus")

with open(os.path.join(ROOT, "docs", "DASHBOARD_RECONCILIATION.md"), "w") as f:
    f.write("# Dashboard reconciliation\n\n")
    f.write(f"Generated by `checks/dashboard_reconcile.py` on {datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))):%Y-%m-%d %H:%M} CST against the data snapshot {ASOF}.\n\n")
    f.write("\"Shown on the page\" is read from the rendered page (headless Chromium, `docs/screenshots/dashboard.png`). "
            "\"Independent\" is recomputed in Python from raw rows downloaded through the SCO Data API "
            f"({len(orders)} sales orders, {len(lines)} order lines, {len(ships)} supply shipments, {len(inv)} inventory rows) or, for humidity, from the readings table. "
            "The page itself gets its figures from other paths (SCO Business KPI API, IRIS BI MDX, server-side SQL), named on each card.\n\n")
    f.write(f"Result: **{len(rows_out) - failed} of {len(rows_out)} figures match**.\n\n")
    f.write("| Card | Figure | Shown on the page | Independent | Result | Independent calculation |\n|---|---|---|---|---|---|\n")
    for r in rows_out: f.write("| " + " | ".join(str(x) for x in r) + " |\n")
    f.write("\n## Definitions used on the page\n\n"
            "- **Late sales orders (213)**: sales orders that are not Closed and whose committed ship date is before the snapshot date. 120 of them are FullShip (everything shipped, order not closed yet); 93 are not yet shipped in full.\n"
            "- **Supplier on time**: delivered supply shipments whose actual arrival is no more than 8 hours after the reference time. Early (more than 8 hours before) counts as on time. The 8-hour bands are those of the built-in `SupplyShipmentCube`. Committed and Requested are shown side by side because they rank the suppliers differently.\n"
            f"- **Expiry bands**: calendar days from the snapshot date to the expiration date: expired (< 0), expiring soon (0 to {MIN_DAYS}, both ends), good (> {MIN_DAYS}). The built-in `ProductInventoryCube` uses a 7-day band against the system clock instead; its Expired count is the same 8 lots.\n"
            "- **Promise check**: only Open sales orders, exploded through the bill of materials, served by committed ship date from the shared stock on hand; a lot counts only if more than 21 days of shelf life remain on the ship date; an order takes stock only if all its parts are covered. Inbound supply is not counted, so short means not covered by the stock on hand today. Full reconciliation: `docs/PROMISE_CHECK_RECONCILIATION.md`.\n"
            "- **Closed revenue**: sum of `orderValue` of Closed sales orders; equals the sum of their order lines.\n"
            "- **Humidity**: outdoor relative humidity at the warehouse coordinates (Open-Meteo), a proxy for storage conditions; rule and calibration in `docs/HUMIDITY_CALIBRATION.md`.\n")
print(f"RESULT: {'ALL MATCH' if not failed else str(failed) + ' MISMATCH'} ({len(rows_out)} figures)")
sys.exit(1 if failed else 0)
