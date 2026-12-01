# SwarmDesk — Multi-Agent Support Operations

![Platform](https://img.shields.io/badge/platform-Zyrelyx%20AI%20Platform-blue)
![Runtime](https://img.shields.io/badge/runtime-Python%203.12%20stdlib%20only-green)
![Status](https://img.shields.io/badge/status-hackathon%20scaffold-orange)

**SwarmDesk** is a support-operations SaaS for small SaaS teams. Every incoming
support ticket is handled by a crew of specialized AI agents — **Classifier,
Researcher, Drafter, Verifier** — coordinated by an **Orchestrator** over an
explicit **agent-to-agent bus**, grounded in a **Smart Database** knowledge
base, with every agent action written to an auditable provenance log. No draft
reaches a human until an independent Verifier agent has checked it against the
retrieved evidence.

Built for the **Zyrelyx Global AI Hackathon** (Dec 1–7, 2026).

## How it maps to the Zyrelyx AI Platform

| Platform component | Where it lives | What it does |
|---|---|---|
| **Orchestrator** | `app/orchestrator.py` | Runs the ticket pipeline as an explicit step graph; retries/failure states are surfaced, each step timed and audited |
| **Inference Engine** | `app/inference.py` | Structured inference (classify / draft / verify) with a provider chain and an evaluation pass |
| **Smart Database** | `app/smartdb.py` | SQLite store: tickets, KB with FTS5 retrieval, agent memory, append-only audit/provenance log |
| **Agent-to-Agent** | `app/bus.py` | Typed message envelopes between agents; agents never call each other directly. The UI's Activity Feed renders live bus traffic |

All platform access goes through one integration seam,
`app/zyrelyx_adapter.py`. If the organizers publish an official Zyrelyx
endpoint, set `ZYRELYX_API_BASE` / `ZYRELYX_API_KEY` and the adapter routes
there — nothing else changes.

> **Honesty note on inference:** with no API key configured, the Inference
> Engine falls back to a deterministic built-in engine whose output is
> labeled **`MOCK`** in API responses (`"provider": "mock"`) and in the UI.
> Set `INFERENCE_API_BASE` / `INFERENCE_API_KEY` (any OpenAI-compatible
> endpoint) to use a live model. The demo never presents mock output as a
> live model call.

## Quick start (zero dependencies)

```bash
python3 tests/smoke_test.py     # end-to-end pipeline check
./run.sh                        # serves http://localhost:8000
```

Open the page, click **Load demo tickets**, and watch the Agent Activity Feed
while the pipeline triages, researches, drafts and verifies each ticket.
Then submit your own ticket and approve the verified draft.

## API

| Endpoint | Description |
|---|---|
| `GET /api/health` | platform mode + inference provider |
| `GET /api/tickets` | list tickets |
| `POST /api/tickets` | create ticket → runs the full pipeline |
| `POST /api/tickets/<id>/approve` | mark a verified draft as sent |
| `POST /api/demo/seed` | load the demo ticket set |
| `GET /api/feed` | agent-to-agent bus history |
| `GET /api/audit` | Smart Database audit/provenance log |

## Status (2 Dec 2026 — scaffold)

Working end-to-end today: server + API, all four platform modules, the
4-agent pipeline including the verifier bounce loop, KB seeding + FTS
retrieval, demo tickets, smoke test, vanilla-JS UI with live bus feed.

Roadmap before submission (Dec 7): pipeline hardening (timeouts, rate-limit
paths), hosted deployment, demo video, per-tenant workspaces and auth.

## Layout

```
app/            platform modules + agents + server (stdlib only)
web/            UI (vanilla HTML/CSS/JS, no build step)
tests/          smoke test
../DESIGN.md    recon + design notes (in the parent workspace folder)
```
