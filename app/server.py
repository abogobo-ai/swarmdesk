"""SwarmDesk HTTP server — stdlib only, no dependencies.

Serves the web UI from ../web and a small JSON API:

  GET    /api/health               platform mode + inference providers
  GET    /api/stats                dashboard counters (from audit log)
  GET    /api/tickets              list tickets (evidence ids enriched)
  POST   /api/tickets              create ticket -> runs the pipeline
  POST   /api/tickets/<id>/approve mark a ready draft as sent
  POST   /api/demo/seed            create + process the demo ticket set
  GET    /api/kb                   list knowledge-base articles
  POST   /api/kb                   add an article
  PUT    /api/kb/<id>              edit an article
  DELETE /api/kb/<id>              delete an article
  GET    /api/feed                 A2A bus history (Agent Activity Feed)
  GET    /api/audit                Smart Database audit log (?ticket=<id>)

Run:  python3 -m app.server        (from the repo root)
"""
from __future__ import annotations

import json
import os
import re
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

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


def _enrich(ticket: dict) -> dict:
    """Attach evidence article titles next to the stored id list."""
    out = dict(ticket)
    ids = []
    if ticket.get("evidence"):
        try:
            ids = json.loads(ticket["evidence"])
        except (ValueError, TypeError):
            ids = []
    out["evidence_articles"] = [
        {"id": aid, "title": (db.get_kb_article(aid) or {}).get("title", aid)}
        for aid in ids
    ]
    return out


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

    # -- API: reads ------------------------------------------------------
    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        if path in ("/api/health", "/kaithhealth"):
            providers = [p.name for p in engine._chain] or ["mock"]
            return self._json({
                "ok": True,
                "platform_mode": platform_mode(),
                "inference_providers": providers,
                "inference_provider": providers[0],
                "mock_labeled": True,
            })
        if path == "/api/stats":
            return self._json({"stats": db.stats()})
        if path == "/api/tickets":
            return self._json(
                {"tickets": [_enrich(t) for t in db.list_tickets()]})
        if path == "/api/kb":
            return self._json({"articles": db.list_kb_articles()})
        if path == "/api/feed":
            return self._json({"feed": orch.bus.history()})
        if path == "/api/audit":
            rows = db.list_audit(limit=500)
            tid = (parse_qs(parsed.query).get("ticket") or [None])[0]
            if tid:
                rows = [r for r in rows if r["ticket_id"] == tid]
            return self._json({"audit": rows})
        return self._static(path)

    # -- API: writes -----------------------------------------------------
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
            return self._json({"ticket": _enrich(ticket)}, 201)
        if path == "/api/demo/seed":
            created = seed_demo_tickets(db)
            for t in created:
                orch.process_ticket(t["id"])
            return self._json({"seeded": len(created)}, 201)
        if path == "/api/kb":
            data = self._read_json()
            title = (data.get("title") or "").strip()
            body = (data.get("body") or "").strip()
            if not title or not body:
                return self._json(
                    {"error": "title and body are required"}, 400)
            aid = "kb-" + re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
            aid = (aid[:40] or "kb-article") + "-" + uuid.uuid4().hex[:6]
            db.add_kb_article(aid, title, body, data.get("tags") or "")
            return self._json({"article": db.get_kb_article(aid)}, 201)
        if path.startswith("/api/tickets/") and path.endswith("/approve"):
            tid = path.split("/")[3]
            if db.get_ticket(tid) is None:
                return self._json({"error": "ticket not found"}, 404)
            db.update_ticket(tid, status="sent")
            return self._json({"ticket": _enrich(db.get_ticket(tid))})
        return self._json({"error": "not found"}, 404)

    def do_PUT(self) -> None:
        path = urlparse(self.path).path
        if path.startswith("/api/kb/"):
            aid = path.split("/")[3]
            if db.get_kb_article(aid) is None:
                return self._json({"error": "article not found"}, 404)
            data = self._read_json()
            title = (data.get("title") or "").strip()
            body = (data.get("body") or "").strip()
            if not title or not body:
                return self._json(
                    {"error": "title and body are required"}, 400)
            db.add_kb_article(aid, title, body, data.get("tags") or "")
            return self._json({"article": db.get_kb_article(aid)})
        return self._json({"error": "not found"}, 404)

    def do_DELETE(self) -> None:
        path = urlparse(self.path).path
        if path.startswith("/api/kb/"):
            aid = path.split("/")[3]
            if not db.delete_kb_article(aid):
                return self._json({"error": "article not found"}, 404)
            return self._json({"deleted": aid})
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
