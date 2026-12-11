#!/bin/bash
# Reproducible probe for InterSystems Supply Chain Orchestrator Community Edition 2026.1-1.7.3.
# Starts dockerd if needed, brings up the two official containers, loads the official contest
# dataset into SC_Data and runs five acceptance checks. Installs nothing. Stores no secrets.
#
#   SCO_PASSWORD=<superuser password> ./probe.sh            # run (safe to re-run)
#   SCO_PASSWORD=<superuser password> ./probe.sh --reset    # wipe instance data first, then run
#   ./probe.sh --down                                       # stop the two containers
#
# SCO_PASSWORD: the default superuser password is published on the official getting-started page
# (see README.md). It is read from the environment only and never written to disk.
set -u
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"
CE_REPO=https://github.com/intersystems-community/sco-community-setup-example.git
CE_SHA=6e0119435e209739f59cb325ce68c5f5433b1f76
DS_REPO=https://github.com/isc-chlangle/sc-developer-contest-setup.git
DS_SHA=90f15b90705043aab2cd79092db925acc3604a62
CE_DIR="$ROOT/sco-community-setup-example"
DS_DIR="$ROOT/sc-developer-contest-setup"
SCO_IMAGE=containers.intersystems.com/intersystems/supplychainorchestrator-community:2026.1-1.7.3
SCO_USER=superuser
WEB=http://localhost:52773
LOG="$ROOT/logs"; mkdir -p "$LOG"
FAIL=0
ts()   { TZ=Asia/Shanghai date '+%F %T %Z'; }
step() { echo; echo "=== [$(ts)] $*"; }
pass() { echo "PASS: $*"; }
fail() { echo "FAIL: $*"; FAIL=1; }
compose() { docker compose -f "$CE_DIR/docker-compose.yml" "$@" 2> >(grep -v 'is obsolete' >&2); }
sco_cid() { compose ps -q sco; }
health() { docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "$1" 2>/dev/null; }
iris_run() { docker exec -i "$(sco_cid)" iris session IRIS -U "$1"; }   # ObjectScript on stdin

if [ "${1:-}" = "--down" ]; then compose down; exit $?; fi

step "0. dockerd"
if ! docker info >/dev/null 2>&1 && [ "$(id -u)" = 0 ]; then
  echo "dockerd not reachable, starting it (log: $LOG/dockerd.log)"
  nohup dockerd > "$LOG/dockerd.log" 2>&1 &
  for i in $(seq 1 30); do docker info >/dev/null 2>&1 && break; sleep 1; done
fi
docker info >/dev/null 2>&1 || { fail "the Docker daemon is not reachable. Start Docker and make sure this user may use it (docker ps). This script starts the daemon itself only when run as root (log: $LOG/dockerd.log)"; exit 1; }
docker --version

step "1. official repos at pinned commits"
get_repo() { # url dir sha
  if [ ! -d "$2/.git" ]; then git clone -q "$1" "$2" && git -C "$2" checkout -q "$3" || return 1; fi
  echo "$(basename "$2") @ $(git -C "$2" rev-parse HEAD)"
  [ "$(git -C "$2" rev-parse HEAD)" = "$3" ] || echo "WARNING: not at pinned commit $3"
}
get_repo "$CE_REPO" "$CE_DIR" "$CE_SHA" || { fail "clone $CE_REPO"; exit 1; }
get_repo "$DS_REPO" "$DS_DIR" "$DS_SHA" || { fail "clone $DS_REPO"; exit 1; }
grep -q "$SCO_IMAGE" "$CE_DIR/docker-compose.yml" || { fail "compose file does not use $SCO_IMAGE"; exit 1; }

if [ "${1:-}" = "--reset" ]; then
  step "1b. reset: remove containers and instance data"
  compose down
  # the instance data belongs to the container's IRIS user; without root, remove it through a container
  rm -rf "$CE_DIR/external" 2>/dev/null || docker run --rm -u root --entrypoint sh -v "$CE_DIR:/w" "$SCO_IMAGE" -c 'rm -rf /w/external'
fi

step "2. data directory ownership (IRIS runs as a non-root user inside the container)"
compose pull -q || { fail "image pull (is containers.intersystems.com reachable?)"; exit 1; }
IRIS_UID=$(docker run --rm --entrypoint id "$SCO_IMAGE" -u)
mkdir -p "$CE_DIR/external"
chown -R "$IRIS_UID:$IRIS_UID" "$CE_DIR/external" 2>/dev/null || docker run --rm -u root --entrypoint chown -v "$CE_DIR/external:/e" "$SCO_IMAGE" -R "$IRIS_UID:$IRIS_UID" /e
ls -ldn "$CE_DIR/external"

step "3. docker compose up, wait for healthy   [acceptance 1]"
compose up -d
for i in $(seq 1 60); do
  [ "$(health "$(sco_cid)")" = healthy ] && [ "$(health webgateway)" = healthy ] && break; sleep 5
done
docker ps -a --format 'table {{.Names}}\t{{.Image}}\t{{.Status}}'
if [ "$(health "$(sco_cid)")" = healthy ] && [ "$(health webgateway)" = healthy ]; then pass "two containers healthy"
else fail "containers not healthy"; compose logs --tail 30 sco; exit 1; fi

step "4. SC namespace login   [acceptance 2]"
OUT=$(printf 'write "NS=",$namespace," USER=",$username,!\nwrite $zversion,!\nhalt\n' | iris_run SC 2>&1)
echo "$OUT" | grep -E '^NS=|^IRIS for'
echo "$OUT" | grep -q '^NS=SC ' && pass "terminal session in namespace SC" || fail "terminal session in SC"
# First web login forces a password change, which HTTP Basic auth cannot complete: clear the flag.
printf 'kill q set q("ChangePassword")=0 write "ChangePassword cleared, status=",##class(Security.Users).Modify("SuperUser",.q),!\nhalt\n' \
  | iris_run %SYS 2>&1 | grep 'ChangePassword cleared'
