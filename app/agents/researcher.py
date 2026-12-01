"""Researcher agent — KB retrieval against the Smart Database."""
from ..smartdb import SmartDatabase


def make_handler(db: SmartDatabase):
    def handle(envelope) -> dict:
        p = envelope.payload
        query = f"{p.get('subject', '')} {p.get('category', '')} {p.get('body', '')}"
        articles = db.search_kb(query, limit=3)
        return {"evidence": articles}
    return handle
