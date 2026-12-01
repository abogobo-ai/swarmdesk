"""Zyrelyx AI Platform adapter — the single integration seam.

Everything in SwarmDesk that conceptually belongs to the "Zyrelyx AI
Platform" (Orchestrator, Inference Engine, Smart Database,
Agent-to-Agent) is accessed behind the small contracts defined by the
component modules. This adapter decides *where* platform calls go:

  * If ZYRELYX_API_BASE and ZYRELYX_API_KEY are configured (values the
    organizers would publish — none were publicly verifiable as of
    2 Dec 2026; see ../DESIGN.md section 2), remote mode is reported
    as available and HTTP calls are attempted against that base URL.
  * Otherwise the app uses the local reference implementation bundled
    in this repository (orchestrator.py / inference.py / smartdb.py /
    bus.py). That is the mode the demo runs in.

No Zyrelyx endpoint is hard-coded anywhere in this repository, because
no official endpoint has been verified to exist. This module never
fabricates a remote response: remote failures raise, and the caller
decides whether to fall back (the Inference Engine does, and labels
the fallback honestly).
"""
from __future__ import annotations

import json
import urllib.request
import urllib.error

from .config import config


class ZyrelyxNotConfigured(RuntimeError):
    """Raised when a remote Zyrelyx call is attempted without config."""


class ZyrelyxAdapter:
    """Thin client for a (future) official Zyrelyx platform endpoint."""

    def __init__(self) -> None:
        self.base = config.zyrelyx_api_base.rstrip("/")
        self.key = config.zyrelyx_api_key

    @property
    def remote_available(self) -> bool:
        return config.zyrelyx_remote_configured

    def call(self, path: str, payload: dict, timeout: float = 20.0) -> dict:
        """POST JSON to the configured Zyrelyx endpoint.

        Raises ZyrelyxNotConfigured when no endpoint is configured, and
        urllib errors on transport failure — callers must handle both.
        """
        if not self.remote_available:
            raise ZyrelyxNotConfigured(
                "ZYRELYX_API_BASE / ZYRELYX_API_KEY are not set; "
                "no official Zyrelyx endpoint has been verified."
            )
        req = urllib.request.Request(
            f"{self.base}{path}",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.key}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))


adapter = ZyrelyxAdapter()


def platform_mode() -> str:
    """Human-readable platform mode, surfaced via /api/health and the UI."""
    if adapter.remote_available:
        return "zyrelyx-remote"
    return "local-reference"
