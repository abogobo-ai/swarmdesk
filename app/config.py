"""Runtime configuration, read from environment variables only.

No secrets are stored in the repository. Copy .env.example to .env for
local development and export the variables (or use `set -a; . ./.env`).
"""
from __future__ import annotations

import os


def _get(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


class Config:
    # Official Zyrelyx platform (unverified publicly as of 2 Dec 2026 —
    # see DESIGN.md). Empty means: use the local reference adapter.
    zyrelyx_api_base: str = _get("ZYRELYX_API_BASE")
    zyrelyx_api_key: str = _get("ZYRELYX_API_KEY")

    # Optional generic OpenAI-compatible inference endpoint.
    inference_api_base: str = _get("INFERENCE_API_BASE")
    inference_api_key: str = _get("INFERENCE_API_KEY")
    inference_model: str = _get("INFERENCE_MODEL", "swarmdesk-default")

    port: int = int(_get("PORT", "8000") or "8000")
    db_path: str = _get("SWARMDESK_DB", "data/swarmdesk.db")

    @property
    def zyrelyx_remote_configured(self) -> bool:
        return bool(self.zyrelyx_api_base and self.zyrelyx_api_key)

    @property
    def inference_remote_configured(self) -> bool:
        # A base URL alone is enough: some free tiers (Pollinations
        # anonymous) serve chat completions without any API key.
        return bool(self.inference_api_base)


config = Config()
