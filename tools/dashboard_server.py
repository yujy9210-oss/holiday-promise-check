#!/usr/bin/env python3
"""Serve the one-screen dashboard and forward its API calls to the local SCO instance.

  SCO_PASSWORD=... tools/dashboard_server.py [--port 8090]      then open http://localhost:8090/

The page (dashboard/index.html) calls the real SCO endpoints under /api/... ; this server forwards those
requests to SCO and adds the Basic credentials from the environment, so no password is typed into the
browser or stored in a file. Only GET is forwarded, plus POST to the IRIS BI MDX query endpoint
(read-only). Listens on 127.0.0.1 only."""
import base64, http.server, os, sys, threading, time, urllib.request, urllib.error
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "dashboard")
SCO = os.environ.get("SCO_URL", "http://localhost:52773")
USER = os.environ.get("SCO_USER", "superuser")
PASSWORD = os.environ.get("SCO_PASSWORD")
POST_ALLOWED = ("/api/deepsee/v3/SC/Data/MDXExecute",)
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
GATE = threading.Semaphore(3)      # the Community Edition allows few concurrent connections: queue the page's calls

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args): pass
    def _send(self, status, body, ctype):
        self.send_response(status); self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body))); self.send_header("Cache-Control", "no-store")
        self.end_headers(); self.wfile.write(body)
    def _forward(self, method, data=None):
        req = urllib.request.Request(SCO + self.path, data=data, method=method)
        req.add_header("Authorization", "Basic " + base64.b64encode(f"{USER}:{PASSWORD}".encode()).decode())
        if data is not None: req.add_header("Content-Type", "application/json")
        last = None
        for attempt in (1, 2, 3):          # a call is read-only, so it is safe to repeat after a timeout or a 5xx
            try:
                with GATE:
                    with OPENER.open(req, timeout=20) as r: return self._send(r.status, r.read(), r.headers.get("Content-Type", "application/json"))
            except urllib.error.HTTPError as e:
                last = (e.code, e.read(), e.headers.get("Content-Type", "application/json"))
                if e.code < 500: break
            except Exception as e:
                last = (502, ('{"error":"SCO is not reachable: %s"}' % str(e).replace('"', "'")).encode(), "application/json")
            time.sleep(attempt)
        self._send(*last)
    def do_GET(self):
        if self.path.startswith("/api/"): return self._forward("GET")
        name = "index.html" if self.path.split("?")[0] in ("/", "/index.html") else None
        if not name: return self._send(404, b"not found", "text/plain")
        with open(os.path.join(ROOT, name), "rb") as f: self._send(200, f.read(), "text/html; charset=utf-8")
    def do_POST(self):
        if self.path not in POST_ALLOWED: return self._send(405, b'{"error":"only read-only calls are forwarded"}', "application/json")
        self._forward("POST", self.rfile.read(int(self.headers.get("Content-Length", 0))))

if __name__ == "__main__":
    if not PASSWORD: sys.exit("SCO_PASSWORD is not set (see README.md)")
    port = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else 8090
    print(f"dashboard: http://localhost:{port}/   (forwarding /api to {SCO})", flush=True)
    http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
