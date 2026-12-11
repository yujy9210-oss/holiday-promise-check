#!/usr/bin/env python3
"""Tests for GET /api/holiday/lots/next (contest task 2).

The expected answer is computed independently in Python from the raw rows returned by SCO's own
Data API (/api/SC/scdata/v1/productinventories), then compared with the API under test for every
item and a set of as-of dates that sit exactly on the rule's boundaries.
Needs SCO_PASSWORD in the environment. Exit code 0 = all passed.
"""
import base64, datetime as dt, json, os, sys, urllib.request, urllib.error, urllib.parse
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import sco

SNAPSHOT, MIN_DAYS = "2026-12-11", 21
passed = failed = 0

def check(name, ok, detail=""):
    global passed, failed
    if ok: passed += 1
    else: failed += 1
    print(("PASS" if ok else "FAIL"), name, ("" if ok else "-> " + detail))

def api(params):
    st, _, txt = sco.call("GET", "/api/holiday/lots/next?" + urllib.parse.urlencode(params))
    try: return st, json.loads(txt)
    except ValueError: return st, {"_raw": txt[:200]}

def fetch(path):
    rows, page = [], 0
    while True:
        st, hdr, txt = sco.call("GET", f"/api/SC/scdata/v1/{path}{'&' if '?' in path else '?'}pageSize=1000&pageIndex={page}")
        assert st == 200, (st, txt[:200])
        got = json.loads(txt)
        rows += got
        if len(got) < 1000: return rows
        page += 1

def reference(lots, item, as_of, min_days=MIN_DAYS):
    """Independent implementation of the rule."""
    as_of_d = dt.date.fromisoformat(as_of)
    counts = dict(total=0, noStock=0, expired=0, expiringTooSoon=0, eligible=0)
    best = None
    for l in lots:
        if l["productId"] != item: continue
        counts["total"] += 1
        if (l.get("quantity") or 0) - (l.get("quantityReserved") or 0) <= 0:
            counts["noStock"] += 1; continue
        days = (dt.date.fromisoformat(l["expirationDate"][:10]) - as_of_d).days
        if days < 0: counts["expired"] += 1; continue
        if days <= min_days: counts["expiringTooSoon"] += 1; continue
        counts["eligible"] += 1
        key = (l["expirationDate"], l["uid"])
        if best is None or key < best[0]: best = (key, l["uid"], days)
    return (best[1] if best else None), (best[2] if best else None), counts

lots = fetch("productinventories")
products = fetch("products")
items = sorted(p["uid"] for p in products)
parts = sorted({l["productId"] for l in lots})
print(f"# data: {len(lots)} inventory rows, {len(products)} products, {len(parts)} items with lots")

def compare(item, as_of, min_days=None):
    params = {"item": item}
    if as_of: params["asOf"] = as_of
    if min_days is not None: params["minDays"] = min_days
    st, body = api(params)
    exp_lot, exp_days, exp_counts = reference(lots, item, as_of or SNAPSHOT, MIN_DAYS if min_days is None else min_days)
    got_lot = (body.get("lot") or {}).get("lotId")
    got_days = (body.get("lot") or {}).get("daysToExpiry")
    ok = st == 200 and got_lot == exp_lot and got_days == exp_days and body.get("lotCounts") == exp_counts
    return ok, f"HTTP {st} got lot={got_lot} days={got_days} counts={body.get('lotCounts')} expected lot={exp_lot} days={exp_days} counts={exp_counts}", body

print("\n# 1. default as-of (snapshot day) for every item, against the independent reference")
bad = []
for it in items:
    ok, detail, body = compare(it, None)
    if not ok: bad.append(it + ": " + detail)
    if it in ("PART001", "PART003", "PROD001"):
        print("  ", it, "->", json.dumps(body, ensure_ascii=False)[:420])
