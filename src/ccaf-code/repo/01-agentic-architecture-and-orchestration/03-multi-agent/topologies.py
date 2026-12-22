"""
Topic 1.8 · Multi-agent topology patterns — hub-and-spoke, pipeline, peer-to-peer
Domain 1 · Agentic Architecture & Orchestration (27%)

WHAT THE EXAM TESTS
  - Hub-and-spoke: one coordinator talks to every worker; workers never talk to each other.
    Central control, easy to observe; the hub is a bottleneck and single point of failure.
  - Pipeline: agents in a fixed chain, each transforms and passes on (A -> B -> C).
    Simple, predictable; an early error flows downstream, and stages wait on each other.
  - Peer-to-peer: agents message each other directly (e.g. debate, negotiation).
    Flexible and emergent; hardest to bound, debug and terminate.
  - Picking the topology from the scenario: who must coordinate, is the order fixed, is
    traceability required.

KEY IDEAS
  - Default to hub-and-spoke for most production systems: traceable and bounded.
  - Pipeline when every item goes through the same fixed stages (ingest -> extract -> validate).
  - Peer-to-peer needs explicit termination (max rounds) and a shared message log.
  - Distractor: "peer-to-peer is most scalable, so prefer it". It is the hardest to control.

RUN
  python 03-multi-agent/topologies.py     # offline; prints the message flow of each topology
"""

from __future__ import annotations

from typing import Callable

Agent = Callable[[str], str]


def make_agent(name: str) -> Agent:
    """Stand-in for an agent: in production each would be its own model call + tools."""
    return lambda msg: f"{name}({msg})"


# ---------------------------------------------------------------------------
# Hub-and-spoke
# The hub sends a brief to each spoke and receives a result. Spokes have no
# references to each other, so every message passes through (and is logged by)
# the hub. That is what makes this topology easy to audit.
# ---------------------------------------------------------------------------
def hub_and_spoke(task: str) -> list[str]:
    spokes = {name: make_agent(name) for name in ["search", "code", "writer"]}
    log = []
    for name, agent in spokes.items():
        result = agent(task)
        log.append(f"hub -> {name} -> hub : {result}")
    log.append("hub synthesises the final answer")
    return log


# ---------------------------------------------------------------------------
# Pipeline
# Fixed order. Each stage's output is the next stage's input. A validation
# gate between stages stops bad data before it propagates.
# ---------------------------------------------------------------------------
def pipeline(document: str) -> list[str]:
    stages = [make_agent(n) for n in ["ingest", "extract", "validate", "load"]]
    log, payload = [], document
    for stage in stages:
        payload = stage(payload)
        if "corrupt" in payload:           # gate: stop early instead of passing errors on
            log.append("gate: stopped pipeline")
            break
        log.append(payload)
    return log


# ---------------------------------------------------------------------------
# Peer-to-peer
# Agents address each other directly through a shared message log. There is
# no coordinator, so termination must be explicit: a max-rounds limit and a
# stopping condition (here: agreement).
# ---------------------------------------------------------------------------
def peer_to_peer(question: str, max_rounds: int = 3) -> list[str]:
    positions = {"optimist": 0.9, "skeptic": 0.4}
    log = []
    for rnd in range(1, max_rounds + 1):
        # each peer reads the other's latest position and concedes 30% of the gap
        o, s = positions["optimist"], positions["skeptic"]
        gap = o - s
        positions = {"optimist": o - 0.3 * gap, "skeptic": s + 0.3 * gap}
        log.append(f"round {rnd}: optimist <-> skeptic  {positions['optimist']:.2f} / {positions['skeptic']:.2f}")
        if abs(positions["optimist"] - positions["skeptic"]) <= 0.1:
            log.append("agreement reached")
            break
    else:
        log.append("max rounds hit: hand to a human or a judge agent")
    return log


if __name__ == "__main__":
    for title, lines in [
        ("HUB-AND-SPOKE", hub_and_spoke("compare vendors")),
        ("PIPELINE", pipeline("invoice.pdf")),
        ("PEER-TO-PEER", peer_to_peer("ship on Friday?")),
    ]:
        print(title)
        print("\n".join("  " + line for line in lines))
