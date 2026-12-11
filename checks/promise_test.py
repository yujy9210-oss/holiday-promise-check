#!/usr/bin/env python3
"""Promise Check reconciliation.

An independent Python implementation of the published rules, fed with raw rows from the SCO Data API
(salesorders with their lines, billofmaterials, productinventories), is compared with the API
(/api/holiday/promise/summary and /promise/check): every open order, every part, and four sample orders
in full detail (need, usable stock, lots taken, shortage). Writes docs/PROMISE_CHECK_RECONCILIATION.md.
Gate: if this script does not exit 0 the Promise Check entry points must be removed.
Needs SCO_PASSWORD. Exit 0 = all reconciled."""
import datetime, json, os, sys
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "tools"))
import sco
failed = 0; log = []
def check(name, ok, detail=""):
    global failed
    if not ok: failed += 1
    line = ("PASS " if ok else "FAIL ") + name + ("" if ok else " -> " + str(detail)[:700]); print(line); log.append(line)
def fetch_all(obj):
    out, page = [], 0
    while True:
        st, _, txt = sco.call("GET", f"/api/SC/scdata/v1/{obj}?pageSize=1000&pageIndex={page}")
        assert st == 200, (obj, st, txt[:200])
        got = json.loads(txt); out += got
        if len(got) < 1000: return out
        page += 1
def api(path):
    st, _, txt = sco.call("GET", path)
    try: return st, json.loads(txt)
    except ValueError: return st, {"_raw": txt[:300]}
D = lambda s: datetime.date.fromisoformat(s[:10])

orders_raw, boms, inv = fetch_all("salesorders"), fetch_all("billofmaterials"), fetch_all("productinventories")
print(f"raw rows from the Data API: {len(orders_raw)} sales orders, {len(boms)} BOM rows, {len(inv)} inventory rows")

def reference(as_of, min_days):
    """Independent implementation of the rules. Returns (orders in queue order, per-part totals)."""
    lots = {}
    for r in inv:
        a = r.get("quantity", 0) - r.get("quantityReserved", 0)
        if a > 0 and r.get("expirationDate"): lots.setdefault(r["productId"], []).append([D(r["expirationDate"]), r["uid"], a])
    for v in lots.values(): v.sort()                               # earliest expiry first, then lot id
    on_hand = {p: sum(l[2] for l in v) for p, v in lots.items()}
    bom = {}
    for b in boms: bom.setdefault(b["productId"], []).append((b["itemId"], b["quantity"]))
    queue = sorted((o for o in orders_raw if o["orderStatus"].lower() == "open"), key=lambda o: (o["committedShipDate"], o["orderPlacedDate"], o["uid"]))
    out = []
    for pos, o in enumerate(queue, 1):
        ship = max(D(o["committedShipDate"]), as_of); limit = ship + datetime.timedelta(days=min_days)
        need = {}
        for l in o["lineItems"]:
            for part, q in bom.get(l["productId"], []): need[part] = need.get(part, 0) + l["quantity"] * q
        usable = {p: sum(l[2] for l in lots.get(p, []) if l[0] > limit) for p in need}
        ok = all(usable[p] >= need[p] for p in need) and all(l["productId"] in bom for l in o["lineItems"])
        taken = {p: [] for p in need}
        if ok:
            for p, n in need.items():
                for l in lots[p]:
                    if n == 0: break
                    if l[0] > limit and l[2] > 0:
                        t = min(n, l[2]); l[2] -= t; n -= t; taken[p].append((l[1], l[0].isoformat(), t))
        out.append({"uid": o["uid"], "pos": pos, "ship": ship.isoformat(), "committedShipDate": o["committedShipDate"][:10], "value": o["orderValue"], "customerId": o["customerId"],
                    "status": "promisable" if ok else "short", "need": need, "usable": usable, "taken": taken,
                    "lines": [(l["productId"], l["quantity"]) for l in sorted(o["lineItems"], key=lambda l: int(l["lineNumber"]))]})
    parts = {p: {"available": on_hand[p], "remaining": sum(l[2] for l in lots[p]), "demand": sum(o["need"].get(p, 0) for o in out),
                 "shortOrders": sum(1 for o in out if o["status"] == "short" and o["usable"].get(p, 0) < o["need"].get(p, 0))} for p in lots}
    return out, parts

