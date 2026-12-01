"""Smart Database — SQLite-backed store with retrieval + provenance.

Implements the platform's data layer:

  * tickets        — support tickets and their pipeline state
  * kb_articles    — knowledge base, with FTS5 full-text retrieval
                     (falls back to LIKE search when FTS5 is absent)
  * audit_log      — append-only provenance record of every agent
                     action (step, agent, trace, input hash, summary)
  * agent_memory   — small key/value memory shared between agents
                     (always written/read through the A2A bus in the
                     agent layer; the store itself is transport-free)

Every mutating method stamps created_at/updated_at; audit entries are
never updated or deleted by application code.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import time
import uuid

SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets (
    id          TEXT PRIMARY KEY,
    subject     TEXT NOT NULL,
    body        TEXT NOT NULL,
    requester   TEXT NOT NULL DEFAULT 'anonymous',
    status      TEXT NOT NULL DEFAULT 'new',
    category    TEXT,
    priority    TEXT,
    sentiment   TEXT,
    summary     TEXT,
    draft       TEXT,
    evidence    TEXT,           -- JSON list of KB article ids
    trace_id    TEXT,
    created_at  REAL NOT NULL,
    updated_at  REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS kb_articles (
    id          TEXT PRIMARY KEY,
    title       TEXT NOT NULL,
    body        TEXT NOT NULL,
    tags        TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS audit_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    ts          REAL NOT NULL,
    trace_id    TEXT NOT NULL,
    ticket_id   TEXT,
    agent       TEXT NOT NULL,
    step        TEXT NOT NULL,
    input_hash  TEXT,
    summary     TEXT,
    latency_ms  INTEGER
);
CREATE TABLE IF NOT EXISTS agent_memory (
    key         TEXT PRIMARY KEY,
    value       TEXT NOT NULL,
    updated_at  REAL NOT NULL
);
"""


# Common English words carry no retrieval signal; counting them
# would inflate the coverage of unrelated articles.
_STOPWORDS = {
    "the", "and", "for", "are", "was", "were", "with", "this", "that",
    "our", "your", "you", "can", "how", "what", "when", "every", "from",
    "have", "has", "had", "not", "but", "all", "any", "now", "get",
    "got", "please", "help", "keeps", "keep", "seems", "seem", "also",
    "just", "very", "much", "many", "into", "out", "back", "few",
}


def _hash(payload) -> str:
    raw = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


