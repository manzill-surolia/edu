"""
Topic 1.7 · Orchestrator–subagent model — roles, scope, and context isolation
Domain 1 · Agentic Architecture & Orchestration (27%)

WHAT THE EXAM TESTS
  - The orchestrator owns the goal, splits work, delegates, and synthesises. Subagents do one
    scoped job and return a compact result.
  - Context isolation: each subagent starts with a FRESH context holding only its brief.
    It does not see the orchestrator's history, and the orchestrator does not see the
    subagent's intermediate reading, only its summary.
  - Least privilege: each subagent gets only the tools its job needs.
  - The brief must be self-contained (goal, inputs, constraints, output format), because the
    subagent has nothing else to go on.

KEY IDEAS
  - Why isolate: keeps the orchestrator's context small (only summaries come back), stops one
    subagent's mistakes or prompt-injected content from leaking into others, enables parallelism.
  - Cost: briefs and summaries lose detail; multi-agent runs use several times more tokens.
  - Distractor: "pass the full conversation history to every subagent". Defeats isolation and cost.
  - Distractor: "give every subagent all tools for flexibility". Violates least privilege.

RUN
  python 03-multi-agent/orchestrator_subagents.py           # offline
  python 03-multi-agent/orchestrator_subagents.py --live    # subagents call Claude
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass

MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-6")
WORKER_MODEL = os.environ.get("CLAUDE_WORKER_MODEL", "claude-sonnet-5-6")  # cheaper model for scoped work
LIVE = "--live" in sys.argv


@dataclass(frozen=True)
class SubagentSpec:
    """
    A subagent's definition: role (system prompt), the ONLY tools it may use,
    and the model. Tools are an allow-list, enforced when tools are executed.
    """
    role: str
    system: str
    tools: tuple[str, ...]


SPECS = {
    "researcher": SubagentSpec("researcher", "You find facts and cite sources. Return at most 5 bullets.", ("web_search",)),
    "analyst": SubagentSpec("analyst", "You compute figures from given data. Show the formula.", ("run_python",)),
}


@dataclass
class Brief:
    """
    The ONLY thing a subagent receives. It must stand alone: goal, inputs,
    constraints and the output format the orchestrator expects back.
    """
    goal: str
    inputs: str
    constraints: str
    output_format: str

    def render(self) -> str:
        return (
            f"<goal>{self.goal}</goal>\n<inputs>{self.inputs}</inputs>\n"
            f"<constraints>{self.constraints}</constraints>\n<output_format>{self.output_format}</output_format>"
        )


def run_subagent(spec: SubagentSpec, brief: Brief) -> str:
    """
    Context isolation in code: a NEW messages list containing only the brief.
    Nothing from the orchestrator's conversation is passed in.
    """
    messages = [{"role": "user", "content": brief.render()}]
    if not LIVE:
        return f"[{spec.role}] summary for '{brief.goal}' (tools allowed: {', '.join(spec.tools)})"
    import anthropic

    response = anthropic.Anthropic().messages.create(
        model=WORKER_MODEL, max_tokens=4000, system=spec.system, messages=messages,
        output_config={"effort": "low"},  # scoped work: low effort keeps workers cheap and fast
    )
    return "".join(b.text for b in response.content if b.type == "text")


def orchestrate(goal: str) -> str:
    """
    The orchestrator:
      1. decomposes the goal (hard-coded here; in practice a model call with a schema),
      2. writes a self-contained brief per subtask and picks the specialist,
      3. collects ONLY the compact summaries,
      4. synthesises the final answer from those summaries.
    Its own context never contains the subagents' raw reading.
    """
    assignments = [
        ("researcher", Brief("Find 2025 EV sales for the EU", "public sources", "cite each figure", "bullets with source")),
        ("analyst", Brief("Compute year-on-year growth", "2024=2.0M, 2025=2.4M", "no external data", "one number + formula")),
    ]
    summaries = [run_subagent(SPECS[role], brief) for role, brief in assignments]

    synthesis_context = "\n".join(summaries)   # all the orchestrator ever sees from workers
    return f"Final answer for '{goal}', built from {len(summaries)} summaries:\n{synthesis_context}"


if __name__ == "__main__":
    print(orchestrate("Brief me on EU EV market growth"))
