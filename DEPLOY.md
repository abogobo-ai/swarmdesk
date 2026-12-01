# Deploying SwarmDesk (1 page)

SwarmDesk is a zero-dependency Python 3.12 app: one process serves the
UI and the JSON API. No build step, no packages to install.

## Option A — Render free tier (primary, public URL)

1. Push this repo to a public GitHub repository.
2. Render dashboard → **New → Web Service** → connect the repo.
   Render reads `render.yaml`: build command `true`, start command
   `python3 -m app.server`, free plan.
3. Deploy. First boot seeds the knowledge base automatically; open
   the URL and click **Load demo tickets (8)** to populate the demo
   workspace.

Caveats that matter for judging:

- **Spin-down:** free instances sleep after ~15 min idle; the first
  request afterwards takes ~50 s. Open the URL once before recording
  the demo video or sharing it with judges.
- **Ephemeral disk:** the SQLite database (`/tmp/swarmdesk.db`) resets
  on every redeploy/restart. KB articles added in the UI do not
  survive a restart on the free tier — for a persistent demo, bake
  articles into `app/seed.py` and redeploy.
- **Inference:** with no env vars set, the app runs on the built-in
  deterministic engine, labeled **MOCK** in the UI. To use the
  verified keyless free tier instead, uncomment the
  `INFERENCE_API_BASE` / `INFERENCE_MODEL` lines in `render.yaml`
  (anonymous quota is per-IP and shared — expect occasional fallbacks
  to MOCK, which the UI badge reports honestly).

## Option B — Local (offline, identical behavior)

```bash
python3 tests/smoke_test.py   # pipeline check
python3 tests/e2e_test.py     # 30-check end-to-end suite
./run.sh                      # http://localhost:8000
```

## Pre-demo checklist

- [ ] Service awake (open the URL, wait for the dashboard).
- [ ] Health badge shows the inference mode you intend to present.
- [ ] Demo tickets loaded; stats row shows 8 processed, bounce rate
      visible; submit one fresh ticket live so the feed moves.
