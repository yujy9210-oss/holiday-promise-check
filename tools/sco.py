#!/usr/bin/env python3
"""Tiny REST client for a local SCO instance. Password comes from $SCO_PASSWORD only.
usage: sco.py METHOD PATH [json-body | @file]      e.g. sco.py GET /api/SC/scbi/v1/kpi/definitions
       sco.py MDX "SELECT ... FROM [CUBE]"          prints axis labels and cell values
       sco.py SQL "SELECT ..."                      read-only SQL through the Atelier query API, tab-separated
"""
import base64, json, os, sys, urllib.request, urllib.error

BASE = os.environ.get("SCO_URL", "http://localhost:52773")
USER = os.environ.get("SCO_USER", "superuser")
NS = os.environ.get("SCO_NAMESPACE", "SC")

def call(method, path, body=None):
    pw = os.environ.get("SCO_PASSWORD")
    if not pw:
        sys.exit("SCO_PASSWORD is not set (see README.md)")
    data = None
    if body is not None:
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
    req = urllib.request.Request(BASE + path, data=data, method=method)
    req.add_header("Authorization", "Basic " + base64.b64encode(f"{USER}:{pw}".encode()).decode())
    req.add_header("Content-Type", "application/json")
    req.add_header("Accept", "application/json")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        r = opener.open(req, timeout=120)
        return r.status, dict(r.headers), r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read().decode("utf-8", "replace")

def mdx(query):
    st, _, txt = call("POST", f"/api/deepsee/v3/{NS}/Data/MDXExecute", {"MDX": query})
    try:
        d = json.loads(txt)
    except ValueError:
        return st, txt, None
    if d.get("Info", {}).get("Error"):
        return st, d["Info"]["Error"], None
    res = d.get("Result", {})
    axes = [[" / ".join("%s {key=%s}" % (m.get("text"), m.get("memberKey")) if m.get("memberKey") not in ("", m.get("text")) else str(m.get("text"))
                       for m in t.get("MemberInfo", [])) for t in ax.get("Tuples", [])] for ax in res.get("Axes", [])]
    return st, axes, res.get("CellData", [])

if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    if sys.argv[1].upper() == "SQL":
        st, _, txt = call("POST", f"/api/atelier/v1/{NS}/action/query", {"query": sys.argv[2]})
        d = json.loads(txt)
        if d.get("status", {}).get("errors"):
            print("HTTP", st, d["status"]["errors"]); sys.exit(1)
        rows = d["result"]["content"]
        if rows:
            print("\t".join(rows[0].keys()))
            for r in rows:
                print("\t".join("" if v is None else str(v) for v in r.values()))
        print(f"({len(rows)} rows)")
    elif sys.argv[1].upper() == "MDX":
        st, axes, cells = mdx(sys.argv[2])
        print("HTTP", st)
        if cells is None:
            print(axes); sys.exit(1)
        vals = [c.get("ValueLogical") for c in cells]
        rows = axes[1] if len(axes) > 1 and axes[1] else [""]
        cols = axes[0] if axes and axes[0] else [""]
        print("\t" + "\t".join(str(c) for c in cols))
        for i, r in enumerate(rows):
            print(str(r) + "\t" + "\t".join(str(v) for v in vals[i*len(cols):(i+1)*len(cols)]))
    else:
        body = None
        if len(sys.argv) > 3:
            a = sys.argv[3]
            body = open(a[1:], "rb").read() if a.startswith("@") else a.encode()
        st, hdr, txt = call(sys.argv[1].upper(), sys.argv[2], body)
        print("HTTP", st)
        print(txt)
