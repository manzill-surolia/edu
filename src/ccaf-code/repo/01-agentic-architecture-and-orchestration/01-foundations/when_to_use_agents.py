"""
Topic 1.3 · When to use agentic architecture vs. simpler patterns
Domain 1 · Agentic Architecture & Orchestration (27%)

WHAT THE EXAM TESTS
  - Start with the simplest tier that works: single call -> workflow -> agent.
  - Four checks before choosing an agent: complexity (path not knowable up front), value
    (outcome justifies cost/latency), viability (model is good at this task), cost of error
    (mistakes can be caught and rolled back).
  - A "no" on any check means: stay at a simpler tier, or add a human/approval step.
  - Recognising over-engineering: a fixed 3-step extraction does not need an agent.

KEY IDEAS
  - Agents trade predictability for flexibility. Each extra turn adds tokens, latency, and a
    chance to go wrong. Workflows are easier to test, monitor, and price.
  - Distractor: "use an agent because the task uses tools". Tools fit inside workflows too.
  - Distractor: "use an agent for high-volume, latency-sensitive classification". A single
    call (possibly batched) is the right answer.

RUN
  python 01-foundations/when_to_use_agents.py     # offline; scores sample scenarios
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
# Scenarios in the style of exam questions. Read each one and predict the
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
