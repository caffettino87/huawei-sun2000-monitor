#!/usr/bin/env python3
"""
Huawei SUN2000 — WebUI (Modbus live).

Lettore PURO: non cattura nulla. Serve index.html ed espone l'ultimo snapshot
scritto dal poller Modbus (modbus/meter_poller.py -> meter_live.json) su
/api/meter. La pagina si aggiorna ogni 2s.

Config via env (vedi config/huawei-monitor.env.example):
  HUAWEI_WEB_PORT      porta HTTP (default 18090)
  HUAWEI_METER_JSON    percorso dello snapshot JSON scritto dal poller
"""
import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("HUAWEI_WEB_PORT", "18090"))
METER_LIVE_FILE = os.environ.get("HUAWEI_METER_JSON", "/run/huawei/meter_live.json")

INDEX_PATH = os.path.join(os.path.dirname(__file__), "index.html")
INDEX_HTML = open(INDEX_PATH, "rb").read() if os.path.exists(INDEX_PATH) else b"index.html mancante"


def meter_live():
    """Ultimo snapshot Modbus live dal poller. Aggiunge age_s; None-safe."""
    try:
        with open(METER_LIVE_FILE) as f:
            d = json.load(f)
        d["age_s"] = round(time.time() - d["ts"], 1) if d.get("ts") else None
        return d
    except (OSError, ValueError):
        return {"ok": False, "error": "poller Modbus non attivo", "age_s": None}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):  # silenzia access log
        pass

    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self._send(200, INDEX_HTML, "text/html; charset=utf-8")
        elif self.path == "/api/meter":
            self._send(200, json.dumps(meter_live()).encode(), "application/json")
        elif self.path == "/health":
            m = meter_live()
            body = json.dumps({"ok": m.get("ok"), "age_s": m.get("age_s"),
                               "error": m.get("error")}).encode()
            self._send(200, body, "application/json")
        else:
            self._send(404, b"not found", "text/plain")


def main():
    srv = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"Huawei WebUI su http://0.0.0.0:{PORT}")
    srv.serve_forever()


if __name__ == "__main__":
    main()
