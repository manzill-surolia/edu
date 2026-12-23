"""
Carries out one Agent call. Every coordinator in this project uses it, so a failed
subagent looks the same everywhere and never ends the run.
"""

from __future__ import annotations

from coordinator.loop import AgentStopped, tool_result
from errors.context import error_context
from errors.deadline import SubagentTimeout
from subagents.runner import run_subagent


def run_call(client, call, partial: list | None = None, run=run_subagent, **extra) -> dict:
    """The tool_result for one Agent call: the subagent's report, or errors/context.py's structure when it failed.
    `partial` is the list a deadline fills with results. `run` can be replaced when more than the bare subagent has
    to run (a schema, a check of its draft); `extra` goes to it."""
    name, brief = call.input["subagent_type"], call.input["prompt"]
    try:
        return tool_result(call, run(client, name, brief, **extra))
    except SubagentTimeout as exc:
        return tool_result(call, error_context(name, "timeout", str(exc), partial or [], "no answer before the deadline"),
                           failed=True)
    except AgentStopped as exc:  # a refusal, max_tokens, the round limit or a reply that is not JSON
        return tool_result(call, error_context(name, exc.kind, brief, partial or [], str(exc)), failed=True)
