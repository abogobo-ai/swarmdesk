"""Extended end-to-end tests — pipeline breadth, KB CRUD, stats, HTTP.

Part 1 (in-process, in-memory DB, MOCK inference):
  * every demo ticket completes the pipeline and lands on "ready"
  * classification covers several distinct categories
  * the verifier bounce loop fires at least once across the demo set
    (a 'revise' step appears in the audit log) and bounced tickets
    still finish "ready" with the Sources block in the final draft
  * every processed ticket has audit rows from all four agents
  * KB add -> searchable -> edit -> delete round-trip
  * seed() never overwrites user edits (seed-once semantics)
  * stats() agrees with the underlying tables

Part 2 (real HTTP): boots the actual server on an ephemeral port with
a temp database file and exercises the JSON API the UI uses.

Run:  python3 tests/e2e_test.py   (from the repo root)
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.smartdb import SmartDatabase          # noqa: E402
from app.orchestrator import Orchestrator        # noqa: E402
from app.seed import seed, DEMO_TICKETS          # noqa: E402

PASS = []


def check(name: str, cond: bool, detail: str = "") -> None:
    PASS.append(cond)
    print(f"  [{'ok' if cond else 'FAIL'}] {name} {detail}")
    if not cond:
        raise AssertionError(f"{name} {detail}")


def part1() -> None:
    print("Part 1 — pipeline breadth (in-memory, MOCK provider)")
    db = SmartDatabase(":memory:")
    seed(db)
    check("KB seeded with 12 articles", db.kb_count() == 12,
          f"got {db.kb_count()}")
    orch = Orchestrator(db)

    results = []
    for subject, body, requester in DEMO_TICKETS:
        t = db.create_ticket(subject, body, requester)
        results.append(orch.process_ticket(t["id"]))

    check("all demo tickets ready",
          all(r["status"] == "ready" for r in results),
          str([(r["subject"], r["status"]) for r in results]))
    cats = {r["category"] for r in results}
    check("at least 3 distinct categories", len(cats) >= 3, str(cats))

    audit = db.list_audit(limit=1000)
    bounces = [a for a in audit if a["step"] == "revise"]
    check("verifier bounce loop fired at least once", len(bounces) >= 1,
          f"bounces={len(bounces)}")
    bounced_ids = {a["ticket_id"] for a in bounces}
    for r in results:
        if r["id"] in bounced_ids:
            check("bounced ticket finished with Sources block",
                  "Sources consulted" in (r["draft"] or ""),
                  r["subject"])
            break
    for r in results:
        agents = {a["agent"] for a in audit if a["ticket_id"] == r["id"]}
        check(f"audit covers 4 agents for '{r['subject'][:24]}'",
              {"classifier", "researcher", "drafter", "verifier"} <= agents,
              str(agents))

    # KB CRUD round-trip
    db.add_kb_article("kb-test-1", "Zebra printer jam codes",
                      "Error Z-42 means the zebra printer has a paper "
                      "jam near the feed roller.", "printer zebra jam")
    hits = db.search_kb("zebra printer jam", limit=3)
    check("new article is retrievable",
          any(h["id"] == "kb-test-1" for h in hits), str([h["id"] for h in hits]))
    db.add_kb_article("kb-test-1", "Zebra printer jam codes v2",
                      "Updated body about the feed roller.", "printer")
    check("edit sticks", db.get_kb_article("kb-test-1")["title"].endswith("v2"))
    seed(db)  # must NOT clobber the edit (seed-once semantics)
    check("re-seed does not clobber user edits",
          db.get_kb_article("kb-test-1")["title"].endswith("v2"))
    check("delete works", db.delete_kb_article("kb-test-1")
          and db.get_kb_article("kb-test-1") is None)

    st = db.stats()
    check("stats totals agree",
          st["tickets_total"] == len(DEMO_TICKETS)
          and st["tickets_ready"] == len(DEMO_TICKETS)
          and st["verifier_bounces"] == len(bounces)
          and st["kb_articles"] == 12,
          json.dumps(st))


def _req(method: str, url: str, payload: dict | None = None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.status, json.loads(resp.read().decode())


def part2() -> None:
    print("Part 2 — HTTP API (real server, temp DB)")
    root = os.path.join(os.path.dirname(__file__), "..")
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, PORT="0", SWARMDESK_DB=os.path.join(tmp, "t.db"))
        # PORT=0 is not supported by config parsing for display, so pick
        # a concrete free port instead.
        import socket
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        env["PORT"] = str(port)
        proc = subprocess.Popen(
            [sys.executable, "-m", "app.server"], cwd=root, env=env,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        base = f"http://127.0.0.1:{port}"
        try:
            for _ in range(50):
                try:
                    code, health = _req("GET", base + "/api/health")
                    break
                except Exception:
                    time.sleep(0.2)
            else:
                raise RuntimeError("server did not come up")
            check("health ok + mock labeled",
                  code == 200 and health["ok"]
                  and health["inference_provider"] == "mock",
                  json.dumps(health))

            code, page = None, None
            with urllib.request.urlopen(base + "/", timeout=10) as resp:
                page = resp.read().decode()
            check("UI served with pricing tab",
                  "SwarmDesk" in page and "Growth" in page
                  and "$79" in page)

            code, out = _req("POST", base + "/api/tickets", {
                "subject": "Charged twice and locked out",
                "body": "My card was charged twice and now I am locked "
                        "out of my account, password rejected.",
                "requester": "e2e@example.com"})
            ticket = out["ticket"]
            check("ticket processed over HTTP",
                  code == 201 and ticket["status"] == "ready",
                  ticket["status"])
            check("evidence enriched with titles",
                  bool(ticket["evidence_articles"])
                  and "title" in ticket["evidence_articles"][0])

            code, out = _req("POST", base + f"/api/tickets/{ticket['id']}/approve")
            check("approve -> sent", out["ticket"]["status"] == "sent")

            code, out = _req("GET", base + "/api/kb")
            check("KB list over HTTP", code == 200 and len(out["articles"]) == 12)
            code, out = _req("POST", base + "/api/kb", {
                "title": "HTTP-added article", "body": "Body via API.",
                "tags": "api"})
            aid = out["article"]["id"]
            check("KB create over HTTP", code == 201 and aid.startswith("kb-"))
            code, out = _req("PUT", base + f"/api/kb/{aid}", {
                "title": "HTTP-added article v2", "body": "Edited body.",
                "tags": "api v2"})
            check("KB edit over HTTP",
                  out["article"]["title"].endswith("v2"))
            code, out = _req("DELETE", base + f"/api/kb/{aid}")
            check("KB delete over HTTP", out["deleted"] == aid)

            code, out = _req("GET", base + "/api/stats")
            check("stats over HTTP",
                  out["stats"]["tickets_sent"] == 1
                  and out["stats"]["kb_articles"] == 12,
                  json.dumps(out["stats"]))
            code, out = _req("GET", base + f"/api/audit?ticket={ticket['id']}")
            check("audit filtered by ticket",
                  len(out["audit"]) >= 4
                  and all(a["ticket_id"] == ticket["id"] for a in out["audit"]),
                  f"rows={len(out['audit'])}")
            code, out = _req("GET", base + "/api/feed")
            check("feed has A2A traffic", len(out["feed"]) >= 8,
                  f"events={len(out['feed'])}")
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()


def main() -> int:
    part1()
    part2()
    print(f"E2E OK — {sum(PASS)}/{len(PASS)} checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
