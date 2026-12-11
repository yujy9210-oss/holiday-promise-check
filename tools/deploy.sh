#!/bin/bash
# Copy src/ into the running SCO container, compile everything and run HolidayPromise.Setup.
cd "$(dirname "$0")/.."
CID=$(docker compose -f sco-community-setup-example/docker-compose.yml ps -q sco 2>/dev/null)
[ -n "$CID" ] || { echo "SCO container is not running (run ./probe.sh first)"; exit 1; }
docker exec -u root "$CID" rm -rf /tmp/hpc && docker exec "$CID" mkdir -p /tmp/hpc
docker cp src "$CID:/tmp/hpc/src" >/dev/null
docker exec -u root "$CID" chmod -R a+rX /tmp/hpc
OUT=$(printf 'do $system.OBJ.LoadDir("/tmp/hpc/src","ck",,1)\ndo ##class(HolidayPromise.Setup).Run()\nhalt\n' | docker exec -i "$CID" iris session IRIS -U SC 2>&1)
echo "$OUT" | grep -E 'Compiling class|ERROR|Detected|Load finished|web application|production hosts'
echo "$OUT" | grep -q 'Load finished successfully' && ! echo "$OUT" | grep -q 'ERROR'
