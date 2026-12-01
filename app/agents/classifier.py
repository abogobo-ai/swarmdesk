"""Classifier agent — structured triage via the Inference Engine."""
from ..inference import engine


def handle(envelope) -> dict:
    p = envelope.payload
    return engine.classify(p["subject"], p["body"])
