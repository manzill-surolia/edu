"""
Checks and orders a plan of subtasks that the model returns as JSON.

  - Each subtask has one job, explicit dependencies and a success check.
  - The plan is structured output with a schema, not prose to parse.
  - Dependencies decide what runs in order and what can run together.

Run:
  python 02-planning/task_decomposition.py          offline; validates
                                                    and orders a plan
  python 02-planning/task_decomposition.py --live   Claude writes the
                                                    plan (structured
                                                    outputs)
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