class SmartDatabase:
    def __init__(self, path: str) -> None:
        self.path = path
        if path != ":memory:":
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._conn.executescript(SCHEMA)
            self._fts = self._try_enable_fts()
            self._conn.commit()

    def _try_enable_fts(self) -> bool:
        try:
            self._conn.execute(
                "CREATE VIRTUAL TABLE IF NOT EXISTS kb_fts "
                "USING fts5(id, title, body, tags)"
            )
            return True
        except sqlite3.OperationalError:
            return False

    # -- tickets ------------------------------------------------------
    def create_ticket(self, subject: str, body: str, requester: str) -> dict:
        tid = uuid.uuid4().hex[:12]
        now = time.time()
        with self._lock:
            self._conn.execute(
                "INSERT INTO tickets (id, subject, body, requester, status,"
                " created_at, updated_at) VALUES (?,?,?,?, 'new', ?, ?)",
                (tid, subject, body, requester, now, now),
            )
            self._conn.commit()
        return self.get_ticket(tid)

    def get_ticket(self, tid: str) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM tickets WHERE id = ?", (tid,)
            ).fetchone()
        return dict(row) if row else None

    def list_tickets(self, limit: int = 50) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM tickets ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]

    def update_ticket(self, tid: str, **fields) -> None:
        if not fields:
            return
        fields["updated_at"] = time.time()
        cols = ", ".join(f"{k} = ?" for k in fields)
        with self._lock:
            self._conn.execute(
                f"UPDATE tickets SET {cols} WHERE id = ?",
                (*fields.values(), tid),
            )
            self._conn.commit()

    # -- knowledge base ------------------------------------------------
    def add_kb_article(self, aid: str, title: str, body: str, tags: str) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO kb_articles (id, title, body, tags)"
                " VALUES (?,?,?,?)",
                (aid, title, body, tags),
            )
            if self._fts:
                self._conn.execute("DELETE FROM kb_fts WHERE id = ?", (aid,))
                self._conn.execute(
                    "INSERT INTO kb_fts (id, title, body, tags) VALUES (?,?,?,?)",
                    (aid, title, body, tags),
                )
            self._conn.commit()

    def list_kb_articles(self) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM kb_articles ORDER BY id"
            ).fetchall()
        return [dict(r) for r in rows]

    def get_kb_article(self, aid: str) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM kb_articles WHERE id = ?", (aid,)
            ).fetchone()
        return dict(row) if row else None

    def kb_count(self) -> int:
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) AS n FROM kb_articles").fetchone()
        return int(row["n"])

    def delete_kb_article(self, aid: str) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM kb_articles WHERE id = ?", (aid,))
            if self._fts:
                self._conn.execute("DELETE FROM kb_fts WHERE id = ?", (aid,))
            self._conn.commit()
        return cur.rowcount > 0

    def search_kb(self, query: str, limit: int = 3) -> list[dict]:
        """Retrieve KB articles relevant to a query (FTS5, LIKE fallback).

        Raw OR-matching over-fetches: almost any ticket shares *some*
        word with most of the KB. Candidates are therefore re-scored
        by distinct-term coverage (how many different query terms an
        article actually contains) and only articles with at least
        half the best candidate's coverage — and at least 2 terms —
        are kept. A ticket about one topic grounds in one article; a
        genuinely multi-topic ticket grounds in several, which is
        exactly what the Verifier's grounding gate needs to see.
        """
        terms = list({t.lower() for t in query.split()
                      if len(t) > 2 and t.lower() not in _STOPWORDS})
        if not terms:
            return []
        fetch = max(limit * 4, limit)
        with self._lock:
            if self._fts:
                match = " OR ".join(f'"{t}"' for t in terms[:12])
                rows = self._conn.execute(
                    "SELECT id, title, body, tags FROM kb_fts"
                    " WHERE kb_fts MATCH ? ORDER BY rank LIMIT ?",
                    (match, fetch),
                ).fetchall()
            else:
                like = " OR ".join("body LIKE ? OR title LIKE ?" for _ in terms)
                params = [p for t in terms for p in (f"%{t}%", f"%{t}%")]
                rows = self._conn.execute(
                    f"SELECT id, title, body, tags FROM kb_articles"
                    f" WHERE {like} LIMIT ?",
                    (*params, fetch),
                ).fetchall()
        scored = []
        for r in rows:
            text = f"{r['title']} {r['tags']} {r['body']}".lower()
            coverage = sum(1 for t in terms if t in text)
            if coverage >= 2:
                scored.append((coverage, dict(r)))
        if not scored:
            return []
        best = max(c for c, _ in scored)
        kept = [a for c, a in scored if c >= best / 2]
        return kept[:limit]

    # -- audit / provenance --------------------------------------------
    def audit(self, trace_id: str, ticket_id: str | None, agent: str,
              step: str, payload, summary: str, latency_ms: int) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO audit_log (ts, trace_id, ticket_id, agent, step,"
                " input_hash, summary, latency_ms) VALUES (?,?,?,?,?,?,?,?)",
                (time.time(), trace_id, ticket_id, agent, step,
                 _hash(payload), summary, latency_ms),
            )
            self._conn.commit()

    def list_audit(self, limit: int = 100) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]

    # -- dashboard statistics -------------------------------------------
    def stats(self) -> dict:
        """Aggregate counters for the dashboard, computed from the
        ticket table and the append-only audit log (single source of
        truth — no separate counters that could drift)."""
        with self._lock:
            by_status = {r["status"]: r["n"] for r in self._conn.execute(
                "SELECT status, COUNT(*) AS n FROM tickets GROUP BY status")}
            total = sum(by_status.values())
            audit_rows = self._conn.execute(
                "SELECT COUNT(*) AS n FROM audit_log").fetchone()["n"]
            verified_tickets = self._conn.execute(
                "SELECT COUNT(DISTINCT ticket_id) AS n FROM audit_log"
                " WHERE agent = 'verifier'").fetchone()["n"]
            bounces = self._conn.execute(
                "SELECT COUNT(*) AS n FROM audit_log WHERE step = 'revise'"
            ).fetchone()["n"]
            kb = self._conn.execute(
                "SELECT COUNT(*) AS n FROM kb_articles").fetchone()["n"]
        return {
            "tickets_total": total,
            "tickets_by_status": by_status,
            "tickets_ready": by_status.get("ready", 0),
            "tickets_sent": by_status.get("sent", 0),
            "audit_events": audit_rows,
            "avg_agent_steps_per_ticket": (
                round(audit_rows / verified_tickets, 1)
                if verified_tickets else 0),
            "verifier_checks": verified_tickets,
            "verifier_bounces": bounces,
            "verifier_bounce_rate": (
                round(bounces / verified_tickets, 3)
                if verified_tickets else 0),
            "kb_articles": kb,
        }

    # -- agent memory ----------------------------------------------------
    def memory_set(self, key: str, value) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO agent_memory (key, value, updated_at)"
                " VALUES (?,?,?)",
                (key, json.dumps(value), time.time()),
            )
            self._conn.commit()

    def memory_get(self, key: str):
        with self._lock:
            row = self._conn.execute(
                "SELECT value FROM agent_memory WHERE key = ?", (key,)
            ).fetchone()
        return json.loads(row["value"]) if row else None
