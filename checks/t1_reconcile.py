#!/usr/bin/env python3
"""Reconcile the supplier delivery KPIs (contest task 1) against plain SQL on SC_Data.

KPI side : /api/SC/scbi/v1/kpi/values/{name}?expandDimension=supplier  (details.rawValue / baseValue)
SQL side : SC_Data.SupplyShipment joined to SC_Data.Supplier, lateness in hours computed in SQL.
Rule (from the cube definition): hours late < -8 Early, -8..8 OnTime, > 8 Late; on time = Early or OnTime.
Needs SCO_PASSWORD. Exit code 0 = everything reconciles.
"""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
import sco

failed = 0
def check(name, ok, detail=""):
    global failed
    if not ok: failed += 1
    print(("PASS" if ok else "FAIL"), name, ("" if ok else "-> " + str(detail)[:500]))

def sql(q):
    st, _, txt = sco.call("POST", "/api/atelier/v1/SC/action/query", {"query": q})
    d = json.loads(txt)
    assert not d["status"]["errors"], d["status"]["errors"]
    return d["result"]["content"]

def kpi(name, expand=None):
    st, _, txt = sco.call("GET", f"/api/SC/scbi/v1/kpi/values/{name}" + (f"?expandDimension={expand}" if expand else ""))
    assert st == 200, (st, txt[:200])
    return json.loads(txt)["values"]

H = lambda target: f"DATEDIFF('mi', h.{target}, h.actualTimeOfArrival)/60.0"
rows = sql(f"""
SELECT s.name AS supplier,
       COUNT(*) AS shipments,
       SUM(CASE WHEN h.actualTimeOfArrival IS NOT NULL THEN 1 ELSE 0 END) AS delivered,
       SUM(CASE WHEN h.actualTimeOfArrival IS NOT NULL AND {H('committedTimeOfArrival')} <= 8 THEN 1 ELSE 0 END) AS onTimeCommitted,
       SUM(CASE WHEN h.actualTimeOfArrival IS NOT NULL AND {H('committedTimeOfArrival')} > 8 THEN 1 ELSE 0 END) AS lateCommitted,
       SUM(CASE WHEN h.actualTimeOfArrival IS NOT NULL AND {H('requestedTimeOfArrival')} <= 8 THEN 1 ELSE 0 END) AS onTimeRequested,
       SUM(CASE WHEN h.actualTimeOfArrival IS NULL AND DATEDIFF('mi', h.committedTimeOfArrival, h.estimatedTimeOfArrival)/60.0 > 8 THEN 1 ELSE 0 END) AS inTransitExpectedLate
FROM SC_Data.SupplyShipment h JOIN SC_Data.Supplier s ON s.uid = h.supplierId
GROUP BY s.name ORDER BY s.name""")
# GROUP BY returns names upper-cased (SQLUPPER collation), so compare case-insensitively
S = {r["supplier"].upper(): {k: int(v) for k, v in r.items() if k != "supplier"} for r in rows}

def by_supplier(name):
    return {v["label"].upper(): v for v in kpi(name, "supplier")}

K_c, K_r, K_l, K_x = (by_supplier(n) for n in ("SupplierOnTimeDeliveryCommitted", "SupplierOnTimeDeliveryRequested", "SupplierLateDeliveryCommitted", "InboundShipmentExpectedLate"))

