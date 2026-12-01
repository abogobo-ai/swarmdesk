"""Specialist agents. Each agent exposes `handle(envelope) -> dict` and
is registered on the A2A bus by name. Agents hold no references to each
other — all coordination flows through bus envelopes and the
orchestrator.
"""
