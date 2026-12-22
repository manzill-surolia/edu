"""
Topic 1.4 · Task analysis and decomposition strategies
Domain 1 · Agentic Architecture & Orchestration (27%)

WHAT THE EXAM TESTS
  - Breaking a goal into subtasks that are small, independently checkable, and have clear inputs/outputs.
  - Decomposition styles: by step (sequential pipeline), by data (map over items), by expertise
    (specialist roles), by dependency graph (DAG: some parallel, some ordered).
  - Each subtask needs a success criterion, so failure is detected where it happens.
  - Asking the model to produce the plan as STRUCTURED output (schema), not free text.

KEY IDEAS
  - Good subtasks: one responsibility, explicit dependencies, verifiable output.
  - Over-decomposition adds coordination cost and context hand-offs; under-decomposition makes
    each step too big to check. Aim for the coarsest split that is still verifiable.
  - Distractor: "let the model decompose in prose and parse it". Use a JSON schema instead.
  - Distractor: "decompose by number of tokens". Decompose by responsibility and dependency.

RUN
  python 02-planning/task_decomposition.py           # offline: validates and orders a sample plan
  python 02-planning/task_decomposition.py --live    # asks Claude for a plan with structured outputs
"""

from __future__ import annotations

import json
import os
import sys

MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-6")

# ---------------------------------------------------------------------------
# The plan schema. Asking for this shape (structured outputs) gives us a plan
# code can check: ids, explicit dependencies, and a success check per subtask.
# ---------------------------------------------------------------------------
PLAN_SCHEMA = {
    "type": "object",
    "properties": {
        "subtasks": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "description": {"type": "string"},
                    "strategy": {"type": "string", "enum": ["step", "data", "expertise"]},
                    "depends_on": {"type": "array", "items": {"type": "string"}},
                    "success_check": {"type": "string"},
                },
                "required": ["id", "description", "strategy", "depends_on", "success_check"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["subtasks"],
    "additionalProperties": False,
}

SAMPLE_PLAN = {
    "subtasks": [
        {"id": "collect", "description": "Pull last quarter's tickets", "strategy": "step", "depends_on": [], "success_check": "row count > 0"},
        {"id": "classify", "description": "Tag each ticket by product area", "strategy": "data", "depends_on": ["collect"], "success_check": "every ticket has one tag"},
        {"id": "billing_review", "description": "Billing specialist summarises billing tags", "strategy": "expertise", "depends_on": ["classify"], "success_check": "summary cites ticket ids"},
        {"id": "infra_review", "description": "Infra specialist summarises outage tags", "strategy": "expertise", "depends_on": ["classify"], "success_check": "summary cites ticket ids"},
        {"id": "report", "description": "Merge summaries into one report", "strategy": "step", "depends_on": ["billing_review", "infra_review"], "success_check": "both sections present"},
    ]
}


def validate_and_order(plan: dict) -> list[list[str]]:
    """
    Code checks the model's plan before anything runs:
      - every dependency must point to a real subtask,
      - no cycles,
    then groups subtasks into "waves": everything in one wave can run in parallel,
    waves run in order. This is a topological sort (Kahn's algorithm).
    """
    tasks = {t["id"]: set(t["depends_on"]) for t in plan["subtasks"]}
    for tid, deps in tasks.items():
        missing = deps - tasks.keys()
        if missing:
            raise ValueError(f"{tid} depends on unknown subtasks {missing}")

    waves, done = [], set()
    while len(done) < len(tasks):
        ready = sorted(t for t, deps in tasks.items() if t not in done and deps <= done)
        if not ready:
            raise ValueError("cycle in plan")
        waves.append(ready)
        done.update(ready)
    return waves


def plan_live(goal: str) -> dict:
    """Ask Claude for a plan that MUST match PLAN_SCHEMA (structured outputs)."""
    import anthropic

    client = anthropic.Anthropic()
    response = client.messages.create(
        model=MODEL,
        max_tokens=16000,
        output_config={"format": {"type": "json_schema", "schema": PLAN_SCHEMA}},
        messages=[{"role": "user", "content": f"Decompose this goal into 3-7 verifiable subtasks: {goal}"}],
    )
    if response.stop_reason != "end_turn":  # e.g. max_tokens, refusal, schema_enforcement_failed
        raise RuntimeError(f"no usable plan: {response.stop_reason}")
    text = next(b.text for b in reversed(response.content) if b.type == "text")
    return json.loads(text)


if __name__ == "__main__":
    plan = plan_live("Write a quarterly support-quality report") if "--live" in sys.argv else SAMPLE_PLAN
    for i, wave in enumerate(validate_and_order(plan), 1):
        print(f"wave {i}: {wave}  ({'parallel' if len(wave) > 1 else 'single'})")
