#!/bin/bash
# Build everything on top of the probe and run every check.
#   SCO_PASSWORD=<superuser password> ./run_all.sh [--reset]
# Steps: probe.sh (instance + dataset) -> compile classes + web app -> wait for cubes -> KPIs ->
#        data chain check -> T2 tests -> T1 reconciliation + issues -> humidity collection + T3 tests.
set -u
cd "$(dirname "$0")"
[ -n "${SCO_PASSWORD:-}" ] || { echo "SCO_PASSWORD is not set (see README.md)"; exit 1; }
mkdir -p logs
RC=0; SKIPPED=""; NOTE=""
step() { echo; echo "##### [$(TZ=Asia/Shanghai date '+%F %T %Z')] $*"; }
run()  { "$@"; local rc=$?; [ $rc -eq 0 ] || { echo ">>> FAILED ($rc): $*"; RC=1; }; return $rc; }
# runq: run a check, keep its full output in logs/run_all_<name>.txt, show only the verdict lines
runq() { local name=$1; shift; "$@" > "logs/run_all_$name.txt" 2>&1; local rc=$?
         grep -E '^(PASS|FAIL|RESULT|POST)' "logs/run_all_$name.txt"
         [ $rc -eq 0 ] || { echo ">>> FAILED ($rc): $* (see logs/run_all_$name.txt)"; RC=1; }; return $rc; }

step "probe.sh ${1:-}";            run ./probe.sh ${1:-} > logs/run_all_probe.txt 2>&1; grep -E 'PASS|FAIL|ALL ACCEPTANCE|SOME CHECKS' logs/run_all_probe.txt
[ $RC -eq 0 ] || exit 1
step "compile classes, create web application, add production hosts"; run tools/deploy.sh || exit 1
step "wait for the scheduled cube synchronisation (SupplyShipmentCube must hold all shipments)"
for i in $(seq 1 60); do
  n=$(tools/sco.py MDX "SELECT FROM [SupplyShipmentCube]" 2>/dev/null | tail -1 | tr -d '\t ')
  [ "$n" = "1777" ] && break; sleep 10
done
echo "SupplyShipmentCube facts: ${n:-none} (waited $(( (i-1)*10 ))s)"
[ "$n" = "1777" ] || { echo ">>> cube not synchronised"; exit 1; }
step "deploy KPI definitions";     run tools/kpi_deploy.sh
step "data chain check";           run checks/data_chain.sh > logs/run_all_data_chain.txt; grep -c 'expect 0' logs/run_all_data_chain.txt | sed 's/^/expect-0 checks run: /'
step "T2 next-expiring lot API";   runq t2 python3 checks/t2_test.py
step "T1 KPI vs SQL";              runq t1 python3 checks/t1_reconcile.py
step "T1 issues from KPI";         runq t1_issues python3 checks/t1_issues.py
step "T3 humidity: Open-Meteo -> file -> production -> issue"; runq t3_file python3 checks/t3_file_test.py
step "T3 humidity issue life cycle"; runq t3 python3 checks/t3_test.py
step "T3 humidity cubes and Business KPIs vs SQL"; runq t3_kpi python3 checks/t3_kpi_test.py
step "T3 humidity profile (Embedded Python) vs independent calculation"; runq t3_profile python3 checks/t3_profile_test.py
step "Promise Check vs independent reference (gate for the entry points)"; runq promise python3 checks/promise_test.py
step "dashboard: every figure on the page vs raw rows"
if node -e "require('playwright')" 2>/dev/null; then runq dashboard python3 checks/dashboard_reconcile.py
else SKIPPED="$SKIPPED dashboard-reconciliation"; echo "SKIPPED (not verified in this run): needs node with playwright; the dashboard itself needs neither"; fi
step "RESULT"
grep -q 'GENERATED FIXTURE' logs/run_all_t3_file.txt 2>/dev/null && NOTE=" Humidity readings in this run are a GENERATED FIXTURE (weather source not reachable), not real weather."
if [ $RC -ne 0 ]; then echo "SOMETHING FAILED"
elif [ -n "$SKIPPED" ]; then echo "ALL EXECUTED CHECKS PASSED, NOT VERIFIED:$SKIPPED.${NOTE:-}"
else echo "EVERYTHING PASSED.${NOTE:-}"; fi
exit $RC
