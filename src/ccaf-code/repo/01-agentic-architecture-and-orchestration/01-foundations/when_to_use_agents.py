"""
Picks the simplest design for each sample scenario: call, workflow, agent.

  - Four checks: is the path unknown, worth the cost, within the model's
    reach, and are errors recoverable?
  - A "no" on any check keeps the design simpler, or adds a human step.

Run:
  python 01-foundations/when_to_use_agents.py   offline; scores sample
                                                scenarios
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Scenario:
    name: str
    steps_known_in_advance: bool   # can a developer write the step list today?
    needs_tools: bool              # must it read/act on live systems?
    value_justifies_cost: bool     # is a slower, pricier run worth it?
    model_is_capable: bool         # has the task type been shown to work?
    errors_recoverable: bool       # tests, review, rollback, or human approval exist?


def recommend(s: Scenario) -> str:
    """
    Decision procedure, simplest tier first.

    1) No tools and no multi-step reasoning      -> single LLM call.
    2) Steps known in advance                     -> workflow (code owns control flow).
    3) Steps NOT known in advance: check the four agent criteria.
       Any "no" -> do not hand control to the model; use a workflow with a
       human checkpoint, or narrow the task until the criteria pass.
    4) All four "yes"                             -> agent, with code-enforced limits.
    """
    if not s.needs_tools and s.steps_known_in_advance:
        return "single call"
    if s.steps_known_in_advance:
        return "workflow"

    failed = [
        label
        for label, ok in [
            ("value", s.value_justifies_cost),
            ("viability", s.model_is_capable),
            ("cost of error", s.errors_recoverable),
        ]
        if not ok
    ]
    if failed:
        return f"workflow + human checkpoint (agent criteria failed: {', '.join(failed)})"
    return "agent (with max-iterations, budget and permission limits)"


# ---------------------------------------------------------------------------
# Sample scenarios. Read each one and predict the
# answer before running the file.
# ---------------------------------------------------------------------------
SCENARIOS = [
    Scenario("Classify 2M support tickets by sentiment", True, False, True, True, True),
    Scenario("Extract invoice fields, validate, write to ERP", True, True, True, True, True),
    Scenario("Fix a failing test in an unfamiliar repo", False, True, True, True, True),
    Scenario("Autonomously move money between customer accounts", False, True, True, True, False),
    Scenario("Research a market across unknown sources and write a brief", False, True, True, True, True),
]

if __name__ == "__main__":
    for s in SCENARIOS:
        print(f"{s.name:<58} -> {recommend(s)}")
