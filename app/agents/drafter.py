"""Drafter agent — composes a KB-grounded reply draft.

Accepts an optional "revision_notes" field (sent by the Verifier via
the orchestrator when a draft is bounced) and appends an evidence
citation block when asked to revise, so the verify loop is visible.
"""
from ..inference import engine


def handle(envelope) -> dict:
    p = envelope.payload
    out = engine.draft(p["ticket"], p.get("evidence", []))
    if p.get("revision_notes"):
        out["draft"] += (
            "\n\nSources consulted: "
            + ", ".join(a["title"] for a in p.get("evidence", []))
        )
    return out
