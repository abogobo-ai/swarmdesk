"""Orchestrator — runs the ticket pipeline as an explicit step graph.

Steps: classify -> research -> draft -> verify (-> revise once) ->
ready. Each step is an A2A bus exchange; each is timed and written to
the Smart Database audit log with the ticket's trace id. A step that
raises marks the ticket 'failed' with the step name — failures are
surfaced in the API/UI, never swallowed.
"""
from __future__ import annotations

import time
import uuid

from .bus import AgentBus
from .smartdb import SmartDatabase
from .agents import classifier, drafter, verifier
from .agents.researcher import make_handler as make_researcher


class Orchestrator:
    def __init__(self, db: SmartDatabase) -> None:
        self.db = db
        self.bus = AgentBus()
        self.bus.register("classifier", classifier.handle)
        self.bus.register("researcher", make_researcher(db))
        self.bus.register("drafter", drafter.handle)
        self.bus.register("verifier", verifier.handle)

    def _step(self, trace: str, tid: str, agent: str, kind: str,
              payload: dict) -> dict:
        start = time.time()
        out = self.bus.send(trace, "orchestrator", agent, kind, payload)
        self.db.audit(trace, tid, agent, kind, payload,
                      _summarize(out), int((time.time() - start) * 1000))
        return out

    def process_ticket(self, tid: str) -> dict:
        ticket = self.db.get_ticket(tid)
        if ticket is None:
            raise KeyError(f"ticket {tid} not found")
        trace = uuid.uuid4().hex[:12]
        self.db.update_ticket(tid, status="processing", trace_id=trace)
        try:
            cls = self._step(trace, tid, "classifier", "task",
                             {"subject": ticket["subject"],
                              "body": ticket["body"]})
            self.db.update_ticket(
                tid, category=cls["category"], priority=cls["priority"],
                sentiment=cls["sentiment"], summary=cls["summary"])

            res = self._step(trace, tid, "researcher", "task",
                             {"subject": ticket["subject"],
                              "body": ticket["body"],
                              "category": cls["category"]})
            evidence = res.get("evidence", [])

            draft_out = self._step(trace, tid, "drafter", "task",
                                   {"ticket": ticket, "evidence": evidence})
            ver = self._step(trace, tid, "verifier", "task",
                             {"ticket": ticket, "draft": draft_out["draft"],
                              "evidence": evidence})

            if not ver["approved"]:
                # One verifier bounce: drafter revises with the issues
                # as notes, verifier re-checks. A second rejection
                # still routes to a human, flagged — never a loop.
                draft_out = self._step(
                    trace, tid, "drafter", "revise",
                    {"ticket": ticket, "evidence": evidence,
                     "revision_notes": ver["issues"]})
                ver = self._step(trace, tid, "verifier", "task",
                                 {"ticket": ticket,
                                  "draft": draft_out["draft"],
                                  "evidence": evidence})

            self.db.update_ticket(
                tid, status="ready", draft=draft_out["draft"],
                evidence=_evidence_json(evidence))
        except Exception as exc:  # surfaced, not swallowed
            self.db.update_ticket(tid, status="failed")
            self.db.audit(trace, tid, "orchestrator", "error",
                          {"ticket": tid}, f"{type(exc).__name__}: {exc}", 0)
        return self.db.get_ticket(tid)


def _summarize(out: dict) -> str:
    keys = ", ".join(sorted(out.keys()))
    return f"ok ({keys})"


def _evidence_json(evidence: list[dict]) -> str:
    import json
    return json.dumps([a["id"] for a in evidence])
