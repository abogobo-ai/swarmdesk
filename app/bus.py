"""Agent-to-Agent bus — typed message envelopes between agents.

Agents in SwarmDesk never import or call each other directly. They
exchange envelopes through this bus:

    {id, ts, trace_id, sender, recipient, kind, payload}

The bus is an in-process pub/sub with a recorded history (the UI's
Agent Activity Feed renders it, and every envelope is mirrored into
the Smart Database audit log by the orchestrator). The envelope shape
is deliberately transport-shaped so the bus can be swapped for a real
network A2A transport (HTTP/webhook) without changing agent code.
"""
from __future__ import annotations

import threading
import time
import uuid


class Envelope:
    def __init__(self, trace_id: str, sender: str, recipient: str,
                 kind: str, payload: dict) -> None:
        self.id = uuid.uuid4().hex[:12]
        self.ts = time.time()
        self.trace_id = trace_id
        self.sender = sender
        self.recipient = recipient
        self.kind = kind            # e.g. "task", "result", "revise"
        self.payload = payload

    def to_dict(self) -> dict:
        return {
            "id": self.id, "ts": self.ts, "trace_id": self.trace_id,
            "sender": self.sender, "recipient": self.recipient,
            "kind": self.kind, "payload": self.payload,
        }


class AgentBus:
    def __init__(self) -> None:
        self._handlers: dict[str, callable] = {}
        self._history: list[dict] = []
        self._lock = threading.Lock()

    def register(self, name: str, handler: callable) -> None:
        self._handlers[name] = handler

    def send(self, trace_id: str, sender: str, recipient: str,
             kind: str, payload: dict) -> dict:
        """Deliver an envelope to a registered agent and return its reply
        payload. Raises KeyError for an unknown recipient — orchestration
        treats that as a step failure, never a silent drop."""
        env = Envelope(trace_id, sender, recipient, kind, payload)
        with self._lock:
            self._history.append(env.to_dict())
        handler = self._handlers.get(recipient)
        if handler is None:
            raise KeyError(f"no agent registered as {recipient!r}")
        reply = handler(env)
        reply_env = Envelope(trace_id, recipient, sender, "result",
                             reply if isinstance(reply, dict) else {"value": reply})
        with self._lock:
            self._history.append(reply_env.to_dict())
        return reply_env.payload

    def history(self, limit: int = 100) -> list[dict]:
        with self._lock:
            return list(reversed(self._history[-limit:]))
