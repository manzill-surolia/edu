"""
Replans the remaining work when a step fails, and asks when unclear.

  - Done steps are kept; only the rest of the plan changes.
  - Replanning is capped, so a confused agent can't loop forever.
  - A request with readings that lead to different outcomes gets
    a clarifying question before anything runs.

Run:
  python 02-planning/replanning.py     offline
"""

from __future__ import annotations

from dataclasses import dataclass, field

MAX_REPLANS = 2


@dataclass
class Step:
    name: str
    ok: bool = True          # simulated outcome of running the step


@dataclass
class Run:
    done: list[str] = field(default_factory=list)
    replans: int = 0
    log: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Ambiguity check, done BEFORE planning.
# The rule: list the plausible interpretations; if they lead to different
# irreversible actions, ask. Otherwise proceed and record the assumption.
# In production the interpretations come from the model (structured output).
# ---------------------------------------------------------------------------
def resolve_ambiguity(request: str) -> tuple[str, str | None]:
    if "delete old" in request:
        readings = ["older than 30 days", "older than 1 year"]
        return "ask", f"Which do you mean: {' or '.join(readings)}? Deletion cannot be undone."
    return "proceed", "Assumed: report for the current quarter."


def make_plan(goal: str, avoid: set[str]) -> list[Step]:
    """
    Stand-in for "ask the model for a plan". The avoid-set carries what we learned:
    a replan must not propose the approach that just failed.
    """
    if "primary_api" not in avoid:
        return [Step("fetch_from_primary_api", ok=False), Step("summarise")]
    return [Step("fetch_from_cache_export"), Step("summarise")]


def execute(goal: str) -> Run:
    run, avoid = Run(), set()
    plan = make_plan(goal, avoid)
    while plan:
        step = plan.pop(0)
        if step.ok:
            run.done.append(step.name)
            run.log.append(f"ok    {step.name}")
            continue

        # -------------------------------------------------------------------
        # Observation contradicted the plan: re-plan the remaining work.
        # Completed steps stay in run.done; we do not redo them.
        # The replan budget is enforced in code.
        # -------------------------------------------------------------------
        run.log.append(f"fail  {step.name} -> replanning")
        if run.replans >= MAX_REPLANS:
            run.log.append("stop  replan budget exhausted, escalate to a human")
            break
        run.replans += 1
        avoid.add("primary_api")
        plan = [s for s in make_plan(goal, avoid) if s.name not in run.done]
    return run


if __name__ == "__main__":
    for request in ["delete old log files", "write the support report"]:
        decision, note = resolve_ambiguity(request)
        print(f"{request!r}: {decision} - {note}")

    result = execute("write the support report")
    print("\n".join(result.log))
    print("replans used:", result.replans)