check(f"all {len(items)} items match the reference with no parameters", not bad, "; ".join(bad)[:600])
st, body = api({"item": "PART001"})
check("default asOf is the snapshot day 2026-12-11 and minDays is 21", body.get("asOf") == SNAPSHOT and body.get("minDays") == 21, str(body)[:200])
ok, detail, _ = compare("PART001", "2026-12-11")
check("explicit asOf=2026-12-11 gives the same answer as the default", ok, detail)

print("\n# 2. boundaries: for each item, as-of dates placed around its earliest in-stock lot (expiry date D)")
bad, n = [], 0
edge_examples = []
for it in parts:
    stocked = [l for l in lots if l["productId"] == it and (l.get("quantity") or 0) > 0]
    if not stocked: continue
    first = min(stocked, key=lambda l: (l["expirationDate"], l["uid"]))
    D = dt.date.fromisoformat(first["expirationDate"][:10])
    for label, delta in (("D-22", -22), ("D-21", -21), ("D-20", -20), ("D-1", -1), ("D", 0), ("D+1", 1)):
        as_of = (D + dt.timedelta(days=delta)).isoformat()
        ok, detail, body = compare(it, as_of); n += 1
        if not ok: bad.append(f"{it} {label}: {detail}")
        got = (body.get("lot") or {}).get("lotId")
        # explicit statements of the rule, independent of the reference function
        if label == "D-22" and got != first["uid"]: bad.append(f"{it}: lot expiring in 22 days must be returned")
        if label in ("D-21", "D", "D+1") and got == first["uid"]: bad.append(f"{it} {label}: lot must be skipped")
        if it == parts[0]: edge_examples.append((label, as_of, got == first["uid"], body.get("lotCounts")))
check(f"{n} boundary calls across {len(parts)} items match the reference and the explicit rule", not bad, "; ".join(bad)[:800])
print(f"   example {parts[0]} (earliest in-stock lot expires on D):")
for label, as_of, is_first, counts in edge_examples:
    print(f"     asOf={as_of} ({label}): earliest lot returned={is_first} counts={counts}")

print("\n# 3. no eligible lot -> 200 with lot=null")
st, body = api({"item": parts[0], "asOf": "2030-01-01"})
print("  ", json.dumps(body)[:300])
check("asOf after every expiry: HTTP 200, lot is null, reason given", st == 200 and "lot" in body and body["lot"] is None and body.get("reason") and body["lotCounts"]["eligible"] == 0, f"{st} {body}")
st, body = api({"item": "PROD001"})
print("  ", json.dumps(body)[:300])
check("finished basket with no inventory rows: HTTP 200, lot is null, total=0", st == 200 and body.get("lot", 1) is None and body["lotCounts"]["total"] == 0, f"{st} {body}")
st_all = [api({"item": it})[1] for it in parts]
none_now = [b["item"] for b in st_all if b.get("lot") is None]
print("   items with no eligible lot on the snapshot day:", none_now or "none")

print("\n# 4. minDays parameter")
ok, detail, _ = compare("PART003", SNAPSHOT, 0); check("minDays=0 matches reference (lots expiring on the as-of day are still skipped)", ok, detail)
ok, detail, _ = compare("PART003", SNAPSHOT, 60); check("minDays=60 matches reference", ok, detail)

print("\n# 5. errors")
for name, params, want in (("missing item", {}, 400), ("unknown item", {"item": "NOPE"}, 404), ("asOf not a date", {"item": "PART001", "asOf": "abc"}, 400),
                           ("asOf impossible date", {"item": "PART001", "asOf": "2026-13-40"}, 400), ("negative minDays", {"item": "PART001", "minDays": "-1"}, 400),
                           ("non-numeric minDays", {"item": "PART001", "minDays": "x"}, 400)):
    st, body = api(params)
    check(f"{name}: HTTP {want} with an error message", st == want and "error" in body, f"{st} {body}")
req = urllib.request.Request(sco.BASE + "/api/holiday/lots/next?item=PART001")
try: st = urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=30).status
except urllib.error.HTTPError as e: st = e.code
check("no credentials: HTTP 401", st == 401, str(st))

print(f"\nRESULT: {passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
