"""Inference Engine — structured inference with an honest provider chain.

Provider order for every call:

  1. Zyrelyx platform (via zyrelyx_adapter) — only when an official
     endpoint + key are configured. None were publicly verifiable as
     of 2 Dec 2026 (see ../DESIGN.md), so this normally falls through.
  2. A generic OpenAI-compatible endpoint — only when INFERENCE_API_*
     env vars are configured.
  3. MockProvider — a deterministic, rule-based engine bundled with
     the repo so the demo runs end-to-end with zero external keys.

Every response carries the name of the provider that actually served
it ("provider": "mock" | "openai-compatible" | "zyrelyx"). Mock output
is labeled MOCK in the UI. Nothing in this module pretends a fallback
is a live model.
"""
from __future__ import annotations

import json
import re
import urllib.request

from .config import config
from .zyrelyx_adapter import adapter, ZyrelyxNotConfigured

# ---------------------------------------------------------------- mock

_CATEGORY_KEYWORDS = {
    "billing": ["charged", "charge", "invoice", "refund", "payment",
                "billing", "subscription", "price", "twice"],
    "account-access": ["login", "log in", "password", "locked", "access",
                       "sign in", "verification", "2fa", "account"],
    "bug": ["crash", "error", "bug", "broken", "fails", "failed",
            "freeze", "export", "upload", "sync"],
    "shipping": ["delivery", "shipping", "package", "arrived", "tracking"],
    "feature-request": ["feature", "would be nice", "please add", "suggestion"],
}
_HIGH_PRIORITY = ["twice", "urgent", "immediately", "locked out", "down",
                  "charged", "refund", "cannot", "can't", "fraud"]
_NEGATIVE = ["angry", "terrible", "frustrated", "unacceptable", "worst",
             "disappointed", "furious"]


class MockProvider:
    """Deterministic offline engine. Labeled 'mock' in every response."""

    name = "mock"

    def classify(self, subject: str, body: str) -> dict:
        text = f"{subject} {body}".lower()
        scores = {c: sum(1 for k in kws if k in text)
                  for c, kws in _CATEGORY_KEYWORDS.items()}
        category = max(scores, key=scores.get) if max(scores.values()) else "other"
        priority = "high" if any(k in text for k in _HIGH_PRIORITY) else "normal"
        sentiment = "negative" if any(k in text for k in _NEGATIVE) else "neutral"
        summary = (subject.strip().rstrip(".") or body.strip()[:80])
        return {"category": category, "priority": priority,
                "sentiment": sentiment, "summary": summary,
                "provider": self.name}

    def draft(self, ticket: dict, evidence: list[dict]) -> dict:
        # First-pass behavior: answer from the single strongest source.
        # Using *everything* the Researcher retrieved — and citing it
        # in the Sources block — is what the revision pass adds after
        # a Verifier bounce (see drafter agent + verify() below).
        name = ticket.get("requester", "there").split("@")[0] or "there"
        lines = [f"Hi {name},", "",
                 f"Thanks for reaching out about \"{ticket['subject']}\". "
                 "We're sorry for the trouble — here's what we found:"]
        if evidence:
            art = evidence[0]
            snippet = re.sub(r"\s+", " ", art["body"]).strip()[:220]
            lines.append(f"- From our guide \"{art['title']}\": {snippet}")
        else:
            lines.append("- Our team is investigating this with the "
                         "details you provided.")
        lines += ["",
                  "If this doesn't resolve it, reply to this message and "
                  "we'll escalate right away.",
                  "", "— The Support Team"]
        return {"draft": "\n".join(lines), "provider": self.name}

    def verify(self, ticket: dict, draft: str, evidence: list[dict]) -> dict:
        issues = []
        if len(draft) < 80:
            issues.append("draft too short to be helpful")
        uncited = [a["title"] for a in evidence if a["title"] not in draft]
        if evidence and len(uncited) == len(evidence):
            issues.append("draft does not cite any retrieved KB evidence")
        elif uncited:
            issues.append(
                "draft ignores retrieved evidence: " + "; ".join(uncited))
        # Grounding-completeness gate: when the Researcher grounded the
        # ticket in MULTIPLE sources, the reply must carry an explicit
        # "Sources consulted" block citing every one of them, so a
        # human can audit the grounding at a glance. The Drafter's
        # first pass quotes sources inline but omits the block — this
        # is the check that produces the (single, bounded) revision
        # bounce the Orchestrator forwards as revision notes.
        if len(evidence) >= 2 and "Sources consulted" not in draft:
            issues.append(
                "multi-source draft is missing the 'Sources consulted' "
                "citation block listing all retrieved evidence")
        if "TODO" in draft or "lorem" in draft.lower():
            issues.append("draft contains placeholder text")
        return {"approved": not issues, "issues": issues,
                "provider": self.name}


