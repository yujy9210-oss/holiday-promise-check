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

# ---- inbound supply shown as evidence (not allocated)
ships = fetch_all("supplyshipments"); pos = fetch_all("purchaseorders")
ref_in = {}
for sh in ships:
    if sh.get("actualTimeOfArrival"): continue
    for l in sh["lineItems"]:
        e = ref_in.setdefault(l["productId"], {"n": 0, "q": 0, "etas": [], "po_n": 0, "po_q": 0, "po_d": []})
        e["n"] += 1; e["q"] += l["quantityShipped"]; e["etas"].append((sh["estimatedTimeOfArrival"][:10], l["quantityShipped"]))
for po in pos:
    if po["orderStatus"].lower() != "open": continue
    for l in po["lineItems"]:
        e = ref_in.setdefault(l["productId"], {"n": 0, "q": 0, "etas": [], "po_n": 0, "po_q": 0, "po_d": []})
        e["po_n"] += 1; e["po_q"] += l["quantity"]; e["po_d"].append(po["requestedDeliveryDate"][:10])
bad = {}
for p_ in summary["parts"]:
    e = ref_in.get(p_["partId"], {"n": 0, "q": 0, "etas": [], "po_n": 0, "po_q": 0, "po_d": []}); i_ = p_["inbound"]
    exp = (e["n"], e["q"], min(x[0] for x in e["etas"]) if e["etas"] else "", max(x[0] for x in e["etas"]) if e["etas"] else "", e["po_n"], e["po_q"], min(e["po_d"]) if e["po_d"] else "", max(e["po_d"]) if e["po_d"] else "")
    got = (i_["inTransit"]["shipments"], i_["inTransit"]["quantity"], i_["inTransit"]["earliestEta"], i_["inTransit"]["latestEta"], i_["openPurchaseOrders"]["lines"], i_["openPurchaseOrders"]["quantity"], i_["openPurchaseOrders"]["earliestRequestedDelivery"], i_["openPurchaseOrders"]["latestRequestedDelivery"])
    if got != exp: bad[p_["partId"]] = (got, exp)
check(f"inbound evidence per part (in transit: shipments, quantity, ETA range; open purchase orders: lines, quantity, date range) equals raw rows ({len(summary['parts'])} parts)", not bad, bad)
st, d = api(f"/api/holiday/promise/check?order={first_short['uid']}")
sp = [x for x in d["parts"] if x["short"] > 0]
exp_due = {x["partId"]: sum(q for eta, q in ref_in[x["partId"]]["etas"] if eta <= first_short["ship"]) for x in sp}
check("short part of a short order carries the inbound evidence, incl. quantity in transit due by its ship date", bool(sp) and all(x.get("inbound", {}).get("inTransit", {}).get("quantityDueByShipDate") == exp_due[x["partId"]] for x in sp) and all("inbound" not in x for x in d["parts"] if x["short"] == 0), (exp_due, sp))
same_alloc = summary["orders"]["promisable"] == sum(o["status"] == "promisable" for o in ref)
check("inbound evidence does not change the allocation (counts unchanged)", same_alloc)
doc += ["## Inbound supply (evidence only)\n",
        "Inbound supply is listed next to a shortage but never allocated: an inbound lot has no expiration date yet, so the shelf-life rule cannot be applied to it. In transit = supply shipments without an actual arrival; open purchase orders = status Open (no shipment yet).\n",
        "| Part | Orders short on it | In transit: shipments / quantity / ETA range | Open purchase orders: lines / quantity / requested delivery range |", "|---|---|---|---|"]
for p_ in summary["parts"]:
    i_ = p_["inbound"]; t_ = i_["inTransit"]; o_ = i_["openPurchaseOrders"]
    doc.append(f"| {p_['partId']} | {p_['shortOrders']} | {t_['shipments']} / {t_['quantity']} / {t_['earliestEta']} to {t_['latestEta']} | {o_['lines']} / {o_['quantity']} / {o_['earliestRequestedDelivery']} to {o_['latestRequestedDelivery']} |")
x = sp[0]
doc += ["", f"Example: order `{first_short['uid']}` (ship date {first_short['ship']}) is short {x['short']} of {x['partId']}; {x['inbound']['inTransit']['quantityDueByShipDate']} units of it are in transit with an ETA on or before that date.\n"]

# ---- boundaries and queue behaviour
past = [o for o in ref if o["committedShipDate"] < ASOF.isoformat()]
check(f"orders whose committed ship date is already past ({len(past)}) are checked with the snapshot date as ship date", bool(past) and all(o["ship"] == ASOF.isoformat() for o in past))
st, d = api(f"/api/holiday/promise/check?order={past[0]['uid']}")
check("  ... and the API reports shipDateUsed = snapshot date for such an order", d.get("shipDateUsed") == ASOF.isoformat() and d["order"]["committedShipDate"] == past[0]["committedShipDate"], d)
# shelf-life boundary: for the first order and its first part, the lot that expires latest
o1 = ref[0]; part1 = sorted(o1["need"])[0]
lots1 = sorted((D(r["expirationDate"]), r["uid"], r.get("quantity", 0) - r.get("quantityReserved", 0)) for r in inv if r["productId"] == part1 and r.get("quantity", 0) - r.get("quantityReserved", 0) > 0)
last_exp = lots1[-1][0]; gap = (last_exp - D(o1["ship"])).days; qty_last = sum(l[2] for l in lots1 if l[0] == last_exp)
def usable_api(md):
    st, d = api(f"/api/holiday/promise/check?order={o1['uid']}&minDays={md}")
    return next(x["usableWhenChecked"] for x in d["parts"] if x["partId"] == part1)
