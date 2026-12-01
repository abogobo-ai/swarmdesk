"""SwarmDesk HTTP server — stdlib only, no dependencies.

Serves the web UI from ../web and a small JSON API:

  GET  /api/health             platform mode + inference provider
  GET  /api/tickets            list tickets
  POST /api/tickets            create ticket -> runs the pipeline
  POST /api/tickets/<id>/approve   mark a ready draft as sent
  GET  /api/feed               A2A bus history (Agent Activity Feed)
  GET  /api/audit              Smart Database audit log

Run:  python3 -m app.server        (from the repo root)
"""
from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from .config import config
from .orchestrator import Orchestrator
from .smartdb import SmartDatabase
from .seed import seed, seed_demo_tickets
from .zyrelyx_adapter import platform_mode
from .inference import engine

WEB_DIR = os.path.join(os.path.dirname(__file__), "..", "web")

db = SmartDatabase(config.db_path)
seed(db)
orch = Orchestrator(db)


class Handler(BaseHTTPRequestHandler):
    # -- helpers -------------------------------------------------------
    def _json(self, obj, status: int = 200) -> None:
        body = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if not length:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def log_message(self, *args):  # keep stdout clean for demos
        pass

    # -- API -----------------------------------------------------------
    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/health":
            return self._json({
                "ok": True,
                "platform_mode": platform_mode(),
                "inference_provider": (
                    "remote-configured" if engine._chain else "mock"),
                "mock_labeled": True,
            })
        if path == "/api/tickets":
            return self._json({"tickets": db.list_tickets()})
        if path == "/api/feed":
            return self._json({"feed": orch.bus.history()})
        if path == "/api/audit":
            return self._json({"audit": db.list_audit()})
        return self._static(path)

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/tickets":
            data = self._read_json()
            subject = (data.get("subject") or "").strip()
            body = (data.get("body") or "").strip()
            if not subject or not body:
                return self._json(
                    {"error": "subject and body are required"}, 400)
            ticket = db.create_ticket(
                subject, body, data.get("requester") or "anonymous")
            ticket = orch.process_ticket(ticket["id"])
            return self._json({"ticket": ticket}, 201)
        if path == "/api/demo/seed":
            created = seed_demo_tickets(db)
            for t in created:
                orch.process_ticket(t["id"])
            return self._json({"seeded": len(created)}, 201)
        if path.startswith("/api/tickets/") and path.endswith("/approve"):
            tid = path.split("/")[3]
            if db.get_ticket(tid) is None:
                return self._json({"error": "ticket not found"}, 404)
            db.update_ticket(tid, status="sent")
            return self._json({"ticket": db.get_ticket(tid)})
        return self._json({"error": "not found"}, 404)

    # -- static ----------------------------------------------------------
    def _static(self, path: str) -> None:
        if path in ("/", ""):
            path = "/index.html"
        full = os.path.normpath(os.path.join(WEB_DIR, path.lstrip("/")))
        if not full.startswith(os.path.normpath(WEB_DIR)) or \
                not os.path.isfile(full):
            return self._json({"error": "not found"}, 404)
        ctype = {".html": "text/html", ".css": "text/css",
                 ".js": "application/javascript"}.get(
                     os.path.splitext(full)[1], "application/octet-stream")
        with open(full, "rb") as fh:
            body = fh.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main() -> None:
    server = ThreadingHTTPServer(("0.0.0.0", config.port), Handler)
    print(f"SwarmDesk listening on http://localhost:{config.port} "
          f"(platform: {platform_mode()})")
    server.serve_forever()


if __name__ == "__main__":
    main()