# ------------------------------------------------------- remote (opt-in)

class RemoteProvider:
    """Calls an OpenAI-compatible chat endpoint for structured tasks.

    Used only when INFERENCE_API_* are configured, or (first) the
    Zyrelyx adapter when ZYRELYX_API_* are configured. Responses are
    parsed as JSON; parse failures raise so the engine can fall back
    to the mock and say so.
    """

    def __init__(self, kind: str) -> None:
        self.kind = kind  # "zyrelyx" | "openai-compatible"
        self.name = kind

    def _complete_json(self, system: str, user: str) -> dict:
        prompt = {"system": system, "user": user}
        if self.kind == "zyrelyx":
            out = adapter.call("/inference", prompt)
            return out if isinstance(out, dict) else {}
        headers = {"Content-Type": "application/json"}
        if config.inference_api_key:
            # Keyless free tiers (e.g. Pollinations anonymous) omit it.
            headers["Authorization"] = f"Bearer {config.inference_api_key}"
        req = urllib.request.Request(
            f"{config.inference_api_base.rstrip('/')}/chat/completions",
            data=json.dumps({
                "model": config.inference_model,
                "messages": [{"role": "system", "content": system},
                             {"role": "user", "content": user}],
                "response_format": {"type": "json_object"},
            }).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return json.loads(data["choices"][0]["message"]["content"])

    def classify(self, subject: str, body: str) -> dict:
        out = self._complete_json(
            "Classify the support ticket. Reply with JSON keys: category "
            "(billing|account-access|bug|shipping|feature-request|other), "
            "priority (high|normal), sentiment (negative|neutral|positive), "
            "summary (one line).",
            f"Subject: {subject}\n\n{body}")
        out["provider"] = self.name
        return out

    def draft(self, ticket: dict, evidence: list[dict]) -> dict:
        kb = "\n".join(f"[{a['title']}] {a['body'][:400]}" for a in evidence)
        out = self._complete_json(
            "Draft a helpful support reply grounded ONLY in the KB "
            "excerpts. Reply with JSON key: draft.",
            f"Ticket: {ticket['subject']}\n{ticket['body']}\n\nKB:\n{kb}")
        out["provider"] = self.name
        return out

    def verify(self, ticket: dict, draft: str, evidence: list[dict]) -> dict:
        out = self._complete_json(
            "Check the draft reply against the KB evidence and support "
            "policy (grounded, helpful, no placeholders). Reply with JSON "
            "keys: approved (bool), issues (list of strings).",
            f"Draft:\n{draft}\n\nEvidence titles: "
            f"{[a['title'] for a in evidence]}")
        out["provider"] = self.name
        return out


# ---------------------------------------------------------------- engine

class InferenceEngine:
    """Tries remote providers in order; falls back to the mock, labeled."""

    def __init__(self) -> None:
        self.mock = MockProvider()
        self._chain: list = []
        if adapter.remote_available:
            self._chain.append(RemoteProvider("zyrelyx"))
        if config.inference_remote_configured:
            self._chain.append(RemoteProvider("openai-compatible"))

    def _run(self, method: str, *args) -> dict:
        for provider in self._chain:
            try:
                return getattr(provider, method)(*args)
            except (ZyrelyxNotConfigured, Exception):
                continue  # fall through; final fallback labels itself
        return getattr(self.mock, method)(*args)

    def classify(self, subject: str, body: str) -> dict:
        return self._run("classify", subject, body)

    def draft(self, ticket: dict, evidence: list[dict]) -> dict:
        return self._run("draft", ticket, evidence)

    def verify(self, ticket: dict, draft: str, evidence: list[dict]) -> dict:
        return self._run("verify", ticket, draft, evidence)


engine = InferenceEngine()
