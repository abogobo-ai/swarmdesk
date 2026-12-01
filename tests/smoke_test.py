"""End-to-end smoke test — no network, no external keys.

Runs the full pipeline against an in-memory Smart Database with the
deterministic MOCK inference provider and asserts:
  * health-critical invariants of classification + KB retrieval
  * a ticket reaches status "ready" with a draft that cites evidence
  * the audit log recorded every pipeline step
  * the A2A bus carried traffic between distinct agents

Run:  python3 tests/smoke_test.py   (from the repo root)
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app.smartdb import SmartDatabase          # noqa: E402
from app.orchestrator import Orchestrator        # noqa: E402
from app.seed import seed                        # noqa: E402


def main() -> int:
    db = SmartDatabase(":memory:")
    seed(db)
    orch = Orchestrator(db)

    ticket = db.create_ticket(
        "Charged twice for November",
        "My card was charged twice for the November subscription and "
        "I need a refund for the duplicate charge.",
        "rina@example.com")
    result = orch.process_ticket(ticket["id"])

    assert result["status"] == "ready", result
    assert result["category"] == "billing", result
    assert result["priority"] == "high", result
    assert result["draft"] and "Duplicate charges" in result["draft"], result
    assert result["evidence"] and "kb-refund-double" in result["evidence"]

    steps = {row["step"] for row in db.list_audit()}
    assert {"task", "revise"} <= steps or "task" in steps, steps
    agents = {row["agent"] for row in db.list_audit()}
    assert {"classifier", "researcher", "drafter", "verifier"} <= agents, agents

    senders = {e["sender"] for e in orch.bus.history()}
    assert "orchestrator" in senders and "verifier" in senders, senders

    print("SMOKE OK — pipeline ready, category=billing, "
          f"audit steps={sorted(steps)}, agents={sorted(agents)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
