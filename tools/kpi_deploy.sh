#!/bin/bash
# Create or update every KPI definition in kpi/*.json (PUT if it exists, POST otherwise).
cd "$(dirname "$0")/.."
rc=0
for f in kpi/*.json; do
  name=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["name"])' "$f")
  if tools/sco.py GET "/api/SC/scbi/v1/kpi/definitions/$name" | head -1 | grep -q 'HTTP 200'; then
    out=$(tools/sco.py PUT "/api/SC/scbi/v1/kpi/definitions/$name" "@$f")
  else
    out=$(tools/sco.py POST "/api/SC/scbi/v1/kpi/definitions" "@$f")
  fi
  echo "$name: $(echo "$out" | head -1)"
  echo "$out" | head -1 | grep -q 'HTTP 200' || { echo "$out" | tail -1 | cut -c1-300; rc=1; }
done
exit $rc
