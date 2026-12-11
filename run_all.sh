#!/bin/bash
# Build everything on top of the probe and run every check.
#   SCO_PASSWORD=<superuser password> ./run_all.sh [--reset]
# Steps: probe.sh (instance + dataset) -> compile classes + web app -> wait for cubes -> KPIs ->
#        data chain check -> T2 tests -> T1 reconciliation + issues -> humidity collection + T3 tests.
set -u
cd "$(dirname "$0")"
[ -n "${SCO_PASSWORD:-}" ] || { echo "SCO_PASSWORD is not set (see README.md)"; exit 1; }
mkdir -p logs
RC=0
step() { echo; echo "##### [$(TZ=Asia/Shanghai date '+%F %T %Z')] $*"; }
run()  { "$@"; local rc=$?; [ $rc -eq 0 ] || { echo ">>> FAILED ($rc): $*"; RC=1; }; return $rc; }

step "probe.sh ${1:-}";            run ./probe.sh ${1:-} > logs/run_all_probe.txt 2>&1; grep -E 'PASS|FAIL|ALL ACCEPTANCE|SOME CHECKS' logs/run_all_probe.txt
[ $RC -eq 0 ] || exit 1
step "compile classes, create web application"; run tools/deploy.sh || exit 1
step "wait for the scheduled cube synchronisation (SupplyShipmentCube must hold all shipments)"
for i in $(seq 1 60); do
  n=$(tools/sco.py MDX "SELECT FROM [SupplyShipmentCube]" 2>/dev/null | tail -1 | tr -d '\t ')
  [ "$n" = "1777" ] && break; sleep 10
done
echo "SupplyShipmentCube facts: ${n:-none} (waited $(( (i-1)*10 ))s)"
[ "$n" = "1777" ] || { echo ">>> cube not synchronised"; exit 1; }
step "deploy KPI definitions";     run tools/kpi_deploy.sh
step "data chain check";           run checks/data_chain.sh > logs/run_all_data_chain.txt; grep -c 'expect 0' logs/run_all_data_chain.txt | sed 's/^/expect-0 checks run: /'
step "T2 next-expiring lot API";   run python3 checks/t2_test.py | grep -E '^(PASS|FAIL|RESULT)'
step "T1 KPI vs SQL";              run python3 checks/t1_reconcile.py | grep -E '^(PASS|FAIL|RESULT)'
step "T1 issues from KPI";         run python3 checks/t1_issues.py | grep -E '^(PASS|FAIL|RESULT|POST)'
step "T3 humidity collection";     run tools/humidity_collect.py
step "T3 humidity issue tests";    run python3 checks/t3_test.py | grep -E '^(PASS|FAIL|RESULT)'
step "RESULT"; [ $RC -eq 0 ] && echo "EVERYTHING PASSED" || echo "SOMETHING FAILED"
exit $RC