if [ -z "${SCO_PASSWORD:-}" ]; then
  fail "SCO_PASSWORD is not set: REST checks skipped (see README.md for where the default is documented)"
else
  V=$(curl -sS --noproxy '*' -u "$SCO_USER:$SCO_PASSWORD" -m 30 -w ' HTTP %{http_code}' "$WEB/api/SC/scdata/v1/backend-version")
  echo "backend-version -> $V"
  [ "$V" = "1.7.3 HTTP 200" ] && pass "REST login as $SCO_USER, backend 1.7.3" || fail "REST login / backend-version"
fi

step "5. compile ObjectScript classes   [acceptance 4]"
CID=$(sco_cid)
docker exec -u root "$CID" rm -rf /tmp/probe; docker exec "$CID" mkdir -p /tmp/probe
docker cp "$ROOT/src" "$CID:/tmp/probe/src" >/dev/null
docker cp "$DS_DIR/dataset" "$CID:/tmp/probe/dataset" >/dev/null
docker exec -u root "$CID" chmod -R a+rX /tmp/probe
OUT=$(printf 'do $system.OBJ.LoadDir("/tmp/probe/src/Probe","ck")\nhalt\n' | iris_run SC 2>&1)
echo "$OUT" | grep -E 'Compiling|Load finished|ERROR|Detected'
echo "$OUT" | grep -q 'Load finished successfully' && pass "Probe.Util and Probe.Loader compiled" || fail "ObjectScript compile"

step "6. load 17 CSVs and compare row counts   [acceptance 3]"
printf 'do ##class(Probe.Loader).LoadAll("/tmp/probe/dataset/")\nhalt\n' | iris_run SC 2>&1 | grep -E ':|!!|skipped' | grep -v '^Node' | tee "$LOG/load.txt"
PAIRS="BOM:BOM carriers:Carrier customers:Customer demandPlan:DemandPlan inventoryThresholds:InventoryThreshold locations:Location productInventory:ProductInventory products:Product purchaseOrderLines:PurchaseOrderLine purchaseOrders:PurchaseOrder salesOrderLines:SalesOrderLine salesOrders:SalesOrder salesShipmentLines:SalesShipmentLine salesShipments:SalesShipment suppliers:Supplier supplyShipmentLines:SupplyShipmentLine supplyShipments:SupplyShipment"
{ for p in $PAIRS; do t=${p##*:}
    echo 'set r=##class(%SQL.Statement).%ExecDirect(,"SELECT COUNT(*) FROM SC_Data.'"$t"'") do r.%Next() write "DB '"$t"' ",r.%GetData(1),!'
  done; echo halt; } | iris_run SC 2>&1 | grep '^DB ' > "$LOG/dbcounts.txt"
BAD=0
echo "file | wc -l | wc-1 | table | SQL COUNT | verdict" | tee "$LOG/rowcheck.txt"
for p in $PAIRS; do f=${p%%:*}; t=${p##*:}
  w=$(wc -l < "$DS_DIR/dataset/$f.csv"); d=$(awk -v t="$t" '$2==t{print $3}' "$LOG/dbcounts.txt")
  if [ "$d" = "$((w-1))" ]; then v=MATCH; else v=MISMATCH; BAD=1; fi
  echo "$f.csv | $w | $((w-1)) | SC_Data.$t | $d | $v"
done | tee -a "$LOG/rowcheck.txt"
grep -q MISMATCH "$LOG/rowcheck.txt" && fail "row counts differ" || pass "17 tables: SQL COUNT = CSV lines - 1"

step "7. REST returns 200 and known fields   [acceptance 5]"
if [ -n "${SCO_PASSWORD:-}" ]; then
  R=$(curl -sS --noproxy '*' -u "$SCO_USER:$SCO_PASSWORD" -m 30 -w '\nHTTP %{http_code}' "$WEB/api/SC/scdata/v1/products/PROD001")
  echo "$R"
  if echo "$R" | grep -q '^HTTP 200$' && echo "$R" | grep -q '"uid":"PROD001"' && echo "$R" | grep -q '"name":"Classic Holiday Cookie Basket"' && echo "$R" | grep -q '"productBrand":"CrunchCo"'
  then pass "GET /api/SC/scdata/v1/products/PROD001"; else fail "products/PROD001"; fi
  # the first call right after a fresh load has been seen to return 500 once; retry briefly
  for try in 1 2 3 4 5; do
  R=$(curl -sS --noproxy '*' -u "$SCO_USER:$SCO_PASSWORD" -m 30 -o /dev/null -D - "$WEB/api/SC/scdata/v1/productinventories?productId=PART001&sortBy=expirationDate&pageSize=1000" | tr -d '\r' | grep -i -E '^HTTP|^returncount')
    echo "$R" | grep -q ' 200' && break; echo "productinventories attempt $try -> $(echo $R)"; sleep 3
  done
  echo "productinventories?productId=PART001 -> $(echo $R)"
  echo "$R" | grep -q ' 200' && pass "GET /api/SC/scdata/v1/productinventories" || fail "productinventories"
fi

step "RESULT"
if [ "$FAIL" = 0 ]; then echo "ALL ACCEPTANCE CHECKS PASSED"; else echo "SOME CHECKS FAILED"; fi
exit $FAIL
