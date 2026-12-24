"""
Runs one subagent on one brief, in a conversation of its own.

  - The coordinator uses it for every Agent call (coordinator/).
  - The research and synthesis runs use it too.
"""

from __future__ import annotations

from coordinator.loop import talk, tool_result
from sources import tools
from subagents.team import AGENTS


def run_subagent(client, name: str, brief: str, run_tool=tools.run_tool, **extra) -> str:
    """Returns the subagent's final text. `run_tool` can be replaced, as errors/deadline.py does to add a deadline."""
    agent = AGENTS[name]

    def run_calls(calls: list) -> list[dict]:
        results = []
        for call in calls:
            try:
                results.append(tool_result(call, run_tool(call.name, call.input)))
            except LookupError as exc:  # a wrong file name: the subagent can read this and correct itself
                results.append(tool_result(call, str(exc), failed=True))
        return results

    # Step 3: Start the subagent in a new conversation with one message.
    #   Why: the brief is all it gets; the coordinator's history stays behind.
    #   - What the subagent reads stays in here.
    #   - Only its final text goes back.
    return talk(client, agent["prompt"], [tools.TOOLS[t] for t in agent["tools"]], brief, run_calls, **extra)
