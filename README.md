# SwarmDesk — Multi-Agent Support Operations

![Platform](https://img.shields.io/badge/architecture-Orchestrator%20·%20Inference%20·%20Smart%20DB%20·%20A2A-blue)
![Runtime](https://img.shields.io/badge/runtime-Python%203.12%20stdlib%20only-green)
![Tests](https://img.shields.io/badge/tests-smoke%20%2B%2030%2F30%20e2e-brightgreen)
![Status](https://img.shields.io/badge/status-complete%20demo-success)

**SwarmDesk** is a support-operations SaaS for small SaaS teams. Every
incoming ticket is handled by a crew of specialized agents —
**Classifier, Researcher, Drafter, Verifier** — coordinated by an
**Orchestrator** over an explicit **agent-to-agent bus**, grounded in a
**Smart Database** knowledge base, with every agent action written to
an auditable provenance log. **No draft reaches a human until an
independent Verifier agent has checked it** against everything the
Researcher retrieved — a draft that ignores evidence is bounced back
with concrete revision notes, exactly once, and the loop is visible
live in the Agent Activity Feed.

Built for the **Zyrelyx Global AI Hackathon** (Dec 1–7, 2026).

## The four platform components (our own modules — no external platform required)

| Component | Where it lives | What it does |
|---|---|---|
| **Orchestrator** | `app/orchestrator.py` | Runs the pipeline as an explicit step graph (classify → research → draft → verify → revise once → ready); every step timed and audited; failures surface as ticket state, never swallowed |
| **Inference Engine** | `app/inference.py` | Structured inference (classify / draft / verify) behind a provider chain with an evaluation pass |
| **Smart Database** | `app/smartdb.py` | SQLite store: tickets, KB with FTS5 retrieval + term-coverage precision scoring, agent memory, append-only audit/provenance log; dashboard stats are computed from the audit log, not separate counters |
| **Agent-to-Agent** | `app/bus.py` | Typed message envelopes between agents; agents never import or call each other. The UI feed renders live bus traffic |

## Features

- **Verifier-gated pipeline** — grounding-completeness gate: multi-source
  tickets must cite *all* retrieved evidence in a Sources block before
  a human sees the draft; one bounded revision loop, never an infinite one.
- **Knowledge base you can edit** — add/edit/delete articles from the UI;
  edits take effect on the next ticket (seed data loads once and never
  overwrites user edits).
- **Live dashboard** — tickets processed, ready/sent counts, average
  agent steps per ticket, verifier bounce rate, SLA timers per ticket,
  per-ticket audit trail (agent, step, latency, input hash).
- **Retrieval with precision scoring** — FTS5 candidates are re-scored by
  distinct-term coverage (stopword-filtered); single-topic tickets ground
  in one article, multi-topic tickets in several.
- **Pricing built in** — the Pricing tab lays out the three tiers and the
  unit economics (see *Monetization* below).

## Quick start (zero dependencies)

```bash
python3 tests/smoke_test.py   # fast pipeline check
python3 tests/e2e_test.py     # full suite: 30 checks, incl. real HTTP
./run.sh                      # serves http://localhost:8000
```

Open the page, click **Load demo tickets (8)**, and watch the feed while
the pipeline triages, researches, drafts and verifies each ticket. Then
submit your own ticket, edit a KB article, submit again, and approve
the verified draft.

## Inference providers — honest by design

Every inference response carries the provider that actually served it.
The chain is: an optional configured remote endpoint first, then the
built-in deterministic engine, which is labeled **`MOCK`** in API
responses (`"provider": "mock"`) and in the UI badge. The demo never
presents mock output as a live model call.

An optional live provider needs no key: **Pollinations**
(`https://text.pollinations.ai/openai`, OpenAI-compatible) was verified
with real calls on 2 Dec 2026, including a full structured classify
call through this app's own `RemoteProvider` (returned with
`"provider": "openai-compatible"` — see `.env.example` to enable it).
Its anonymous tier allows ~100 replies/day **per IP**, so on shared
egress IPs the quota can be exhausted (HTTP 402 `FREE_LIMIT`, observed
and logged); when that happens the engine falls back to MOCK and the
badge says so. Any other OpenAI-compatible endpoint (with key) works
via the same env vars.

## Validation (2 Dec 2026)

- `tests/smoke_test.py` — passes (pipeline → ready, category=billing).
- `tests/e2e_test.py` — **30/30 checks pass**: all 8 demo tickets reach
  "ready" across 3+ categories; audit rows from all 4 agents per ticket;
  KB CRUD round-trip incl. seed-once semantics; stats agree with the
  underlying tables; full HTTP API exercised against a real server.
- Seeded demo set, measured: **8 tickets, 42 audit events, 5.2 avg
  agent steps/ticket, verifier bounce rate 62.5%** — single-topic
  tickets pass verification first try; multi-topic tickets bounce once
  for incomplete grounding, then pass with the Sources block.

## Monetization

Priced per *processed ticket*, not per seat, against the ~$15–25 cost
of a human-handled ticket: **Starter $29/mo** (500 tickets),
**Growth $79/mo** (2,500 tickets, ≈$0.03 per verified draft),
**Scale $199/mo** (10,000 tickets, custom verifier policies, BYO model
endpoint), with per-ticket overage. The knowledge base and audit
history live in SwarmDesk, which keeps switching costs real; expansion
revenue tracks the customer's own support volume. Full rationale is on
the app's Pricing tab.

## API

| Endpoint | Description |
|---|---|
| `GET /api/health` | platform mode + inference provider chain |
| `GET /api/stats` | dashboard counters computed from the audit log |
| `GET /api/tickets` | list tickets (evidence enriched with titles) |
| `POST /api/tickets` | create ticket → runs the full pipeline |
| `POST /api/tickets/<id>/approve` | mark a verified draft as sent |
| `POST /api/demo/seed` | create + process the 8 demo tickets |
| `GET/POST /api/kb` · `PUT/DELETE /api/kb/<id>` | knowledge-base CRUD |
| `GET /api/feed` | agent-to-agent bus history |
| `GET /api/audit?ticket=<id>` | audit/provenance log, filterable |

## Deployment

See **DEPLOY.md** (Render free tier via `render.yaml`, spin-down and
ephemeral-disk caveats, pre-demo checklist).

## Layout

```
app/            platform modules + agents + server (stdlib only)
web/            UI (vanilla HTML/CSS/JS, no build step)
tests/          smoke test + 30-check e2e suite
render.yaml     Render free-tier deployment
DEPLOY.md       deployment guide
```

## Roadmap

Per-tenant workspaces + auth, async worker queue for the pipeline,
webhook ingestion from real helpdesks, verifier policy editor.
