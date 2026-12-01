"""SwarmDesk application package.

SwarmDesk is a multi-agent support-operations SaaS built for the
Zyrelyx Global AI Hackathon. Its architecture implements the four
Zyrelyx AI Platform components as first-class modules:

  Orchestrator      -> app/orchestrator.py
  Inference Engine  -> app/inference.py
  Smart Database    -> app/smartdb.py
  Agent-to-Agent    -> app/bus.py

All platform access goes through app/zyrelyx_adapter.py (the single
integration seam). See ../DESIGN.md for the verification notes on
platform availability.
"""