def compare_summary(as_of, min_days, label):
    ref, parts = reference(as_of, min_days)
    st, s = api(f"/api/holiday/promise/summary?asOf={as_of}&minDays={min_days}")
    n_ok = sum(o["status"] == "promisable" for o in ref)
    print(f"  [{label}] reference: {len(ref)} open, {n_ok} promisable, {len(ref) - n_ok} short | API: {s.get('orders')}")
    check(f"[{label}] counts of open / promisable / short orders", st == 200 and s["orders"] == {"open": len(ref), "promisable": n_ok, "short": len(ref) - n_ok}, s.get("orders"))
    v_ok = round(sum(o["value"] for o in ref if o["status"] == "promisable"), 2); v_sh = round(sum(o["value"] for o in ref if o["status"] == "short"), 2)
    check(f"[{label}] order value promisable / short ({v_ok} / {v_sh})", round(s["orderValue"]["promisable"], 2) == v_ok and round(s["orderValue"]["short"], 2) == v_sh, s.get("orderValue"))
    api_short = [(r["order"], r["queuePosition"], sorted(r["shortParts"])) for r in s["shortOrders"]]
    ref_short = [(o["uid"], o["pos"], sorted(p for p in o["need"] if o["usable"][p] < o["need"][p])) for o in ref if o["status"] == "short"]
    check(f"[{label}] every short order: same order, queue position and short parts ({len(ref_short)} orders)", api_short == ref_short, [x for x in zip(api_short, ref_short) if x[0] != x[1]][:2])
    api_parts = {p["partId"]: (p["available"], p["demandOpenOrders"], p["allocated"], p["remaining"], p["shortOrders"]) for p in s["parts"]}
    ref_parts = {p: (v["available"], v["demand"], v["available"] - v["remaining"], v["remaining"], v["shortOrders"]) for p, v in parts.items()}
    check(f"[{label}] every part: available, demand, allocated, remaining, short orders ({len(ref_parts)} parts)", api_parts == ref_parts, {p: (api_parts.get(p), ref_parts[p]) for p in ref_parts if api_parts.get(p) != ref_parts[p]})
    return ref, parts, s

ASOF = datetime.date(2026, 12, 11)
ref, parts, summary = compare_summary(ASOF, 21, "default: asOf 2026-12-11, minDays 21")
compare_summary(ASOF, 0, "minDays 0")
compare_summary(datetime.date(2026, 12, 25), 21, "asOf 2026-12-25")

def detail_ok(o, d):
    if d.get("status") != o["status"] or d.get("queuePosition") != o["pos"] or d.get("shipDateUsed") != o["ship"]: return False
    if [(l["productId"], l["quantity"]) for l in d["lines"]] != o["lines"]: return False
    got = {p["partId"]: (p["need"], p["usableWhenChecked"], p["short"], [(l["lotId"], l["expirationDate"], l["quantity"]) for l in p["lots"]]) for p in d["parts"]}
    exp = {p: (o["need"][p], o["usable"][p], max(0, o["need"][p] - o["usable"][p]), o["taken"][p]) for p in o["need"]}
    return got == exp
bad = []
for o in ref:
    st, d = api(f"/api/holiday/promise/check?order={o['uid']}")
    if st != 200 or not detail_ok(o, d): bad.append((o["uid"], st, d))
check(f"all {len(ref)} open orders: /promise/check detail (lines, needs, usable stock, lots taken, shortage) equals the reference", not bad, bad[:1])

# ---- four samples, written out in full
first = ref[0]
multi = next(o for o in ref if o["status"] == "promisable" and any(len(t) > 1 for t in o["taken"].values()))
first_short = next(o for o in ref if o["status"] == "short")
expiry_short = next(o for o in reversed(ref) if o["status"] == "short" and len([p for p in o["need"] if o["usable"][p] < o["need"][p]]) > 1)
samples = [("first order in the queue", first), ("promisable order that takes one part from two lots", multi),
           ("first order that is short", first_short), ("late order short on several parts (stock expires before its ship date)", expiry_short)]