u_at, u_below = usable_api(gap), usable_api(gap - 1)
print(f"  boundary: {part1} lot expiring {last_exp}, ship date {o1['ship']}, {gap} days apart: usable with minDays={gap}: {u_at}; with minDays={gap - 1}: {u_below}; lot quantity {qty_last}")
check("shelf-life boundary: a lot with exactly minDays left on the ship date is not usable, with minDays - 1 it is", u_at == 0 and u_below == qty_last, (u_at, u_below, qty_last))
st, d = api("/api/holiday/promise/summary?minDays=999")
check("minDays 999: no lot is usable, every open order is short, nothing is allocated", d["orders"]["promisable"] == 0 and all(x["allocated"] == 0 for x in d["parts"]), d.get("orders"))
exact = [o for o in ref if o["status"] == "promisable" and any(o["usable"][p_] == o["need"][p_] for p_ in o["need"])]
if exact:
    st, d = api(f"/api/holiday/promise/check?order={exact[0]['uid']}")
    check(f"exact fit: order at position {exact[0]['pos']} needs exactly what is left of a part and is promisable", d.get("status") == "promisable" and detail_ok(exact[0], d), d)
else: print("  exact fit (need = usable): no such order in this dataset; the >= comparison is covered by the full reference comparison")
# queue: a short order does not block later ones
first_short_pos = first_short["pos"]; later_ok = [o for o in ref if o["pos"] > first_short_pos and o["status"] == "promisable"]
check(f"a short order does not block the queue: {len(later_ok)} orders after the first short one (position {first_short_pos}) are promisable", len(later_ok) > 0)
overtake = later_ok[0]
st, d = api(f"/api/holiday/promise/check?order={overtake['uid']}")
check(f"  ... sample: order at position {overtake['pos']} is promisable although position {first_short_pos} is short", d.get("status") == "promisable" and detail_ok(overtake, d), d)
# not a maximum: other sequences cover a different number of orders (reference only)
def count_with(key):
    global orders_raw
    keep = orders_raw
    opens = sorted((o for o in keep if o["orderStatus"].lower() == "open"), key=key)
    lots = {}
    for r in inv:
        a = r.get("quantity", 0) - r.get("quantityReserved", 0)
        if a > 0: lots.setdefault(r["productId"], []).append([D(r["expirationDate"]), r["uid"], a])
    for v in lots.values(): v.sort()
    bomd = {}
    for b in boms: bomd.setdefault(b["productId"], []).append((b["itemId"], b["quantity"]))
    n_ok = 0
    for o in opens:
        limit = max(D(o["committedShipDate"]), ASOF) + datetime.timedelta(days=21); need = {}
        for l in o["lineItems"]:
            for part, q in bomd[l["productId"]]: need[part] = need.get(part, 0) + l["quantity"] * q
        if any(sum(l[2] for l in lots.get(p_, []) if l[0] > limit) < need[p_] for p_ in need): continue
        n_ok += 1
        for p_, k in need.items():
            for l in lots[p_]:
                if k and l[0] > limit and l[2] > 0: t = min(k, l[2]); l[2] -= t; k -= t
    return n_ok
bomq = {}
for b in boms: bomq.setdefault(b["productId"], {})[b["itemId"]] = b["quantity"]
scarce = max(summary["parts"], key=lambda x: x["shortOrders"])["partId"]
need_scarce = lambda o: sum(l["quantity"] * bomq[l["productId"]].get(scarce, 0) for l in o["lineItems"])
alt = {"committed ship date (the rule in force)": count_with(lambda o: (o["committedShipDate"], o["orderPlacedDate"], o["uid"])),
       f"smallest need of {scarce} first": count_with(lambda o: (need_scarce(o), o["committedShipDate"], o["uid"])),
       "latest committed ship date first": count_with(lambda o: (o["committedShipDate"], o["uid"]), ) if False else count_with(lambda o: tuple(-ord(c) for c in o["committedShipDate"]))}
print("  orders covered under different sequences (reference):", alt)
check("the rule in force gives the API's count; other sequences give other counts (the result is a priority outcome, not a maximum)", alt["committed ship date (the rule in force)"] == summary["orders"]["promisable"] and len(set(alt.values())) > 1, alt)
doc += ["## Boundaries and queue behaviour\n",
        f"- {len(past)} open orders have a committed ship date before the snapshot date; they are checked with the snapshot date as ship date.",
        f"- Shelf-life boundary: {part1} has a lot expiring {last_exp}, {gap} days after the ship date of the first order. With `minDays={gap}` the API counts {u_at} usable units for that order, with `minDays={gap - 1}` it counts {u_below} (the lot holds {qty_last}).",
        "- `minDays=999`: every open order is short and nothing is allocated.",
        f"- A short order takes nothing and does not block the queue: the first short order is at position {first_short_pos}; {len(later_ok)} later orders are promisable, the first of them at position {overtake['pos']} (`{overtake['uid']}`).",
        "", "## Not a maximum\n",
        "The number of covered orders is the outcome of the priority rule (earliest committed ship date first). It is **not** the largest number of orders that could be shipped. The same reference implementation with other sequences:\n",
        "| Sequence | Orders covered |", "|---|---|"] + [f"| {k} | {v} |" for k, v in alt.items()] + [""]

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
