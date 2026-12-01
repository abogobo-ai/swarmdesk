"""Verifier agent — independent check of a draft before a human sees it.

A draft is approved only if the Inference Engine's verification pass
finds it grounded in the retrieved evidence, helpful in length, and
free of placeholders. Rejections carry concrete issues, which the
orchestrator forwards to the Drafter as revision notes (one bounce).
"""
from ..inference import engine


def handle(envelope) -> dict:
    p = envelope.payload
    return engine.verify(p["ticket"], p["draft"], p.get("evidence", []))