check("four distinct sample orders found", len({o["uid"] for _, o in samples}) == 4, [o["uid"] for _, o in samples])
doc = ["# Promise Check reconciliation\n",
       f"Generated by `checks/promise_test.py` on {datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))):%Y-%m-%d %H:%M} CST, snapshot date {ASOF}, minDays 21.\n",
       "Left side: `GET /api/holiday/promise/...` (ObjectScript class `HolidayPromise.Promise`, SQL on `SC_Data`). Right side: an independent Python implementation of the same published rules "
       f"on raw rows downloaded through the SCO Data API ({len(orders_raw)} sales orders with lines, {len(boms)} BOM rows, {len(inv)} inventory rows).\n",
       "## Rules\n"] + [f"- {r}" for r in summary["rules"]] + ["",
       "## Totals\n", "| Figure | API | Reference |", "|---|---|---|",
       f"| Open orders | {summary['orders']['open']} | {len(ref)} |",
       f"| Promisable from stock on hand | {summary['orders']['promisable']} | {sum(o['status'] == 'promisable' for o in ref)} |",
       f"| Short | {summary['orders']['short']} | {sum(o['status'] == 'short' for o in ref)} |",
       f"| Value promisable | {summary['orderValue']['promisable']:.2f} | {sum(o['value'] for o in ref if o['status'] == 'promisable'):.2f} |",
       f"| Value short | {summary['orderValue']['short']:.2f} | {sum(o['value'] for o in ref if o['status'] == 'short'):.2f} |", "",
       "## Parts\n", "| Part | Available | Demand of open orders | Allocated | Remaining | Orders short on it | Same in the reference |", "|---|---|---|---|---|---|---|"]
for p in summary["parts"]:
    v = parts[p["partId"]]; same = (p["available"], p["demandOpenOrders"], p["remaining"], p["shortOrders"]) == (v["available"], v["demand"], v["remaining"], v["shortOrders"])
    doc.append(f"| {p['partId']} | {p['available']} | {p['demandOpenOrders']} | {p['allocated']} | {p['remaining']} | {p['shortOrders']} | {'yes' if same else 'NO'} |")
doc += ["", "## Four sample orders\n"]
for title, o in samples:
    st, d = api(f"/api/holiday/promise/check?order={o['uid']}")
    ok = st == 200 and detail_ok(o, d)
    check(f"sample '{title}' ({o['uid']}, position {o['pos']}, {o['status']}): API detail equals the reference", ok, d)
    doc += [f"### {title[0].upper() + title[1:]}\n",
            f"Order `{o['uid']}` · customer {o['customerId']} · committed ship date {o['committedShipDate']} (ship date used {o['ship']}) · queue position {o['pos']} of {len(ref)} · lines: " + ", ".join(f"{q} x {p}" for p, q in o["lines"]) + "\n",
            f"Status: API **{d.get('status')}**, reference **{o['status']}** → {'match' if ok else 'MISMATCH'}\n",
            "| Part | Need (API / ref) | Usable when checked (API / ref) | Short (API / ref) | Lots taken (API) | Lots taken (reference) |", "|---|---|---|---|---|---|"]
    for p in d.get("parts", []):
        pid = p["partId"]; lots_api = "; ".join(f"{l['quantity']} from {l['lotId'][:8]} (exp {l['expirationDate']})" for l in p["lots"]) or "none"
        lots_ref = "; ".join(f"{t} from {u[:8]} (exp {e})" for u, e, t in o["taken"][pid]) or "none"
        doc.append(f"| {pid} | {p['need']} / {o['need'][pid]} | {p['usableWhenChecked']} / {o['usable'][pid]} | {p['short']} / {max(0, o['need'][pid] - o['usable'][pid])} | {lots_api} | {lots_ref} |")
    doc.append("")

# ---- edges
closed = next(o for o in orders_raw if o["orderStatus"].lower() == "closed")
st, d = api(f"/api/holiday/promise/check?order={closed['uid']}"); check("a Closed order is not checked (status notChecked)", st == 200 and d.get("status") == "notChecked", (st, d))
st, d = api("/api/holiday/promise/check?order=NOPE"); check("unknown order: HTTP 404", st == 404, (st, d))
st, d = api("/api/holiday/promise/check"); check("missing order: HTTP 400", st == 400, (st, d))
st, d = api("/api/holiday/promise/summary?asOf=2026-13-45"); check("bad asOf: HTTP 400", st == 400, (st, d))
st, d = api("/api/holiday/promise/summary?minDays=x"); check("bad minDays: HTTP 400", st == 400, (st, d))
total_alloc = sum(p["allocated"] for p in summary["parts"]); need_ok = sum(sum(o["need"].values()) for o in ref if o["status"] == "promisable")
check(f"conservation: stock allocated ({total_alloc}) = needs of the promisable orders ({need_ok}); no lot goes negative", total_alloc == need_ok and all(p["remaining"] >= 0 for p in summary["parts"]))

doc += ["## Checks\n", "```"] + log + ["```", "", f"Result: **{'all reconciled' if not failed else str(failed) + ' check(s) failed'}**"]
with open(os.path.join(ROOT, "docs", "PROMISE_CHECK_RECONCILIATION.md"), "w") as f: f.write("\n".join(doc) + "\n")
print(f"RESULT: {'ALL RECONCILED' if not failed else str(failed) + ' FAILED'}")
sys.exit(1 if failed else 0)