print("supplier                    | delivered | on-time vs committed (KPI/SQL)   %   | on-time vs requested (KPI/SQL)   %   | late vs committed (KPI/SQL) | in transit, expected late (KPI/SQL)")
ok_all = True
for name, s in S.items():
    c, r, l, x = K_c.get(name, {}), K_r.get(name, {}), K_l.get(name, {}), K_x.get(name, {})
    cd, rd, ld = c.get("details", {}), r.get("details", {}), l.get("details", {})
    row_ok = (cd.get("rawValue") == s["onTimeCommitted"] and cd.get("baseValue") == s["delivered"] and
              rd.get("rawValue") == s["onTimeRequested"] and rd.get("baseValue") == s["delivered"] and
              ld.get("rawValue") == s["lateCommitted"] and ld.get("baseValue") == s["delivered"] and
              x.get("value", 0) == s["inTransitExpectedLate"])
    ok_all &= row_ok
    pc = 100.0 * s["onTimeCommitted"] / s["delivered"]; pr = 100.0 * s["onTimeRequested"] / s["delivered"]
    print(f"{c.get('label', name):27s} | {s['delivered']:9d} | {cd.get('rawValue')}/{s['onTimeCommitted']:<5d} {pc:5.1f}% (API value {c.get('value')}) | "
          f"{rd.get('rawValue')}/{s['onTimeRequested']:<5d} {pr:5.1f}% (API value {r.get('value')}) | {ld.get('rawValue')}/{s['lateCommitted']:<5d} | "
          f"{x.get('value', 0)}/{s['inTransitExpectedLate']}  {'ok' if row_ok else 'MISMATCH'}")
check("per-supplier numerators and denominators equal SQL for all four KPIs", ok_all and len(S) == 6 and set(S) == set(K_c))

T = {k: sum(s[k] for s in S.values()) for k in next(iter(S.values()))}
tc, tr, tl, tx = kpi("SupplierOnTimeDeliveryCommitted")[0], kpi("SupplierOnTimeDeliveryRequested")[0], kpi("SupplierLateDeliveryCommitted")[0], kpi("InboundShipmentExpectedLate")[0]
print(f"\ntotals SQL: {T}")
print(f"totals KPI: committed {tc}, requested {tr}, late {tl}, expectedLate {tx}")
check("total on-time vs committed", (tc["details"]["rawValue"], tc["details"]["baseValue"]) == (T["onTimeCommitted"], T["delivered"]))
check("total on-time vs requested", (tr["details"]["rawValue"], tr["details"]["baseValue"]) == (T["onTimeRequested"], T["delivered"]))
check("on-time + late = delivered (vs committed)", tc["details"]["rawValue"] + tl["details"]["rawValue"] == T["delivered"])
check("total in transit and expected late", tx["value"] == T["inTransitExpectedLate"])
check("delivered + in transit = all shipments", T["delivered"] + int(sql("SELECT COUNT(*) AS n FROM SC_Data.SupplyShipment WHERE actualTimeOfArrival IS NULL")[0]["n"]) == T["shipments"])

print("\n# purchase-order link: does the shipment's requested arrival equal the PO's requested delivery date?")
r = sql("""SELECT COUNT(*) AS shipments,
 SUM(CASE WHEN CAST(h.requestedTimeOfArrival AS DATE) = CAST(o.requestedDeliveryDate AS DATE) THEN 1 ELSE 0 END) AS sameDay,
 SUM(CASE WHEN CAST(h.requestedTimeOfArrival AS DATE) > CAST(o.requestedDeliveryDate AS DATE) THEN 1 ELSE 0 END) AS shipmentLater,
 SUM(CASE WHEN CAST(h.requestedTimeOfArrival AS DATE) < CAST(o.requestedDeliveryDate AS DATE) THEN 1 ELSE 0 END) AS shipmentEarlier
FROM SC_Data.SupplyShipment h
JOIN (SELECT supplyShipmentId, MIN(purchaseOrderId) AS purchaseOrderId FROM SC_Data.SupplyShipmentLine GROUP BY supplyShipmentId) l ON l.supplyShipmentId = h.uid
JOIN SC_Data.PurchaseOrder o ON o.uid = l.purchaseOrderId""")[0]
print("  ", r)
r2 = sql("""SELECT o.orderStatus, COUNT(*) AS orders, SUM(CASE WHEN EXISTS (SELECT 1 FROM SC_Data.SupplyShipmentLine l WHERE l.purchaseOrderId=o.uid) THEN 1 ELSE 0 END) AS withShipment FROM SC_Data.PurchaseOrder o GROUP BY o.orderStatus""")
print("   purchase orders by status:", r2)

print(f"\nRESULT: {'all reconciled' if not failed else str(failed) + ' check(s) failed'}")
sys.exit(1 if failed else 0)
