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

    # Step 3: Start each subagent in a new conversation, rather than relying on automatic context inheritance.
    #
    #   A subagent does not see the coordinator's conversation. When web-search starts, it knows nothing of the question, the other subagents or what they found, except what its brief says, so the brief must carry everything it needs.
    #
    #   Good practice: start each subagent with a complete brief, its own system prompt and only its tools, because it sees none of the coordinator's conversation.
    #   Bad practice: a brief that assumes the subagent knows the question or the other agents' results: it starts with nothing else, so it guesses or searches the wrong thing.
    #
    #   So every subagent runs in a conversation of its own, with its own system prompt and tools and the brief as its one message; run_subagent(client, name, brief, run_tool) starts it.
    # talk(client, system, tools, prompt, run_calls) starts a new list of messages that holds the brief alone, with only the tools named in the subagent's definition.
    # What the subagent reads stays in here: talk() returns only its final text, and that is the report the coordinator gets.
    return talk(client, agent["prompt"], [tools.TOOLS[t] for t in agent["tools"]], brief, run_calls, **extra)
